package knowledge

import "testing"

func TestEnsureComplete(t *testing.T) {
	if err := EnsureComplete(nil); err == nil {
		t.Fatal("nil should fail")
	}
	if err := EnsureComplete(map[string]any{"knowledge_completed": false}); err == nil {
		t.Fatal("false should fail")
	}
	if err := EnsureComplete(map[string]any{"knowledge_completed": true}); err != nil {
		t.Fatal(err)
	}
	// Python only blocks on explicit False; missing key is ok after setdefault path
	if err := EnsureComplete(map[string]any{"next_capabilities": []any{}}); err != nil {
		t.Fatal(err)
	}
}

func TestCaseLocal(t *testing.T) {
	doc, err := (CaseLocal{}).Retrieve(nil, map[string]any{
		"slug": "x", "map_revision": "m", "scope_revision": "s",
		"blackboard": map[string]any{"completed_capabilities": []any{"a"}},
	})
	if err != nil {
		t.Fatal(err)
	}
	if doc["knowledge_completed"] != true {
		t.Fatalf("%v", doc)
	}
	if doc["knowledge_source"] != "case-local" {
		t.Fatalf("%v", doc)
	}
	if _, ok := doc["knowledge_hash"].(string); !ok || len(doc["knowledge_hash"].(string)) != 64 {
		t.Fatalf("hash=%v", doc["knowledge_hash"])
	}
}

func TestNextCapabilities(t *testing.T) {
	got := NextCapabilities(map[string]any{"next_capabilities": []any{"a", "a", "b", ""}})
	if len(got) != 2 || got[0] != "a" || got[1] != "b" {
		t.Fatalf("%v", got)
	}
}
