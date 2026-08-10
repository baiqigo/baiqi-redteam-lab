from pathlib import Path


def test_brain_repository_creates_hash_chained_case(tmp_path):
    from brain_backend.app.domain.case_repository import CaseRepository

    repository = CaseRepository(tmp_path)
    snapshot = repository.create(
        target_url="https://Example.test/path/",
        name="Example Case",
        scope=["https://example.test"],
        policy_mode="guided",
    )

    assert snapshot["case_id"] == "example-case"
    assert snapshot["state"]["scope"]["targets"] == ["https://example.test"]
    assert snapshot["revision"] == 2
    assert (tmp_path / "cases" / "example-case" / "workflow.events.jsonl").exists()


def test_brain_repository_rejects_url_credentials(tmp_path):
    from brain_backend.app.domain.case_repository import CaseRepository
    import pytest

    with pytest.raises(ValueError, match="credentials"):
        CaseRepository(tmp_path).create(
            target_url="https://user:secret@example.test",
            name="case",
            scope=[],
            policy_mode="guided",
        )


def test_brain_graph_keeps_case_provenance(tmp_path):
    from brain_backend.app.domain.case_repository import CaseRepository

    repository = CaseRepository(tmp_path)
    repository.create(target_url="https://example.test", name="case", scope=[], policy_mode="guided")
    repository.append("case", "hypothesis.added", {"id": "h1", "claim": "check route"})
    graph = repository.knowledge_graph("case")

    assert any(node["kind"] == "hypothesis" for node in graph["nodes"])
    assert all(edge["provenance"] == "case_evidence" for edge in graph["edges"])
