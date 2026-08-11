package supervisor

import (
	"context"
	"fmt"
	"os"
	"path/filepath"

	"opentgtylab/braind/internal/blackboard"
	"opentgtylab/braind/internal/cases"
	"opentgtylab/braind/internal/contracts"
	"opentgtylab/braind/internal/knowledge"
	"opentgtylab/braind/internal/store"
	"opentgtylab/braind/internal/workers"
)

// RunLocalMapFirst prepares scope/map then runs the full supervisor loop.
func RunLocalMapFirst(repo *cases.Repository, caseID string) (*Result, error) {
	return RunOrchestrator(context.Background(), repo, caseID, []string{"web.recon.surface"}, 4)
}

// RunOrchestrator boots case anchors and runs Loop with configured workers/skills/knowledge.
func RunOrchestrator(ctx context.Context, repo *cases.Repository, caseID string, initial []string, maxRounds int) (*Result, error) {
	directory, err := repo.CaseDirectory(caseID)
	if err != nil {
		return nil, err
	}
	if err := ensureCaseAnchors(directory); err != nil {
		return nil, err
	}

	reg, err := loadWorkerRegistry(repo.RepoRoot)
	if err != nil {
		return nil, err
	}
	knowledgeClient := knowledge.DefaultClient(repo.RepoRoot)

	loop := &Loop{
		Board:          blackboard.New(directory),
		Workers:        reg,
		Knowledge:      knowledgeClient,
		MaxRounds:      maxRounds,
		MaxConcurrency: 2,
	}
	if len(initial) == 0 {
		initial = []string{"web.recon.surface"}
	}
	return loop.Run(ctx, initial)
}

// RunWithOptions is used by unit tests to inject knowledge/workers.
func RunWithOptions(ctx context.Context, caseDir string, initial []string, maxRounds int, knowledgeClient knowledge.Client, reg *workers.Registry) (*Result, error) {
	if reg == nil {
		var err error
		reg, err = workers.DefaultLocalRegistry(filepath.Clean(filepath.Join(caseDir, "..", "..")))
		if err != nil {
			// fall back to fixture skills + local mapper
			reg = workers.NewRegistry(nil)
			// DefaultLocalRegistry already handles fixture; if path wrong use explicit fixture path
			reg, err = workers.DefaultLocalRegistry(".")
			if err != nil {
				return nil, err
			}
		}
	}
	if knowledgeClient == nil {
		knowledgeClient = knowledge.CaseLocal{}
	}
	loop := &Loop{
		Board:          blackboard.New(caseDir),
		Workers:        reg,
		Knowledge:      knowledgeClient,
		MaxRounds:      maxRounds,
		MaxConcurrency: 2,
	}
	return loop.Run(ctx, initial)
}

func ensureCaseAnchors(directory string) error {
	st := store.New(directory)
	state, err := st.Load()
	if err != nil {
		return err
	}

	scope := asMap(state["scope"])
	targets := asSlice(scope["targets"])
	if asString(state["scope_revision"]) == "" {
		scopeRev := fmt.Sprintf("scope-%s", shortHash(scope))
		if _, _, err := st.Append("scope.revised", map[string]any{
			"scope":          scope,
			"scope_revision": scopeRev,
		}, "brain-supervisor", nil); err != nil {
			return err
		}
	}

	state, err = st.Load()
	if err != nil {
		return err
	}
	if asString(state["map_revision"]) == "" || asString(asMap(state["map"])["status"]) == "empty" {
		assets := make([]any, 0, len(targets))
		for i, t := range targets {
			assets = append(assets, map[string]any{
				"asset_id": fmt.Sprintf("asset-%d", i+1),
				"url":      fmt.Sprint(t),
				"source":   "case.scope",
				"in_scope": true,
			})
		}
		mapRev := fmt.Sprintf("map-%s", shortHash(assets))
		m := map[string]any{
			"revision": mapRev,
			"status":   "frozen",
			"assets":   assets,
			"coverage": map[string]any{"declared_targets": len(assets)},
		}
		if _, _, err := st.Append("map.frozen", map[string]any{"map": m, "map_revision": mapRev}, "brain-supervisor", nil); err != nil {
			return err
		}
	}

	state, err = st.Load()
	if err != nil {
		return err
	}
	groups := asMap(state["identity_groups"])
	if _, ok := groups["anonymous"]; !ok {
		if _, _, err := st.Append("identity.bound", map[string]any{
			"identity": map[string]any{
				"group_id":           "anonymous",
				"evidence_namespace": "anonymous",
			},
		}, "brain-supervisor", nil); err != nil {
			return err
		}
	}
	return nil
}

func loadWorkerRegistry(repoRoot string) (*workers.Registry, error) {
	candidates := []string{
		filepath.Join(repoRoot, "config", "brain-workers.json"),
		filepath.Join(repoRoot, "config", "brain-workers.example.json"),
	}
	for _, path := range candidates {
		if _, err := os.Stat(path); err != nil {
			continue
		}
		cfg, err := workers.LoadConfig(path)
		if err != nil {
			return nil, fmt.Errorf("load workers config %s: %w", path, err)
		}
		return workers.BuildRegistry(repoRoot, cfg)
	}
	return workers.DefaultLocalRegistry(repoRoot)
}

func shortHash(v any) string {
	h := contracts.SHA256Value(v)
	if len(h) > 12 {
		return h[:12]
	}
	return h
}
