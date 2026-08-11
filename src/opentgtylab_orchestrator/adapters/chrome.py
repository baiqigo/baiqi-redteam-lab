"""Scope-gated Chrome/browser execution adapter."""
from __future__ import annotations
import re
from dataclasses import dataclass
from typing import Any,Callable,Mapping
from ..contracts import WorkerResult,WorkerTask
from .base import AdapterStatus
_ALLOWED=frozenset({"navigate","read","network","console","screenshot"});_KEY=re.compile(r"(?i)(cookie|storage|authorization|bearer|token|password|secret|api[_-]?key|salt)");_TEXT=re.compile(r"(?i)(?:bearer\s+|authorization\s*[:=]|cookie\s*[:=]|(?:api[_-]?key|token|password|secret|salt)\s*[:=])");_MANUAL=re.compile(r"(?i)(captcha|mfa|multi[- ]factor|operator[_ -]?task|manual[_ -]?required)")
def _redact(v):
 if isinstance(v,Mapping):return {str(k):"[redacted]" if _KEY.search(str(k)) else _redact(x) for k,x in v.items()}
 if isinstance(v,(list,tuple)):return [_redact(x) for x in v]
 if isinstance(v,str):return "[redacted]" if _TEXT.search(v) else v
 return v
@dataclass
class ChromeBrowserAdapter:
 broker:Callable|None=None;context_provider:Callable|None=None;scope_gate:Callable|None=None;adapter_id:str="chrome";capabilities:tuple[str,...]=tuple(sorted(_ALLOWED))
 def __post_init__(self):self._groups={}
 def status(self):return AdapterStatus(self.adapter_id,"ready") if self.broker and self.context_provider else AdapterStatus(self.adapter_id,"external_unavailable","browser broker/context provider is not connected")
 def execute(self,task):
  status=self.status()
  if status.state!="ready":raise RuntimeError(f"adapter {self.adapter_id} is {status.state}: {status.reason}")
  action=str(task.input.get("action",task.capability)).lower()
  if action not in _ALLOWED or task.capability not in self.capabilities:raise ValueError("browser action is not allowlisted")
  context=self.context_provider(task.identity.group_id);ref=context.get("browser_ref") if isinstance(context,Mapping) else getattr(context,"browser_ref",None);ref=ref or task.identity.browser_ref
  if not ref:raise ValueError("identity requires browser_ref")
  previous=self._groups.setdefault(task.identity.group_id,str(ref))
  if previous!=str(ref):raise ValueError("identity browser_ref changed")
  params=dict(task.input.get("parameters",{}))
  if self.scope_gate is None or not self.scope_gate(task.identity.group_id,action,params):return self._result(task,"blocked","scope gate blocked",errors=({"reason":"scope_gate"},))
  params["browser_ref"]=ref;response=dict(self.broker(action,params))
  if _MANUAL.search(str(response.get("status",""))+" "+str(response.get("summary",""))):return self._result(task,"blocked","operator action required",errors=({"operator_task":"complete CAPTCHA/MFA manually"},))
  return self._result(task,str(response.get("status","ok")),str(response.get("summary",f"browser {action} completed")),observations=tuple(_redact(x) for x in response.get("observations",())),artifacts=tuple(_redact(x) for x in response.get("artifacts",())),metrics={"action":action,"dom":_redact(response.get("dom",{})),"network":_redact(response.get("network",{})),"console":_redact(response.get("console",{}))})
 def _result(self,task,status,summary,**fields):return WorkerResult(run_id=f"run-{task.task_id}",task_id=task.task_id,task_key=task.task_key,worker_id=self.adapter_id,case_revision=task.case_revision,case_state_hash=task.case_state_hash,scope_snapshot_hash=task.scope_snapshot_hash,skill_digests=task.required_skills,status=status if status in {"ok","partial","blocked","failed","cancelled"} else "failed",summary=str(_redact(summary)),identity_group=task.identity.group_id,map_revision=task.map_revision,scope_revision=task.scope_revision,lease_id=task.lease.lease_id if task.lease else "",**fields)
ChromeAdapter=ChromeBrowserAdapter
