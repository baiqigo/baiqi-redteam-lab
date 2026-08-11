from __future__ import annotations
import re
from collections.abc import Callable,Mapping
from typing import Any
from ..contracts import WorkerResult,WorkerTask
Broker=Callable[[str,dict[str,Any]],Mapping[str,Any]]
CAPABILITY_TO_TOOL={"web.recon.surface":"hunter_fast_recon","web.recon.subdomain":"hunter_subdomain","web.recon.tech":"hunter_tech_detect","web.scan.ports":"hunter_port_scan"};PARAMETERS={"target","targets","scope","headers","ports","case_slug","timeout_seconds"};SENSITIVE_KEYS=re.compile(r"(?:token|secret|password|passwd|api[_-]?key|authorization|cookie|session|salt|private[_-]?key)",re.I);SENSITIVE_VALUE=re.compile(r"(?:bearer\s+|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.|sk-[A-Za-z0-9_-]{12,})",re.I)
def _sensitive(v):
 if isinstance(v,Mapping):return any(SENSITIVE_KEYS.search(str(k)) or _sensitive(x) for k,x in v.items())
 if isinstance(v,(list,tuple)):return any(_sensitive(x) for x in v)
 return isinstance(v,str) and bool(SENSITIVE_VALUE.search(v))
class HunterAdapter:
 worker_id="hunter-compact-gateway";cli="generic";capabilities=tuple(sorted(CAPABILITY_TO_TOOL))
 def __init__(self,broker):self._broker=broker
 def status(self):
  try:
   value=self._broker("hunter_healthcheck",{});return {"status":"external_unavailable" if value.get("available",True) is False or value.get("status") in {"unavailable","error"} else "ready"}
  except Exception:return {"status":"external_unavailable"}
 def execute(self,task):
  tool=CAPABILITY_TO_TOOL.get(task.capability)
  if tool is None:raise ValueError(f"unknown capability: {task.capability}")
  unknown=set(task.input)-PARAMETERS
  if unknown:raise ValueError(f"unknown parameter: {sorted(unknown)[0]}")
  try:raw=self._broker(tool,dict(task.input))
  except Exception:return self._result(task,"blocked","Hunter gateway unavailable",errors=({"code":"external_unavailable"},))
  if _sensitive(raw):return self._result(task,"failed","Hunter output rejected",errors=({"code":"sensitive_output_rejected"},))
  status=str(raw.get("status","ok"));status=status if status in {"ok","partial","blocked","failed","cancelled"} else "failed"
  return self._result(task,status,str(raw.get("summary",""))[:2000],observations=tuple(dict(x) for x in raw.get("observations",()) if isinstance(x,Mapping)))
 def _result(self,task,status,summary,*,observations=(),errors=()):
  return WorkerResult(run_id=f"hunter:{task.task_id}",task_id=task.task_id,task_key=task.task_key,worker_id=self.worker_id,case_revision=task.case_revision,case_state_hash=task.case_state_hash,scope_snapshot_hash=task.scope_snapshot_hash,skill_digests=task.required_skills,status=status,summary=summary,identity_group=task.identity.group_id,map_revision=task.map_revision,scope_revision=task.scope_revision,lease_id=task.lease.lease_id if task.lease else "",observations=tuple(observations),errors=tuple(errors))
