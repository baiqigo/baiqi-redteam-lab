package protocol

import (
	"strings"
	"testing"

	"opentgtylab/braind/internal/contracts"
)

func TestParseHappyAndDoubleTerminal(t *testing.T) {
	progress := contracts.WorkerProgress{
		RunID: "run-1", TaskID: "t1", TaskKey: "k", Phase: "running", Message: "go",
		Metrics: map[string]any{}, ContractVersion: "1.0", MessageType: "worker.progress",
	}
	result := contracts.WorkerResult{
		RunID: "run-1", TaskID: "t1", TaskKey: "k", WorkerID: "w1",
		CaseRevision: 1, CaseStateHash: strings.Repeat("a", 64), ScopeSnapshotHash: strings.Repeat("a", 64),
		SkillDigests: map[string]string{"s": strings.Repeat("a", 64)},
		Status: "ok", Summary: "done", IdentityGroup: "anonymous",
		ContractVersion: "1.0", MessageType: "worker.result", Metrics: map[string]any{},
	}
	pLine, err := EncodeMessage(progress)
	if err != nil {
		t.Fatal(err)
	}
	rLine, err := EncodeMessage(result)
	if err != nil {
		t.Fatal(err)
	}
	raw := pLine + "\n" + rLine + "\n"
	prog, terminal, err := ParseWorkerJSONL(strings.NewReader(raw))
	if err != nil {
		t.Fatal(err)
	}
	if len(prog) != 1 || terminal.Status != "ok" {
		t.Fatalf("prog=%d status=%s", len(prog), terminal.Status)
	}

	// double terminal
	bad := rLine + "\n" + rLine + "\n"
	if _, _, err := ParseWorkerJSONL(strings.NewReader(bad)); err == nil {
		t.Fatal("expected double terminal error")
	}
	// no terminal
	if _, _, err := ParseWorkerJSONL(strings.NewReader(pLine + "\n")); err == nil {
		t.Fatal("expected no terminal error")
	}
}
