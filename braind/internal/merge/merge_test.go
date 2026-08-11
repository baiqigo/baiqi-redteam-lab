package merge

import (
	"strings"
	"testing"

	"opentgtylab/braind/internal/contracts"
)

func TestMergeAcceptAndQuarantine(t *testing.T) {
	h := strings.Repeat("a", 64)
	task := contracts.WorkerTask{
		WorkflowID: "wf", Round: 1, Capability: "web.recon.surface",
		Input: map[string]any{"x": 1}, CaseRevision: 1,
		CaseStateHash: h, ScopeSnapshotHash: h,
		RequiredSkills: map[string]string{"s": h}, TaskID: "task-1",
		Identity: contracts.IdentityContext{GroupID: "anonymous", EvidenceNamespace: "anonymous"},
	}
	task.EnsureTaskKey()
	result := contracts.WorkerResult{
		RunID: "run-1", TaskID: task.TaskID, TaskKey: task.TaskKey, WorkerID: "w1",
		CaseRevision: 1, CaseStateHash: h, ScopeSnapshotHash: h,
		SkillDigests: map[string]string{"s": h}, Status: "ok", Summary: "done",
		IdentityGroup: "anonymous",
		Observations:  []map[string]any{{"observation_id": "o1"}},
		Metrics:       map[string]any{},
	}
	merged, decision := Results([]contracts.WorkerTask{task}, []contracts.WorkerResult{result}, nil)
	if len(decision.AcceptedResultHashes) != 1 {
		t.Fatalf("accepted=%v", decision.AcceptedResultHashes)
	}
	if len(merged["observations"]) != 1 {
		t.Fatalf("obs=%v", merged["observations"])
	}

	// unknown task
	orphan := result
	orphan.TaskKey = strings.Repeat("b", 64)
	_, bad := Results(nil, []contracts.WorkerResult{orphan}, nil)
	if len(bad.Quarantined) != 1 || bad.Quarantined[0]["reason"] != "unknown_task" {
		t.Fatalf("quarantine=%v", bad.Quarantined)
	}
}
