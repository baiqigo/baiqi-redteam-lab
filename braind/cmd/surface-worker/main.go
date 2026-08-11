// Command surface-worker is a minimal Go JSONL worker for web.recon.surface.
// stdin: one WorkerTask JSON line; stdout: optional progress + one worker.result.
package main

import (
	"bufio"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"strings"
	"time"
)

func main() {
	if err := run(os.Stdin, os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}

func run(in io.Reader, out io.Writer) error {
	reader := bufio.NewReader(in)
	line, err := reader.ReadBytes('\n')
	if err != nil && err != io.EOF {
		return err
	}
	line = []byte(strings.TrimSpace(string(line)))
	if len(line) == 0 {
		return fmt.Errorf("empty task on stdin")
	}
	var task map[string]any
	if err := json.Unmarshal(line, &task); err != nil {
		return fmt.Errorf("task json: %w", err)
	}

	// progress
	_ = writeJSON(out, map[string]any{
		"message_type":     "worker.progress",
		"contract_version": "1.0",
		"run_id":           fmt.Sprintf("surface-%v", task["task_id"]),
		"task_id":          task["task_id"],
		"task_key":         task["task_key"],
		"phase":            "probe",
		"message":          "probing declared targets",
		"metrics":          map[string]any{},
	})

	input, _ := task["input"].(map[string]any)
	scope, _ := input["scope"].(map[string]any)
	targets := asSlice(scope["targets"])
	if len(targets) == 0 {
		if t := asString(input["target"]); t != "" {
			targets = []any{t}
		}
	}

	mode := os.Getenv("SURFACE_WORKER_MODE")
	if mode == "" {
		mode = "fixture" // fixture | http
	}

	observations := []map[string]any{}
	client := &http.Client{Timeout: 5 * time.Second}
	for i, raw := range targets {
		url := fmt.Sprint(raw)
		obs := map[string]any{
			"observation_id": fmt.Sprintf("surface-%d", i+1),
			"kind":           "http_baseline",
			"value":          url,
			"source":         "surface-worker",
		}
		if mode == "http" && (strings.HasPrefix(url, "http://") || strings.HasPrefix(url, "https://")) {
			status, headers, err := probe(client, url)
			if err != nil {
				obs["error"] = err.Error()
				obs["reachable"] = false
			} else {
				obs["reachable"] = true
				obs["http_status"] = status
				obs["header_names"] = headers
			}
		} else {
			obs["reachable"] = true
			obs["http_status"] = 200
			obs["fixture"] = true
			obs["header_names"] = []string{"content-type", "server"}
		}
		observations = append(observations, obs)
	}

	now := time.Now().UTC().Format(time.RFC3339Nano)
	requiredSkills, _ := task["required_skills"].(map[string]any)
	skillDigests := map[string]string{}
	for k, v := range requiredSkills {
		skillDigests[k] = fmt.Sprint(v)
	}
	identity, _ := task["identity"].(map[string]any)
	identityGroup := "anonymous"
	if identity != nil {
		if g := asString(identity["group_id"]); g != "" {
			identityGroup = g
		}
	}

	result := map[string]any{
		"message_type":         "worker.result",
		"contract_version":     "1.0",
		"run_id":               fmt.Sprintf("surface-%v", task["task_id"]),
		"task_id":              task["task_id"],
		"task_key":             task["task_key"],
		"worker_id":            firstNonEmpty(os.Getenv("SURFACE_WORKER_ID"), "surface-worker@1"),
		"case_revision":        task["case_revision"],
		"case_state_hash":      task["case_state_hash"],
		"scope_snapshot_hash":  task["scope_snapshot_hash"],
		"skill_digests":        skillDigests,
		"status":               "ok",
		"summary":              fmt.Sprintf("Surfaced %d target(s) via %s mode", len(observations), mode),
		"identity_group":       identityGroup,
		"map_revision":         task["map_revision"],
		"scope_revision":       task["scope_revision"],
		"lease_id":             "",
		"budget_used":          map[string]any{"requests": len(observations), "seconds": 0, "bytes": 0, "tool_calls": len(observations), "browser_actions": 0, "provider_units": 0},
		"handoffs":             []any{},
		"observations":         observations,
		"hypotheses":           []any{},
		"evidence":             []any{},
		"artifacts":            []any{},
		"graph_updates":        []any{},
		"suggested_tasks":      []any{},
		"metrics":              map[string]any{"targets": len(observations), "mode": mode},
		"errors":               []any{},
		"started_at":           now,
		"finished_at":          now,
	}
	// optional content hash for stability
	_ = sha256hex(fmt.Sprintf("%v", observations))
	return writeJSON(out, result)
}

func probe(client *http.Client, rawURL string) (int, []string, error) {
	req, err := http.NewRequest(http.MethodGet, rawURL, nil)
	if err != nil {
		return 0, nil, err
	}
	req.Header.Set("User-Agent", "braind-surface-worker/0.1")
	res, err := client.Do(req)
	if err != nil {
		return 0, nil, err
	}
	defer res.Body.Close()
	names := make([]string, 0, len(res.Header))
	for k := range res.Header {
		lk := strings.ToLower(k)
		if strings.Contains(lk, "cookie") || strings.Contains(lk, "auth") || strings.Contains(lk, "token") {
			continue
		}
		names = append(names, lk)
	}
	return res.StatusCode, names, nil
}

func writeJSON(w io.Writer, v any) error {
	enc := json.NewEncoder(w)
	enc.SetEscapeHTML(false)
	if err := enc.Encode(v); err != nil {
		return err
	}
	return nil
}

func asString(v any) string {
	if v == nil {
		return ""
	}
	if s, ok := v.(string); ok {
		return s
	}
	return fmt.Sprint(v)
}

func asSlice(v any) []any {
	if s, ok := v.([]any); ok {
		return s
	}
	return nil
}

func firstNonEmpty(vals ...string) string {
	for _, v := range vals {
		if v != "" {
			return v
		}
	}
	return ""
}

func sha256hex(s string) string {
	sum := sha256.Sum256([]byte(s))
	return hex.EncodeToString(sum[:])
}
