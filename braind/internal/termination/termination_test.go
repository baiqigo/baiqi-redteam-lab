package termination

import "testing"

func TestEvaluateTable(t *testing.T) {
	doneState := map[string]any{
		"objective": map[string]any{"success_conditions": []any{"c1"}},
		"blackboard": map[string]any{
			"evidence": []any{
				map[string]any{"evidence_id": "e1", "reproducibility": "reproduced", "supports": []any{"c1"}},
			},
		},
	}
	d := Evaluate(doneState, 0, 1, 4)
	if d.Status != "DONE" {
		t.Fatalf("DONE got %s %s", d.Status, d.Reason)
	}

	open := map[string]any{
		"objective":  map[string]any{"success_conditions": []any{"c1"}},
		"blackboard": map[string]any{"evidence": []any{}},
	}
	d = Evaluate(open, 2, 1, 4)
	if d.Status != "CONTINUE" {
		t.Fatalf("CONTINUE got %s", d.Status)
	}
	d = Evaluate(open, 0, 1, 4)
	if d.Status != "EXHAUSTED" || d.Reason != "no executable task remains" {
		t.Fatalf("EXHAUSTED no task got %s %s", d.Status, d.Reason)
	}
	d = Evaluate(open, 0, 4, 4)
	if d.Status != "EXHAUSTED" || d.Reason != "round budget exhausted with no executable task" {
		t.Fatalf("EXHAUSTED budget got %s %s", d.Status, d.Reason)
	}
}
