"""Render canonical supervisor and worker prompts."""
from __future__ import annotations

from pathlib import Path

from .bootstrap import SessionBootstrap

BOOTSTRAP_BEGIN = "<!-- open-tgtylab:bootstrap:v1 -->"
BOOTSTRAP_END = "<!-- /open-tgtylab:bootstrap:v1 -->"


def _read(root: Path, relative: str) -> str:
    return (root / relative).read_text(encoding="utf-8").strip()


def render_bootstrap(bootstrap: SessionBootstrap) -> str:
    return f"{BOOTSTRAP_BEGIN}\n```json\n{bootstrap.canonical()}\n```\n{BOOTSTRAP_END}"


def render_supervisor_prompt(repo_root: Path, bootstrap: SessionBootstrap) -> str:
    sections = [
        _read(repo_root, "prompts/supervisor/base.md"),
        _read(repo_root, "prompts/supervisor/lab-context.md"),
        _read(repo_root, "prompts/supervisor/workflow.md"),
        render_bootstrap(bootstrap),
    ]
    return "\n\n".join(sections) + "\n"


def render_worker_prompt(repo_root: Path, bootstrap: SessionBootstrap, skill_documents: list[str]) -> str:
    if not bootstrap.assigned_task:
        raise ValueError("worker bootstrap requires an assigned task")
    if len(skill_documents) != len(bootstrap.required_skill_ids):
        raise ValueError("worker prompt requires every declared skill document")
    sections = [_read(repo_root, "prompts/workers/base.md"), render_bootstrap(bootstrap)]
    sections.extend(skill_documents)
    return "\n\n".join(sections) + "\n"
