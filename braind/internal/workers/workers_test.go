package workers

import (
	"testing"

	"opentgtylab/braind/internal/skills"
)

func TestResolveRealDigest(t *testing.T) {
	reg := NewRegistry(skills.FixtureWebRecon())
	if err := reg.Register(LocalMapper{}); err != nil {
		t.Fatal(err)
	}
	ctx := map[string]any{"scope": map[string]any{"target_allowed": true}}
	binding, err := reg.Resolve("web.recon.surface", ctx)
	if err != nil {
		t.Fatal(err)
	}
	if binding.SkillID != "web.recon" {
		t.Fatalf("skill=%s", binding.SkillID)
	}
	if binding.SkillDigest == "" || len(binding.SkillDigest) != 64 {
		t.Fatalf("digest=%q", binding.SkillDigest)
	}
	// Must not be the old fake local.* digest scheme
	fake := "local.web.recon.surface"
	if binding.SkillDigest == fake {
		t.Fatal("still using fake digest")
	}
}

func TestResolveRequiresSkills(t *testing.T) {
	reg := NewRegistry(nil)
	_ = reg.Register(LocalMapper{})
	_, err := reg.Resolve("web.recon.surface", map[string]any{"scope": map[string]any{"target_allowed": true}})
	if err == nil {
		t.Fatal("expected error without skills registry")
	}
}
