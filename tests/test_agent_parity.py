import json
from pathlib import Path

from scripts.misc import check_agent_parity


def write_manifest(root: Path, **overrides):
    manifest = {
        "schema_version": "1.0",
        "owned_skill_source": ".claude/skills",
        "owned_skill_destination": ".agents/skills",
        "shared_resources": ["kb"],
        "excluded_runtime_paths": ["cases"],
        "identical_files": [["one.md", "two.md"]],
        "translated_documents": [{"files": ["AGENTS.md"], "reason": "adapter"}],
        "required_codex_mcp_servers": ["hunter_tools", "knowledge_database"],
    }
    manifest.update(overrides)
    (root / "config").mkdir()
    (root / "config" / "agent-parity.json").write_text(json.dumps(manifest), encoding="utf-8")


def write_base(root: Path):
    (root / ".claude" / "skills" / "demo").mkdir(parents=True)
    (root / ".claude" / "skills" / "demo" / "SKILL.md").write_text("skill", encoding="utf-8")
    (root / ".agents" / "skills" / "demo").mkdir(parents=True)
    (root / ".agents" / "skills" / "demo" / "SKILL.md").write_text("skill", encoding="utf-8")
    for board in ("ctf-website", "apk-reverse", "pe-reverse", "general"):
        (root / "kb" / board / "techniques").mkdir(parents=True)
    (root / "one.md").write_text("same", encoding="utf-8")
    (root / "two.md").write_text("same", encoding="utf-8")
    (root / "AGENTS.md").write_text("current", encoding="utf-8")
    (root / ".claude" / "workflows").mkdir(parents=True)
    (root / ".claude" / "workflows" / "ctf-24h-round.js").write_text("current", encoding="utf-8")
    (root / "codex-files" / "codex-config-bundle").mkdir(parents=True)
    (root / "codex-files" / "codex-config-bundle" / "gpt5.5-unrestricted.md").write_text("prompt", encoding="utf-8")
    (root / "installer.py").write_text('ROOT / "codex-files" / "codex-config-bundle" / "gpt5.5-unrestricted.md"', encoding="utf-8")
    (root / ".mcp.json").write_text(json.dumps({"mcpServers": {
        "hunter_tools": {},
        "knowledge_database": {"args": ["scripts/knowledge_mcp.py"], "env": {"OPEN_TGTYLAB_ROOT": "."}},
    }}), encoding="utf-8")
    (root / ".codex").mkdir()
    (root / ".codex" / "config.toml").write_text('''[mcp_servers.hunter_tools]\n[mcp_servers.knowledge_database]\nargs = ["scripts/knowledge_mcp.py"]\n[mcp_servers.knowledge_database.env]\nOPEN_TGTYLAB_ROOT = "."\n''', encoding="utf-8")


def test_parity_check_accepts_owned_sync_and_preserves_unmanaged(tmp_path):
    write_base(tmp_path)
    write_manifest(tmp_path)
    (tmp_path / ".agents" / "skills" / "external").mkdir()
    (tmp_path / ".agents" / "skills" / "external" / "SKILL.md").write_text("external", encoding="utf-8")

    result = check_agent_parity.check(tmp_path)

    assert result["status"] == "ok"
    assert result["unmanaged_skill_files"] == 1
    assert result["warnings"]


def test_parity_check_rejects_changed_owned_skill(tmp_path):
    write_base(tmp_path)
    write_manifest(tmp_path)
    (tmp_path / ".agents" / "skills" / "demo" / "SKILL.md").write_text("drift", encoding="utf-8")

    result = check_agent_parity.check(tmp_path)

    assert result["status"] == "error"
    assert any("skill mirror changed" in error for error in result["errors"])


def test_parity_check_rejects_missing_codex_knowledge_registration(tmp_path):
    write_base(tmp_path)
    write_manifest(tmp_path)
    (tmp_path / ".codex" / "config.toml").write_text("[mcp_servers.hunter_tools]\n", encoding="utf-8")

    result = check_agent_parity.check(tmp_path)

    assert result["status"] == "error"
    assert "Codex MCP registration missing: knowledge_database" in result["errors"]
