from __future__ import annotations

from pathlib import Path

from opentgtylab_knowledge.case_profile import build_case_profile
from opentgtylab_knowledge.snippet_resolve import attach_snippets, resolve_snippet


def test_case_profile_extracts_legacy_surface_signals(event_case: Path):
    (event_case / "state.json").write_text(
        '{"slug":"demo","observations":["springboot_marker","waf_signal_cloudflare","rate_limit_429"],"surface":{"xhr_fetch":{"method":"GET","endpoints":["/api/preview"]},"api_parameter_map":{"preview":["url","key"]}},"blockers":["rate_limit_429"]}',
        encoding="utf-8",
    )
    (event_case / "workflow.events.jsonl").unlink()
    profile = build_case_profile(event_case)
    assert profile["source_kind"] == "legacy_state"
    assert "spring-boot" in profile["stacks"]
    assert "waf_block" in profile["signals"]
    assert profile["endpoints"][0]["parameters"] == ["url", "key"]
    assert "url" in profile["interesting_parameters"]
    assert "/api/preview" not in profile["knowledge_query"]
    assert "spring-boot" in profile["knowledge_query"]
    # Free-text/noise blockers must not dominate the retrieval query.
    assert "rate_limit_429" not in profile["knowledge_query"] or "rate_limit" in profile["signals"]


def test_case_profile_reads_observations_add_and_normalizes_param_map(event_case: Path):
    (event_case / "state.json").write_text(
        """{
          "slug":"shop",
          "observations_add":["stack_laravel","stack_vue_spa_ajax","vuln_unauth_orderInfo_idor","vuln_slider_hardcoded_key"],
          "blockers":["Hunter JS analyzer errored on root URL; switch to direct confirmed static bundle analysis"],
          "surface":{
            "xhr_fetch":{"method":"GET","endpoints":["/ajax/orderInfo","/fofaapi/v1/validate-key"]},
            "api_parameter_map":{"orderInfo":["id"],"validate_key":["key"]}
          }
        }""",
        encoding="utf-8",
    )
    (event_case / "workflow.events.jsonl").unlink()
    profile = build_case_profile(event_case)
    assert "laravel" in profile["stacks"]
    assert "numeric_object_id" in profile["signals"]
    assert any(item["path"] == "/ajax/orderInfo" and item["parameters"] == ["id"] for item in profile["endpoints"])
    assert any(item["path"].endswith("validate-key") and "key" in item["parameters"] for item in profile["endpoints"])
    assert "Hunter JS analyzer" not in profile["knowledge_query"]
    assert "laravel" in profile["knowledge_query"]
    # Product-ish stack tokens may appear in stacks, but query prefers known stacks.
    assert "id" in profile["interesting_parameters"] or "key" in profile["interesting_parameters"]
    assert "cost leak" not in profile["knowledge_query"]


def test_resolve_snippet_reads_cached_source(tmp_path: Path):
    root = tmp_path
    source = root / "data" / "knowledge" / "sources" / "demo-source" / "abc123" / "notes"
    source.mkdir(parents=True)
    (source / "guide.md").write_text("# Title\n\nline2\nline3 secret payload\nline4\n", encoding="utf-8")
    snippet = resolve_snippet(
        root,
        source_id="demo-source",
        source_commit="abc123",
        source_path="notes/guide.md",
        line_start=3,
        line_end=4,
    )
    assert "secret payload" in snippet
    rows = attach_snippets(
        [
            {
                "source_id": "demo-source",
                "source_commit": "abc123",
                "source_path": "notes/guide.md",
                "metadata": {"line_start": 3, "line_end": 4},
                "title": "guide",
            }
        ],
        root,
    )
    assert "secret payload" in rows[0]["snippet"]
