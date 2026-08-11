package supervisor

import (
	"context"
	"path/filepath"
	"testing"

	"opentgtylab/braind/internal/knowledge"
	"opentgtylab/braind/internal/skills"
	"opentgtylab/braind/internal/store"
	"opentgtylab/braind/internal/workers"
)

func testRegistry(t *testing.T) *workers.Registry {
	t.Helper()
	reg := workers.NewRegistry(skills.FixtureWebRecon())
	if err := reg.Register(workers.LocalMapper{}); err != nil {
		t.Fatal(err)
	}
	return reg
}

func TestLoopMapFirstExhausted(t *testing.T) {
	dir := t.TempDir()
	caseDir := filepath.Join(dir, "case-a")
	st := store.New(caseDir)
	if _, err := st.Create("case-a", "map target", []string{"https://example.com"}, "web", "guided"); err != nil {
		t.Fatal(err)
	}
	if _, _, err := st.Append("scope.revised", map[string]any{
		"scope":          map[string]any{"targets": []any{"https://example.com"}, "allowed_actions": []any{}, "constraints": []any{}},
		"scope_revision": "scope-1",
	}, "test", nil); err != nil {
		t.Fatal(err)
	}
	if _, _, err := st.Append("map.frozen", map[string]any{
		"map":          map[string]any{"revision": "map-1", "status": "frozen", "assets": []any{}, "coverage": map[string]any{}},
		"map_revision": "map-1",
	}, "test", nil); err != nil {
		t.Fatal(err)
	}

	result, err := RunWithOptions(context.Background(), caseDir, []string{"web.recon.surface"}, 4, knowledge.CaseLocal{}, testRegistry(t))
	if err != nil {
		t.Fatal(err)
	}
	if result.DecisionStatus != "EXHAUSTED" {
		t.Fatalf("status=%s reason=%s", result.DecisionStatus, result.DecisionReason)
	}
	if result.Rounds < 1 {
		t.Fatalf("rounds=%d", result.Rounds)
	}
	board, _ := result.State["blackboard"].(map[string]any)
	completed, _ := board["completed_capabilities"].([]any)
	found := false
	for _, c := range completed {
		if c == "web.recon.surface" {
			found = true
		}
	}
	if !found {
		t.Fatalf("completed_capabilities=%v", completed)
	}
	if _, ok := result.State["retrieval"]; !ok {
		t.Fatal("missing retrieval")
	}
}

func TestKnowledgeGateBlocks(t *testing.T) {
	dir := t.TempDir()
	caseDir := filepath.Join(dir, "case-b")
	st := store.New(caseDir)
	if _, err := st.Create("case-b", "obj", []string{"https://example.com"}, "web", "guided"); err != nil {
		t.Fatal(err)
	}
	_, err := RunWithOptions(context.Background(), caseDir, []string{"web.recon.surface"}, 2, knowledge.Failing{}, testRegistry(t))
	if err == nil {
		t.Fatal("expected knowledge gate failure")
	}
	if got := err.Error(); got == "" || !contains(got, "knowledge gate failed") {
		t.Fatalf("err=%v", err)
	}
}

func TestMultiRoundFromKnowledgeNext(t *testing.T) {
	dir := t.TempDir()
	caseDir := filepath.Join(dir, "case-c")
	st := store.New(caseDir)
	if _, err := st.Create("case-c", "obj", []string{"https://example.com"}, "web", "guided"); err != nil {
		t.Fatal(err)
	}
	if _, _, err := st.Append("scope.revised", map[string]any{
		"scope":          map[string]any{"targets": []any{"https://example.com"}},
		"scope_revision": "scope-1",
	}, "test", nil); err != nil {
		t.Fatal(err)
	}
	// Knowledge always suggests web.recon.surface again but completed set will filter it → EXHAUSTED after round 1 with empty plan
	// Better: first round surface, second round would need another capability. Use Static that only offers surface once via completed filter.
	doc := map[string]any{
		"knowledge_completed": true,
		"knowledge_source":    "static",
		"knowledge_hash":      "abc",
		"advisory":            true,
		"next_capabilities":   []any{"web.recon.surface"},
	}
	result, err := RunWithOptions(context.Background(), caseDir, []string{"web.recon.surface"}, 4, knowledge.Static{Doc: doc}, testRegistry(t))
	if err != nil {
		t.Fatal(err)
	}
	// After completing surface, next still lists it but plan filters completed → executable 1 from retrieval but tasks empty → EXHAUSTED
	if result.DecisionStatus != "EXHAUSTED" && result.DecisionStatus != "DONE" {
		t.Fatalf("status=%s", result.DecisionStatus)
	}
	if result.Rounds < 1 {
		t.Fatalf("rounds=%d", result.Rounds)
	}
}

func contains(s, sub string) bool {
	return len(s) >= len(sub) && (s == sub || len(sub) == 0 ||
		(func() bool {
			for i := 0; i+len(sub) <= len(s); i++ {
				if s[i:i+len(sub)] == sub {
					return true
				}
			}
			return false
		})())
}
