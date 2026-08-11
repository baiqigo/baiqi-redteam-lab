package workers

import (
	"context"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"testing"
	"time"

	"opentgtylab/braind/internal/contracts"
	"opentgtylab/braind/internal/skills"
)

func repoRoot(t *testing.T) string {
	t.Helper()
	_, file, _, ok := runtime.Caller(0)
	if !ok {
		t.Fatal("no caller")
	}
	return filepath.Clean(filepath.Join(filepath.Dir(file), "..", "..", ".."))
}

func TestLoadExampleConfig(t *testing.T) {
	root := repoRoot(t)
	cfg, err := LoadConfig(filepath.Join(root, "config", "brain-workers.example.json"))
	if err != nil {
		t.Fatal(err)
	}
	reg, err := BuildRegistry(root, cfg)
	if err != nil {
		t.Fatal(err)
	}
	ctx := map[string]any{"scope": map[string]any{"target_allowed": true}}
	binding, err := reg.Resolve("web.recon.surface", ctx)
	if err != nil {
		t.Fatal(err)
	}
	if binding.SkillID != "web.recon" || len(binding.SkillDigest) != 64 {
		t.Fatalf("%+v", binding)
	}
}

func TestSubprocessSurfaceWorker(t *testing.T) {
	root := repoRoot(t)
	binName := "surface-worker-test"
	if runtime.GOOS == "windows" {
		binName += ".exe"
	}
	bin := filepath.Join(t.TempDir(), binName)
	cmd := exec.Command("go", "build", "-o", bin, "./cmd/surface-worker")
	cmd.Dir = filepath.Join(root, "braind")
	if out, err := cmd.CombinedOutput(); err != nil {
		t.Fatalf("build surface-worker: %v\n%s", err, out)
	}

	skillReg, err := skills.Load(filepath.Join(root, "skills-src"))
	if err != nil {
		t.Fatal(err)
	}
	reg := NewRegistry(skillReg)
	if err := reg.Register(SubprocessWorker{
		ID:      "surface-worker@1",
		Caps:    []string{"web.recon.surface"},
		CliName: "generic",
		Command: []string{bin},
		WorkDir: root,
		Timeout: 30 * time.Second,
	}); err != nil {
		t.Fatal(err)
	}
	_ = os.Setenv("SURFACE_WORKER_MODE", "fixture")
	_ = os.Setenv("SURFACE_WORKER_ID", "surface-worker@1")

	ctxRoute := map[string]any{"scope": map[string]any{"target_allowed": true}}
	binding, err := reg.Resolve("web.recon.surface", ctxRoute)
	if err != nil {
		t.Fatal(err)
	}
	task := contracts.WorkerTask{
		WorkflowID:        "wf-test",
		Round:             1,
		Capability:        "web.recon.surface",
		Input:             map[string]any{"scope": map[string]any{"targets": []any{"https://surface.test"}}},
		CaseRevision:      1,
		CaseStateHash:     "a",
		ScopeSnapshotHash: "b",
		RequiredSkills:    map[string]string{binding.SkillID: binding.SkillDigest},
		TaskID:            "task-1",
		Identity:          contracts.IdentityContext{GroupID: "anonymous", EvidenceNamespace: "anonymous"},
		MapRevision:       "map-1",
		ScopeRevision:     "scope-1",
		TimeoutSeconds:    30,
		ContractVersion:   contracts.WorkerContractVersion,
		MessageType:       "worker.task",
	}
	task.EnsureTaskKey()
	result, err := binding.Adapter.Execute(context.Background(), task)
	if err != nil {
		t.Fatal(err)
	}
	if err := result.ValidateAgainst(task); err != nil {
		t.Fatal(err)
	}
	if result.Status != "ok" {
		t.Fatalf("status=%s", result.Status)
	}
	if len(result.Observations) == 0 {
		t.Fatal("expected observations")
	}
}
