"""LangGraph supervisor for bounded plan, fan-out, ingest, retrieve, and replan rounds."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Protocol, TypedDict

from langgraph.graph import END, START, StateGraph

from .blackboard import CaseBlackboard
from .contracts import WorkerResult, WorkerTask
from .termination import TerminationDecision, evaluate_termination
from .workers import WorkerRegistry


class Retriever(Protocol):
    def retrieve(self, case_state: dict[str, Any]) -> dict[str, Any]: ...


class SupervisorState(TypedDict, total=False):
    round_number: int
    max_rounds: int
    initial_capabilities: list[str]
    capabilities: list[str]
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
    def __init__(self, blackboard: CaseBlackboard, workers: WorkerRegistry, retriever: Retriever, *, max_rounds: int = 4, max_concurrency: int = 4):
        self.blackboard = blackboard
        self.workers = workers
        self.retriever = retriever
        self.max_rounds = max_rounds
        self.max_concurrency = max_concurrency
        self.graph = self._build_graph()

    def _build_graph(self):
        graph = StateGraph(SupervisorState)
        graph.add_node("plan", self._plan)
        graph.add_node("dispatch", self._dispatch)
        graph.add_node("ingest", self._ingest)
        graph.add_node("retrieve", self._retrieve)
        graph.add_node("decide", self._decide)
        graph.add_edge(START, "plan")
        graph.add_conditional_edges("plan", lambda state: "dispatch" if state.get("tasks") else "decide", {"dispatch": "dispatch", "decide": "decide"})
        graph.add_edge("dispatch", "ingest")
        graph.add_edge("ingest", "retrieve")
        graph.add_edge("retrieve", "decide")
        graph.add_conditional_edges("decide", lambda state: "plan" if state["decision"].status == "CONTINUE" else "end", {"plan": "plan", "end": END})
        return graph.compile()

    def run(self, initial_capabilities: list[str]) -> SupervisorResult:
        current = self.blackboard.load().get("supervisor", {})
        start_round = int(current.get("round_number", 0))
        output = self.graph.invoke({
            "round_number": start_round,
            "max_rounds": self.max_rounds,
            "initial_capabilities": initial_capabilities,
            "capabilities": [],
        }, {"recursion_limit": max(25, self.max_rounds * 8)})
        return SupervisorResult(output["decision"], int(output["round_number"]), self.blackboard.load())

    def _plan(self, state: SupervisorState) -> dict[str, Any]:
        round_number = int(state.get("round_number", 0))
        case_state = self.blackboard.load()
        board = case_state.get("blackboard", {})
        completed_capabilities = set(board.get("completed_capabilities", []))
        if round_number == 0:
            capabilities = list(state.get("initial_capabilities", []))
        else:
            capabilities = list(state.get("retrieval", {}).get("next_capabilities", []))
            capabilities.extend(
                str(item.get("capability"))
                for item in board.get("suggested_tasks", [])
                if isinstance(item, dict) and item.get("capability")
            )
        capabilities = [item for item in dict.fromkeys(capabilities) if item and item not in completed_capabilities]
        snapshot = self.blackboard.snapshot()
        tasks: list[WorkerTask] = []
        for index, capability in enumerate(capabilities):
            context = {
                "scope": {"target_allowed": True},
                "input": {"baseline_evidence": board.get("evidence", [])},
            }
            binding = self.workers.resolve(capability, context)
            task_input = {
                "case_id": case_state.get("slug", ""),
                "scope": case_state.get("scope", {}),
                "objective": case_state.get("objective", {}),
                "blackboard": board,
                "retrieval": state.get("retrieval", {}),
            }
            tasks.append(WorkerTask(
                workflow_id=str(case_state["workflow_id"]),
                round=round_number + 1,
                capability=capability,
                input=task_input,
                case_revision=snapshot["revision"],
                case_state_hash=snapshot["state_hash"],
                scope_snapshot_hash=snapshot["scope_hash"],
                required_skills={binding.skill_id: binding.skill_digest},
                task_id=f"{case_state['workflow_id']}-r{round_number + 1}-{index + 1}",
            ))
        self.blackboard.update_supervisor({"status": "planned", "round_number": round_number, "capabilities": capabilities, "task_keys": [item.task_key for item in tasks]})
        return {"capabilities": capabilities, "tasks": tasks, "dispatch_snapshot": snapshot, "results": []}

    def _dispatch(self, state: SupervisorState) -> dict[str, Any]:
        tasks = state.get("tasks", [])
        def execute(task: WorkerTask) -> WorkerResult:
            context = {"scope": {"target_allowed": True}, "input": {"baseline_evidence": task.input.get("blackboard", {}).get("evidence", [])}}
            return self.workers.resolve(task.capability, context).adapter.execute(task)
        with ThreadPoolExecutor(max_workers=min(self.max_concurrency, max(1, len(tasks)))) as pool:
            results = list(pool.map(execute, tasks))
        return {"results": results}

    def _ingest(self, state: SupervisorState) -> dict[str, Any]:
        accepted_capabilities: list[str] = []
        for task, result in zip(state.get("tasks", []), state.get("results", [])):
            accepted, _ = self.blackboard.ingest(result, state.get("dispatch_snapshot"))
            if accepted:
                accepted_capabilities.append(task.capability)
        case_state = self.blackboard.load()
        board = dict(case_state.get("blackboard", {}))
        board["completed_capabilities"] = sorted(set(board.get("completed_capabilities", [])).union(accepted_capabilities))
        self.blackboard.store.append("blackboard.updated", {"blackboard": board}, actor="supervisor")
        return {}

    def _retrieve(self, state: SupervisorState) -> dict[str, Any]:
        retrieval = self.retriever.retrieve(self.blackboard.load())
        self.blackboard.record_retrieval(retrieval)
        return {"retrieval": retrieval}

    def _decide(self, state: SupervisorState) -> dict[str, Any]:
        next_round = int(state.get("round_number", 0)) + 1
        executable = len(state.get("retrieval", {}).get("next_capabilities", []))
        decision = evaluate_termination(self.blackboard.load(), executable_tasks=executable, round_number=next_round, max_rounds=self.max_rounds)
        self.blackboard.record_proof({"status": decision.status, "satisfied": list(decision.satisfied), "missing": list(decision.missing), "reason": decision.reason, "round_number": next_round})
        self.blackboard.update_supervisor({"status": decision.status.lower(), "round_number": next_round, "reason": decision.reason})
        return {"round_number": next_round, "decision": decision}
