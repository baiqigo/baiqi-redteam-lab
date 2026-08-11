package workers

import (
	"bytes"
	"context"
	"fmt"
	"os/exec"
	"sort"
	"strings"
	"time"

	"opentgtylab/braind/internal/contracts"
	"opentgtylab/braind/internal/protocol"
	"opentgtylab/braind/internal/skills"
	"opentgtylab/braind/internal/store"
)

// Adapter executes a WorkerTask.
type Adapter interface {
	WorkerID() string
	Capabilities() []string
	CLI() string
	Execute(ctx context.Context, task contracts.WorkerTask) (contracts.WorkerResult, error)
}

// Binding is a resolved worker + skill digest pair.
type Binding struct {
	Adapter     Adapter
	SkillID     string
	SkillDigest string
}

// Registry maps capabilities to adapters and routes skill digests.
type Registry struct {
	byCapability map[string][]Adapter
	skills       *skills.Registry
}

// NewRegistry creates a registry. skills may be nil only when using ResolveRaw for tests.
func NewRegistry(skillReg *skills.Registry) *Registry {
	return &Registry{byCapability: map[string][]Adapter{}, skills: skillReg}
}

// Skills returns the attached skill registry.
func (r *Registry) Skills() *skills.Registry { return r.skills }

// Register adds an adapter for each of its capabilities.
func (r *Registry) Register(adapter Adapter) error {
	for _, cap := range adapter.Capabilities() {
		list := r.byCapability[cap]
		for _, existing := range list {
			if existing.WorkerID() == adapter.WorkerID() {
				return fmt.Errorf("duplicate worker binding: %s", adapter.WorkerID())
			}
		}
		list = append(list, adapter)
		sort.Slice(list, func(i, j int) bool { return list[i].WorkerID() < list[j].WorkerID() })
		r.byCapability[cap] = list
	}
	return nil
}

// Resolve picks an adapter and attaches a real skill digest when skills are configured.
func (r *Registry) Resolve(capability string, context map[string]any) (Binding, error) {
	list := r.byCapability[capability]
	if len(list) == 0 {
		return Binding{}, fmt.Errorf("no worker for capability: %s", capability)
	}
	if r.skills == nil {
		return Binding{}, fmt.Errorf("skills registry is required to resolve %s", capability)
	}
	if context == nil {
		context = map[string]any{}
	}
	var lastErr error
	for _, adapter := range list {
		cli := adapter.CLI()
		if cli == "" {
			cli = "generic"
		}
		manifest, err := r.skills.Route(capability, cli, context)
		if err != nil {
			lastErr = err
			continue
		}
		return Binding{Adapter: adapter, SkillID: manifest.SkillID(), SkillDigest: manifest.Digest}, nil
	}
	if lastErr != nil {
		return Binding{}, lastErr
	}
	return Binding{}, fmt.Errorf("no compatible worker satisfies %s preconditions", capability)
}

// Capabilities returns sorted capability names.
func (r *Registry) Capabilities() []string {
	out := make([]string, 0, len(r.byCapability))
	for k := range r.byCapability {
		out = append(out, k)
	}
	sort.Strings(out)
	return out
}

// LocalMapper ports brain_backend _LocalMappingWorker (demo / offline).
type LocalMapper struct{}

func (LocalMapper) WorkerID() string       { return "local-mapper@1" }
func (LocalMapper) Capabilities() []string { return []string{"web.recon.surface"} }
func (LocalMapper) CLI() string            { return "generic" }

func (LocalMapper) Execute(_ context.Context, task contracts.WorkerTask) (contracts.WorkerResult, error) {
	scope, _ := task.Input["scope"].(map[string]any)
	var targets []any
	if scope != nil {
		if t, ok := scope["targets"].([]any); ok {
			targets = t
		} else if t, ok := scope["targets"].([]string); ok {
			for _, s := range t {
				targets = append(targets, s)
			}
		}
	}
	observations := make([]map[string]any, 0, len(targets))
	for i, target := range targets {
		observations = append(observations, map[string]any{
			"observation_id": fmt.Sprintf("target-%d", i+1),
			"kind":           "declared_target",
			"value":          fmt.Sprint(target),
			"source":         "case.scope",
		})
	}
	now := time.Now().UTC().Format(time.RFC3339Nano)
	return contracts.WorkerResult{
		RunID:             fmt.Sprintf("run-%s", task.TaskID),
		TaskID:            task.TaskID,
		TaskKey:           task.TaskKey,
		WorkerID:          "local-mapper@1",
		CaseRevision:      task.CaseRevision,
		CaseStateHash:     task.CaseStateHash,
		ScopeSnapshotHash: task.ScopeSnapshotHash,
		SkillDigests:      copySkills(task.RequiredSkills),
		Status:            "ok",
		Summary:           "Declared scope normalized into the local asset map",
		IdentityGroup:     task.Identity.GroupID,
		MapRevision:       task.MapRevision,
		ScopeRevision:     task.ScopeRevision,
		Observations:      observations,
		StartedAt:         now,
		FinishedAt:        now,
		ContractVersion:   contracts.WorkerContractVersion,
		MessageType:       "worker.result",
		Metrics:           map[string]any{},
	}, nil
}

// SubprocessWorker spawns an external command, feeds one task JSON line, parses JSONL stdout.
type SubprocessWorker struct {
	ID       string
	Caps     []string
	CliName  string
	Command  []string
	WorkDir  string
	ExtraEnv []string
	Timeout  time.Duration
}

func (s SubprocessWorker) WorkerID() string       { return s.ID }
func (s SubprocessWorker) Capabilities() []string { return append([]string{}, s.Caps...) }
func (s SubprocessWorker) CLI() string {
	if s.CliName == "" {
		return "generic"
	}
	return s.CliName
}

func (s SubprocessWorker) Execute(ctx context.Context, task contracts.WorkerTask) (contracts.WorkerResult, error) {
	if len(s.Command) == 0 {
		return contracts.WorkerResult{}, fmt.Errorf("subprocess worker %s has empty command", s.ID)
	}
	timeout := s.Timeout
	if timeout <= 0 {
		timeout = time.Duration(task.TimeoutSeconds) * time.Second
		if timeout <= 0 {
			timeout = 5 * time.Minute
		}
	}
	ctx, cancel := context.WithTimeout(ctx, timeout)
	defer cancel()

	cmd := exec.CommandContext(ctx, s.Command[0], s.Command[1:]...)
	cmd.Dir = s.WorkDir
	if len(s.ExtraEnv) > 0 {
		cmd.Env = append(cmd.Environ(), s.ExtraEnv...)
	}
	taskLine, err := store.CanonicalJSON(task.ToMap())
	if err != nil {
		return contracts.WorkerResult{}, err
	}
	cmd.Stdin = bytes.NewReader(append(taskLine, '\n'))
	var stdout, stderr bytes.Buffer
	cmd.Stdout = &stdout
	cmd.Stderr = &stderr
	if err := cmd.Run(); err != nil {
		return contracts.WorkerResult{}, fmt.Errorf("subprocess %s failed: %w; stderr=%s", s.ID, err, truncate(stderr.String(), 500))
	}
	_, result, err := protocol.ParseWorkerJSONL(strings.NewReader(stdout.String()))
	if err != nil {
		return contracts.WorkerResult{}, err
	}
	return result, nil
}

func copySkills(in map[string]string) map[string]string {
	out := map[string]string{}
	for k, v := range in {
		out[k] = v
	}
	return out
}

func truncate(s string, n int) string {
	if len(s) <= n {
		return s
	}
	return s[:n] + "..."
}
