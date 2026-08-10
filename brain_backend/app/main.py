from __future__ import annotations

import asyncio
import json
import os
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from brain_backend.app.domain import CaseRepository
from brain_backend.app.runtime import RuntimeSupervisor


REPO_ROOT = Path(os.environ.get("OPEN_TGTYLAB_ROOT", Path(__file__).resolve().parents[2])).resolve()
repository = CaseRepository(REPO_ROOT)
supervisor = RuntimeSupervisor(repository)
ACCESS_TOKEN = os.environ.get("BRAIN_ACCESS_TOKEN", "")


class CreateCaseRequest(BaseModel):
    target_url: str
    name: str | None = None
    scope: list[str] = Field(default_factory=list)
    policy_mode: Literal["interactive", "guided", "autopilot"] = "guided"
    lane: str = "web"
    objective: dict[str, object] | None = None


class CommandRequest(BaseModel):
    expected_revision: int | None = None
    idempotency_key: str = Field(min_length=8, max_length=128)
    adapter: str = "synthetic"


def require_local_token(authorization: str | None = Header(default=None)) -> None:
    if not ACCESS_TOKEN:
        return
    if authorization != f"Bearer {ACCESS_TOKEN}":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid dashboard token")


def case_or_404(case_id: str) -> dict[str, object]:
    try:
        return repository.snapshot(case_id)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


app = FastAPI(title="OpenTgtyLab Brain", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("BRAIN_CORS_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173").split(","),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type", "Last-Event-ID"],
)


@app.get("/api/v1/health")
def health() -> dict[str, object]:
    return {"status": "ok", "repo_root": str(REPO_ROOT), "api_version": "v1"}


@app.get("/api/v1/capabilities", dependencies=[Depends(require_local_token)])
def capabilities() -> dict[str, object]:
    return {"capabilities": [item.__dict__ | {"provenance": item.provenance.value} for item in supervisor.capabilities()]}


@app.get("/api/v1/cases", dependencies=[Depends(require_local_token)])
def list_cases() -> dict[str, object]:
    return {"cases": repository.list_cases()}


@app.post("/api/v1/cases", dependencies=[Depends(require_local_token)])
def create_case(body: CreateCaseRequest) -> dict[str, object]:
    try:
        return repository.create(target_url=body.target_url, name=body.name, scope=body.scope, policy_mode=body.policy_mode, lane=body.lane, objective=body.objective)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/v1/cases/{case_id}", dependencies=[Depends(require_local_token)])
def get_case(case_id: str) -> dict[str, object]:
    return case_or_404(case_id)


@app.get("/api/v1/cases/{case_id}/timeline", dependencies=[Depends(require_local_token)])
def timeline(case_id: str, after_revision: int = 0) -> dict[str, object]:
    case_or_404(case_id)
    return {"events": repository.events_after(case_id, after_revision)}


@app.get("/api/v1/cases/{case_id}/knowledge-graph", dependencies=[Depends(require_local_token)])
def knowledge_graph(case_id: str) -> dict[str, object]:
    case_or_404(case_id)
    return repository.knowledge_graph(case_id)


@app.get("/api/v1/cases/{case_id}/operational-graph", dependencies=[Depends(require_local_token)])
def operational_graph(case_id: str) -> dict[str, object]:
    case_or_404(case_id)
    return supervisor.operational_graph(case_id)


@app.get("/api/v1/cases/{case_id}/runs", dependencies=[Depends(require_local_token)])
def runs(case_id: str) -> dict[str, object]:
    case_or_404(case_id)
    return {"runs": supervisor.list_runs(case_id)}


@app.post("/api/v1/cases/{case_id}/commands/start", dependencies=[Depends(require_local_token)])
async def start_case(case_id: str, body: CommandRequest) -> dict[str, object]:
    snapshot = case_or_404(case_id)
    existing = supervisor.find_by_idempotency(case_id, body.idempotency_key)
    if existing:
        return {"run": existing.to_dict(), "idempotent": True}
    if body.expected_revision is not None and snapshot["revision"] != body.expected_revision:
        raise HTTPException(status_code=409, detail="revision conflict")
    repository.append(case_id, "brain.command.accepted", {"command": "start", "idempotency_key": body.idempotency_key, "adapter": body.adapter}, actor="brain-api", expected_revision=snapshot["revision"])
    run = await supervisor.start(case_id, body.adapter, body.idempotency_key)
    return {"run": run.to_dict(), "idempotent": False}


@app.post("/api/v1/cases/{case_id}/commands/cancel", dependencies=[Depends(require_local_token)])
async def cancel_case(case_id: str, body: CommandRequest) -> dict[str, object]:
    case_or_404(case_id)
    run = await supervisor.cancel(case_id)
    if run is None:
        raise HTTPException(status_code=409, detail="no active run")
    return {"run": run.to_dict()}


@app.get("/api/v1/cases/{case_id}/events", dependencies=[Depends(require_local_token)])
async def case_events(case_id: str, request: Request, last_event_id: str | None = Header(default=None)) -> StreamingResponse:
    case_or_404(case_id)
    try:
        cursor = int(last_event_id or 0)
    except ValueError:
        cursor = 0

    async def stream() -> AsyncIterator[str]:
        nonlocal cursor
        yield "event: brain.connected\ndata: {\"status\":\"connected\"}\n\n"
        while not await request.is_disconnected():
            events = repository.events_after(case_id, cursor)
            for event in events:
                cursor = event["revision"]
                payload = json.dumps(event, ensure_ascii=False, separators=(",", ":"))
                yield f"id: {cursor}\ndata: {payload}\n\n"
            yield ": heartbeat\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
