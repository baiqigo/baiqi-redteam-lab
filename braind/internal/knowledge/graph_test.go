package knowledge

import (
	"os"
	"path/filepath"
	"testing"
)

func TestAttackGraphFileNextCaps(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "graph.json")
	content := `{
	  "nodes": [
	    {"node_id": "n1", "kind": "action", "label": "x", "properties": {"verification_capability": "web.recon.surface"}},
	    {"node_id": "n2", "kind": "action", "label": "y", "properties": {"verification_capability": "web.sqli.validate"}},
	    {"node_id": "n3", "kind": "asset", "label": "z", "properties": {}}
	  ],
	  "edges": []
	}`
	if err := os.WriteFile(path, []byte(content), 0o644); err != nil {
		t.Fatal(err)
	}
	doc, err := (AttackGraphFile{Path: path}).Retrieve(nil, map[string]any{
		"slug": "c",
		"blackboard": map[string]any{
			"completed_capabilities": []any{"web.recon.surface"},
		},
	})
	if err != nil {
		t.Fatal(err)
	}
	if doc["knowledge_completed"] != true {
		t.Fatalf("%v", doc)
	}
	next := NextCapabilities(doc)
	if len(next) != 1 || next[0] != "web.sqli.validate" {
		t.Fatalf("next=%v", next)
	}
}

func TestChainFallsThrough(t *testing.T) {
	chain := Chain{Failing{Reason: "boom"}, CaseLocal{}}
	doc, err := chain.Retrieve(nil, map[string]any{"slug": "s"})
	// Failing returns completed=false without error from Retrieve — EnsureComplete in Chain skips it
	if err != nil {
		t.Fatal(err)
	}
	// Wait - Failing.Retrieve returns error? No it returns doc with completed false, Chain calls EnsureComplete which fails, continues to CaseLocal
	if doc["knowledge_source"] != "case-local" {
		t.Fatalf("%v", doc)
	}
}
