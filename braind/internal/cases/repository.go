package cases

import (
	"encoding/json"
	"fmt"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"

	"opentgtylab/braind/internal/store"
)

var nonSlug = regexp.MustCompile(`[^a-z0-9]+`)

// Repository is the dashboard-facing adapter over WorkflowStore.
type Repository struct {
	RepoRoot  string
	CasesRoot string
}

func NewRepository(repoRoot string) (*Repository, error) {
	abs, err := filepath.Abs(repoRoot)
	if err != nil {
		return nil, err
	}
	return &Repository{
		RepoRoot:  abs,
		CasesRoot: filepath.Join(abs, "cases"),
	}, nil
}

func SafeSlug(value string) (string, error) {
	slug := strings.Trim(nonSlug.ReplaceAllString(strings.ToLower(value), "-"), "-")
	if slug == "" {
		return "", fmt.Errorf("case name must contain letters or digits")
	}
	if len(slug) > 80 {
		slug = slug[:80]
	}
	return slug, nil
}

func NormalizeTarget(raw string) (string, error) {
	parsed, err := url.Parse(strings.TrimSpace(raw))
	if err != nil {
		return "", fmt.Errorf("target URL must use http or https and include a host")
	}
	scheme := strings.ToLower(parsed.Scheme)
	if scheme != "http" && scheme != "https" {
		return "", fmt.Errorf("target URL must use http or https and include a host")
	}
	if parsed.Hostname() == "" {
		return "", fmt.Errorf("target URL must use http or https and include a host")
	}
	if parsed.User != nil {
		return "", fmt.Errorf("target URL must not embed credentials")
	}
	hostname := strings.ToLower(parsed.Hostname())
	netloc := hostname
	if parsed.Port() != "" {
		netloc = fmt.Sprintf("%s:%s", hostname, parsed.Port())
	}
	path := strings.TrimRight(parsed.Path, "/")
	if path == "" {
		path = "/"
	}
	out := url.URL{
		Scheme:   scheme,
		Host:     netloc,
		Path:     path,
		RawQuery: parsed.RawQuery,
	}
	return out.String(), nil
}

func CasePath(casesRoot, caseID string) (string, error) {
	normalized, err := SafeSlug(caseID)
	if err != nil {
		return "", err
	}
	root, err := filepath.Abs(casesRoot)
	if err != nil {
		return "", err
	}
	candidate := filepath.Join(root, normalized)
	abs, err := filepath.Abs(candidate)
	if err != nil {
		return "", err
	}
	rel, err := filepath.Rel(root, abs)
	if err != nil || strings.HasPrefix(rel, "..") {
		return "", fmt.Errorf("invalid case path")
	}
	return abs, nil
}

type GraphNode struct {
	ID     string         `json:"id"`
	Label  string         `json:"label"`
	Kind   string         `json:"kind"`
	Status *string        `json:"status"`
	Data   map[string]any `json:"data"`
}

type GraphEdge struct {
	ID         string  `json:"id"`
	Source     string  `json:"source"`
	Target     string  `json:"target"`
	Label      string  `json:"label"`
	Confidence *float64 `json:"confidence"`
	Provenance string  `json:"provenance"`
}

type CreateInput struct {
	TargetURL  string
	Name       *string
	Scope      []string
	PolicyMode string
	Lane       string
	Objective  map[string]any
}

func (r *Repository) Create(in CreateInput) (map[string]any, error) {
	target, err := NormalizeTarget(in.TargetURL)
	if err != nil {
		return nil, err
	}
	name := target
	if in.Name != nil && *in.Name != "" {
		name = *in.Name
	} else if parts := strings.SplitN(target, "//", 2); len(parts) == 2 {
		name = parts[1]
	}
	caseID, err := SafeSlug(name)
	if err != nil {
		return nil, err
	}
	directory, err := CasePath(r.CasesRoot, caseID)
	if err != nil {
		return nil, err
	}
	scope := in.Scope
	if len(scope) == 0 {
		scope = []string{target}
	}
	policy := in.PolicyMode
	if policy == "" {
		policy = "guided"
	}
	lane := in.Lane
	if lane == "" {
		lane = "web"
	}
	if err := EnsureLayout(directory); err != nil {
		return nil, err
	}
	objective, err := NormalizeObjective(in.Objective, target)
	if err != nil {
		return nil, err
	}
	st := store.New(directory)
	if _, err := st.Create(caseID, asString(objective["text"]), scope, lane, policy); err != nil {
		return nil, err
	}
	if _, _, err := st.Append("brain.case.configured", map[string]any{
		"brain_version": "1.0",
		"target_url":    target,
		"scope":         stringSliceToAny(scope),
		"policy_mode":   policy,
		"lane":          lane,
	}, "brain-api", nil); err != nil {
		return nil, err
	}
	if _, _, err := st.Append("objective.updated", map[string]any{"objective": objective}, "brain-api", nil); err != nil {
		return nil, err
	}
	snap, err := r.Snapshot(caseID)
	if err != nil {
		return nil, err
	}
	snap["layout"] = LayoutStatus(directory)
	snap["path"] = directory
	return snap, nil
}

func stringSliceToAny(in []string) []any {
	out := make([]any, len(in))
	for i, v := range in {
		out[i] = v
	}
	return out
}

func (r *Repository) ListCases() []map[string]any {
	entries, err := os.ReadDir(r.CasesRoot)
	if err != nil {
		return []map[string]any{}
	}
	names := make([]string, 0, len(entries))
	for _, e := range entries {
		if !e.IsDir() {
			continue
		}
		events := filepath.Join(r.CasesRoot, e.Name(), "workflow.events.jsonl")
		if _, err := os.Stat(events); err != nil {
			continue
		}
		names = append(names, e.Name())
	}
	sort.Strings(names)
	cases := make([]map[string]any, 0, len(names))
	for _, name := range names {
		snap, err := r.Snapshot(name)
		if err != nil {
			continue
		}
		cases = append(cases, snap)
	}
	return cases
}

func (r *Repository) CaseDirectory(caseID string) (string, error) {
	return CasePath(r.CasesRoot, caseID)
}

func (r *Repository) Snapshot(caseID string) (map[string]any, error) {
	directory, err := CasePath(r.CasesRoot, caseID)
	if err != nil {
		return nil, err
	}
	st := store.New(directory)
	state, err := st.Load()
	if err != nil {
		return nil, err
	}
	events, err := store.ValidateEvents(st.EventsFile())
	if err != nil {
		return nil, err
	}
	return map[string]any{
		"case_id":     asString(state["slug"]),
		"workflow_id": state["workflow_id"],
		"state":       state,
		"revision":    len(events),
	}, nil
}

func (r *Repository) EventsAfter(caseID string, revision int) ([]map[string]any, error) {
	directory, err := CasePath(r.CasesRoot, caseID)
	if err != nil {
		return nil, err
	}
	events, err := store.ValidateEvents(filepath.Join(directory, "workflow.events.jsonl"))
	if err != nil {
		return nil, err
	}
	out := make([]map[string]any, 0)
	for _, event := range events {
		if storeRevision(event) > revision {
			out = append(out, map[string]any(event))
		}
	}
	return out, nil
}

func storeRevision(event store.Event) int {
	switch v := event["revision"].(type) {
	case int:
		return v
	case float64:
		return int(v)
	case json.Number:
		i, _ := v.Int64()
		return int(i)
	default:
		return 0
	}
}

func (r *Repository) Append(caseID, eventType string, payload map[string]any, actor string, expectedRevision *int) (map[string]any, error) {
	if actor == "" {
		actor = "brain-api"
	}
	directory, err := CasePath(r.CasesRoot, caseID)
	if err != nil {
		return nil, err
	}
	event, _, err := store.New(directory).Append(eventType, payload, actor, expectedRevision)
	if err != nil {
		return nil, err
	}
	return map[string]any(event), nil
}

func (r *Repository) KnowledgeGraph(caseID string) (map[string]any, error) {
	snapshot, err := r.Snapshot(caseID)
	if err != nil {
		return nil, err
	}
	state := asMap(snapshot["state"])
	nodes := []GraphNode{{
		ID:    fmt.Sprintf("case:%s", caseID),
		Label: caseID,
		Kind:  "case",
		Data:  map[string]any{"target": asMap(state["scope"])["targets"]},
	}}
	edges := []GraphEdge{}
	groups := []struct {
		key, kind string
	}{
		{"assets", "asset"},
		{"signals", "signal"},
		{"hypotheses", "hypothesis"},
		{"evidence", "evidence"},
		{"findings", "finding"},
		{"blockers", "blocker"},
	}
	for _, g := range groups {
		items, _ := state[g.key].([]any)
		for index, item := range items {
			itemData := map[string]any{"value": fmt.Sprint(item)}
			if m, ok := item.(map[string]any); ok {
				itemData = m
			}
			itemID := fmt.Sprintf("%s:%d", g.kind, index)
			if id := asString(itemData["id"]); id != "" {
				itemID = id
			}
			nodeID := fmt.Sprintf("%s:%s", g.kind, itemID)
			label := firstNonEmpty(asString(itemData["title"]), asString(itemData["claim"]), asString(itemData["value"]), itemID)
			var status *string
			if s := asString(itemData["status"]); s != "" {
				status = &s
			}
			nodes = append(nodes, GraphNode{
				ID:     nodeID,
				Label:  label,
				Kind:   g.kind,
				Status: status,
				Data:   itemData,
			})
			edges = append(edges, GraphEdge{
				ID:         fmt.Sprintf("case-%s", nodeID),
				Source:     fmt.Sprintf("case:%s", caseID),
				Target:     nodeID,
				Label:      fmt.Sprintf("has %s", g.kind),
				Provenance: "case_evidence",
			})
		}
	}
	nodeMaps := make([]map[string]any, 0, len(nodes))
	for _, n := range nodes {
		nodeMaps = append(nodeMaps, map[string]any{
			"id": n.ID, "label": n.Label, "kind": n.Kind, "status": n.Status, "data": n.Data,
		})
	}
	edgeMaps := make([]map[string]any, 0, len(edges))
	for _, e := range edges {
		edgeMaps = append(edgeMaps, map[string]any{
			"id": e.ID, "source": e.Source, "target": e.Target, "label": e.Label,
			"confidence": e.Confidence, "provenance": e.Provenance,
		})
	}
	return map[string]any{
		"case_id": caseID,
		"nodes":   nodeMaps,
		"edges":   edgeMaps,
	}, nil
}

func asMap(v any) map[string]any {
	if m, ok := v.(map[string]any); ok {
		return m
	}
	return map[string]any{}
}

func asString(v any) string {
	if v == nil {
		return ""
	}
	switch s := v.(type) {
	case string:
		return s
	default:
		return fmt.Sprint(v)
	}
}

func firstNonEmpty(vals ...string) string {
	for _, v := range vals {
		if v != "" {
			return v
		}
	}
	return ""
}

func asSlice(v any) []any {
	if s, ok := v.([]any); ok {
		return s
	}
	return nil
}

