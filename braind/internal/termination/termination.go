package termination

// Decision mirrors Python TerminationDecision.
type Decision struct {
	Status    string
	Satisfied []string
	Missing   []string
	Reason    string
}

// Evaluate mirrors Python evaluate_termination.
func Evaluate(state map[string]any, executableTasks, roundNumber, maxRounds int) Decision {
	objective, _ := state["objective"].(map[string]any)
	var conditions []any
	if objective != nil {
		if c, ok := objective["success_conditions"].([]any); ok {
			conditions = c
		}
	}
	board, _ := state["blackboard"].(map[string]any)
	var evidence []any
	if board != nil {
		if e, ok := board["evidence"].([]any); ok {
			evidence = e
		}
	}

	satisfied := map[string]struct{}{}
	for _, item := range evidence {
		m, ok := item.(map[string]any)
		if !ok {
			continue
		}
		if asString(m["evidence_id"]) == "" {
			continue
		}
		repro := asString(m["reproducibility"])
		if repro != "reproduced" && repro != "fixture" {
			continue
		}
		if supports, ok := m["supports"].([]any); ok {
			for _, s := range supports {
				satisfied[asString(s)] = struct{}{}
			}
		}
	}

	required := map[string]struct{}{}
	for _, item := range conditions {
		if m, ok := item.(map[string]any); ok {
			id := asString(m["id"])
			if id == "" {
				id = asString(item)
			}
			required[id] = struct{}{}
			continue
		}
		required[asString(item)] = struct{}{}
	}

	var met, missing []string
	for id := range required {
		if _, ok := satisfied[id]; ok {
			met = append(met, id)
		} else {
			missing = append(missing, id)
		}
	}
	sortStrings(met)
	sortStrings(missing)

	if len(required) > 0 && len(missing) == 0 {
		return Decision{Status: "DONE", Satisfied: met, Missing: nil, Reason: "all success conditions have evidence"}
	}
	if executableTasks == 0 {
		reason := "no executable task remains"
		if roundNumber >= maxRounds {
			reason = "round budget exhausted with no executable task"
		}
		return Decision{Status: "EXHAUSTED", Satisfied: met, Missing: missing, Reason: reason}
	}
	return Decision{Status: "CONTINUE", Satisfied: met, Missing: missing, Reason: "proof is incomplete"}
}

func asString(v any) string {
	if v == nil {
		return ""
	}
	if s, ok := v.(string); ok {
		return s
	}
	return ""
}

func sortStrings(items []string) {
	for i := 0; i < len(items); i++ {
		for j := i + 1; j < len(items); j++ {
			if items[j] < items[i] {
				items[i], items[j] = items[j], items[i]
			}
		}
	}
}
