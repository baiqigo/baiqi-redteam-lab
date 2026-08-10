from __future__ import annotations

import subprocess
import sys

import pytest

from opentgtylab_knowledge.contracts import QuerySpec
from opentgtylab_knowledge.gateway import KnowledgeGateway


def test_search_is_bounded_and_deterministic(repo):
    gateway = KnowledgeGateway(repo)
    result = gateway.dispatch(QuerySpec(operation="search", query="general signal", limit=1))
    assert result["total"] >= 1
    assert len(result["results"]) == 1


def test_graph_without_node_returns_only_summary(repo):
    result = KnowledgeGateway(repo).dispatch(QuerySpec(operation="graph", limit=1))
    assert "summary" in result
    assert "graph" not in result


def test_gateway_rejects_mutation_and_bad_bounds(repo):
    gateway = KnowledgeGateway(repo)
    with pytest.raises(ValueError):
        gateway.dispatch(QuerySpec(operation="mutate"))
    with pytest.raises(ValueError):
        gateway.dispatch(QuerySpec(operation="search", limit=101))
    with pytest.raises(ValueError):
        gateway.dispatch(QuerySpec(operation="graph", depth=4))


def test_cli_rejects_case_escape_and_output_outside_derived_root(repo):
    root = __import__("pathlib").Path(__file__).resolve().parents[2]
    command = [sys.executable, str(root / "scripts" / "knowledge_query.py"), "--repo-root", str(repo)]
    escaped = subprocess.run(command + ["--case", "../outside", "manifest"], capture_output=True, text=True)
    assert escaped.returncode == 2
    assert "escapes" in escaped.stderr
    outside = subprocess.run(command + ["--output", str(repo / "outside.json"), "manifest"], capture_output=True, text=True)
    assert outside.returncode == 2
    assert "data/knowledge" in outside.stderr
