package knowledge

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"time"

	"opentgtylab/braind/internal/contracts"
)

// Client retrieves advisory knowledge before each plan round.
type Client interface {
	Retrieve(ctx context.Context, caseState map[string]any) (map[string]any, error)
}

// CaseLocal mirrors Python _CaseKnowledgeRetriever (no next capabilities).
type CaseLocal struct{}

func (CaseLocal) Retrieve(_ context.Context, state map[string]any) (map[string]any, error) {
	completed := completedCapabilities(state)
	body := map[string]any{
		"case_id":        asString(state["slug"]),
		"map_revision":   asString(state["map_revision"]),
		"scope_revision": asString(state["scope_revision"]),
		"completed":      completed,
		"source":         "case-local",
	}
	return map[string]any{
		"case_id":             body["case_id"],
		"map_revision":        body["map_revision"],
		"scope_revision":      body["scope_revision"],
		"completed":           completed,
		"source":              "case-local",
		"knowledge_completed": true,
		"knowledge_source":    "case-local",
		"knowledge_hash":      contracts.SHA256Value(body),
		"advisory":            true,
		"next_capabilities":   []any{},
	}, nil
}

// Static returns a fixed retrieval document (tests / dual-run fixtures).
type Static struct {
	Doc map[string]any
}

func (s Static) Retrieve(_ context.Context, _ map[string]any) (map[string]any, error) {
	out := map[string]any{}
	for k, v := range s.Doc {
		out[k] = v
	}
	return out, nil
}

// Failing always fails the gate.
type Failing struct {
	Reason string
}

func (f Failing) Retrieve(_ context.Context, _ map[string]any) (map[string]any, error) {
	reason := f.Reason
	if reason == "" {
		reason = "forced knowledge failure"
	}
	return map[string]any{
		"knowledge_completed": false,
		"knowledge_source":    "failing",
		"reason":              reason,
		"next_capabilities":   []any{},
	}, nil
}

// HTTPClient posts case state to an external knowledge service.
type HTTPClient struct {
	URL    string
	Client *http.Client
}

func (h HTTPClient) Retrieve(ctx context.Context, caseState map[string]any) (map[string]any, error) {
	url := h.URL
	if url == "" {
		url = os.Getenv("BRAIN_KNOWLEDGE_URL")
	}
	if url == "" {
		return CaseLocal{}.Retrieve(ctx, caseState)
	}
	client := h.Client
	if client == nil {
		client = &http.Client{Timeout: 15 * time.Second}
	}
	payload, err := json.Marshal(map[string]any{"case_state": caseState})
	if err != nil {
		return nil, err
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, url, bytes.NewReader(payload))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", "application/json")
	res, err := client.Do(req)
	if err != nil {
		return nil, err
	}
	defer res.Body.Close()
	if res.StatusCode >= 300 {
		return nil, fmt.Errorf("knowledge HTTP %d", res.StatusCode)
	}
	var doc map[string]any
	if err := json.NewDecoder(res.Body).Decode(&doc); err != nil {
		return nil, err
	}
	return doc, nil
}

// AttackGraphFile reads a compact attack-graph JSON and suggests next capabilities
// from node properties.verification_capability, skipping completed ones.
type AttackGraphFile struct {
	Path string
}

func (a AttackGraphFile) Retrieve(_ context.Context, state map[string]any) (map[string]any, error) {
	path := a.Path
	if path == "" {
		return nil, fmt.Errorf("attack graph path is empty")
	}
	raw, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	var doc map[string]any
	if err := json.Unmarshal(raw, &doc); err != nil {
		return nil, err
	}
	completed := map[string]struct{}{}
	for _, item := range completedCapabilities(state) {
		completed[fmt.Sprint(item)] = struct{}{}
	}
	next := []string{}
	seen := map[string]struct{}{}
	nodes, _ := doc["nodes"].([]any)
	for _, item := range nodes {
		n, ok := item.(map[string]any)
		if !ok {
			continue
		}
		props, _ := n["properties"].(map[string]any)
		if props == nil {
			continue
		}
		cap := asString(props["verification_capability"])
		if cap == "" {
			continue
		}
		if _, done := completed[cap]; done {
			continue
		}
		if _, ok := seen[cap]; ok {
			continue
		}
		seen[cap] = struct{}{}
		next = append(next, cap)
	}
	sort.Strings(next)
	nextAny := make([]any, len(next))
	for i, c := range next {
		nextAny[i] = c
	}
	body := map[string]any{
		"case_id":           asString(state["slug"]),
		"map_revision":      asString(state["map_revision"]),
		"scope_revision":    asString(state["scope_revision"]),
		"completed":         completedCapabilities(state),
		"next_capabilities": nextAny,
		"source":            "attack_graph_file",
		"graph_path":        path,
	}
	return map[string]any{
		"case_id":             body["case_id"],
		"map_revision":        body["map_revision"],
		"scope_revision":      body["scope_revision"],
		"completed":           body["completed"],
		"source":              "attack_graph_file",
		"knowledge_completed": true,
		"knowledge_source":    "attack_graph_file",
		"knowledge_hash":      contracts.SHA256Value(body),
		"advisory":            true,
		"next_capabilities":   nextAny,
		"paths":               []any{},
	}, nil
}

// Chain tries clients in order; first successful complete retrieval wins.
// If a client errors and more remain, continue; if all fail, return last error.
type Chain []Client

func (c Chain) Retrieve(ctx context.Context, caseState map[string]any) (map[string]any, error) {
	if len(c) == 0 {
		return CaseLocal{}.Retrieve(ctx, caseState)
	}
	var lastErr error
	for _, client := range c {
		if client == nil {
			continue
		}
		doc, err := client.Retrieve(ctx, caseState)
		if err != nil {
			lastErr = err
			continue
		}
		if err := EnsureComplete(doc); err != nil {
			lastErr = err
			continue
		}
		return doc, nil
	}
	if lastErr != nil {
		return nil, lastErr
	}
	return CaseLocal{}.Retrieve(ctx, caseState)
}

// DefaultClient builds the production knowledge client for a repo root.
// Order: BRAIN_KNOWLEDGE_URL HTTP → attack-graph file if present → case-local.
func DefaultClient(repoRoot string) Client {
	var chain Chain
	if os.Getenv("BRAIN_KNOWLEDGE_URL") != "" {
		chain = append(chain, HTTPClient{})
	}
	graphPath := filepath.Join(repoRoot, "data", "knowledge", "attack-graph-v1.json")
	if st, err := os.Stat(graphPath); err == nil && !st.IsDir() {
		chain = append(chain, AttackGraphFile{Path: graphPath})
	}
	chain = append(chain, CaseLocal{})
	return chain
}

// EnsureComplete validates the knowledge gate contract.
func EnsureComplete(retrieval map[string]any) error {
	if retrieval == nil {
		return fmt.Errorf("knowledge gate failed; planning is blocked")
	}
	if completed, ok := retrieval["knowledge_completed"].(bool); ok && !completed {
		return fmt.Errorf("knowledge gate failed; planning is blocked")
	}
	if v, exists := retrieval["knowledge_completed"]; exists {
		if b, ok := v.(bool); ok && b == false {
			return fmt.Errorf("knowledge gate failed; planning is blocked")
		}
	}
	return nil
}

// NextCapabilities extracts capability strings from retrieval.
func NextCapabilities(retrieval map[string]any) []string {
	raw, _ := retrieval["next_capabilities"].([]any)
	out := make([]string, 0, len(raw))
	seen := map[string]struct{}{}
	for _, item := range raw {
		s := asString(item)
		if s == "" {
			continue
		}
		if _, ok := seen[s]; ok {
			continue
		}
		seen[s] = struct{}{}
		out = append(out, s)
	}
	return out
}

func completedCapabilities(state map[string]any) []any {
	completed := []any{}
	if board, ok := state["blackboard"].(map[string]any); ok {
		if c, ok := board["completed_capabilities"].([]any); ok {
			completed = append([]any{}, c...)
		}
	}
	return completed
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
