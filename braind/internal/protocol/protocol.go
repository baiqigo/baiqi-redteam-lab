package protocol

import (
	"bufio"
	"encoding/json"
	"fmt"
	"io"
	"strings"

	"opentgtylab/braind/internal/contracts"
	"opentgtylab/braind/internal/store"
)

// ParseWorkerJSONL reads progress lines and exactly one terminal result.
func ParseWorkerJSONL(r io.Reader) ([]contracts.WorkerProgress, contracts.WorkerResult, error) {
	scanner := bufio.NewScanner(r)
	// Allow large result lines.
	buf := make([]byte, 0, 64*1024)
	scanner.Buffer(buf, contracts.MaxResultBytes+1024)

	var progress []contracts.WorkerProgress
	var terminal *contracts.WorkerResult
	lineNumber := 0
	for scanner.Scan() {
		lineNumber++
		raw := strings.TrimSpace(scanner.Text())
		if raw == "" {
			continue
		}
		var value map[string]any
		dec := json.NewDecoder(strings.NewReader(raw))
		dec.UseNumber()
		if err := dec.Decode(&value); err != nil {
			return nil, contracts.WorkerResult{}, fmt.Errorf("worker protocol line %d is not valid JSON", lineNumber)
		}
		messageType, _ := value["message_type"].(string)
		switch messageType {
		case "worker.progress":
			if terminal != nil {
				return nil, contracts.WorkerResult{}, fmt.Errorf("worker progress cannot follow the terminal result")
			}
			p, err := decodeProgress(value)
			if err != nil {
				return nil, contracts.WorkerResult{}, err
			}
			progress = append(progress, p)
		case "worker.result":
			if terminal != nil {
				return nil, contracts.WorkerResult{}, fmt.Errorf("worker emitted more than one terminal result")
			}
			res, err := decodeResult(value)
			if err != nil {
				return nil, contracts.WorkerResult{}, err
			}
			terminal = &res
		default:
			return nil, contracts.WorkerResult{}, fmt.Errorf("unknown worker message type on line %d", lineNumber)
		}
	}
	if err := scanner.Err(); err != nil {
		return nil, contracts.WorkerResult{}, err
	}
	if terminal == nil {
		return nil, contracts.WorkerResult{}, fmt.Errorf("worker emitted no terminal result")
	}
	return progress, *terminal, nil
}

// EncodeMessage encodes progress or result with sorted keys (Python encode_message).
func EncodeMessage(message any) (string, error) {
	var m map[string]any
	switch v := message.(type) {
	case contracts.WorkerProgress:
		m = v.ToMap()
	case *contracts.WorkerProgress:
		m = v.ToMap()
	case contracts.WorkerResult:
		m = v.ToMap()
	case *contracts.WorkerResult:
		m = v.ToMap()
	case map[string]any:
		m = v
	default:
		return "", fmt.Errorf("unsupported message type %T", message)
	}
	b, err := store.CanonicalJSON(m)
	if err != nil {
		return "", err
	}
	return string(b), nil
}

func decodeProgress(value map[string]any) (contracts.WorkerProgress, error) {
	metrics, _ := value["metrics"].(map[string]any)
	if metrics == nil {
		metrics = map[string]any{}
	}
	return contracts.WorkerProgress{
		RunID:           asString(value["run_id"]),
		TaskID:          asString(value["task_id"]),
		TaskKey:         asString(value["task_key"]),
		Phase:           asString(value["phase"]),
		Message:         asString(value["message"]),
		Metrics:         metrics,
		ContractVersion: asStringDefault(value["contract_version"], contracts.WorkerContractVersion),
		MessageType:     "worker.progress",
	}, nil
}

func decodeResult(value map[string]any) (contracts.WorkerResult, error) {
	skills := map[string]string{}
	if raw, ok := value["skill_digests"].(map[string]any); ok {
		for k, v := range raw {
			skills[k] = asString(v)
		}
	}
	metrics, _ := value["metrics"].(map[string]any)
	if metrics == nil {
		metrics = map[string]any{}
	}
	budget := contracts.BudgetLimit{}
	if raw, ok := value["budget_used"].(map[string]any); ok {
		budget = contracts.BudgetLimit{
			Requests:       asInt(raw["requests"]),
			Seconds:        asInt(raw["seconds"]),
			Bytes:          asInt(raw["bytes"]),
			ToolCalls:      asInt(raw["tool_calls"]),
			BrowserActions: asInt(raw["browser_actions"]),
			ProviderUnits:  asInt(raw["provider_units"]),
		}
	}
	return contracts.WorkerResult{
		RunID:             asString(value["run_id"]),
		TaskID:            asString(value["task_id"]),
		TaskKey:           asString(value["task_key"]),
		WorkerID:          asString(value["worker_id"]),
		CaseRevision:      asInt(value["case_revision"]),
		CaseStateHash:     asString(value["case_state_hash"]),
		ScopeSnapshotHash: asString(value["scope_snapshot_hash"]),
		SkillDigests:      skills,
		Status:            asString(value["status"]),
		Summary:           asString(value["summary"]),
		IdentityGroup:     asStringDefault(value["identity_group"], "anonymous"),
		MapRevision:       asString(value["map_revision"]),
		ScopeRevision:     asString(value["scope_revision"]),
		LeaseID:           asString(value["lease_id"]),
		BudgetUsed:        budget,
		Handoffs:          asMapSlice(value["handoffs"]),
		Observations:      asMapSlice(value["observations"]),
		Hypotheses:        asMapSlice(value["hypotheses"]),
		Evidence:          asMapSlice(value["evidence"]),
		Artifacts:         asMapSlice(value["artifacts"]),
		GraphUpdates:      asMapSlice(value["graph_updates"]),
		SuggestedTasks:    asMapSlice(value["suggested_tasks"]),
		Metrics:           metrics,
		Errors:            asMapSlice(value["errors"]),
		StartedAt:         asString(value["started_at"]),
		FinishedAt:        asString(value["finished_at"]),
		ContractVersion:   asStringDefault(value["contract_version"], contracts.WorkerContractVersion),
		MessageType:       "worker.result",
	}, nil
}

func asString(v any) string {
	if v == nil {
		return ""
	}
	switch s := v.(type) {
	case string:
		return s
	case json.Number:
		return s.String()
	default:
		return fmt.Sprint(v)
	}
}

func asStringDefault(v any, def string) string {
	s := asString(v)
	if s == "" {
		return def
	}
	return s
}

func asInt(v any) int {
	switch n := v.(type) {
	case int:
		return n
	case int64:
		return int(n)
	case float64:
		return int(n)
	case json.Number:
		i, _ := n.Int64()
		return int(i)
	default:
		return 0
	}
}

func asMapSlice(v any) []map[string]any {
	arr, ok := v.([]any)
	if !ok || arr == nil {
		return []map[string]any{}
	}
	out := make([]map[string]any, 0, len(arr))
	for _, item := range arr {
		if m, ok := item.(map[string]any); ok {
			out = append(out, m)
		}
	}
	return out
}
