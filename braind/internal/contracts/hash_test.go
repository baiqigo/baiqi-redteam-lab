package contracts

import (
	"bytes"
	"encoding/json"
	"os"
	"path/filepath"
	"runtime"
	"testing"
)

func goldenPath(t *testing.T) string {
	t.Helper()
	_, file, _, ok := runtime.Caller(0)
	if !ok {
		t.Fatal("no caller")
	}
	return filepath.Clean(filepath.Join(filepath.Dir(file), "..", "..", "testdata", "golden", "hashes.json"))
}

func TestCanonicalGolden(t *testing.T) {
	raw, err := os.ReadFile(goldenPath(t))
	if err != nil {
		t.Fatal(err)
	}
	var doc struct {
		CanonicalVectors []struct {
			Name          string          `json:"name"`
			Input         json.RawMessage `json:"input"`
			CanonicalJSON string          `json:"canonical_json"`
			SHA256        string          `json:"sha256"`
		} `json:"canonical_vectors"`
		TaskKeys []struct {
			WorkflowID        string         `json:"workflow_id"`
			Round             int            `json:"round"`
			Capability        string         `json:"capability"`
			Input             map[string]any `json:"input"`
			ScopeSnapshotHash string         `json:"scope_snapshot_hash"`
			TaskKey           string         `json:"task_key"`
		} `json:"task_keys"`
	}
	if err := json.Unmarshal(raw, &doc); err != nil {
		t.Fatal(err)
	}
	for _, v := range doc.CanonicalVectors {
		var input any
		dec := json.NewDecoder(bytes.NewReader(v.Input))
		dec.UseNumber()
		if err := dec.Decode(&input); err != nil {
			t.Fatalf("%s: decode input %s: %v", v.Name, string(v.Input), err)
		}
		got, err := CanonicalJSON(input)
		if err != nil {
			t.Fatalf("%s: canonical: %v", v.Name, err)
		}
		if got != v.CanonicalJSON {
			t.Fatalf("%s canonical\n got %s\nwant %s", v.Name, got, v.CanonicalJSON)
		}
		if sum := SHA256Value(input); sum != v.SHA256 {
			t.Fatalf("%s sha\n got %s\nwant %s", v.Name, sum, v.SHA256)
		}
	}
	for _, tk := range doc.TaskKeys {
		got := MakeTaskKey(tk.WorkflowID, tk.Round, tk.Capability, tk.Input, tk.ScopeSnapshotHash)
		if got != tk.TaskKey {
			t.Fatalf("task_key %s round %d\n got %s\nwant %s", tk.Capability, tk.Round, got, tk.TaskKey)
		}
	}
}
