package api_test

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"testing"
	"time"

	"opentgtylab/braind/internal/api"
)

func TestHealthCreateCaseSyntheticRun(t *testing.T) {
	root := t.TempDir()
	_ = ensureCasesDir(root)

	srv, err := api.NewServer(root)
	if err != nil {
		t.Fatal(err)
	}
	ts := httptest.NewServer(srv.Handler())
	defer ts.Close()

	// health
	res, err := http.Get(ts.URL + "/api/v1/health")
	if err != nil {
		t.Fatal(err)
	}
	defer res.Body.Close()
	if res.StatusCode != 200 {
		t.Fatalf("health status %d", res.StatusCode)
	}
	var health map[string]any
	if err := json.NewDecoder(res.Body).Decode(&health); err != nil {
		t.Fatal(err)
	}
	if health["status"] != "ok" || health["api_version"] != "v1" {
		t.Fatalf("unexpected health: %#v", health)
	}

	// create case
	body := map[string]any{
		"target_url": "https://example.test",
		"name":       "e2e-case",
	}
	raw, _ := json.Marshal(body)
	res, err = http.Post(ts.URL+"/api/v1/cases", "application/json", bytes.NewReader(raw))
	if err != nil {
		t.Fatal(err)
	}
	defer res.Body.Close()
	if res.StatusCode != 200 {
		t.Fatalf("create status %d", res.StatusCode)
	}
	var created map[string]any
	if err := json.NewDecoder(res.Body).Decode(&created); err != nil {
		t.Fatal(err)
	}
	caseID, _ := created["case_id"].(string)
	if caseID != "e2e-case" {
		t.Fatalf("case_id=%v", created["case_id"])
	}

	// get case
	res, err = http.Get(ts.URL + "/api/v1/cases/" + caseID)
	if err != nil {
		t.Fatal(err)
	}
	defer res.Body.Close()
	if res.StatusCode != 200 {
		t.Fatalf("get case %d", res.StatusCode)
	}

	// start synthetic
	cmd := map[string]any{
		"idempotency_key": "e2e-start-001",
		"adapter":         "synthetic",
	}
	raw, _ = json.Marshal(cmd)
	res, err = http.Post(ts.URL+"/api/v1/cases/"+caseID+"/commands/start", "application/json", bytes.NewReader(raw))
	if err != nil {
		t.Fatal(err)
	}
	defer res.Body.Close()
	if res.StatusCode != 200 {
		var detail any
		_ = json.NewDecoder(res.Body).Decode(&detail)
		t.Fatalf("start status %d detail=%v", res.StatusCode, detail)
	}
	var started map[string]any
	if err := json.NewDecoder(res.Body).Decode(&started); err != nil {
		t.Fatal(err)
	}
	run := started["run"].(map[string]any)
	runID := run["run_id"].(string)

	// idempotent replay
	raw, _ = json.Marshal(cmd)
	res, err = http.Post(ts.URL+"/api/v1/cases/"+caseID+"/commands/start", "application/json", bytes.NewReader(raw))
	if err != nil {
		t.Fatal(err)
	}
	defer res.Body.Close()
	var dup map[string]any
	_ = json.NewDecoder(res.Body).Decode(&dup)
	if dup["idempotent"] != true {
		t.Fatalf("expected idempotent true, got %#v", dup)
	}

	// wait for success
	deadline := time.Now().Add(5 * time.Second)
	var status string
	for time.Now().Before(deadline) {
		res, err = http.Get(ts.URL + "/api/v1/cases/" + caseID + "/runs")
		if err != nil {
			t.Fatal(err)
		}
		var payload map[string]any
		_ = json.NewDecoder(res.Body).Decode(&payload)
		res.Body.Close()
		runs, _ := payload["runs"].([]any)
		for _, item := range runs {
			m := item.(map[string]any)
			if m["run_id"] == runID {
				status, _ = m["status"].(string)
			}
		}
		if status == "succeeded" {
			break
		}
		time.Sleep(50 * time.Millisecond)
	}
	if status != "succeeded" {
		t.Fatalf("run status=%s", status)
	}

	// timeline has expected events
	res, err = http.Get(ts.URL + "/api/v1/cases/" + caseID + "/timeline")
	if err != nil {
		t.Fatal(err)
	}
	defer res.Body.Close()
	var timeline map[string]any
	_ = json.NewDecoder(res.Body).Decode(&timeline)
	types := map[string]bool{}
	for _, ev := range timeline["events"].([]any) {
		types[ev.(map[string]any)["type"].(string)] = true
	}
	for _, need := range []string{"brain.run.started", "brain.log.appended", "brain.run.finished"} {
		if !types[need] {
			t.Fatalf("missing event type %s in %#v", need, types)
		}
	}

	// 404
	res, err = http.Get(ts.URL + "/api/v1/cases/missing/runs")
	if err != nil {
		t.Fatal(err)
	}
	res.Body.Close()
	if res.StatusCode != 404 {
		t.Fatalf("expected 404 got %d", res.StatusCode)
	}
}

func TestOrchestratorAdapter(t *testing.T) {
	root := t.TempDir()
	_ = ensureCasesDir(root)
	srv, err := api.NewServer(root)
	if err != nil {
		t.Fatal(err)
	}
	ts := httptest.NewServer(srv.Handler())
	defer ts.Close()

	body := map[string]any{
		"target_url": "https://orchestrator.example",
		"name":       "orchestrator-case",
		"objective": map[string]any{
			"text":               "map the declared target",
			"success_conditions": []any{map[string]any{"id": "runtime-proof"}},
		},
	}
	raw, _ := json.Marshal(body)
	res, err := http.Post(ts.URL+"/api/v1/cases", "application/json", bytes.NewReader(raw))
	if err != nil {
		t.Fatal(err)
	}
	var created map[string]any
	_ = json.NewDecoder(res.Body).Decode(&created)
	res.Body.Close()
	caseID := created["case_id"].(string)

	cmd := map[string]any{"idempotency_key": "orchestrator-start-001", "adapter": "orchestrator"}
	raw, _ = json.Marshal(cmd)
	res, err = http.Post(ts.URL+"/api/v1/cases/"+caseID+"/commands/start", "application/json", bytes.NewReader(raw))
	if err != nil {
		t.Fatal(err)
	}
	var started map[string]any
	_ = json.NewDecoder(res.Body).Decode(&started)
	res.Body.Close()
	runID := started["run"].(map[string]any)["run_id"].(string)

	deadline := time.Now().Add(5 * time.Second)
	var current map[string]any
	for time.Now().Before(deadline) {
		res, err = http.Get(ts.URL + "/api/v1/cases/" + caseID + "/runs")
		if err != nil {
			t.Fatal(err)
		}
		var payload map[string]any
		_ = json.NewDecoder(res.Body).Decode(&payload)
		res.Body.Close()
		for _, item := range payload["runs"].([]any) {
			m := item.(map[string]any)
			if m["run_id"] == runID {
				current = m
			}
		}
		if st, _ := current["status"].(string); st == "succeeded" || st == "failed" {
			break
		}
		time.Sleep(50 * time.Millisecond)
	}
	if current["status"] != "succeeded" {
		t.Fatalf("orchestrator status=%v meta=%v", current["status"], current["metadata"])
	}
	meta := current["metadata"].(map[string]any)
	if meta["decision"] != "EXHAUSTED" {
		t.Fatalf("decision=%v", meta["decision"])
	}
}

func ensureCasesDir(root string) error {
	return nil // repository creates cases on demand; just ensure root exists via TempDir
	// silence unused
	_ = filepath.Join(root, "cases")
	return nil
}
