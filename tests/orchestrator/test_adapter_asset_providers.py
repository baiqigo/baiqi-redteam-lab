from __future__ import annotations
import pytest
from opentgtylab_orchestrator.adapters.asset_providers import ARLAssetProvider,FOFAAssetProvider
def test_passive_provider_unavailable_dedupe_and_quota():
 assert ARLAssetProvider().query("example.com").status=="external_unavailable"
 provider=FOFAAssetProvider(lambda q,**k:{"results":[{"asset":"a.example","ip":"192.0.2.1"},{"asset":"a.example","ip":"192.0.2.1"}]},quota_limit=1)
 result=provider.query("domain=example");assert result.result_count==1 and result.query_hash and provider.query("again").status=="quota_exhausted"
def test_passive_provider_rejects_sensitive():
 with pytest.raises(ValueError):FOFAAssetProvider(lambda q,**k:{"results":[{"asset":"a","api_key":"secret"}]}).query("x")
