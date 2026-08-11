package supervisor_test

import (
	"context"
	"path/filepath"
	"testing"

	"opentgtylab/braind/internal/knowledge"
	"opentgtylab/braind/internal/skills"
	"opentgtylab/braind/internal/store"
	"opentgtylab/braind/internal/supervisor"
	"opentgtylab/braind/internal/workers"
)

// Dual-run style assertion: Go loop must emit the critical event types
// the Python LocalSupervisor path relies on for dashboard recovery.
func TestOrchestratorEventTypes(t *testing.T) {
	dir := t.TempDir()
	caseDir := filepath.Join(dir, "dual-case")
	st := store.New(caseDir)
	if _, err := st.Create("dual-case", "dual", []string{"https://dual.example"}, "web", "guided"); err != nil {
		t.Fatal(err)
	}
	if _, _, err := st.Append("scope.revised", map[string]any{
		"scope":          map[string]any{"targets": []any{"https://dual.example"}},
		"scope_revision": "scope-dual",
	}, "test", nil); err != nil {
		t.Fatal(err)
	}
	if _, _, err := st.Append("map.frozen", map[string]any{
		"map":          map[string]any{"revision": "map-dual", "status": "frozen", "assets": []any{}, "coverage": map[string]any{}},
		"map_revision": "map-dual",
	}, "test", nil); err != nil {
		t.Fatal(err)
	}

	reg := workers.NewRegistry(skills.FixtureWebRecon())
	if err := reg.Register(workers.LocalMapper{}); err != nil {
		t.Fatal(err)
	}
	result, err := supervisor.RunWithOptions(context.Background(), caseDir, []string{"web.recon.surface"}, 4, knowledge.CaseLocal{}, reg)
	if err != nil {
		t.Fatal(err)
	}
	if result.DecisionStatus != "EXHAUSTED" && result.DecisionStatus != "DONE" {
		t.Fatalf("decision=%s", result.DecisionStatus)
	}

	events, err := store.ValidateEvents(st.EventsPath)
	if err != nil {
		t.Fatal(err)
	}
	rawEvents := make([]string, 0, len(events))
	for _, event := range events {
		if typ, ok := event["type"].(string); ok {
			rawEvents = append(rawEvents, typ)
		}
	}
	required := []string{
		"retrieval.completed",
		"task.created",
		"supervisor.updated",
		"blackboard.updated",
		"proof.materialized",
	}
	for _, name := range required {
		if !contains(rawEvents, name) {
			t.Fatalf("missing event type %s in %v", name, rawEvents)
		}
	}
	if !contains(rawEvents, "task.completed") && !contains(rawEvents, "result.quarantined") {
		t.Fatalf("expected task.completed or quarantine, got %v", rawEvents)
	}
}

func contains(items []string, want string) bool {
	for _, item := range items {
		if item == want {
			return true
		}
	}
	return false
}
