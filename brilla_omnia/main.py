from __future__ import annotations

import os
import secrets
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from brilla_omnia.core import OmniaCore, ApprovalRequired, PermissionDenied
from brilla_omnia.connectors.openai_compatible import OpenAICompatibleConnector

APP_KEY = os.getenv("OMNIA_API_KEY", "")
CREATOR_ID = os.getenv("OMNIA_CREATOR_ID", "creator")
core = OmniaCore(os.getenv("OMNIA_DB_PATH", "data/omnia.db"), creator_id=CREATOR_ID)
connector = OpenAICompatibleConnector(int(os.getenv("OMNIA_REQUEST_TIMEOUT", "45")))
app = FastAPI(title="BRILLA OMNIA", version="0.1.0", description="Authorized multi-AI registry and orchestration service")


def auth(x_omnia_key: str | None = Header(default=None, alias="X-OMNIA-KEY")):
    if not APP_KEY or not x_omnia_key or not secrets.compare_digest(x_omnia_key, APP_KEY):
        raise HTTPException(status_code=401, detail="Invalid or missing OMNIA API key")


def creator(x_creator_id: str | None = Header(default=None, alias="X-CREATOR-ID")) -> str:
    if not x_creator_id or not secrets.compare_digest(x_creator_id, CREATOR_ID):
        raise HTTPException(status_code=403, detail="Creator authorization required")
    return x_creator_id


class ProviderInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    model: str = Field(min_length=1, max_length=120)
    endpoint: str = Field(min_length=10, max_length=500)
    api_key_env: str = Field(pattern=r"^[A-Z][A-Z0-9_]{2,100}$")
    capabilities: list[str] = Field(min_length=1, max_length=30)


class TaskInput(BaseModel):
    prompt: str = Field(min_length=1, max_length=12000)
    capability: str = Field(min_length=1, max_length=80)


class MemoryInput(BaseModel):
    content: str = Field(min_length=1, max_length=20000)
    category: str = Field(default="general", max_length=80)


class PolicyInput(BaseModel):
    allow_auto_execution: bool = False


@app.get("/")
def health():
    return core.status()


@app.get("/omnia/providers", dependencies=[Depends(auth)])
def list_providers(capability: str | None = None):
    if capability:
        return {"providers": core.discover_providers(capability)}
    with core._lock:
        rows = core._conn.execute("SELECT * FROM providers ORDER BY name").fetchall()
    return {"providers": [core._provider_dict(row) for row in rows]}


@app.post("/omnia/providers", dependencies=[Depends(auth)])
def register_provider(item: ProviderInput, actor: str = Depends(creator)):
    try:
        return {"ok": True, "provider": core.register_provider(**item.model_dump(), actor=actor)}
    except (ValueError, PermissionDenied) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/omnia/tasks", dependencies=[Depends(auth)])
def create_task(item: TaskInput, x_requester: str = Header(default="creator", alias="X-REQUESTER")):
    return {"ok": True, "task": core.create_task(item.prompt, capability=item.capability, requester=x_requester)}


@app.post("/omnia/tasks/{task_id}/approve", dependencies=[Depends(auth)])
def approve_task(task_id: str, actor: str = Depends(creator)):
    try:
        return core.approve_task(task_id, actor=actor)
    except PermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=404 if isinstance(exc, KeyError) else 409, detail=str(exc)) from exc


@app.post("/omnia/tasks/{task_id}/execute", dependencies=[Depends(auth)])
def execute_task(task_id: str, actor: str = Depends(creator)):
    try:
        plan = core.authorize_execution(task_id, actor=actor)
    except ApprovalRequired as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (KeyError, ValueError, PermissionDenied) as exc:
        raise HTTPException(status_code=403 if isinstance(exc, PermissionDenied) else 409, detail=str(exc)) from exc
    try:
        result = connector.complete(endpoint=plan["endpoint"], model=plan["model"],
                                    api_key_env=plan["api_key_env"], prompt=core.get_task(task_id)["prompt"])
        return {"ok": True, "task": core.record_execution(task_id, actor=actor, result=result)}
    except Exception as exc:
        core.record_execution(task_id, actor=actor, error=str(exc))
        raise HTTPException(status_code=502, detail="Provider execution failed; see audit record") from exc


@app.get("/omnia/tasks/{task_id}", dependencies=[Depends(auth)])
def get_task(task_id: str):
    task = core.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"task": task}


@app.post("/omnia/memory", dependencies=[Depends(auth)])
def save_memory(item: MemoryInput, actor: str = Depends(creator)):
    return {"ok": True, "memory": core.save_memory(item.content, category=item.category, actor=actor)}


@app.get("/omnia/memory", dependencies=[Depends(auth)])
def search_memory(q: str, limit: int = 10):
    return {"memory": core.search_memory(q, limit)}


@app.get("/omnia/audit", dependencies=[Depends(auth), Depends(creator)])
def audit(limit: int = 100):
    return {"events": core.audit_events(limit)}


@app.put("/omnia/policy", dependencies=[Depends(auth)])
def update_policy(item: PolicyInput, actor: str = Depends(creator)):
    try:
        return core.set_policy("global", allow_auto_execution=item.allow_auto_execution, actor=actor)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
