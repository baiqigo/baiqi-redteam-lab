package cases

import (
	"fmt"
)

// NormalizeObjective ensures every case has a machine-checkable objective.
// If text-only is provided, synthesizes one success_condition id.
func NormalizeObjective(raw map[string]any, target string) (map[string]any, error) {
	if raw == nil {
		raw = map[string]any{}
	}
	out := map[string]any{}
	for k, v := range raw {
		out[k] = v
	}
	text := asString(out["text"])
	if text == "" {
		text = asString(out["goal"])
	}
	if text == "" {
		text = fmt.Sprintf("Analyze %s to a verified terminal result", target)
	}
	out["text"] = text

	conditions := asSlice(out["success_conditions"])
	if len(conditions) == 0 {
		// Default verifiable condition id used by termination when evidence supports it.
		conditions = []any{
			map[string]any{
				"id":          "proof-chain",
				"description": "At least one reproduced evidence item supports the case objective",
			},
		}
	}
	// Validate each condition has an id
	normalized := make([]any, 0, len(conditions))
	for i, item := range conditions {
		switch v := item.(type) {
		case string:
			if v == "" {
				return nil, fmt.Errorf("success_conditions[%d] is empty", i)
			}
			normalized = append(normalized, map[string]any{"id": v})
		case map[string]any:
			id := asString(v["id"])
			if id == "" {
				return nil, fmt.Errorf("success_conditions[%d] missing id", i)
			}
			normalized = append(normalized, v)
		default:
			return nil, fmt.Errorf("success_conditions[%d] must be string or object", i)
		}
	}
	out["success_conditions"] = normalized
	return out, nil
}

