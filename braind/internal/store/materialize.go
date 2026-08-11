package store

import (
	"fmt"
)

// MaterializeEvents rebuilds workflow state from a validated event chain.
// Mirrors scripts.misc.workflow_state.materialize_events for brain-relevant types.
func MaterializeEvents(events []Event) (map[string]any, error) {
	var state map[string]any
	history := make([]any, 0, len(events))

	for _, event := range events {
		eventType := asString(event["type"])
		payload := asMap(event["payload"])
		handled := true

		switch eventType {
		case "workflow.created":
			state = ensureStateDefaults(deepCopyMap(asMap(payload["state"])))
		default:
			if state == nil {
				return nil, fmt.Errorf("workflow.created must be the first event")
			}
			switch eventType {
			case "phase.transitioned":
				phase := payload["phase"]
				if phase == nil {
					phase = payload["to"]
				}
				state["phase"] = phase
				if gate, ok := payload["gate"]; ok {
					state["last_gate"] = deepCopyAny(gate)
				}
			case "hypothesis.added":
				state["hypotheses"] = append(asSlice(state["hypotheses"]), deepCopyAny(payload["hypothesis"]))
			case "policy.changed":
				state["policy"] = deepCopyMap(asMap(payload["policy"]))
			case "objective.updated":
				if obj, ok := payload["objective"]; ok {
					state["objective"] = deepCopyAny(obj)
				} else {
					state["objective"] = deepCopyMap(payload)
				}
			case "decision.recorded":
				state["decisions"] = append(asSlice(state["decisions"]), deepCopyAny(payload["decision"]))
			case "tool_run.recorded":
				state["tool_runs"] = append(asSlice(state["tool_runs"]), deepCopyAny(payload["tool_run"]))
				metrics := asMap(state["metrics"])
				metrics["tool_calls"] = asInt(metrics["tool_calls"]) + 1
				state["metrics"] = metrics
			case "dead_end.recorded":
				state["dead_ends"] = append(asSlice(state["dead_ends"]), deepCopyAny(payload["dead_end"]))
			case "evidence.registered":
				state["evidence"] = append(asSlice(state["evidence"]), deepCopyAny(payload["evidence"]))
			case "finding.promoted":
				finding := deepCopyMap(asMap(payload["finding"]))
				state["findings"] = append(asSlice(state["findings"]), finding)
			case "checkpoint.created":
				state["checkpoints"] = append(asSlice(state["checkpoints"]), deepCopyAny(payload["checkpoint"]))
				metrics := asMap(state["metrics"])
				metrics["checkpoints"] = asInt(metrics["checkpoints"]) + 1
				state["metrics"] = metrics
			case "supervisor.updated":
				if v, ok := payload["supervisor"]; ok {
					state["supervisor"] = deepCopyAny(v)
				} else {
					state["supervisor"] = deepCopyMap(payload)
				}
			case "blackboard.updated":
				if v, ok := payload["blackboard"]; ok {
					state["blackboard"] = deepCopyAny(v)
				} else {
					state["blackboard"] = deepCopyMap(payload)
				}
			case "retrieval.completed":
				if v, ok := payload["retrieval"]; ok {
					state["retrieval"] = deepCopyAny(v)
				} else {
					state["retrieval"] = deepCopyMap(payload)
				}
			case "proof.materialized":
				var materialization any
				if v, ok := payload["proof_materialization"]; ok {
					materialization = deepCopyAny(v)
				} else {
					materialization = deepCopyMap(payload)
				}
				state["proof_materializations"] = append(asSlice(state["proof_materializations"]), materialization)
				state["last_proof_materialization"] = materialization
			case "map.created", "map.revised", "map.frozen":
				var value map[string]any
				if v, ok := payload["map"]; ok {
					value = deepCopyMap(asMap(v))
				} else {
					value = deepCopyMap(payload)
				}
				state["map"] = value
				rev := asString(value["revision"])
				if rev == "" {
					rev = asString(payload["map_revision"])
				}
				state["map_revision"] = rev
			case "scope.revised":
				if v, ok := payload["scope"]; ok {
					state["scope"] = deepCopyAny(v)
				}
				state["scope_revision"] = asString(payload["scope_revision"])
			case "identity.bound":
				identity := deepCopyMap(asMap(payload["identity"]))
				groups := asMap(state["identity_groups"])
				groups[asString(identity["group_id"])] = identity
				state["identity_groups"] = groups
			case "task.created":
				task := deepCopyMap(asMap(payload["task"]))
				tasks := asMap(state["tasks"])
				tasks[asString(task["task_id"])] = task
				state["tasks"] = tasks
			case "task.leased", "task.heartbeat":
				lease := deepCopyMap(asMap(payload["lease"]))
				leases := asMap(state["leases"])
				leases[asString(lease["lease_id"])] = lease
				state["leases"] = leases
				taskID := asString(payload["task_id"])
				tasks := asMap(state["tasks"])
				if task, ok := tasks[taskID].(map[string]any); ok {
					task["lease_id"] = lease["lease_id"]
					task["status"] = "leased"
					tasks[taskID] = task
					state["tasks"] = tasks
				}
			case "task.completed":
				taskID := asString(payload["task_id"])
				tasks := asMap(state["tasks"])
				if task, ok := tasks[taskID].(map[string]any); ok {
					status := asString(payload["status"])
					if status == "" {
						status = "completed"
					}
					task["status"] = status
					task["result_hash"] = payload["result_hash"]
					tasks[taskID] = task
					state["tasks"] = tasks
				}
			case "handoff.recorded":
				state["handoffs"] = append(asSlice(state["handoffs"]), deepCopyAny(payload["handoff"]))
			case "merge.applied":
				state["merge_decisions"] = append(asSlice(state["merge_decisions"]), deepCopyAny(payload["merge_decision"]))
			case "result.quarantined":
				bb := asMap(state["blackboard"])
				list := asSlice(bb["quarantined_results"])
				bb["quarantined_results"] = append(list, deepCopyMap(payload))
				state["blackboard"] = bb
			case "budget.debited":
				budgetID := asString(payload["budget_id"])
				if budgetID == "" {
					budgetID = "default"
				}
				budgets := asMap(state["budgets"])
				budget := asMap(budgets[budgetID])
				used := asMap(budget["used"])
				for k, v := range asMap(payload["debit"]) {
					used[k] = asInt(used[k]) + asInt(v)
				}
				budget["used"] = used
				budgets[budgetID] = budget
				state["budgets"] = budgets
			case "operator_task.created", "operator_task.completed":
				task := deepCopyMap(asMap(payload["operator_task"]))
				ops := asMap(state["operator_tasks"])
				ops[asString(task["task_id"])] = task
				state["operator_tasks"] = ops
			default:
				handled = false
			}
		}

		if state != nil && handled {
			ts := event["timestamp"]
			state["updated_at"] = ts
			caseMap := asMap(state["case"])
			caseMap["updated_at"] = ts
			state["case"] = caseMap
		}
		history = append(history, map[string]any{
			"event_id":  event["event_id"],
			"type":      eventType,
			"timestamp": event["timestamp"],
		})
	}

	if state == nil {
		return nil, fmt.Errorf("workflow event stream is empty")
	}
	state = ensureStateDefaults(state)
	state["history"] = history
	return state, nil
}

func ensureStateDefaults(state map[string]any) map[string]any {
	if state == nil {
		state = map[string]any{}
	}
	listKeys := []string{
		"lane_history", "assets", "artifacts", "signals", "hypotheses", "decisions",
		"tool_runs", "evidence", "findings", "dead_ends", "blockers", "checkpoints", "next_steps",
	}
	for _, key := range listKeys {
		if _, ok := state[key]; !ok {
			state[key] = []any{}
		}
	}
	metrics := asMap(state["metrics"])
	if _, ok := metrics["tool_calls"]; !ok {
		metrics["tool_calls"] = 0
	}
	if _, ok := metrics["checkpoints"]; !ok {
		metrics["checkpoints"] = 0
	}
	state["metrics"] = metrics
	if _, ok := state["status"]; !ok {
		state["status"] = "active"
	}
	if _, ok := state["case"]; !ok {
		state["case"] = map[string]any{"slug": asString(state["slug"])}
		if asString(state["slug"]) == "" {
			state["case"] = map[string]any{"slug": "case"}
		}
	}
	return ensureOrchestratorDefaults(state)
}

func ensureOrchestratorDefaults(state map[string]any) map[string]any {
	orch := asMap(state["orchestrator"])
	if _, ok := orch["version"]; !ok {
		orch["version"] = "1.0"
	}
	if _, ok := orch["status"]; !ok {
		orch["status"] = "idle"
	}
	if _, ok := orch["current_stage"]; !ok {
		orch["current_stage"] = "memory"
	}
	if _, ok := orch["profile"]; !ok {
		orch["profile"] = "standard"
	}
	if _, ok := orch["modules"]; !ok {
		orch["modules"] = []any{"all"}
	}
	stageStatus := asMap(orch["stage_status"])
	for _, stage := range []string{"memory", "recon", "attack_surface", "attack_execution", "vulnerability_confirmation", "evidence_learning", "report"} {
		if _, ok := stageStatus[stage]; !ok {
			stageStatus[stage] = "pending"
		}
	}
	orch["stage_status"] = stageStatus
	if _, ok := orch["stage_results"]; !ok {
		orch["stage_results"] = map[string]any{}
	}
	if _, ok := orch["confirmation_required"]; !ok {
		orch["confirmation_required"] = []any{}
	}
	if _, ok := orch["approvals"]; !ok {
		orch["approvals"] = []any{}
	}
	if _, ok := orch["approval_consumptions"]; !ok {
		orch["approval_consumptions"] = []any{}
	}
	if _, ok := orch["observations"]; !ok {
		orch["observations"] = map[string]any{}
	}
	if _, ok := orch["resumed_from"]; !ok {
		orch["resumed_from"] = ""
	}
	state["orchestrator"] = orch

	defaultsEmptyMap := []string{"memo", "target_profile", "attack_surface", "supervisor", "blackboard", "retrieval", "identity_groups", "tasks", "leases", "operator_tasks", "budgets"}
	for _, key := range defaultsEmptyMap {
		if _, ok := state[key]; !ok {
			state[key] = map[string]any{}
		}
	}
	if _, ok := state["attack_queue"]; !ok {
		state["attack_queue"] = []any{}
	}
	if _, ok := state["learning_updates"]; !ok {
		state["learning_updates"] = []any{}
	}
	if _, ok := state["report_path"]; !ok {
		state["report_path"] = ""
	}
	if _, ok := state["proof_materializations"]; !ok {
		state["proof_materializations"] = []any{}
	}
	if _, ok := state["map"]; !ok {
		state["map"] = map[string]any{"revision": "", "status": "empty", "assets": []any{}, "coverage": map[string]any{}}
	}
	if _, ok := state["map_revision"]; !ok {
		state["map_revision"] = ""
	}
	if _, ok := state["scope_revision"]; !ok {
		state["scope_revision"] = ""
	}
	if _, ok := state["handoffs"]; !ok {
		state["handoffs"] = []any{}
	}
	if _, ok := state["merge_decisions"]; !ok {
		state["merge_decisions"] = []any{}
	}
	return state
}
