from __future__ import annotations

import json
from pathlib import Path

from opentgtylab_knowledge.parsers import markdown_sections, parse_cached_source
from opentgtylab_knowledge.sources import CachedSource, SourceSpec, load_registry, source_set_digest


def test_registry_loads_and_has_external_sources():
    root = Path(__file__).resolve().parents[2]
    sources = load_registry(root / "knowledge-sources" / "registry.json")
    assert any(item.source_id == "wafw00f-signatures" for item in sources)
    assert any(item.source_id == "vulnerability-wiki-poc" for item in sources)
    assert source_set_digest(sources) == source_set_digest(sources)


def test_markdown_sections_preserve_heading_provenance():
    sections = markdown_sections("# SSRF\ntext\n## Oracle\ncallback")
    assert [item.title for item in sections] == ["SSRF", "Oracle"]
    assert sections[1].heading_path == ("SSRF", "Oracle")


def test_parse_waf_signature_into_machine_readable_record(tmp_path: Path):
    root = tmp_path / "waf" / "deadbeef"
    plugin = root / "wafw00f" / "plugins" / "cloudflare.py"
    plugin.parent.mkdir(parents=True)
    plugin.write_text("NAME = 'Cloudflare'\ndef is_waf():\n return 'CF-RAY' in headers", encoding="utf-8")
    spec = SourceSpec("wafw00f-signatures", "github_python", "EnableSecurity/wafw00f", "main", "BSD-3-Clause", "structured", "wafw00f_python", ("wafw00f/plugins/*.py",), ("waf",), 10, 10000)
    from opentgtylab_knowledge.sources import CachedSource
    source = CachedSource(spec, "deadbeef", root, "tree", (plugin,))
    records = parse_cached_source(source)
    assert len(records) == 1
    assert records[0].kind == "waf_fingerprint"
    assert records[0].metadata["waf_vendor"] == "Cloudflare"
