from __future__ import annotations

import pytest

from opentgtylab_orchestrator.adapters.network import DNSBaselineAdapter, HTTPBaselineAdapter, ScopeBlocked


class Resolver:
    def resolve(self, host, rtype, lifetime=None, timeout=None):
        return {"A": ["192.0.2.10"], "AAAA": ["2001:db8::10"], "CNAME": ["alias.example."], "MX": [{"preference": 10, "exchange": "mail.example."}], "TXT": ['"v=spf1 -all"'], "NS": ["ns1.example."]}[rtype]


def scope(**extra): return {"target_allowed": True, "targets": ["example.test"], **extra}


def test_dns_normalizes_and_handles_timeout_unavailable():
    result = DNSBaselineAdapter(Resolver()).run("Example.Test.", scope=scope())
    assert result.status == "ok" and {item["name"] for item in result.observations} == {"A", "AAAA", "CNAME", "MX", "TXT", "NS"}
    class Slow:
        def resolve(self, *args, **kwargs): raise TimeoutError()
    assert DNSBaselineAdapter(Slow()).run("example.test", scope=scope()).status == "blocked"
    assert DNSBaselineAdapter().run("example.test", scope=scope()).status == "unavailable"


def test_dns_scope_and_identity():
    with pytest.raises(ScopeBlocked): DNSBaselineAdapter(Resolver()).run("elsewhere.test", scope=scope())
    with pytest.raises(ScopeBlocked): DNSBaselineAdapter(Resolver()).run("example.test", scope=scope(identities=["analyst"]), identity="other")


class Response:
    status_code=200; headers={"Content-Type":"text/plain","Server":"fixture","Authorization":"Bearer secret","Set-Cookie":"session=secret"}; content=b"fixture-body"; history=[{"status":301,"url":"http://example.test/","location":"/final"}]
class Client:
    def request(self, url, **kwargs): return Response()


def test_http_compact_redacted_baseline():
    value = HTTPBaselineAdapter(Client()).run("http://example.test/", scope=scope()).observations[0]["value"]
    assert value["status"] == 200 and value["headers"] == {"content-type":"text/plain","server":"fixture"}
    assert value["body_sha256"] and "fixture-body" not in str(value)


def test_http_scope_timeout_and_unavailable():
    with pytest.raises(ScopeBlocked): HTTPBaselineAdapter(Client()).run("https://other.test/", scope=scope())
    class Slow:
        def request(self, *args, **kwargs): raise TimeoutError()
    assert HTTPBaselineAdapter(Slow()).run("http://example.test/", scope=scope()).status == "blocked"
    assert HTTPBaselineAdapter().run("http://example.test/", scope=scope()).status == "unavailable"
