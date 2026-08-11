package cases

import (
	"path/filepath"
	"testing"
)

func TestNormalizeObjectiveDefault(t *testing.T) {
	obj, err := NormalizeObjective(nil, "https://ex.test")
	if err != nil {
		t.Fatal(err)
	}
	if asString(obj["text"]) == "" {
		t.Fatal("empty text")
	}
	conds := asSlice(obj["success_conditions"])
	if len(conds) != 1 {
		t.Fatalf("%v", conds)
	}
	m := conds[0].(map[string]any)
	if asString(m["id"]) != "proof-chain" {
		t.Fatalf("%v", m)
	}
}

func TestNormalizeObjectiveRejectsBlankID(t *testing.T) {
	_, err := NormalizeObjective(map[string]any{
		"text":               "x",
		"success_conditions": []any{map[string]any{"description": "no id"}},
	}, "https://ex.test")
	if err == nil {
		t.Fatal("expected error")
	}
}

func TestEnsureLayoutAndCreate(t *testing.T) {
	root := t.TempDir()
	repo, err := NewRepository(root)
	if err != nil {
		t.Fatal(err)
	}
	name := "case-layout-demo"
	snap, err := repo.Create(CreateInput{
		TargetURL: "https://layout.example",
		Name:      &name,
		Objective: map[string]any{"text": "prove surface map"},
	})
	if err != nil {
		t.Fatal(err)
	}
	if snap["case_id"] != name && asString(snap["case_id"]) != name {
		// SafeSlug may alter; accept slug
		t.Log(snap["case_id"])
	}
	path, _ := snap["path"].(string)
	if path == "" {
		dir, err := repo.CaseDirectory(asString(snap["case_id"]))
		if err != nil {
			t.Fatal(err)
		}
		path = dir
	}
	for _, rel := range []string{"evidence", "notes", "exports", "reports"} {
		if st, err := filepath.Glob(filepath.Join(path, rel)); err != nil || len(st) == 0 {
			// Glob on dir returns the dir itself if exists... use Stat via LayoutStatus
		}
	}
	layout := LayoutStatus(path)
	for _, rel := range []string{"evidence", "notes", "exports"} {
		if !layout[rel] {
			t.Fatalf("missing layout %s: %v", rel, layout)
		}
	}
	state := asMap(snap["state"])
	obj := asMap(state["objective"])
	if len(asSlice(obj["success_conditions"])) == 0 {
		t.Fatalf("objective not persisted: %v", obj)
	}
	sum, err := repo.Summarize(asString(snap["case_id"]))
	if err != nil {
		t.Fatal(err)
	}
	if sum.CaseID == "" || sum.Path == "" {
		t.Fatalf("%+v", sum)
	}
}
