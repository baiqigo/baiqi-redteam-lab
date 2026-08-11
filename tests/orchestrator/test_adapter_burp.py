from __future__ import annotations
import pytest
from opentgtylab_orchestrator.adapters.burp import BurpAdapter,BurpAdapterError
class Broker:
 def execute(self,action,request):return {"status":"ok","response_status":200,"headers":{"Content-Type":"text/plain","Set-Cookie":"secret"},"response_body":"private","artifact_refs":["artifact://1"]}
def req(**changes):
 value={"url":"https://api.example.test/v1","method":"GET","identity":"analyst","scope":("api.example.test",),"body":"password=secret"};value.update(changes);return value
def test_burp_redacted_and_scoped():
 result=BurpAdapter(Broker()).run("baseline",req());assert result["status"]=="ok" and result["header_names"]==["content-type"] and "private" not in str(result)
 with pytest.raises(BurpAdapterError):BurpAdapter(Broker()).run("baseline",req(url="https://evil-api.example.test"))
def test_burp_unavailable_and_unknown_action():
 assert BurpAdapter(None).run("capture",req())["status"]=="bridge_unavailable"
 with pytest.raises(BurpAdapterError):BurpAdapter(Broker()).run("shell",req())
