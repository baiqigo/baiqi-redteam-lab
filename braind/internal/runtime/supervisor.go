package runtime

import (
	"context"
	"fmt"
	"sync"
	"time"

	"opentgtylab/braind/internal/cases"
	"opentgtylab/braind/internal/supervisor"
)

// Status provenance labels matching Python.
const (
	ProvenanceNative   = "native_runtime"
	ProvenanceExternal = "external_unavailable"
	ProvenanceStale    = "stale"
)

// Run statuses.
const (
	StatusQueued      = "queued"
	StatusRunning     = "running"
	StatusSucceeded   = "succeeded"
	StatusFailed      = "failed"
	StatusCancelled   = "cancelled"
	StatusUnavailable = "unavailable"
)

// RunRecord is a dashboard run.
type RunRecord struct {
	RunID       string         `json:"run_id"`
	CaseID      string         `json:"case_id"`
	Adapter     string         `json:"adapter"`
	Status      string         `json:"status"`
	Provenance  string         `json:"provenance"`
	CreatedAt   string         `json:"created_at"`
	StartedAt   *string        `json:"started_at"`
	EndedAt     *string        `json:"ended_at"`
	HeartbeatAt *string        `json:"heartbeat_at"`
	PID         *int           `json:"pid"`
	ReturnCode  *int           `json:"return_code"`
	Message     string         `json:"message"`
	WorkerID    string         `json:"worker_id"`
	Metadata    map[string]any `json:"metadata"`
}

// ToMap for JSON responses/events.
func (r RunRecord) ToMap() map[string]any {
	return map[string]any{
		"run_id":       r.RunID,
		"case_id":      r.CaseID,
		"adapter":      r.Adapter,
		"status":       r.Status,
		"provenance":   r.Provenance,
		"created_at":   r.CreatedAt,
		"started_at":   r.StartedAt,
		"ended_at":     r.EndedAt,
		"heartbeat_at": r.HeartbeatAt,
		"pid":          r.PID,
		"return_code":  r.ReturnCode,
		"message":      r.Message,
		"worker_id":    r.WorkerID,
		"metadata":     r.Metadata,
	}
}

// Capability describes an available adapter.
type Capability struct {
	ID         string `json:"id"`
	Label      string `json:"label"`
	Status     string `json:"status"`
	Detail     string `json:"detail"`
	Provenance string `json:"provenance"`
}

// Supervisor owns run lifecycle for the Go control plane.
type Supervisor struct {
	repo  *cases.Repository
	mu    sync.Mutex
	runs  map[string]*RunRecord
	cancels map[string]context.CancelFunc
}

// NewSupervisor constructs a runtime supervisor and recovers stale runs.
func NewSupervisor(repo *cases.Repository) *Supervisor {
	s := &Supervisor{
		repo:    repo,
		runs:    map[string]*RunRecord{},
		cancels: map[string]context.CancelFunc{},
	}
	s.recover()
	return s
}

func (s *Supervisor) recover() {
	for _, snap := range s.repo.ListCases() {
		caseID, _ := snap["case_id"].(string)
		if caseID == "" {
			continue
		}
		events, err := s.repo.EventsAfter(caseID, 0)
		if err != nil {
			continue
		}
		for _, event := range events {
			typ, _ := event["type"].(string)
			if len(typ) < 10 || typ[:10] != "brain.run." {
				continue
			}
			payload, _ := event["payload"].(map[string]any)
			runRaw, _ := payload["run"].(map[string]any)
			if runRaw == nil {
				continue
			}
			run := runFromMap(runRaw)
			if run.Status == StatusQueued || run.Status == StatusRunning {
				run.Status = StatusUnavailable
				run.Provenance = ProvenanceStale
				run.Message = "Recovered after backend restart; execution is no longer attached"
			}
			s.runs[run.RunID] = run
		}
	}
}

func runFromMap(m map[string]any) *RunRecord {
	meta, _ := m["metadata"].(map[string]any)
	if meta == nil {
		meta = map[string]any{}
	}
	run := &RunRecord{
		RunID:      asString(m["run_id"]),
		CaseID:     asString(m["case_id"]),
		Adapter:    asString(m["adapter"]),
		Status:     asString(m["status"]),
		Provenance: asString(m["provenance"]),
		CreatedAt:  asString(m["created_at"]),
		Message:    asString(m["message"]),
		WorkerID:   asString(m["worker_id"]),
		Metadata:   meta,
	}
	if v := asStringPtr(m["started_at"]); v != nil {
		run.StartedAt = v
	}
	if v := asStringPtr(m["ended_at"]); v != nil {
		run.EndedAt = v
	}
	if v := asStringPtr(m["heartbeat_at"]); v != nil {
		run.HeartbeatAt = v
	}
	return run
}

// Capabilities is implemented in capabilities.go


// FindByIdempotency returns an existing run for the key.
func (s *Supervisor) FindByIdempotency(caseID, key string) *RunRecord {
	s.mu.Lock()
	defer s.mu.Unlock()
	for _, run := range s.runs {
		if run.CaseID == caseID {
			if v, ok := run.Metadata["idempotency_key"].(string); ok && v == key {
				cp := *run
				return &cp
			}
		}
	}
	return nil
}

// ListRuns returns runs for a case.
func (s *Supervisor) ListRuns(caseID string) []map[string]any {
	s.mu.Lock()
	defer s.mu.Unlock()
	out := []map[string]any{}
	for _, run := range s.runs {
		if run.CaseID == caseID {
			out = append(out, run.ToMap())
		}
	}
	return out
}

// Start begins a run for the given adapter.
func (s *Supervisor) Start(ctx context.Context, caseID, adapter, idempotencyKey string) (*RunRecord, error) {
	if existing := s.FindByIdempotency(caseID, idempotencyKey); existing != nil {
		return existing, nil
	}
	s.mu.Lock()
	for _, run := range s.runs {
		if run.CaseID == caseID && run.Status == StatusRunning {
			cp := *run
			s.mu.Unlock()
			return &cp, nil
		}
	}
	s.mu.Unlock()

	switch adapter {
	case "orchestrator":
		return s.startOrchestrator(caseID, idempotencyKey)
	case "synthetic":
		return s.startSynthetic(caseID, idempotencyKey)
	default:
		run := s.newRun(caseID, adapter, StatusUnavailable, ProvenanceExternal, fmt.Sprintf("%s adapter is not configured", adapter))
		if idempotencyKey != "" {
			run.Metadata["idempotency_key"] = idempotencyKey
		}
		s.persist(run, "brain.run.deferred")
		return run, nil
	}
}

func (s *Supervisor) startSynthetic(caseID, idempotencyKey string) (*RunRecord, error) {
	run := s.newRun(caseID, "synthetic", StatusQueued, ProvenanceNative, "Starting supervised synthetic worker")
	if idempotencyKey != "" {
		run.Metadata["idempotency_key"] = idempotencyKey
	}
	s.persist(run, "brain.run.queued")
	now := utcNow()
	run.Status = StatusRunning
	run.StartedAt = &now
	run.HeartbeatAt = &now
	run.Message = "Synthetic worker is running"
	s.persist(run, "brain.run.started")

	go func() {
		_, _ = s.repo.Append(caseID, "brain.log.appended", map[string]any{
			"run_id": run.RunID, "channel": "stdout", "message": "synthetic: start", "provenance": ProvenanceNative,
		}, "brain-supervisor", nil)
		time.Sleep(50 * time.Millisecond)
		_, _ = s.repo.Append(caseID, "brain.log.appended", map[string]any{
			"run_id": run.RunID, "channel": "stdout", "message": "synthetic: done", "provenance": ProvenanceNative,
		}, "brain-supervisor", nil)
		end := utcNow()
		s.mu.Lock()
		if run.Status == StatusCancelled {
			s.mu.Unlock()
			return
		}
		run.Status = StatusSucceeded
		run.EndedAt = &end
		run.HeartbeatAt = &end
		run.Message = "Worker completed"
		code := 0
		run.ReturnCode = &code
		s.mu.Unlock()
		s.persist(run, "brain.run.finished")
	}()
	cp := *run
	return &cp, nil
}

func (s *Supervisor) startOrchestrator(caseID, idempotencyKey string) (*RunRecord, error) {
	run := s.newRun(caseID, "orchestrator", StatusQueued, ProvenanceNative, "Starting professional Brain workflow")
	if idempotencyKey != "" {
		run.Metadata["idempotency_key"] = idempotencyKey
	}
	s.persist(run, "brain.run.queued")
	now := utcNow()
	run.Status = StatusRunning
	run.StartedAt = &now
	run.HeartbeatAt = &now
	run.Message = "Map-first Brain control plane is running"
	s.persist(run, "brain.run.started")

	ctx, cancel := context.WithCancel(context.Background())
	s.mu.Lock()
	s.cancels[run.RunID] = cancel
	s.mu.Unlock()

	go func() {
		defer func() {
			s.mu.Lock()
			delete(s.cancels, run.RunID)
			s.mu.Unlock()
		}()
		result, err := supervisor.RunLocalMapFirst(s.repo, caseID)
		end := utcNow()
		s.mu.Lock()
		if run.Status == StatusCancelled || ctx.Err() != nil {
			s.mu.Unlock()
			return
		}
		if err != nil {
			run.Status = StatusFailed
			run.Message = fmt.Sprintf("Orchestrator failed: %v", err)
		} else {
			run.Metadata["decision"] = result.DecisionStatus
			run.Metadata["rounds"] = result.Rounds
			run.Metadata["terminal_reason"] = result.DecisionReason
			if result.State != nil {
				run.Metadata["retrieval"] = result.State["retrieval"]
				if bb, ok := result.State["blackboard"].(map[string]any); ok {
					run.Metadata["completed_capabilities"] = bb["completed_capabilities"]
				}
				run.Metadata["map_revision"] = result.State["map_revision"]
				run.Metadata["scope_revision"] = result.State["scope_revision"]
				run.Metadata["merge_count"] = len(asSlice(result.State["merge_decisions"]))
			}
			if result.DecisionStatus == "DONE" || result.DecisionStatus == "EXHAUSTED" {
				run.Status = StatusSucceeded
			} else {
				run.Status = StatusFailed
			}
			run.Message = fmt.Sprintf("Orchestrator finished with %s", result.DecisionStatus)
		}
		run.EndedAt = &end
		run.HeartbeatAt = &end
		s.mu.Unlock()
		s.persist(run, "brain.run.finished")
	}()
	cp := *run
	return &cp, nil
}

// Cancel stops an active run.
func (s *Supervisor) Cancel(caseID string) (*RunRecord, error) {
	s.mu.Lock()
	var run *RunRecord
	for _, item := range s.runs {
		if item.CaseID == caseID && item.Status == StatusRunning {
			run = item
			break
		}
	}
	if run == nil {
		s.mu.Unlock()
		return nil, nil
	}
	if cancel, ok := s.cancels[run.RunID]; ok {
		cancel()
	}
	end := utcNow()
	run.Status = StatusCancelled
	run.EndedAt = &end
	run.HeartbeatAt = &end
	run.Message = "Orchestrator cancelled"
	run.Metadata["cancel_requested"] = true
	s.mu.Unlock()
	s.persist(run, "brain.run.finished")
	cp := *run
	return &cp, nil
}

// OperationalGraph builds the run graph projection.
func (s *Supervisor) OperationalGraph(caseID string) map[string]any {
	runs := s.ListRuns(caseID)
	nodes := []map[string]any{{
		"id": "master", "label": "Brain Supervisor", "kind": "master", "status": "ready", "provenance": ProvenanceNative,
	}}
	edges := []map[string]any{}
	for _, run := range runs {
		nodeID := fmt.Sprintf("run:%v", run["run_id"])
		nodes = append(nodes, map[string]any{
			"id": nodeID, "label": run["worker_id"], "kind": "worker",
			"status": run["status"], "provenance": run["provenance"], "data": run,
		})
		edges = append(edges, map[string]any{
			"id": fmt.Sprintf("master-%s", nodeID), "source": "master", "target": nodeID, "label": run["adapter"],
		})
	}
	return map[string]any{"case_id": caseID, "nodes": nodes, "edges": edges}
}

func (s *Supervisor) newRun(caseID, adapter, status, provenance, message string) *RunRecord {
	return &RunRecord{
		RunID:      fmt.Sprintf("run-%s", shortID()),
		CaseID:     caseID,
		Adapter:    adapter,
		WorkerID:   adapter + "-worker",
		Status:     status,
		Provenance: provenance,
		Message:    message,
		CreatedAt:  utcNow(),
		Metadata:   map[string]any{},
	}
}

func (s *Supervisor) persist(run *RunRecord, eventType string) {
	s.mu.Lock()
	s.runs[run.RunID] = run
	s.mu.Unlock()
	_, _ = s.repo.Append(run.CaseID, eventType, map[string]any{"run": run.ToMap()}, "brain-supervisor", nil)
}

func utcNow() string {
	return time.Now().UTC().Format(time.RFC3339Nano)
}

func shortID() string {
	return fmt.Sprintf("%d", time.Now().UnixNano())[5:17]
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

func asStringPtr(v any) *string {
	if v == nil {
		return nil
	}
	s := asString(v)
	if s == "" {
		return nil
	}
	return &s
}

func asSlice(v any) []any {
	if s, ok := v.([]any); ok {
		return s
	}
	return nil
}
