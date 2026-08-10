from __future__ import annotations

from opentgtylab_knowledge.manifest import build_manifest


def test_manifest_is_deterministic_and_covers_all_boards(repo):
    first = build_manifest(repo)
    second = build_manifest(repo)
    assert first == second
    assert len(first["records"]) == 4
    assert {record["metadata"]["board"] for record in first["records"]} == {"general", "ctf-website", "apk-reverse", "pe-reverse"}
    assert all(record["license_status"] == "unknown" for record in first["records"])


def test_case_blocker_stays_blocker(repo, event_case):
    manifest = build_manifest(repo, event_case)
    statuses = {record["status"] for record in manifest["records"] if record["kind"].startswith("case_")}
    assert "blocker" in statuses
    assert "confirmed" not in statuses
