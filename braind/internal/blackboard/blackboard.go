package blackboard

import (
	"fmt"

	"opentgtylab/braind/internal/contracts"
	"opentgtylab/braind/internal/store"
)

// Blackboard is the event-sourced case view used by the supervisor.
type Blackboard struct {
	CaseDir string
	Store   *store.Store
}

// New opens a blackboard for a case directory.
func New(caseDir string) *Blackboard {
	return &Blackboard{CaseDir: caseDir, Store: store.New(caseDir)}
}

// Load materializes current state.
func (b *Blackboard) Load() (map[string]any, error) {
	return b.Store.Load()
}

// Revision returns the event count.
func (b *Blackboard) Revision() (int, error) {
	events, err := store.ValidateEvents(b.Store.EventsFile())
	if err != nil {
		return 0, err
	}
	return len(events), nil
}

// StateHash is sha256 of the full state document.
func (b *Blackboard) StateHash() (string, error) {
	state, err := b.Load()
	if err != nil {
		return "", err
	}
	return contracts.SHA256Value(state), nil
}

// Snapshot returns revision + hashes + state.
func (b *Blackboard) Snapshot() (map[string]any, error) {
	state, err := b.Load()
	if err != nil {
		return nil, err
	}
	rev, err := b.Revision()
	if err != nil {
		return nil, err
	}
	scope, _ := state["scope"].(map[string]any)
	if scope == nil {
		scope = map[string]any{}
	}
	return map[string]any{
		"revision":   rev,
		"state_hash": contracts.SHA256Value(state),
		"scope_hash": contracts.SHA256Value(scope),
		"state":      state,
	}, nil
}

// Ingest validates and records a worker result against dispatch anchors.
func (b *Blackboard) Ingest(result contracts.WorkerResult, dispatchSnapshot map[string]any, task *contracts.WorkerTask) (bool, map[string]any, error) {
	if task != nil {
		if err := result.ValidateAgainst(*task); err != nil {
			snap, err2 := b.Snapshot()
			if err2 != nil {
				return false, nil, err2
			}
			state, _ := snap["state"].(map[string]any)
			board := copyMap(asMap(state["blackboard"]))
			list := asSlice(board["quarantined_result_hashes"])
			board["quarantined_result_hashes"] = append(list, result.ResultHash())
			_, st, err3 := b.Store.Append("blackboard.updated", map[string]any{"blackboard": board}, "supervisor", nil)
			return false, st, err3
		}
	}
	snap, err := b.Snapshot()
	if err != nil {
		return false, nil, err
	}
	anchors := dispatchSnapshot
	if anchors == nil {
		anchors = snap
	}
	state, _ := snap["state"].(map[string]any)
	board := copyMap(asMap(state["blackboard"]))
	results := asMap(board["results"])
	if results == nil {
		results = map[string]any{}
	}
	taskResults := asSlice(results[result.TaskKey])
	for _, item := range taskResults {
		if m, ok := item.(map[string]any); ok && asString(m["result_hash"]) == result.ResultHash() {
			return false, state, nil
		}
	}
	accepted := result.CaseRevision == asInt(anchors["revision"]) &&
		result.CaseStateHash == asString(anchors["state_hash"]) &&
		result.ScopeSnapshotHash == asString(anchors["scope_hash"])

	record := map[string]any{
		"result_hash":   result.ResultHash(),
		"run_id":        result.RunID,
		"task_id":       result.TaskID,
		"worker_id":     result.WorkerID,
		"status":        result.Status,
		"accepted":      accepted,
		"summary":       result.Summary,
		"observations":  mapsToAny(result.Observations),
		"hypotheses":    mapsToAny(result.Hypotheses),
		"evidence":      mapsToAny(result.Evidence),
		"artifacts":     mapsToAny(result.Artifacts),
		"graph_updates": mapsToAny(result.GraphUpdates),
		"suggested_tasks": mapsToAny(result.SuggestedTasks),
	}
	taskResults = append(taskResults, record)
	results[result.TaskKey] = taskResults
	board["results"] = results

	if accepted {
		keys := stringSet(asStringSlice(board["completed_task_keys"]))
		keys[result.TaskKey] = struct{}{}
		board["completed_task_keys"] = sortedKeys(keys)
		board["observations"] = append(asSlice(board["observations"]), mapsToAny(result.Observations)...)
		board["evidence"] = append(asSlice(board["evidence"]), mapsToAny(result.Evidence)...)
		board["graph_updates"] = append(asSlice(board["graph_updates"]), mapsToAny(result.GraphUpdates)...)
		board["suggested_tasks"] = append(asSlice(board["suggested_tasks"]), mapsToAny(result.SuggestedTasks)...)
	} else {
		board["quarantined_result_hashes"] = append(asSlice(board["quarantined_result_hashes"]), result.ResultHash())
	}
	_, st, err := b.Store.Append("blackboard.updated", map[string]any{"blackboard": board}, result.WorkerID, nil)
	return accepted, st, err
}

// UpdateSupervisor appends supervisor.updated.
func (b *Blackboard) UpdateSupervisor(value map[string]any) (map[string]any, error) {
	_, st, err := b.Store.Append("supervisor.updated", map[string]any{"supervisor": value}, "supervisor", nil)
	return st, err
}

// RecordRetrieval appends retrieval.completed.
func (b *Blackboard) RecordRetrieval(value map[string]any) (map[string]any, error) {
	_, st, err := b.Store.Append("retrieval.completed", map[string]any{"retrieval": value}, "supervisor", nil)
	return st, err
}

// RecordProof appends proof.materialized.
func (b *Blackboard) RecordProof(value map[string]any) (map[string]any, error) {
	_, st, err := b.Store.Append("proof.materialized", map[string]any{"proof_materialization": value}, "supervisor", nil)
	return st, err
}

// Append is a thin passthrough for arbitrary events.
func (b *Blackboard) Append(eventType string, payload map[string]any, actor string) error {
	_, _, err := b.Store.Append(eventType, payload, actor, nil)
	return err
}

func asMap(v any) map[string]any {
	if m, ok := v.(map[string]any); ok {
		return m
	}
	return map[string]any{}
}

func asSlice(v any) []any {
	if s, ok := v.([]any); ok {
		return append([]any{}, s...)
	}
	return []any{}
}

func asString(v any) string {
	if v == nil {
		return ""
	}
	if s, ok := v.(string); ok {
		return s
	}
	return fmt.Sprint(v)
}

func asInt(v any) int {
	switch n := v.(type) {
	case int:
		return n
	case int64:
		return int(n)
	case float64:
		return int(n)
	default:
		return 0
	}
}

func copyMap(in map[string]any) map[string]any {
	out := make(map[string]any, len(in))
	for k, v := range in {
		out[k] = v
	}
	return out
}

func mapsToAny(in []map[string]any) []any {
	out := make([]any, len(in))
	for i, m := range in {
		out[i] = m
	}
	return out
}

func asStringSlice(v any) []string {
	arr := asSlice(v)
	out := make([]string, 0, len(arr))
	for _, item := range arr {
		out = append(out, asString(item))
	}
	return out
}

func stringSet(items []string) map[string]struct{} {
	out := map[string]struct{}{}
	for _, item := range items {
		out[item] = struct{}{}
	}
	return out
}

func sortedKeys(set map[string]struct{}) []any {
	keys := make([]string, 0, len(set))
	for k := range set {
		keys = append(keys, k)
	}
	for i := 0; i < len(keys); i++ {
		for j := i + 1; j < len(keys); j++ {
			if keys[j] < keys[i] {
				keys[i], keys[j] = keys[j], keys[i]
			}
		}
	}
	out := make([]any, len(keys))
	for i, k := range keys {
		out[i] = k
	}
	return out
}
