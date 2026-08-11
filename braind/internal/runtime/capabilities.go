package runtime

import (
	"fmt"
	"os"
	"path/filepath"

	"opentgtylab/braind/internal/workers"
)

// Capabilities lists native + configured worker capabilities.
func (s *Supervisor) Capabilities() []Capability {
	caps := []Capability{
		{ID: "synthetic", Label: "Synthetic local worker", Status: "ready", Detail: "Built-in supervised demo worker", Provenance: ProvenanceNative},
		{ID: "orchestrator", Label: "Professional Brain workflow", Status: "ready", Detail: "Map-first event-sourced control plane with knowledge, scope, identity, merge, and terminal gates", Provenance: ProvenanceNative},
	}
	// Reflect configured workers when present.
	for _, path := range []string{
		filepath.Join(s.repo.RepoRoot, "config", "brain-workers.json"),
		filepath.Join(s.repo.RepoRoot, "config", "brain-workers.example.json"),
	} {
		if _, err := os.Stat(path); err != nil {
			continue
		}
		cfg, err := workers.LoadConfig(path)
		if err != nil {
			caps = append(caps, Capability{
				ID: "workers-config", Label: "Worker registry", Status: "unavailable",
				Detail: fmt.Sprintf("%s: %v", path, err), Provenance: ProvenanceExternal,
			})
			break
		}
		for _, item := range cfg.Workers {
			status := "ready"
			detail := fmt.Sprintf("adapter=%s caps=%v", item.Adapter, item.Capabilities)
			prov := ProvenanceNative
			if item.Adapter == "subprocess" || item.Adapter == "cli" {
				if len(item.Command) == 0 {
					status = "unavailable"
					detail = "subprocess worker missing command"
					prov = ProvenanceExternal
				} else {
					bin := item.Command[0]
					check := bin
					if !filepath.IsAbs(check) && (len(check) > 2 && (check[0] == '.' || check[1] == ':' || containsSlash(check))) {
						check = filepath.Join(s.repo.RepoRoot, bin)
					}
					if containsSlash(bin) || filepath.IsAbs(bin) {
						if _, err := os.Stat(check); err != nil {
							status = "unavailable"
							detail = fmt.Sprintf("binary missing: %s", check)
							prov = ProvenanceExternal
						}
					}
				}
			}
			caps = append(caps, Capability{
				ID: "worker:" + item.WorkerID, Label: item.WorkerID, Status: status, Detail: detail, Provenance: prov,
			})
		}
		break
	}
	caps = append(caps,
		Capability{ID: "hunter", Label: "Hunter external host", Status: "unavailable", Detail: "External host — wire as subprocess worker", Provenance: ProvenanceExternal},
		Capability{ID: "workflow-host", Label: "Claude workflow host", Status: "deferred", Detail: "Requires an explicit workflow host adapter", Provenance: ProvenanceExternal},
	)
	return caps
}

func containsSlash(s string) bool {
	for i := 0; i < len(s); i++ {
		if s[i] == '/' || s[i] == '\\' {
			return true
		}
	}
	return false
}
