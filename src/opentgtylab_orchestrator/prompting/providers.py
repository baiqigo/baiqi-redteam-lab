"""Thin provider format adapters for generated prompt content."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

MANAGED_PREFIX = "open-tgtylab:managed-prompt"


@dataclass(frozen=True)
class PromptArtifact:
    provider: str
    path_hint: str
    content: str
    source_digest: str


def _digest(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def adapt_prompt(provider: str, content: str) -> PromptArtifact:
    digest = _digest(content)
    marker = f"<!-- {MANAGED_PREFIX} provider={provider} source={digest} -->"
    if provider == "claude-code":
        return PromptArtifact(provider, ".claude/CLAUDE.md", f"{marker}\n{content}", digest)
    if provider in {"codex", "opencode", "generic"}:
        heading = f"# {MANAGED_PREFIX} provider={provider} source={digest}"
        hint = {"codex": "AGENTS.md", "opencode": "AGENTS.md", "generic": "supervisor-prompt.md"}[provider]
        return PromptArtifact(provider, hint, f"{heading}\n\n{content}", digest)
    raise ValueError(f"unsupported prompt provider: {provider}")


def is_managed(content: str) -> bool:
    first_line = content.splitlines()[0] if content.splitlines() else ""
    return MANAGED_PREFIX in first_line
