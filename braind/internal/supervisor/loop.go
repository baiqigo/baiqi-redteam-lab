package supervisor

import (
	"context"
	"fmt"
	"net/url"
	"strings"
	"sync"

	"opentgtylab/braind/internal/blackboard"
	"opentgtylab/braind/internal/contracts"
	"opentgtylab/braind/internal/knowledge"
	"opentgtylab/braind/internal/merge"
	"opentgtylab/braind/internal/termination"
	"opentgtylab/braind/internal/workers"
)

// Result is the outcome of a supervisor run.
type Result struct {
	DecisionStatus string
	DecisionReason string
	Satisfied      []string
	Missing        []string
	Rounds         int
	State          map[string]any
}

// Loop is the plain-state-machine port of Python LocalSupervisor (no LangGraph).
type Loop struct {
	Board          *blackboard.Blackboard
	Workers        *workers.Registry
	Knowledge      knowledge.Client
	MaxRounds      int
	MaxConcurrency int
}

// Run executes retrieve→plan→dispatch→ingest→decide until terminal.
func (l *Loop) Run(ctx context.Context, initialCapabilities []string) (*Result, error) {
	if l.MaxRounds <= 0 {
		l.MaxRounds = 4
	}
	if l.MaxConcurrency <= 0 {
		l.MaxConcurrency = 4
	}
	if l.Knowledge == nil {
		l.Knowledge = knowledge.CaseLocal{}
	}
	if l.Workers == nil {
		return nil, fmt.Errorf("supervisor workers registry is required")
	}
	if l.Board == nil {
		return nil, fmt.Errorf("supervisor blackboard is required")
	}

	state, err := l.Board.Load()
	if err != nil {
		return nil, err
	}
	roundNumber := 0
	if sup, ok := state["supervisor"].(map[string]any); ok {
		roundNumber = asInt(sup["round_number"])
	}

	var lastDecision termination.Decision
	var lastRetrieval map[string]any

	for {
		if err := ctx.Err(); err != nil {
			return nil, err
		}

		// retrieve
		caseState, err := l.Board.Load()
		if err != nil {
			return nil, err
		}
		retrieval, err := l.Knowledge.Retrieve(ctx, caseState)
		if err != nil {
			return nil, fmt.Errorf("knowledge gate failed; planning is blocked: %w", err)
		}
		if err := knowledge.EnsureComplete(retrieval); err != nil {
			return nil, err
		}
		if _, ok := retrieval["knowledge_completed"]; !ok {
			retrieval["knowledge_completed"] = true
		}
		if _, err := l.Board.RecordRetrieval(retrieval); err != nil {
			return nil, err
		}
		lastRetrieval = retrieval

		// plan
		tasks, bindings, dispatchSnapshot, err := l.plan(roundNumber, initialCapabilities, retrieval)
		if err != nil {
			return nil, err
		}

		if len(tasks) > 0 {
			// dispatch
			results, err := l.dispatch(ctx, tasks, bindings)
			if err != nil {
				return nil, err
			}
			// ingest
			if err := l.ingest(tasks, results, dispatchSnapshot); err != nil {
				return nil, err
			}
			// After ingest, next retrieve/plan uses updated blackboard; loop via decide.
		}

		// decide — count only capabilities not already completed (avoids infinite CONTINUE).
		nextRound := roundNumber + 1
		caseState, err = l.Board.Load()
		if err != nil {
			return nil, err
		}
		completedSet := map[string]struct{}{}
		for _, item := range asSlice(asMap(caseState["blackboard"])["completed_capabilities"]) {
			completedSet[asString(item)] = struct{}{}
		}
		executable := 0
		for _, cap := range knowledge.NextCapabilities(lastRetrieval) {
			if _, done := completedSet[cap]; !done {
				executable++
			}
		}
		decision := termination.Evaluate(caseState, executable, nextRound, l.MaxRounds)
		if _, err := l.Board.RecordProof(map[string]any{
			"status":       decision.Status,
			"satisfied":    stringSliceAny(decision.Satisfied),
			"missing":      stringSliceAny(decision.Missing),
			"reason":       decision.Reason,
			"round_number": nextRound,
		}); err != nil {
			return nil, err
		}
		if _, err := l.Board.UpdateSupervisor(map[string]any{
			"status":       strings.ToLower(decision.Status),
			"round_number": nextRound,
			"reason":       decision.Reason,
		}); err != nil {
			return nil, err
		}
		lastDecision = decision
		roundNumber = nextRound

		if decision.Status != "CONTINUE" {
			break
		}
		if roundNumber >= l.MaxRounds*2 {
			// safety backstop
			break
		}
	}

	finalState, err := l.Board.Load()
	if err != nil {
		return nil, err
	}
	return &Result{
		DecisionStatus: lastDecision.Status,
		DecisionReason: lastDecision.Reason,
		Satisfied:      lastDecision.Satisfied,
		Missing:        lastDecision.Missing,
		Rounds:         roundNumber,
		State:          finalState,
	}, nil
}

func (l *Loop) plan(roundNumber int, initial []string, retrieval map[string]any) ([]contracts.WorkerTask, map[string]workers.Binding, map[string]any, error) {
	caseState, err := l.Board.Load()
	if err != nil {
		return nil, nil, nil, err
	}
	board := asMap(caseState["blackboard"])
	completed := map[string]struct{}{}
	for _, item := range asSlice(board["completed_capabilities"]) {
		completed[asString(item)] = struct{}{}
	}

	var capabilities []string
	if roundNumber == 0 {
		capabilities = append([]string{}, initial...)
	} else {
		capabilities = knowledge.NextCapabilities(retrieval)
	}
	// dedupe preserve order, drop completed
	filtered := make([]string, 0, len(capabilities))
	seen := map[string]struct{}{}
	for _, cap := range capabilities {
		if cap == "" {
			continue
		}
		if _, ok := completed[cap]; ok {
			continue
		}
		if _, ok := seen[cap]; ok {
			continue
		}
		seen[cap] = struct{}{}
		filtered = append(filtered, cap)
	}
	capabilities = filtered

	snapshot, err := l.Board.Snapshot()
	if err != nil {
		return nil, nil, nil, err
	}
	taskInput := map[string]any{
		"case_id":    asString(caseState["slug"]),
		"scope":      caseState["scope"],
		"objective":  caseState["objective"],
		"blackboard": board,
		"map":        caseState["map"],
		"retrieval":  retrieval,
	}
	identity := contracts.IdentityContext{GroupID: "anonymous", EvidenceNamespace: "anonymous"}
	if groups, ok := caseState["identity_groups"].(map[string]any); ok {
		if anon, ok := groups["anonymous"].(map[string]any); ok {
			identity = contracts.IdentityContext{
				GroupID:           firstNonEmpty(asString(anon["group_id"]), "anonymous"),
				SessionRef:        asString(anon["session_ref"]),
				BrowserRef:        asString(anon["browser_ref"]),
				ProxyRef:          asString(anon["proxy_ref"]),
				EvidenceNamespace: firstNonEmpty(asString(anon["evidence_namespace"]), "anonymous"),
			}
		}
	}

	bindings := map[string]workers.Binding{}
	tasks := make([]contracts.WorkerTask, 0, len(capabilities))
	for index, capability := range capabilities {
		if !scopeAllows(caseState, taskInput) {
			_, _ = l.Board.UpdateSupervisor(map[string]any{
				"status":       "blocked",
				"round_number": roundNumber,
				"reason":       fmt.Sprintf("scope rejected capability %s", capability),
			})
			continue
		}
		routeCtx := map[string]any{
			"scope": map[string]any{
				"target_allowed": true,
				"targets":        asMap(caseState["scope"])["targets"],
			},
			"input": map[string]any{
				"baseline_evidence": board["evidence"],
			},
		}
		binding, err := l.Workers.Resolve(capability, routeCtx)
		if err != nil {
			return nil, nil, nil, err
		}
		bindings[capability] = binding
		role := "validator"
		if strings.HasPrefix(capability, "web.recon") {
			role = "mapper"
		}
		task := contracts.WorkerTask{
			WorkflowID:        asString(caseState["workflow_id"]),
			Round:             roundNumber + 1,
			Capability:        capability,
			Input:             taskInput,
			CaseRevision:      asInt(snapshot["revision"]),
			CaseStateHash:     asString(snapshot["state_hash"]),
			ScopeSnapshotHash: asString(snapshot["scope_hash"]),
			RequiredSkills:    map[string]string{binding.SkillID: binding.SkillDigest},
			TaskID:            fmt.Sprintf("%s-r%d-%d", asString(caseState["workflow_id"]), roundNumber+1, index+1),
			TaskMode:          "automated",
			RoleGroup:         role,
			Identity:          identity,
			MapRevision:       asString(caseState["map_revision"]),
			ScopeRevision:     asString(caseState["scope_revision"]),
			Budget:            contracts.BudgetLimit{Requests: 50, Seconds: 300, Bytes: 1_000_000, ToolCalls: 10},
			TimeoutSeconds:    300,
			Attempt:           1,
			ContractVersion:   contracts.WorkerContractVersion,
			MessageType:       "worker.task",
		}
		task.EnsureTaskKey()
		tasks = append(tasks, task)
		if err := l.Board.Append("task.created", map[string]any{"task": task.ToMap()}, "supervisor"); err != nil {
			return nil, nil, nil, err
		}
	}
	taskKeys := make([]any, len(tasks))
	for i, t := range tasks {
		taskKeys[i] = t.TaskKey
	}
	capsAny := make([]any, len(capabilities))
	for i, c := range capabilities {
		capsAny[i] = c
	}
	if _, err := l.Board.UpdateSupervisor(map[string]any{
		"status":        "planned",
		"round_number":  roundNumber,
		"capabilities":  capsAny,
		"task_keys":     taskKeys,
		"knowledge_hash": retrieval["knowledge_hash"],
	}); err != nil {
		return nil, nil, nil, err
	}
	return tasks, bindings, snapshot, nil
}

func (l *Loop) dispatch(ctx context.Context, tasks []contracts.WorkerTask, bindings map[string]workers.Binding) ([]contracts.WorkerResult, error) {
	n := len(tasks)
	if n == 0 {
		return nil, nil
	}
	workersN := l.MaxConcurrency
	if workersN > n {
		workersN = n
	}
	if workersN < 1 {
		workersN = 1
	}
	results := make([]contracts.WorkerResult, n)
	errCh := make(chan error, n)
	sem := make(chan struct{}, workersN)
	var wg sync.WaitGroup
	for i, task := range tasks {
		wg.Add(1)
		go func(i int, task contracts.WorkerTask) {
			defer wg.Done()
			sem <- struct{}{}
			defer func() { <-sem }()
			binding, ok := bindings[task.Capability]
			if !ok {
				errCh <- fmt.Errorf("missing plan-time binding for %s", task.Capability)
				return
			}
			result, err := binding.Adapter.Execute(ctx, task)
			if err != nil {
				errCh <- err
				return
			}
			if err := result.ValidateAgainst(task); err != nil {
				errCh <- err
				return
			}
			if result.WorkerID != binding.Adapter.WorkerID() {
				errCh <- fmt.Errorf("worker result identity mismatch")
				return
			}
			results[i] = result
		}(i, task)
	}
	wg.Wait()
	close(errCh)
	for err := range errCh {
		if err != nil {
			return nil, err
		}
	}
	return results, nil
}

func (l *Loop) ingest(tasks []contracts.WorkerTask, results []contracts.WorkerResult, dispatchSnapshot map[string]any) error {
	state, err := l.Board.Load()
	if err != nil {
		return err
	}
	known := map[string]struct{}{}
	board := asMap(state["blackboard"])
	if rawResults, ok := board["results"].(map[string]any); ok {
		for _, deliveries := range rawResults {
			for _, item := range asSlice(deliveries) {
				if m, ok := item.(map[string]any); ok {
					if accepted, _ := m["accepted"].(bool); accepted {
						if h := asString(m["result_hash"]); h != "" {
							known[h] = struct{}{}
						}
					}
				}
			}
		}
	}
	_, decision := merge.Results(tasks, results, known)
	acceptedCaps := map[string]struct{}{}
	for i := range tasks {
		if i >= len(results) {
			break
		}
		task := tasks[i]
		result := results[i]
		ok, _, err := l.Board.Ingest(result, dispatchSnapshot, &task)
		if err != nil {
			return err
		}
		if ok {
			acceptedCaps[task.Capability] = struct{}{}
			if err := l.Board.Append("task.completed", map[string]any{
				"task_id":     task.TaskID,
				"status":      result.Status,
				"result_hash": result.ResultHash(),
			}, "supervisor"); err != nil {
				return err
			}
		}
	}
	for _, item := range decision.Quarantined {
		payload := map[string]any{}
		for k, v := range item {
			payload[k] = v
		}
		if err := l.Board.Append("result.quarantined", payload, "supervisor"); err != nil {
			return err
		}
	}
	mergedCounts := map[string]any{}
	if err := l.Board.Append("merge.applied", map[string]any{
		"merge_decision": decision.ToMap(),
		"merged_counts":  mergedCounts,
	}, "supervisor"); err != nil {
		return err
	}
	caseState, err := l.Board.Load()
	if err != nil {
		return err
	}
	board = copyMap(asMap(caseState["blackboard"]))
	existing := map[string]struct{}{}
	for _, item := range asSlice(board["completed_capabilities"]) {
		existing[asString(item)] = struct{}{}
	}
	for cap := range acceptedCaps {
		existing[cap] = struct{}{}
	}
	completed := make([]any, 0, len(existing))
	// stable sort
	keys := make([]string, 0, len(existing))
	for k := range existing {
		keys = append(keys, k)
	}
	for i := 0; i < len(keys); i++ {
		for j := i + 1; j < len(keys); j++ {
			if keys[j] < keys[i] {
				keys[i], keys[j] = keys[j], keys[i]
			}
		}
	}
	for _, k := range keys {
		completed = append(completed, k)
	}
	board["completed_capabilities"] = completed
	return l.Board.Append("blackboard.updated", map[string]any{"blackboard": board}, "supervisor")
}

func scopeAllows(caseState, taskInput map[string]any) bool {
	scope := asMap(caseState["scope"])
	targets := asSlice(scope["targets"])
	requested := asString(taskInput["target"])
	if requested == "" {
		requested = asString(taskInput["url"])
	}
	if requested == "" {
		return len(targets) > 0
	}
	host := hostOf(requested)
	for _, t := range targets {
		if hostOf(asString(t)) == host {
			return true
		}
	}
	return false
}

func hostOf(raw string) string {
	raw = strings.TrimSpace(strings.ToLower(raw))
	if raw == "" {
		return ""
	}
	if strings.Contains(raw, "://") {
		u, err := url.Parse(raw)
		if err == nil && u.Hostname() != "" {
			return u.Hostname()
		}
	}
	return raw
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

func asString(v any) string {
	if v == nil {
		return ""
	}
	if s, ok := v.(string); ok {
		return s
	}
	return fmt.Sprint(v)
}

func asInt(v any) int {
	switch n := v.(type) {
	case int:
		return n
	case int64:
		return int(n)
	case float64:
		return int(n)
	default:
		return 0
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

func stringSliceAny(in []string) []any {
	out := make([]any, len(in))
	for i, v := range in {
		out[i] = v
	}
	return out
}

func copyMap(in map[string]any) map[string]any {
	out := make(map[string]any, len(in))
	for k, v := range in {
		out[k] = v
	}
	return out
}
