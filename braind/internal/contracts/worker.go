package contracts

import (
	"fmt"
	"regexp"
	"unicode/utf8"
)

const (
	WorkerContractVersion = "1.0"
	MaxResultBytes        = 1_000_000
	MaxSummaryLength      = 8_000
)

var secretRE = regexp.MustCompile(`(?i)(api[_-]?key|authorization|bearer|cookie|password|secret|token|salt)\s*[:=]`)

var workerStatuses = map[string]struct{}{
	"ok": {}, "partial": {}, "blocked": {}, "failed": {}, "cancelled": {},
}

// BudgetLimit mirrors Python BudgetLimit.
type BudgetLimit struct {
	Requests        int `json:"requests"`
	Seconds         int `json:"seconds"`
	Bytes           int `json:"bytes"`
	ToolCalls       int `json:"tool_calls"`
	BrowserActions  int `json:"browser_actions"`
	ProviderUnits   int `json:"provider_units"`
}

// IdentityContext mirrors Python IdentityContext.
type IdentityContext struct {
	GroupID            string `json:"group_id"`
	SessionRef         string `json:"session_ref"`
	BrowserRef         string `json:"browser_ref"`
	ProxyRef           string `json:"proxy_ref"`
	EvidenceNamespace  string `json:"evidence_namespace"`
}

// WorkerTask is the stdin task object.
type WorkerTask struct {
	WorkflowID         string            `json:"workflow_id"`
	Round              int               `json:"round"`
	Capability         string            `json:"capability"`
	Input              map[string]any    `json:"input"`
	CaseRevision       int               `json:"case_revision"`
	CaseStateHash      string            `json:"case_state_hash"`
	ScopeSnapshotHash  string            `json:"scope_snapshot_hash"`
	RequiredSkills     map[string]string `json:"required_skills"`
	TaskID             string            `json:"task_id"`
	TaskKey            string            `json:"task_key"`
	TaskMode           string            `json:"task_mode"`
	RoleGroup          string            `json:"role_group"`
	Identity           IdentityContext   `json:"identity"`
	MapRevision        string            `json:"map_revision"`
	ScopeRevision      string            `json:"scope_revision"`
	Budget             BudgetLimit       `json:"budget"`
	DependsOn          []string          `json:"depends_on"`
	TimeoutSeconds     int               `json:"timeout_seconds"`
	Attempt            int               `json:"attempt"`
	ContractVersion    string            `json:"contract_version"`
	MessageType        string            `json:"message_type"`
}

// WorkerProgress is a non-terminal JSONL line.
type WorkerProgress struct {
	RunID           string         `json:"run_id"`
	TaskID          string         `json:"task_id"`
	TaskKey         string         `json:"task_key"`
	Phase           string         `json:"phase"`
	Message         string         `json:"message"`
	Metrics         map[string]any `json:"metrics"`
	ContractVersion string         `json:"contract_version"`
	MessageType     string         `json:"message_type"`
}

// WorkerResult is the terminal JSONL line.
type WorkerResult struct {
	RunID              string           `json:"run_id"`
	TaskID             string           `json:"task_id"`
	TaskKey            string           `json:"task_key"`
	WorkerID           string           `json:"worker_id"`
	CaseRevision       int              `json:"case_revision"`
	CaseStateHash      string           `json:"case_state_hash"`
	ScopeSnapshotHash  string           `json:"scope_snapshot_hash"`
	SkillDigests       map[string]string `json:"skill_digests"`
	Status             string           `json:"status"`
	Summary            string           `json:"summary"`
	IdentityGroup      string           `json:"identity_group"`
	MapRevision        string           `json:"map_revision"`
	ScopeRevision      string           `json:"scope_revision"`
	LeaseID            string           `json:"lease_id"`
	BudgetUsed         BudgetLimit      `json:"budget_used"`
	Handoffs           []map[string]any `json:"handoffs"`
	Observations       []map[string]any `json:"observations"`
	Hypotheses         []map[string]any `json:"hypotheses"`
	Evidence           []map[string]any `json:"evidence"`
	Artifacts          []map[string]any `json:"artifacts"`
	GraphUpdates       []map[string]any `json:"graph_updates"`
	SuggestedTasks     []map[string]any `json:"suggested_tasks"`
	Metrics            map[string]any   `json:"metrics"`
	Errors             []map[string]any `json:"errors"`
	StartedAt          string           `json:"started_at"`
	FinishedAt         string           `json:"finished_at"`
	ContractVersion    string           `json:"contract_version"`
	MessageType        string           `json:"message_type"`
}

// ToMap converts WorkerTask to a canonical map for hashing/events.
func (t WorkerTask) ToMap() map[string]any {
	if t.Input == nil {
		t.Input = map[string]any{}
	}
	if t.RequiredSkills == nil {
		t.RequiredSkills = map[string]string{}
	}
	if t.DependsOn == nil {
		t.DependsOn = []string{}
	}
	if t.TaskMode == "" {
		t.TaskMode = "automated"
	}
	if t.RoleGroup == "" {
		t.RoleGroup = "mapper"
	}
	if t.Identity.GroupID == "" {
		t.Identity.GroupID = "anonymous"
	}
	if t.Identity.EvidenceNamespace == "" {
		t.Identity.EvidenceNamespace = "anonymous"
	}
	if t.TimeoutSeconds == 0 {
		t.TimeoutSeconds = 300
	}
	if t.Attempt == 0 {
		t.Attempt = 1
	}
	if t.ContractVersion == "" {
		t.ContractVersion = WorkerContractVersion
	}
	if t.MessageType == "" {
		t.MessageType = "worker.task"
	}
	if t.TaskKey == "" {
		t.TaskKey = MakeTaskKey(t.WorkflowID, t.Round, t.Capability, t.Input, t.ScopeSnapshotHash)
	}
	return map[string]any{
		"workflow_id":          t.WorkflowID,
		"round":                t.Round,
		"capability":           t.Capability,
		"input":                t.Input,
		"case_revision":        t.CaseRevision,
		"case_state_hash":      t.CaseStateHash,
		"scope_snapshot_hash":  t.ScopeSnapshotHash,
		"required_skills":      t.RequiredSkills,
		"task_id":              t.TaskID,
		"task_key":             t.TaskKey,
		"task_mode":            t.TaskMode,
		"role_group":           t.RoleGroup,
		"identity": map[string]any{
			"group_id":            t.Identity.GroupID,
			"session_ref":         t.Identity.SessionRef,
			"browser_ref":         t.Identity.BrowserRef,
			"proxy_ref":           t.Identity.ProxyRef,
			"evidence_namespace":  t.Identity.EvidenceNamespace,
		},
		"map_revision":      t.MapRevision,
		"scope_revision":    t.ScopeRevision,
		"lease":             nil,
		"budget": map[string]any{
			"requests":         t.Budget.Requests,
			"seconds":          t.Budget.Seconds,
			"bytes":            t.Budget.Bytes,
			"tool_calls":       t.Budget.ToolCalls,
			"browser_actions":  t.Budget.BrowserActions,
			"provider_units":   t.Budget.ProviderUnits,
		},
		"depends_on":        t.DependsOn,
		"timeout_seconds":   t.TimeoutSeconds,
		"attempt":           t.Attempt,
		"contract_version":  t.ContractVersion,
		"message_type":      t.MessageType,
	}
}

// EnsureTaskKey sets task_key from canonical inputs.
func (t *WorkerTask) EnsureTaskKey() {
	t.TaskKey = MakeTaskKey(t.WorkflowID, t.Round, t.Capability, t.Input, t.ScopeSnapshotHash)
}

// ToMap for progress.
func (p WorkerProgress) ToMap() map[string]any {
	if p.Metrics == nil {
		p.Metrics = map[string]any{}
	}
	if p.ContractVersion == "" {
		p.ContractVersion = WorkerContractVersion
	}
	if p.MessageType == "" {
		p.MessageType = "worker.progress"
	}
	return map[string]any{
		"run_id":            p.RunID,
		"task_id":           p.TaskID,
		"task_key":          p.TaskKey,
		"phase":             p.Phase,
		"message":           p.Message,
		"metrics":           p.Metrics,
		"contract_version":  p.ContractVersion,
		"message_type":      p.MessageType,
	}
}

// ToMap for result — field order does not matter; CanonicalJSON sorts keys.
func (r WorkerResult) ToMap() map[string]any {
	if r.SkillDigests == nil {
		r.SkillDigests = map[string]string{}
	}
	if r.Metrics == nil {
		r.Metrics = map[string]any{}
	}
	if r.Handoffs == nil {
		r.Handoffs = []map[string]any{}
	}
	if r.Observations == nil {
		r.Observations = []map[string]any{}
	}
	if r.Hypotheses == nil {
		r.Hypotheses = []map[string]any{}
	}
	if r.Evidence == nil {
		r.Evidence = []map[string]any{}
	}
	if r.Artifacts == nil {
		r.Artifacts = []map[string]any{}
	}
	if r.GraphUpdates == nil {
		r.GraphUpdates = []map[string]any{}
	}
	if r.SuggestedTasks == nil {
		r.SuggestedTasks = []map[string]any{}
	}
	if r.Errors == nil {
		r.Errors = []map[string]any{}
	}
	if r.IdentityGroup == "" {
		r.IdentityGroup = "anonymous"
	}
	if r.ContractVersion == "" {
		r.ContractVersion = WorkerContractVersion
	}
	if r.MessageType == "" {
		r.MessageType = "worker.result"
	}
	// Convert typed slices to []any for canonical encoding parity with Python lists.
	toAny := func(in []map[string]any) []any {
		out := make([]any, len(in))
		for i, item := range in {
			out[i] = item
		}
		return out
	}
	return map[string]any{
		"run_id":               r.RunID,
		"task_id":              r.TaskID,
		"task_key":             r.TaskKey,
		"worker_id":            r.WorkerID,
		"case_revision":        r.CaseRevision,
		"case_state_hash":      r.CaseStateHash,
		"scope_snapshot_hash":  r.ScopeSnapshotHash,
		"skill_digests":        r.SkillDigests,
		"status":               r.Status,
		"summary":              r.Summary,
		"identity_group":       r.IdentityGroup,
		"map_revision":         r.MapRevision,
		"scope_revision":       r.ScopeRevision,
		"lease_id":             r.LeaseID,
		"budget_used": map[string]any{
			"requests":         r.BudgetUsed.Requests,
			"seconds":          r.BudgetUsed.Seconds,
			"bytes":            r.BudgetUsed.Bytes,
			"tool_calls":       r.BudgetUsed.ToolCalls,
			"browser_actions":  r.BudgetUsed.BrowserActions,
			"provider_units":   r.BudgetUsed.ProviderUnits,
		},
		"handoffs":          toAny(r.Handoffs),
		"observations":      toAny(r.Observations),
		"hypotheses":        toAny(r.Hypotheses),
		"evidence":          toAny(r.Evidence),
		"artifacts":         toAny(r.Artifacts),
		"graph_updates":     toAny(r.GraphUpdates),
		"suggested_tasks":   toAny(r.SuggestedTasks),
		"metrics":           r.Metrics,
		"errors":            toAny(r.Errors),
		"started_at":        r.StartedAt,
		"finished_at":       r.FinishedAt,
		"contract_version":  r.ContractVersion,
		"message_type":      r.MessageType,
	}
}

// ResultHash matches Python WorkerResult.result_hash.
func (r WorkerResult) ResultHash() string {
	return SHA256Value(r.ToMap())
}

// ValidateAgainst checks anchors against the originating task.
func (r WorkerResult) ValidateAgainst(task WorkerTask) error {
	var mismatches []string
	if r.TaskID != task.TaskID {
		mismatches = append(mismatches, "task_id")
	}
	if r.TaskKey != task.TaskKey {
		mismatches = append(mismatches, "task_key")
	}
	if r.CaseRevision != task.CaseRevision {
		mismatches = append(mismatches, "case_revision")
	}
	if r.CaseStateHash != task.CaseStateHash {
		mismatches = append(mismatches, "case_state_hash")
	}
	if r.ScopeSnapshotHash != task.ScopeSnapshotHash {
		mismatches = append(mismatches, "scope_snapshot_hash")
	}
	if !mapsEqual(r.SkillDigests, task.RequiredSkills) {
		mismatches = append(mismatches, "skill_digests")
	}
	if r.IdentityGroup != task.Identity.GroupID {
		mismatches = append(mismatches, "identity_group")
	}
	if r.MapRevision != task.MapRevision {
		mismatches = append(mismatches, "map_revision")
	}
	if r.ScopeRevision != task.ScopeRevision {
		mismatches = append(mismatches, "scope_revision")
	}
	if r.WorkerID == "" {
		mismatches = append(mismatches, "worker_id")
	}
	if utf8.RuneCountInString(r.Summary) > MaxSummaryLength || secretRE.MatchString(r.Summary) {
		mismatches = append(mismatches, "summary_redaction")
	}
	if _, ok := workerStatuses[r.Status]; !ok {
		mismatches = append(mismatches, "status")
	}
	if len(mismatches) > 0 {
		return fmt.Errorf("worker result anchors or schema mismatch: %s", joinUnique(mismatches))
	}
	return nil
}

func mapsEqual(a, b map[string]string) bool {
	if len(a) != len(b) {
		return false
	}
	for k, v := range a {
		if b[k] != v {
			return false
		}
	}
	return true
}

func joinUnique(items []string) string {
	seen := map[string]struct{}{}
	out := make([]string, 0, len(items))
	for _, item := range items {
		if _, ok := seen[item]; ok {
			continue
		}
		seen[item] = struct{}{}
		out = append(out, item)
	}
	s := ""
	for i, item := range out {
		if i > 0 {
			s += ", "
		}
		s += item
	}
	return s
}
