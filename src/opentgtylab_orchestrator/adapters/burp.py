"""Typed, scope-bound adapter for the external Burp bridge."""
from __future__ import annotations
import hashlib, json, re, time
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Protocol
from urllib.parse import urlsplit
ACTIONS=frozenset({"baseline","replay","capture"}); _METHODS=frozenset({"GET","HEAD","POST","PUT","PATCH","DELETE","OPTIONS"}); _SECRET_NAME=re.compile(r"(?:authorization|proxy-authorization|cookie|set-cookie|token|secret|password|passwd|api[-_]?key|signature|jwt|session)",re.I)
class BurpBridge(Protocol):
 def execute(self,action:str,request:Mapping[str,Any])->Mapping[str,Any]:...
class BurpAdapterError(ValueError): pass
class BurpBridgeUnavailable(RuntimeError): pass
@dataclass(frozen=True)
class BurpRequest:
 url:str; method:str="GET"; identity:str=""; scope:tuple[str,...]=(); headers:Mapping[str,str]|None=None; body:str|bytes|None=None
def _hash(value):
 raw=b"" if value is None else value if isinstance(value,bytes) else value.encode() if isinstance(value,str) else json.dumps(value,sort_keys=True,separators=(",",":"),default=str).encode(); return hashlib.sha256(raw).hexdigest()
def _in_scope(url,scope):
 parsed=urlsplit(url); host=parsed.hostname
 if parsed.scheme not in {"http","https"} or not host:return False
 host=host.lower().rstrip(".")
 for entry in scope:
  candidate=entry.strip().lower().rstrip(".")
  if not candidate:continue
  if "://" in candidate:
   p=urlsplit(candidate)
   if p.scheme!=parsed.scheme or p.hostname!=host or (p.port and p.port!=parsed.port):continue
   if p.path not in ("","/") and not parsed.path.startswith(p.path.rstrip("/")+"/"):continue
   return True
  if candidate.startswith("*.") and host.endswith("."+candidate[2:]) and host!=candidate[2:]:return True
  if host==candidate:return True
 return False
def _safe_headers(value): return sorted({str(k).lower() for k in value if not _SECRET_NAME.search(str(k))}) if isinstance(value,Mapping) else []
class BurpAdapter:
 def __init__(self,broker,*,scope=()):self._broker=broker;self._scope=tuple(scope)
 def run(self,action,request):
  if action not in ACTIONS:raise BurpAdapterError(f"unknown Burp action: {action}")
  req=self._coerce(request)
  if req.method not in _METHODS or not req.identity:raise BurpAdapterError("unsupported method or missing identity")
  if not req.scope or not _in_scope(req.url,req.scope) or (self._scope and not _in_scope(req.url,self._scope)):raise BurpAdapterError("request is outside scope")
  if self._broker is None:return {"status":"bridge_unavailable","action":action}
  payload={"url":req.url,"method":req.method,"identity":req.identity,"headers":dict(req.headers or {}),"body":req.body};started=time.monotonic()
  try: raw=self._broker.execute(action,payload) if hasattr(self._broker,"execute") else self._broker(action,payload)
  except (ConnectionError,TimeoutError,OSError) as exc:return {"status":"bridge_unavailable","action":action,"error":type(exc).__name__}
  if not isinstance(raw,Mapping):raise BurpBridgeUnavailable("bridge returned non-mapping")
  response=raw.get("response") if isinstance(raw.get("response"),Mapping) else {}; body=response.get("body",raw.get("response_body"))
  return {"status":str(raw.get("status","ok")),"request_hash":_hash({"url":req.url,"method":req.method,"body":req.body}),"response_hash":_hash(body),"response_status":response.get("status",raw.get("response_status")),"header_names":_safe_headers(response.get("headers",raw.get("headers",{}))),"artifact_refs":[str(x) for x in raw.get("artifact_refs",raw.get("artifacts",())) if isinstance(x,(str,int))],"timing_ms":round((time.monotonic()-started)*1000,3)}
 @staticmethod
 def _coerce(value):
  if isinstance(value,BurpRequest):return value
  if not isinstance(value,Mapping):raise BurpAdapterError("request must be mapping")
  try:return BurpRequest(str(value["url"]),str(value.get("method","GET")).upper(),str(value["identity"]),tuple(str(x) for x in value["scope"]),value.get("headers"),value.get("body"))
  except (KeyError,TypeError):raise BurpAdapterError("url, identity, and scope are required") from None
