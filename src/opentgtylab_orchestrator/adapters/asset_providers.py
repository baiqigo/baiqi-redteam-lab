"""Passive ARL and FOFA asset-provider adapters."""
from __future__ import annotations
import hashlib
from dataclasses import dataclass
from datetime import datetime,timezone
from typing import Any,Callable,Mapping
_SENSITIVE={"api_key","apikey","access_token","auth_token","authorization","client_secret","password","passwd","secret","token","private_key"}
def _sensitive(v,key=""):
 if key.lower().replace("-","_") in _SENSITIVE:return True
 if isinstance(v,Mapping):return any(_sensitive(x,str(k)) for k,x in v.items())
 if isinstance(v,(list,tuple)):return any(_sensitive(x) for x in v)
 return False
def _freeze(v):
 if isinstance(v,Mapping):return tuple(sorted((str(k),_freeze(x)) for k,x in v.items()))
 if isinstance(v,list):return tuple(_freeze(x) for x in v)
 return v
@dataclass(frozen=True)
class AssetObservation:
 asset:str;source:str;observed_at:str;ownership:str|None=None;scope:str|None=None;attributes:tuple[tuple[str,Any],...]=()
 def to_dict(self):return {"asset":self.asset,"source":self.source,"observed_at":self.observed_at,"ownership":self.ownership,"scope":self.scope,"attributes":dict(self.attributes)}
@dataclass(frozen=True)
class ProviderResult:
 source:str;status:str;query_hash:str;observed_at:str;quota:dict[str,int];result_count:int;observations:tuple[AssetObservation,...]=();credentials_ref:str|None=None
 def to_dict(self):return {"source":self.source,"status":self.status,"query_hash":self.query_hash,"observed_at":self.observed_at,"quota":dict(self.quota),"result_count":self.result_count,"observations":[x.to_dict() for x in self.observations],"credentials_ref":self.credentials_ref}
class _PassiveProvider:
 source="provider"
 def __init__(self,client:Callable[...,Any]|None=None,*,env_ref=None,quota_limit=None):
  self.client=client;self.env_ref=env_ref;self.quota_limit=(100 if client is not None else 0) if quota_limit is None else quota_limit;self._used=0
  if self.quota_limit<0:raise ValueError("quota_limit must be non-negative")
 def query(self,query,*,ownership=None,scope=None):
  digest=hashlib.sha256(query.encode()).hexdigest();ts=datetime.now(timezone.utc).isoformat().replace("+00:00","Z");remaining=max(0,self.quota_limit-self._used);quota={"limit":self.quota_limit,"used":self._used,"remaining":remaining}
  if self.client is None:return ProviderResult(self.source,"external_unavailable",digest,ts,quota,0,credentials_ref=self.env_ref)
  if remaining<=0:return ProviderResult(self.source,"quota_exhausted",digest,ts,quota,0,credentials_ref=self.env_ref)
  raw=self.client(query,ownership=ownership,scope=scope)
  if _sensitive(raw):raise ValueError("sensitive fields are not accepted")
  rows=raw.get("results",raw) if isinstance(raw,Mapping) else raw
  if rows is None:rows=[]
  if not isinstance(rows,(list,tuple)):raise ValueError("provider results must be sequence")
  observations=[];seen=set()
  for row in rows:
   if isinstance(row,str):row={"asset":row}
   if not isinstance(row,Mapping) or not row.get("asset"):continue
   identity=_freeze(row)
   if identity in seen:continue
   seen.add(identity);attrs=tuple(sorted((str(k),v) for k,v in row.items() if k not in {"asset","ownership","scope"}));observations.append(AssetObservation(str(row["asset"]),self.source,ts,row.get("ownership",ownership),scope,attrs))
   if len(observations)>=remaining:break
  self._used+=len(observations);quota={"limit":self.quota_limit,"used":self._used,"remaining":self.quota_limit-self._used};return ProviderResult(self.source,"ok",digest,ts,quota,len(observations),tuple(observations),self.env_ref)
class ARLAssetProvider(_PassiveProvider):source="arl"
class FOFAAssetProvider(_PassiveProvider):source="fofa"
