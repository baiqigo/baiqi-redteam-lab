"""Generate Agent Skills standard documents from canonical manifests."""
from __future__ import annotations

from pathlib import Path

from .registry import SkillManifest, SkillRegistry


def skill_name(skill_id: str) -> str:
    return skill_id.replace(".", "-")


def render_skill(manifest: SkillManifest) -> str:
    metadata = manifest.data["metadata"]
    capabilities = ", ".join(manifest.capabilities())
    procedure_path = manifest.path.with_name("procedure.md")
    procedure = procedure_path.read_text(encoding="utf-8").strip()
    tools = " ".join(item["id"] for item in manifest.data["allowedTools"])
    return (
        "---\n"
        f"name: {skill_name(manifest.skill_id)}\n"
        f"description: {metadata['description']} Use when a supervisor assigns capabilities: {capabilities}.\n"
        f"license: {metadata.get('license', 'project')}\n"
        f"compatibility: OpenTgtyLab Worker Protocol v1; manifest {manifest.skill_id}@{manifest.version}.\n"
        f"metadata:\n  open-tgtylab-id: {manifest.skill_id}\n  version: {manifest.version}\n  digest: {manifest.digest}\n"
        f"allowed-tools: {tools}\n"
        "---\n\n"
        f"{procedure}\n\n"
        "## Contract\n\n"
        f"Return `schemas/worker-result-v1.schema.json`. Echo skill ID `{manifest.skill_id}`, version `{manifest.version}`, and digest `{manifest.digest}` through the assigned task anchors.\n"
    )


def generate_skills(source_root: Path, output_root: Path) -> list[Path]:
    registry = SkillRegistry.load(source_root)
    written = []
    for item in registry.index():
        manifest = registry.get(item["skill_id"])
        directory = output_root / skill_name(manifest.skill_id)
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / "SKILL.md"
        target.write_text(render_skill(manifest), encoding="utf-8", newline="\n")
        written.append(target)
    return written
