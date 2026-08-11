package merge

import (
	"fmt"
	"sort"

	"opentgtylab/braind/internal/contracts"
)

// Decision mirrors Python MergeDecision.
type Decision struct {
	MergeID               string
	AcceptedResultHashes  []string
	Quarantined           []map[string]string
	CreatedTaskIDs        []string
}

// ToMap serializes the decision for events.
func (d Decision) ToMap() map[string]any {
	quarantined := make([]any, len(d.Quarantined))
	for i, q := range d.Quarantined {
		item := map[string]any{}
		for k, v := range q {
			item[k] = v
		}
		quarantined[i] = item
	}
	accepted := make([]any, len(d.AcceptedResultHashes))
	for i, h := range d.AcceptedResultHashes {
		accepted[i] = h
	}
	created := make([]any, len(d.CreatedTaskIDs))
	for i, id := range d.CreatedTaskIDs {
		created[i] = id
	}
	return map[string]any{
		"merge_id":                d.MergeID,
		"accepted_result_hashes":  accepted,
		"quarantined":             quarantined,
		"created_task_ids":        created,
	}
}

// Results merges validated worker results deterministically.
func Results(tasks []contracts.WorkerTask, results []contracts.WorkerResult, knownResultHashes map[string]struct{}) (map[string][]map[string]any, Decision) {
	taskByKey := map[string]contracts.WorkerTask{}
	for _, t := range tasks {
		taskByKey[t.TaskKey] = t
	}
	known := map[string]struct{}{}
	for h := range knownResultHashes {
		known[h] = struct{}{}
	}

	type ranked struct {
		result contracts.WorkerResult
		hash   string
	}
	rankedResults := make([]ranked, 0, len(results))
	for _, r := range results {
		rankedResults = append(rankedResults, ranked{result: r, hash: r.ResultHash()})
	}
	sort.Slice(rankedResults, func(i, j int) bool {
		if rankedResults[i].result.TaskKey == rankedResults[j].result.TaskKey {
			return rankedResults[i].hash < rankedResults[j].hash
		}
		return rankedResults[i].result.TaskKey < rankedResults[j].result.TaskKey
	})

	var accepted []contracts.WorkerResult
	var quarantined []map[string]string
	for _, item := range rankedResults {
		if _, ok := known[item.hash]; ok {
			continue
		}
		task, ok := taskByKey[item.result.TaskKey]
		if !ok {
			quarantined = append(quarantined, map[string]string{"result_hash": item.hash, "reason": "unknown_task"})
			continue
		}
		if err := item.result.ValidateAgainst(task); err != nil {
			quarantined = append(quarantined, map[string]string{"result_hash": item.hash, "reason": err.Error()})
			continue
		}
		accepted = append(accepted, item.result)
		known[item.hash] = struct{}{}
	}

	keys := []string{"observations", "hypotheses", "evidence", "artifacts", "graph_updates", "suggested_tasks"}
	merged := map[string][]map[string]any{}
	seen := map[string]map[string]struct{}{}
	for _, key := range keys {
		merged[key] = []map[string]any{}
		seen[key] = map[string]struct{}{}
	}
	for _, result := range accepted {
		buckets := map[string][]map[string]any{
			"observations":    result.Observations,
			"hypotheses":      result.Hypotheses,
			"evidence":        result.Evidence,
			"artifacts":       result.Artifacts,
			"graph_updates":   result.GraphUpdates,
			"suggested_tasks": result.SuggestedTasks,
		}
		for key, items := range buckets {
			for _, item := range items {
				id := stableID(item, stringsTrimSuffix(key, "s"))
				if _, ok := seen[key][id]; ok {
					continue
				}
				seen[key][id] = struct{}{}
				cp := map[string]any{}
				for k, v := range item {
					cp[k] = v
				}
				merged[key] = append(merged[key], cp)
			}
		}
	}
	for _, key := range keys {
		sort.Slice(merged[key], func(i, j int) bool {
			return stableID(merged[key][i], stringsTrimSuffix(key, "s")) < stableID(merged[key][j], stringsTrimSuffix(key, "s"))
		})
	}

	acceptedHashes := make([]string, 0, len(accepted))
	for _, r := range accepted {
		acceptedHashes = append(acceptedHashes, r.ResultHash())
	}
	created := make([]string, 0, len(merged["suggested_tasks"]))
	for _, item := range merged["suggested_tasks"] {
		created = append(created, stableID(item, "task"))
	}
	sort.Strings(created)

	body := map[string]any{
		"accepted":      anyStrings(acceptedHashes),
		"quarantined":   quarantined,
		"created_tasks": anyStrings(created),
	}
	mergeID := "merge-" + contracts.SHA256Value(body)[:16]
	return merged, Decision{
		MergeID:              mergeID,
		AcceptedResultHashes: acceptedHashes,
		Quarantined:          quarantined,
		CreatedTaskIDs:       created,
	}
}

func stableID(item map[string]any, prefix string) string {
	for _, key := range []string{prefix + "_id", "id", "observation_id", "evidence_id", "artifact_id", "edge_id", "node_id"} {
		if v, ok := item[key]; ok && fmt.Sprint(v) != "" {
			return fmt.Sprint(v)
		}
	}
	return prefix + "-" + contracts.SHA256Value(item)[:16]
}

func stringsTrimSuffix(s, suffix string) string {
	if len(s) >= len(suffix) && s[len(s)-len(suffix):] == suffix {
		return s[:len(s)-len(suffix)]
	}
	return s
}

func anyStrings(in []string) []any {
	out := make([]any, len(in))
	for i, v := range in {
		out[i] = v
	}
	return out
}
