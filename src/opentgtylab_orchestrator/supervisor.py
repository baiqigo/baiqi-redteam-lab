"""Event-sourced supervisor with a knowledge gate before every plan round."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Protocol, TypedDict
from urllib.parse import urlparse

from langgraph.graph import END, START, StateGraph

from .blackboard import CaseBlackboard
from .contracts import BudgetLimit, IdentityContext, WorkerResult, WorkerTask
from .merge import merge_results
from .termination import TerminationDecision, evaluate_termination
from .workers import WorkerBinding, WorkerRegistry


class Retriever(Protocol):
    def retrieve(self, case_state: dict[str, Any]) -> dict[str, Any]: ...


class ScopeEvaluator(Protocol):
    def allows(self, case_state: dict[str, Any], capability: str, task_input: dict[str, Any]) -> bool: ...


@dataclass(frozen=True)
class CaseScopeEvaluator:
    def allows(self, case_state: dict[str, Any], capability: str, task_input: dict[str, Any]) -> bool:
        scope = case_state.get("scope", {})
        targets = scope.get("targets", []) if isinstance(scope, dict) else scope
        requested = task_input.get("target") or task_input.get("url")
        if not requested:
            return bool(targets)
        requested_host = (urlparse(str(requested)).hostname or str(requested)).lower()
        return any(
            requested_host == (urlparse(str(target)).hostname or str(target)).lower()
            for target in targets
        )


class SupervisorState(TypedDict, total=False):
    round_number: int
    max_rounds: int
    initial_capabilities: list[str]
    capabilities: list[str]
    bindings: dict[str, WorkerBinding]
    tasks: list[WorkerTask]
    dispatch_snapshot: dict[str, Any]
    results: list[WorkerResult]
    retrieval: dict[str, Any]
    decision: TerminationDecision


@dataclass
class SupervisorResult:
    decision: TerminationDecision
    rounds: int
    state: dict[str, Any]


class LocalSupervisor:
    def __init__(self, blackboard: CaseBlackboard, workers: WorkerRegistry, retriever: Retriever, *, max_rounds: int = 4, max_concurrency: int = 4, scope_evaluator: ScopeEvaluator | None = None):
        self.blackboard = blackboard
        self.workers = workers
        self.retriever = retriever
        self.max_rounds = max_rounds
        self.max_concurrency = max_concurrency
        self.scope_evaluator = scope_evaluator or CaseScopeEvaluator()
        self.graph = self._build_graph()

    def _build_graph(self):
        graph = StateGraph(SupervisorState)
        graph.add_node("retrieve", self._retrieve)
        graph.add_node("plan", self._plan)
        graph.add_node("dispatch", self._dispatch)
        graph.add_node("ingest", self._ingest)
        graph.add_node("decide", self._decide)
        graph.add_edge(START, "retrieve")
        graph.add_edge("retrieve", "plan")
        graph.add_conditional_edges("plan", lambda state: "dispatch" if state.get("tasks") else "decide", {"dispatch": "dispatch", "decide": "decide"})
        graph.add_edge("dispatch", "ingest")
        graph.add_edge("ingest", "retrieve")
        graph.add_conditional_edges("decide", lambda state: "retrieve" if state["decision"].status == "CONTINUE" else "end", {"retrieve": "retrieve", "end": END})
        return graph.compile()

    def run(self, initial_capabilities: list[str]) -> SupervisorResult:
        current = self.blackboard.load().get("supervisor", {})
        start_round = int(current.get("round_number", 0))
        output = self.graph.invoke({"round_number": start_round, "max_rounds": self.max_rounds, "initial_capabilities": initial_capabilities, "capabilities": []}, {"recursion_limit": max(25, self.max_rounds * 10)})
        return SupervisorResult(output["decision"], int(output["round_number"]), self.blackboard.load())

    def _plan(self, state: SupervisorState) -> dict[str, Any]:
        round_number = int(state.get("round_number", 0))
        case_state = self.blackboard.load()
        board = case_state.get("blackboard", {})
        completed_capabilities = set(board.get("completed_capabilities", []))
        capabilities = list(state.get("initial_capabilities", [])) if round_number == 0 else list(state.get("retrieval", {}).get("next_capabilities", []))
        capabilities = [item for item in dict.fromkeys(capabilities) if item and item not in completed_capabilities]
        snapshot = self.blackboard.snapshot()
        task_input = {"case_id": case_state.get("slug", ""), "scope": case_state.get("scope", {}), "objective": case_state.get("objective", {}), "blackboard": board, "map": case_state.get("map", {}), "retrieval": state.get("retrieval", {})}
        identity_value = case_state.get("identity_groups", {}).get("anonymous", {})
        identity = IdentityContext(**{key: value for key, value in identity_value.items() if key in IdentityContext.__dataclass_fields__}) if identity_value else IdentityContext()
        bindings: dict[str, WorkerBinding] = {}
        tasks: list[WorkerTask] = []
        for index, capability in enumerate(capabilities):
            if not self.scope_evaluator.allows(case_state, capability, task_input):
                self.blackboard.update_supervisor({"status": "blocked", "round_number": round_number, "reason": f"scope rejected capability {capability}"})
                continue
            binding = self.workers.resolve(capability, {"scope": {**case_state.get("scope", {}), "target_allowed": True}, "input": {"baseline_evidence": board.get("evidence", [])}})
            bindings[capability] = binding
            tasks.append(WorkerTask(
                workflow_id=str(case_state["workflow_id"]), round=round_number + 1,
                capability=capability, input=task_input, case_revision=snapshot["revision"],
                case_state_hash=snapshot["state_hash"], scope_snapshot_hash=snapshot["scope_hash"],
                required_skills={binding.skill_id: binding.skill_digest},
                task_id=f"{case_state['workflow_id']}-r{round_number + 1}-{index + 1}",
                role_group="mapper" if capability.startswith("web.recon") else "validator",
                identity=identity, map_revision=str(case_state.get("map_revision", "")),
                scope_revision=str(case_state.get("scope_revision", "")),
                budget=BudgetLimit(requests=50, seconds=300, bytes=1_000_000, tool_calls=10),
            ))
        for task in tasks:
            self.blackboard.store.append("task.created", {"task": task.to_dict()}, actor="supervisor")
        self.blackboard.update_supervisor({"status": "planned", "round_number": round_number, "capabilities": capabilities, "task_keys": [item.task_key for item in tasks], "knowledge_hash": state.get("retrieval", {}).get("knowledge_hash")})
        return {"capabilities": capabilities, "tasks": tasks, "bindings": bindings, "dispatch_snapshot": snapshot, "results": []}

    def _dispatch(self, state: SupervisorState) -> dict[str, Any]:
        bindings = state.get("bindings", {})
        def execute(task: WorkerTask) -> WorkerResult:
            binding = bindings.get(task.capability)
            if binding is None:
                raise ValueError(f"missing plan-time binding for {task.capability}")
            result = binding.adapter.execute(task)
            result.validate_against(task)
            if result.worker_id != binding.adapter.worker_id:
                raise ValueError("worker result identity mismatch")
            return result
        with ThreadPoolExecutor(max_workers=min(self.max_concurrency, max(1, len(state.get("tasks", []))))) as pool:
            results = list(pool.map(execute, state.get("tasks", [])))
        return {"results": results}

    def _ingest(self, state: SupervisorState) -> dict[str, Any]:
        accepted_capabilities: list[str] = []
        tasks = state.get("tasks", [])
        results = state.get("results", [])
        merged, decision = merge_results(tasks, results, known_result_hashes={item.get("result_hash") for deliveries in self.blackboard.load().get("blackboard", {}).get("results", {}).values() for item in deliveries if isinstance(item, dict) and item.get("accepted")})
        for task, result in zip(tasks, results):
            accepted, _ = self.blackboard.ingest(result, state.get("dispatch_snapshot"), task=task)
            if accepted:
                accepted_capabilities.append(task.capability)
                self.blackboard.store.append("task.completed", {"task_id": task.task_id, "status": result.status, "result_hash": result.result_hash}, actor="supervisor")
        for item in decision.quarantined:
            self.blackboard.store.append("result.quarantined", item, actor="supervisor")
        self.blackboard.store.append("merge.applied", {"merge_decision": decision.to_dict(), "merged_counts": {key: len(value) for key, value in merged.items()}}, actor="supervisor")
        case_state = self.blackboard.load()
        board = dict(case_state.get("blackboard", {}))
        board["completed_capabilities"] = sorted(set(board.get("completed_capabilities", [])).union(accepted_capabilities))
        self.blackboard.store.append("blackboard.updated", {"blackboard": board}, actor="supervisor")
        return {}

    def _retrieve(self, state: SupervisorState) -> dict[str, Any]:
        case_state = self.blackboard.load()
        retrieval = self.retriever.retrieve(case_state)
        if not isinstance(retrieval, dict) or retrieval.get("knowledge_completed") is False:
            raise RuntimeError("knowledge gate failed; planning is blocked")
        retrieval = dict(retrieval)
        retrieval.setdefault("knowledge_completed", True)
        self.blackboard.record_retrieval(retrieval)
        return {"retrieval": retrieval}

    def _decide(self, state: SupervisorState) -> dict[str, Any]:
        next_round = int(state.get("round_number", 0)) + 1
        executable = len(state.get("retrieval", {}).get("next_capabilities", []))
        decision = evaluate_termination(self.blackboard.load(), executable_tasks=executable, round_number=next_round, max_rounds=self.max_rounds)
        self.blackboard.record_proof({"status": decision.status, "satisfied": list(decision.satisfied), "missing": list(decision.missing), "reason": decision.reason, "round_number": next_round})
        self.blackboard.update_supervisor({"status": decision.status.lower(), "round_number": next_round, "reason": decision.reason})
        return {"round_number": next_round, "decision": decision}
