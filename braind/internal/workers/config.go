package workers

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"time"

	"opentgtylab/braind/internal/skills"
)

// ConfigFile is the on-disk worker registry (brain-workers.json).
type ConfigFile struct {
	Version        string         `json:"version"`
	MaxConcurrency int            `json:"max_concurrency"`
	SkillsRoot     string         `json:"skills_root"`
	Workers        []WorkerConfig `json:"workers"`
}

// WorkerConfig describes one adapter binding.
type WorkerConfig struct {
	WorkerID       string   `json:"worker_id"`
	Adapter        string   `json:"adapter"` // local_mapper | subprocess
	CLI            string   `json:"cli"`
	Capabilities   []string `json:"capabilities"`
	Command        []string `json:"command"`
	WorkDir        string   `json:"work_dir"`
	TimeoutSeconds int      `json:"timeout_seconds"`
}

// LoadConfig reads a worker registry JSON file.
func LoadConfig(path string) (*ConfigFile, error) {
	raw, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	var cfg ConfigFile
	if err := json.Unmarshal(raw, &cfg); err != nil {
		return nil, err
	}
	if cfg.Version != "1.0" {
		return nil, fmt.Errorf("worker registry version must be 1.0")
	}
	if len(cfg.Workers) == 0 {
		return nil, fmt.Errorf("worker registry has no workers")
	}
	return &cfg, nil
}

// BuildRegistry loads skills + workers from config relative to repo root.
func BuildRegistry(repoRoot string, cfg *ConfigFile) (*Registry, error) {
	skillsRoot := cfg.SkillsRoot
	if skillsRoot == "" {
		skillsRoot = "skills-src"
	}
	if !filepath.IsAbs(skillsRoot) {
		skillsRoot = filepath.Join(repoRoot, skillsRoot)
	}
	skillReg, err := skills.Load(skillsRoot)
	if err != nil {
		return nil, fmt.Errorf("load skills from %s: %w", skillsRoot, err)
	}
	reg := NewRegistry(skillReg)
	for _, item := range cfg.Workers {
		if err := registerConfigured(reg, repoRoot, item); err != nil {
			return nil, err
		}
	}
	return reg, nil
}

// DefaultLocalRegistry registers LocalMapper against skills-src (or fixture if missing).
func DefaultLocalRegistry(repoRoot string) (*Registry, error) {
	skillsRoot := filepath.Join(repoRoot, "skills-src")
	var skillReg *skills.Registry
	if st, err := os.Stat(skillsRoot); err == nil && st.IsDir() {
		skillReg, err = skills.Load(skillsRoot)
		if err != nil {
			return nil, err
		}
	} else {
		skillReg = skills.FixtureWebRecon()
	}
	reg := NewRegistry(skillReg)
	if err := reg.Register(LocalMapper{}); err != nil {
		return nil, err
	}
	return reg, nil
}

func registerConfigured(reg *Registry, repoRoot string, item WorkerConfig) error {
	if item.WorkerID == "" {
		return fmt.Errorf("worker_id is required")
	}
	adapter := strings.ToLower(strings.TrimSpace(item.Adapter))
	switch adapter {
	case "local_mapper", "local-mapper":
		return reg.Register(LocalMapper{})
	case "subprocess", "cli":
		if len(item.Capabilities) == 0 {
			return fmt.Errorf("subprocess worker %s needs capabilities", item.WorkerID)
		}
		if len(item.Command) == 0 {
			return fmt.Errorf("subprocess worker %s needs command", item.WorkerID)
		}
		cmd := append([]string{}, item.Command...)
		// Resolve relative binary against repo root.
		if len(cmd) > 0 && !filepath.IsAbs(cmd[0]) && !strings.Contains(cmd[0], string(os.PathSeparator)) {
			// keep as PATH lookup (e.g. "go", "python")
		} else if len(cmd) > 0 && !filepath.IsAbs(cmd[0]) {
			cmd[0] = filepath.Join(repoRoot, cmd[0])
		}
		workDir := item.WorkDir
		if workDir == "" {
			workDir = repoRoot
		} else if !filepath.IsAbs(workDir) {
			workDir = filepath.Join(repoRoot, workDir)
		}
		timeout := time.Duration(item.TimeoutSeconds) * time.Second
		return reg.Register(SubprocessWorker{
			ID:      item.WorkerID,
			Caps:    append([]string{}, item.Capabilities...),
			CliName: firstNonEmpty(item.CLI, "generic"),
			Command: cmd,
			WorkDir: workDir,
			Timeout: timeout,
		})
	default:
		return fmt.Errorf("unknown worker adapter %q for %s", item.Adapter, item.WorkerID)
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
