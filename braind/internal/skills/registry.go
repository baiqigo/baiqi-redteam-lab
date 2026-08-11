// Package skills loads SkillManifest digests and routes capabilities.
// It does not execute skill procedures — workers own execution.
package skills

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"

	"opentgtylab/braind/internal/contracts"
)

const APIVersion = "open-tgtylab.dev/v1"

// Manifest is one skill definition with a content digest.
type Manifest struct {
	Path   string
	Data   map[string]any
	Digest string
}

func (m Manifest) SkillID() string {
	meta, _ := m.Data["metadata"].(map[string]any)
	if meta == nil {
		return ""
	}
	return asString(meta["id"])
}

func (m Manifest) Version() string {
	meta, _ := m.Data["metadata"].(map[string]any)
	if meta == nil {
		return ""
	}
	return asString(meta["version"])
}

func (m Manifest) Capabilities() []string {
	raw, _ := m.Data["capabilities"].([]any)
	out := make([]string, 0, len(raw))
	for _, item := range raw {
		if obj, ok := item.(map[string]any); ok {
			if id := asString(obj["id"]); id != "" {
				out = append(out, id)
			}
		}
	}
	return out
}

func (m Manifest) SupportsCLI(cli string) bool {
	raw, _ := m.Data["compatibleWorkers"].([]any)
	for _, item := range raw {
		if obj, ok := item.(map[string]any); ok && asString(obj["cli"]) == cli {
			return true
		}
	}
	return false
}

func (m Manifest) BlockingPreconditions(context map[string]any) []string {
	raw, _ := m.Data["preconditions"].([]any)
	var blocked []string
	for _, item := range raw {
		obj, ok := item.(map[string]any)
		if !ok {
			continue
		}
		if asString(obj["severity"]) != "block" {
			continue
		}
		if !conditionMatches(obj, context) {
			blocked = append(blocked, asString(obj["id"]))
		}
	}
	return blocked
}

// Registry indexes skills by id and exclusive capability ownership.
type Registry struct {
	manifests    map[string]Manifest
	capabilities map[string]string // capability -> skill_id
}

// Load walks root for **/manifest.yaml (JSON content, same as Python).
func Load(root string) (*Registry, error) {
	var manifests []Manifest
	err := filepath.WalkDir(root, func(path string, d os.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if d.IsDir() {
			return nil
		}
		if d.Name() != "manifest.yaml" && d.Name() != "manifest.json" {
			return nil
		}
		raw, err := os.ReadFile(path)
		if err != nil {
			return err
		}
		var data map[string]any
		if err := json.Unmarshal(raw, &data); err != nil {
			return fmt.Errorf("skill manifest is not JSON (%s): %w", path, err)
		}
		if err := validateShape(data, path); err != nil {
			return err
		}
		digest := contracts.SHA256Value(data)
		manifests = append(manifests, Manifest{Path: path, Data: data, Digest: digest})
		return nil
	})
	if err != nil {
		return nil, err
	}
	sort.Slice(manifests, func(i, j int) bool { return manifests[i].Path < manifests[j].Path })
	return New(manifests)
}

// New builds a registry from preloaded manifests.
func New(manifests []Manifest) (*Registry, error) {
	reg := &Registry{
		manifests:    map[string]Manifest{},
		capabilities: map[string]string{},
	}
	for _, m := range manifests {
		id := m.SkillID()
		if id == "" {
			return nil, fmt.Errorf("manifest missing metadata.id: %s", m.Path)
		}
		if _, exists := reg.manifests[id]; exists {
			return nil, fmt.Errorf("duplicate skill ID: %s", id)
		}
		reg.manifests[id] = m
		for _, cap := range m.Capabilities() {
			if owner, ok := reg.capabilities[cap]; ok {
				return nil, fmt.Errorf("capability %s owned by multiple skills: %s and %s", cap, owner, id)
			}
			reg.capabilities[cap] = id
		}
	}
	return reg, nil
}

// Get returns a manifest by skill id.
func (r *Registry) Get(skillID string) (Manifest, error) {
	m, ok := r.manifests[skillID]
	if !ok {
		return Manifest{}, fmt.Errorf("unknown skill: %s", skillID)
	}
	return m, nil
}

// Route resolves capability + cli + context to a skill (Python SkillRegistry.route).
func (r *Registry) Route(capability, cli string, context map[string]any) (Manifest, error) {
	if r == nil {
		return Manifest{}, fmt.Errorf("skills registry is nil")
	}
	skillID, ok := r.capabilities[capability]
	if !ok {
		return Manifest{}, fmt.Errorf("no skill owns capability: %s", capability)
	}
	m, err := r.Get(skillID)
	if err != nil {
		return Manifest{}, err
	}
	if !m.SupportsCLI(cli) {
		return Manifest{}, fmt.Errorf("skill %s does not support %s", skillID, cli)
	}
	if blockers := m.BlockingPreconditions(context); len(blockers) > 0 {
		return Manifest{}, fmt.Errorf("skill preconditions blocked: %s", strings.Join(blockers, ", "))
	}
	return m, nil
}

// CapabilityOwner returns the skill id for a capability, if any.
func (r *Registry) CapabilityOwner(capability string) string {
	if r == nil {
		return ""
	}
	return r.capabilities[capability]
}

// Index returns sorted skill summaries.
func (r *Registry) Index() []map[string]any {
	ids := make([]string, 0, len(r.manifests))
	for id := range r.manifests {
		ids = append(ids, id)
	}
	sort.Strings(ids)
	out := make([]map[string]any, 0, len(ids))
	for _, id := range ids {
		m := r.manifests[id]
		caps := m.Capabilities()
		capAny := make([]any, len(caps))
		for i, c := range caps {
			capAny[i] = c
		}
		out = append(out, map[string]any{
			"skill_id":     m.SkillID(),
			"version":      m.Version(),
			"digest":       m.Digest,
			"capabilities": capAny,
		})
	}
	return out
}

// FixtureWebRecon builds an in-memory web.recon skill for unit tests.
func FixtureWebRecon() *Registry {
	data := map[string]any{
		"apiVersion": APIVersion,
		"kind":       "SkillManifest",
		"metadata": map[string]any{
			"id": "web.recon", "version": "1.0.0", "title": "Web Recon",
			"description": "test", "owners": []any{"test"}, "tags": []any{"recon"}, "license": "project", "sourceRefs": []any{},
		},
		"capabilities": []any{
			map[string]any{"id": "web.recon.surface", "lane": "web", "phase": "map", "priority": 100, "synonyms": []any{}, "requires": []any{}, "excludes": []any{}},
		},
		"inputs":         map[string]any{"schemaRef": "schemas/worker-task-v1.schema.json", "required": []any{"target"}, "optional": []any{}, "sensitive": []any{}},
		"preconditions":  []any{map[string]any{"id": "target-in-scope", "field": "scope.target_allowed", "operator": "equals", "value": true, "severity": "block", "evidenceRequired": false}},
		"allowedTools":   []any{map[string]any{"id": "http.observe", "mode": "network", "bindings": map[string]any{"generic": "http-probe"}, "maxCalls": 50}},
		"procedure":      []any{map[string]any{"stepId": "emit", "action": "emit", "completion": "done", "toolRefs": []any{}, "timeoutSeconds": 30, "retryLimit": 0}},
		"outputs":        map[string]any{"schemaRef": "schemas/worker-result-v1.schema.json", "statuses": []any{"ok"}, "artifactTypes": []any{}},
		"evidence":       map[string]any{"required": []any{}, "redaction": "none", "sha256": true},
		"stopConditions": []any{map[string]any{"id": "done", "field": "result.ok", "operator": "equals", "value": true, "status": "DONE"}},
		"graph":          map[string]any{"consumes": []any{}, "produces": []any{}, "relations": []any{}},
		"compatibleWorkers": []any{
			map[string]any{"cli": "generic", "adapterVersion": "1", "entrypoint": "web-recon", "promptRef": "procedure.md"},
		},
	}
	reg, err := New([]Manifest{{Path: "fixture", Data: data, Digest: contracts.SHA256Value(data)}})
	if err != nil {
		panic(err)
	}
	return reg
}

func validateShape(data map[string]any, path string) error {
	required := []string{
		"apiVersion", "kind", "metadata", "capabilities", "inputs", "preconditions",
		"allowedTools", "procedure", "outputs", "evidence", "stopConditions", "graph", "compatibleWorkers",
	}
	if len(data) != len(required) {
		// allow extra? Python requires exact set.
		for _, key := range required {
			if _, ok := data[key]; !ok {
				return fmt.Errorf("manifest fields are invalid: %s missing %s", path, key)
			}
		}
	}
	for _, key := range required {
		if _, ok := data[key]; !ok {
			return fmt.Errorf("manifest fields are invalid: %s", path)
		}
	}
	if asString(data["apiVersion"]) != APIVersion || asString(data["kind"]) != "SkillManifest" {
		return fmt.Errorf("manifest version or kind is invalid: %s", path)
	}
	meta, _ := data["metadata"].(map[string]any)
	if meta == nil || asString(meta["id"]) == "" || asString(meta["version"]) == "" {
		return fmt.Errorf("manifest metadata is incomplete: %s", path)
	}
	caps, _ := data["capabilities"].([]any)
	proc, _ := data["procedure"].([]any)
	workers, _ := data["compatibleWorkers"].([]any)
	if len(caps) == 0 || len(proc) == 0 || len(workers) == 0 {
		return fmt.Errorf("manifest has no executable route: %s", path)
	}
	return nil
}

func conditionMatches(condition map[string]any, context map[string]any) bool {
	actual := getPath(context, asString(condition["field"]))
	expected := condition["value"]
	switch asString(condition["operator"]) {
	case "exists":
		exists := actual != nil
		want, _ := expected.(bool)
		return exists == want
	case "equals":
		return fmt.Sprint(actual) == fmt.Sprint(expected) || actual == expected
	case "contains":
		switch v := actual.(type) {
		case string:
			return strings.Contains(v, fmt.Sprint(expected))
		case []any:
			for _, item := range v {
				if item == expected || fmt.Sprint(item) == fmt.Sprint(expected) {
					return true
				}
			}
		}
		return false
	case "in":
		switch v := expected.(type) {
		case []any:
			for _, item := range v {
				if item == actual || fmt.Sprint(item) == fmt.Sprint(actual) {
					return true
				}
			}
		}
		return false
	default:
		return false
	}
}

func getPath(value map[string]any, path string) any {
	if path == "" || value == nil {
		return nil
	}
	var current any = value
	for _, part := range strings.Split(path, ".") {
		m, ok := current.(map[string]any)
		if !ok {
			return nil
		}
		current, ok = m[part]
		if !ok {
			return nil
		}
	}
	return current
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
