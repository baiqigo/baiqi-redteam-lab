package store

import (
	"path/filepath"
	"testing"
)

func TestCreateAppendLoad(t *testing.T) {
	dir := t.TempDir()
	caseDir := filepath.Join(dir, "demo")
	st := New(caseDir)
	state, err := st.Create("demo", "get flag", []string{"https://example.com"}, "web", "guided")
	if err != nil {
		t.Fatal(err)
	}
	if state["slug"] != "demo" {
		t.Fatalf("slug=%v", state["slug"])
	}
	if state["workflow_id"] != "wf-demo" {
		t.Fatalf("workflow_id=%v", state["workflow_id"])
	}
	_, _, err = st.Append("supervisor.updated", map[string]any{
		"supervisor": map[string]any{"status": "planned", "round_number": 0},
	}, "supervisor", nil)
	if err != nil {
		t.Fatal(err)
	}
	_, _, err = st.Append("retrieval.completed", map[string]any{
		"retrieval": map[string]any{"knowledge_completed": true, "knowledge_source": "case-local", "next_capabilities": []any{}},
	}, "supervisor", nil)
	if err != nil {
		t.Fatal(err)
	}
	loaded, err := st.Load()
	if err != nil {
		t.Fatal(err)
	}
	events, err := ValidateEvents(st.EventsFile())
	if err != nil {
		t.Fatal(err)
	}
	if len(events) != 3 {
		t.Fatalf("events=%d", len(events))
	}
	// Hash chain integrity
	for i, ev := range events {
		if asInt(ev["revision"]) != i+1 {
			t.Fatalf("revision[%d]=%v", i, ev["revision"])
		}
	}
	sup := asMap(loaded["supervisor"])
	if asString(sup["status"]) != "planned" {
		t.Fatalf("supervisor=%v", sup)
	}
	ret := asMap(loaded["retrieval"])
	if ret["knowledge_completed"] != true {
		t.Fatalf("retrieval=%v", ret)
	}
}

func TestRevisionConflict(t *testing.T) {
	dir := t.TempDir()
	st := New(filepath.Join(dir, "c"))
	if _, err := st.Create("c", "obj", []string{"https://x.test"}, "web", "guided"); err != nil {
		t.Fatal(err)
	}
	bad := 0
	if _, _, err := st.Append("supervisor.updated", map[string]any{"supervisor": map[string]any{"status": "x"}}, "s", &bad); err == nil {
		t.Fatal("expected revision conflict")
	}
}
