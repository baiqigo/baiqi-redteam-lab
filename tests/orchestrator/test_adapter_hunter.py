from __future__ import annotations
import pytest
from opentgtylab_orchestrator.adapters.hunter import HunterAdapter
from opentgtylab_orchestrator.contracts import WorkerTask
def task(capability="web.recon.surface",input=None):return WorkerTask("wf",1,capability,input or {"target":"https://lab.local","scope":{"target_allowed":True}},2,"a"*64,"b"*64,{"web.recon":"c"*64},"task-1")
def test_hunter_normalizes_and_validates():
 calls=[]
 def broker(tool,args):calls.append((tool,args));return {"status":"ok","summary":"mapped","observations":[{"kind":"technology","value":"nginx"}]}
 result=HunterAdapter(broker).execute(task());assert calls[0][0]=="hunter_fast_recon" and result.status=="ok";result.validate_against(task())
def test_hunter_rejects_unknown_and_sensitive():
 with pytest.raises(ValueError):HunterAdapter(lambda *_:{}).execute(task("unknown"))
 result=HunterAdapter(lambda *_:{"status":"ok","observations":[{"api_key":"secret"}]}).execute(task());assert result.status=="failed" and "secret" not in str(result.to_dict())
