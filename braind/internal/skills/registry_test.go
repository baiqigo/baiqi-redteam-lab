package skills

import (
	"path/filepath"
	"runtime"
	"testing"
)

func TestFixtureRoute(t *testing.T) {
	reg := FixtureWebRecon()
	ctx := map[string]any{"scope": map[string]any{"target_allowed": true}}
	m, err := reg.Route("web.recon.surface", "generic", ctx)
	if err != nil {
		t.Fatal(err)
	}
	if m.SkillID() != "web.recon" {
		t.Fatalf("skill=%s", m.SkillID())
	}
	if m.Digest == "" || len(m.Digest) != 64 {
		t.Fatalf("digest=%q", m.Digest)
	}
}

func TestPreconditionBlocks(t *testing.T) {
	reg := FixtureWebRecon()
	_, err := reg.Route("web.recon.surface", "generic", map[string]any{"scope": map[string]any{"target_allowed": false}})
	if err == nil {
		t.Fatal("expected precondition block")
	}
}

func TestLoadSkillsSrc(t *testing.T) {
	_, file, _, ok := runtime.Caller(0)
	if !ok {
		t.Fatal("no caller")
	}
	// braind/internal/skills -> repo root
	root := filepath.Clean(filepath.Join(filepath.Dir(file), "..", "..", ".."))
	skillsRoot := filepath.Join(root, "skills-src")
	reg, err := Load(skillsRoot)
	if err != nil {
		t.Fatal(err)
	}
	if reg.CapabilityOwner("web.recon.surface") != "web.recon" {
		t.Fatalf("owner=%s", reg.CapabilityOwner("web.recon.surface"))
	}
	ctx := map[string]any{"scope": map[string]any{"target_allowed": true}}
	m, err := reg.Route("web.recon.surface", "generic", ctx)
	if err != nil {
		t.Fatal(err)
	}
	if m.Digest == "" {
		t.Fatal("empty digest from skills-src")
	}
	idx := reg.Index()
	if len(idx) < 3 {
		t.Fatalf("expected multiple skills, got %d", len(idx))
	}
}
