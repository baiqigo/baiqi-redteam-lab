package store

import (
	"bytes"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"time"
)

// Event is one hash-chained workflow event.
type Event map[string]any

// Store is the Go port of scripts.misc.workflow_state.WorkflowStore.
type Store struct {
	CaseDir    string
	StatePath  string
	EventsPath string
	LockPath   string
}

func New(caseDir string) *Store {
	abs, err := filepath.Abs(caseDir)
	if err != nil {
		abs = caseDir
	}
	return &Store{
		CaseDir:    abs,
		StatePath:  filepath.Join(abs, "workflow.json"),
		EventsPath: filepath.Join(abs, "workflow.events.jsonl"),
		LockPath:   filepath.Join(abs, ".workflow.lock"),
	}
}

func now() string {
	return time.Now().UTC().Format(time.RFC3339Nano)
}

func deepCopyMap(in map[string]any) map[string]any {
	if in == nil {
		return map[string]any{}
	}
	raw, err := json.Marshal(in)
	if err != nil {
		out := make(map[string]any, len(in))
		for k, v := range in {
			out[k] = v
		}
		return out
	}
	var out map[string]any
	_ = json.Unmarshal(raw, &out)
	if out == nil {
		return map[string]any{}
	}
	return out
}

func deepCopyAny(in any) any {
	raw, err := json.Marshal(in)
	if err != nil {
		return in
	}
	var out any
	dec := json.NewDecoder(bytes.NewReader(raw))
	dec.UseNumber()
	_ = dec.Decode(&out)
	return out
}

// ValidateEvents validates the hash chain and returns events in order.
func ValidateEvents(eventsPath string) ([]Event, error) {
	data, err := os.ReadFile(eventsPath)
	if err != nil {
		if os.IsNotExist(err) {
			return nil, fmt.Errorf("workflow events not found: %s", eventsPath)
		}
		return nil, err
	}
	lines := strings.Split(string(data), "\n")
	events := make([]Event, 0, len(lines))
	previousHash := ""
	expectedRevision := 1
	var workflowID string
	for _, line := range lines {
		line = strings.TrimSpace(line)
		if line == "" {
			continue
		}
		var event Event
		dec := json.NewDecoder(strings.NewReader(line))
		dec.UseNumber()
		if err := dec.Decode(&event); err != nil {
			return nil, err
		}
		suppliedHash, _ := event["event_hash"].(string)
		unsigned := make(map[string]any, len(event))
		for k, v := range event {
			if k == "event_hash" {
				continue
			}
			unsigned[k] = v
		}
		canonical, err := CanonicalJSON(unsigned)
		if err != nil {
			return nil, err
		}
		sum := sha256.Sum256(canonical)
		calculated := hex.EncodeToString(sum[:])
		if suppliedHash != calculated {
			return nil, fmt.Errorf("event hash mismatch")
		}
		rev := asInt(event["revision"])
		prev, _ := event["previous_event_hash"].(string)
		if rev != expectedRevision || prev != previousHash {
			return nil, fmt.Errorf("event chain mismatch")
		}
		wid, _ := event["workflow_id"].(string)
		if workflowID == "" {
			workflowID = wid
		} else if wid != workflowID {
			return nil, fmt.Errorf("event workflow mismatch")
		}
		previousHash = suppliedHash
		expectedRevision++
		events = append(events, event)
	}
	return events, nil
}

func asInt(v any) int {
	switch n := v.(type) {
	case int:
		return n
	case int64:
		return int(n)
	case float64:
		return int(n)
	case json.Number:
		i, _ := n.Int64()
		return int(i)
	default:
		return 0
	}
}

func asString(v any) string {
	if v == nil {
		return ""
	}
	switch s := v.(type) {
	case string:
		return s
	case json.Number:
		return s.String()
	default:
		return fmt.Sprint(v)
	}
}

func asMap(v any) map[string]any {
	if m, ok := v.(map[string]any); ok {
		return m
	}
	return map[string]any{}
}

func asSlice(v any) []any {
	if s, ok := v.([]any); ok {
		return s
	}
	return nil
}

func asBool(v any) bool {
	b, _ := v.(bool)
	return b
}

func (s *Store) lock() *FileLock {
	return NewFileLock(s.LockPath, 10*time.Second)
}

func (s *Store) writeStateLocked(state map[string]any) error {
	if err := os.MkdirAll(s.CaseDir, 0o755); err != nil {
		return err
	}
	raw, err := json.MarshalIndent(state, "", "  ")
	if err != nil {
		return err
	}
	raw = append(raw, '\n')
	tmp := filepath.Join(s.CaseDir, fmt.Sprintf(".workflow.json.%d.tmp", os.Getpid()))
	if err := os.WriteFile(tmp, raw, 0o644); err != nil {
		return err
	}
	return os.Rename(tmp, s.StatePath)
}

func (s *Store) eventLocked(state map[string]any, eventType string, payload map[string]any, actor string, expectedRevision *int) (Event, error) {
	var existing []Event
	if _, err := os.Stat(s.EventsPath); err == nil {
		var err2 error
		existing, err2 = ValidateEvents(s.EventsPath)
		if err2 != nil {
			return nil, err2
		}
	} else if !os.IsNotExist(err) {
		return nil, err
	}
	if expectedRevision != nil && *expectedRevision != len(existing) {
		return nil, fmt.Errorf("revision conflict: expected %d, current %d", *expectedRevision, len(existing))
	}
	revision := len(existing) + 1
	previousHash := ""
	if len(existing) > 0 {
		previousHash, _ = existing[len(existing)-1]["event_hash"].(string)
	}
	event := Event{
		"event_id":            fmt.Sprintf("evt-%s", randomHex(16)),
		"schema_version":      "1.0",
		"workflow_id":         asString(state["workflow_id"]),
		"type":                eventType,
		"timestamp":           now(),
		"actor":               actor,
		"revision":            revision,
		"previous_event_hash": previousHash,
		"payload":             payload,
	}
	canonical, err := CanonicalJSON(event)
	if err != nil {
		return nil, err
	}
	sum := sha256.Sum256(canonical)
	event["event_hash"] = hex.EncodeToString(sum[:])
	if err := os.MkdirAll(s.CaseDir, 0o755); err != nil {
		return nil, err
	}
	line, err := json.Marshal(event)
	if err != nil {
		return nil, err
	}
	f, err := os.OpenFile(s.EventsPath, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o644)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	if _, err := f.Write(append(line, '\n')); err != nil {
		return nil, err
	}
	if err := f.Sync(); err != nil {
		return nil, err
	}
	return event, nil
}

func randomHex(n int) string {
	b := make([]byte, n)
	if _, err := rand.Read(b); err != nil {
		ts := time.Now().UnixNano()
		for i := range b {
			b[i] = byte(ts >> (8 * (i % 8)))
		}
	}
	return hex.EncodeToString(b)
}

func migrateV1State(old map[string]any) map[string]any {
	slug := asString(old["slug"])
	if slug == "" {
		if caseMap := asMap(old["case"]); caseMap != nil {
			slug = asString(caseMap["slug"])
		}
	}
	if slug == "" {
		slug = "case"
	}
	findings := []any{}
	for index, item := range asSlice(old["findings"]) {
		var finding map[string]any
		if m, ok := item.(map[string]any); ok {
			finding = deepCopyMap(m)
		} else {
			finding = map[string]any{"title": fmt.Sprint(item)}
		}
		if _, ok := finding["id"]; !ok {
			finding["id"] = fmt.Sprintf("finding-%04d", index+1)
		}
		if _, ok := finding["status"]; !ok {
			finding["status"] = "lead"
		}
		findings = append(findings, finding)
	}
	phase := asString(old["phase"])
	if phase == "" || !validPhase(phase) {
		phase = "intake"
	}
	lane := asString(old["lane"])
	if lane == "" || !validLane(lane) {
		lane = "mixed"
	}
	targets := []any{}
	if t := asString(old["target"]); t != "" {
		targets = append(targets, t)
	}
	workflowID := asString(old["workflow_id"])
	if workflowID == "" {
		workflowID = fmt.Sprintf("wf-%s", slug)
	}
	return map[string]any{
		"schema_version": "2.0",
		"workflow_id":    workflowID,
		"slug":           slug,
		"case":           map[string]any{"slug": slug},
		"objective": map[string]any{
			"text":               asString(old["objective"]),
			"success_conditions": []any{},
			"proof_types":        []any{},
		},
		"scope": map[string]any{
			"targets":         targets,
			"allowed_actions": []any{},
			"constraints":     []any{},
		},
		"policy":       map[string]any{"mode": "guided", "max_escalation": 2},
		"phase":        phase,
		"lane":         lane,
		"lane_history": []any{},
		"assets":       []any{},
		"artifacts":    []any{},
		"signals":      []any{},
		"hypotheses":   []any{},
		"decisions":    []any{},
		"tool_runs":    []any{},
		"evidence":     []any{},
		"findings":     findings,
		"dead_ends":    []any{},
		"blockers":     asSliceOrEmpty(old["blockers"]),
		"budgets":      map[string]any{},
		"checkpoints":  []any{},
		"metrics":      map[string]any{},
		"next_steps":   asSliceOrEmpty(old["next_steps"]),
	}
}

func asSliceOrEmpty(v any) []any {
	if s := asSlice(v); s != nil {
		return s
	}
	return []any{}
}

func validPhase(p string) bool {
	for _, x := range []string{"intake", "triage", "map", "hypothesis", "deep-analysis", "validation", "evidence", "report", "final"} {
		if x == p {
			return true
		}
	}
	return false
}

func validLane(l string) bool {
	for _, x := range []string{"web", "api", "source", "javascript", "pe", "apk", "firmware", "script", "document", "protocol", "capture", "pwn", "crypto", "mixed"} {
		if x == l {
			return true
		}
	}
	return false
}

func (s *Store) materializeLocked() (map[string]any, error) {
	events, err := ValidateEvents(s.EventsPath)
	if err != nil {
		return nil, err
	}
	state, err := MaterializeEvents(events)
	if err != nil {
		return nil, err
	}
	if err := s.writeStateLocked(state); err != nil {
		return nil, err
	}
	return state, nil
}

func (s *Store) loadLocked() (map[string]any, error) {
	events, err := ValidateEvents(s.EventsPath)
	if err != nil {
		return nil, err
	}
	state, err := MaterializeEvents(events)
	if err != nil {
		return nil, err
	}
	if raw, err := os.ReadFile(s.StatePath); err == nil {
		var cached map[string]any
		if json.Unmarshal(raw, &cached) == nil {
			c1, _ := CanonicalJSON(cached)
			c2, _ := CanonicalJSON(state)
			if bytes.Equal(c1, c2) {
				return state, nil
			}
		}
	}
	if err := s.writeStateLocked(state); err != nil {
		return nil, err
	}
	return state, nil
}

// Create initializes a new workflow for the case directory.
func (s *Store) Create(slug, objective string, targets []string, lane, mode string) (map[string]any, error) {
	var out map[string]any
	err := s.lock().With(func() error {
		if _, err := os.Stat(s.EventsPath); err == nil {
			return fmt.Errorf("workflow already exists")
		} else if !os.IsNotExist(err) {
			return err
		}
		if lane == "" {
			lane = "mixed"
		}
		if mode == "" {
			mode = "guided"
		}
		old := map[string]any{
			"slug":      slug,
			"objective": objective,
			"lane":      lane,
		}
		if len(targets) > 0 {
			old["target"] = targets[0]
		}
		state := migrateV1State(old)
		targetList := make([]any, 0, len(targets))
		for _, t := range targets {
			targetList = append(targetList, t)
		}
		scope := asMap(state["scope"])
		scope["targets"] = targetList
		state["scope"] = scope
		policy := asMap(state["policy"])
		policy["mode"] = mode
		state["policy"] = policy
		if _, err := s.eventLocked(state, "workflow.created", map[string]any{"state": deepCopyMap(state)}, "system", nil); err != nil {
			return err
		}
		materialized, err := s.materializeLocked()
		if err != nil {
			return err
		}
		out = materialized
		return nil
	})
	return out, err
}

// Load materializes current workflow state from the event log.
func (s *Store) Load() (map[string]any, error) {
	var out map[string]any
	err := s.lock().With(func() error {
		state, err := s.loadLocked()
		if err != nil {
			return err
		}
		out = state
		return nil
	})
	return out, err
}

// Append appends an event and re-materializes state.
func (s *Store) Append(eventType string, payload map[string]any, actor string, expectedRevision *int) (Event, map[string]any, error) {
	if actor == "" {
		actor = "system"
	}
	var event Event
	var state map[string]any
	err := s.lock().With(func() error {
		current, err := s.loadLocked()
		if err != nil {
			return err
		}
		wrappers := map[string]string{
			"hypothesis.added":   "hypothesis",
			"evidence.registered": "evidence",
			"finding.promoted":   "finding",
			"decision.recorded":  "decision",
			"dead_end.recorded":  "dead_end",
		}
		eventPayload := payload
		if key, ok := wrappers[eventType]; ok {
			eventPayload = map[string]any{key: payload}
		}
		ev, err := s.eventLocked(current, eventType, eventPayload, actor, expectedRevision)
		if err != nil {
			return err
		}
		materialized, err := s.materializeLocked()
		if err != nil {
			return err
		}
		event = ev
		state = materialized
		return nil
	})
	return event, state, err
}

// EventsPath returns the events jsonl path.
func (s *Store) EventsFile() string { return s.EventsPath }
