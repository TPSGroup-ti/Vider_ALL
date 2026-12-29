# -*- coding: utf-8 -*-
"""Brilla AI Agent Engine — isolated, persistent REST service."""
from __future__ import annotations

import json
import os
import re
import secrets
import socket
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse
from ipaddress import ip_address

import requests
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

APP_NAME = "Brilla AI Agent Engine"
DB_PATH = os.getenv("AGENT_DB_PATH", "data/agent.db")
API_KEY = os.getenv("AGENT_API_KEY", "")
REQUEST_TIMEOUT = int(os.getenv("AGENT_REQUEST_TIMEOUT", "30"))
MAX_RESPONSE_BYTES = 1_000_000

app = FastAPI(title=APP_NAME, version="2.0.0")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def db() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


@app.on_event("startup")
def initialize() -> None:
    if not API_KEY:
        raise RuntimeError("Set AGENT_API_KEY before starting this service.")
    with db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS tools (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS memories (
            id TEXT PRIMARY KEY, content TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'general', created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tasks (
            id TEXT PRIMARY KEY, prompt TEXT NOT NULL, tool_id TEXT,
            status TEXT NOT NULL, payload TEXT NOT NULL DEFAULT '{}',
            result TEXT, error TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_memories_category ON memories(category);
        CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
        CREATE TABLE IF NOT EXISTS coding_jobs (
            id TEXT PRIMARY KEY, prompt TEXT NOT NULL, status TEXT NOT NULL,
            result TEXT, error TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_coding_jobs_status ON coding_jobs(status, created_at);
        """)


def authorize(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> None:
    if not x_api_key or not secrets.compare_digest(x_api_key, API_KEY):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


class ToolInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    url: str = Field(min_length=1, max_length=2048)
    description: str = Field(default="", max_length=500)


class MemoryInput(BaseModel):
    content: str = Field(min_length=1, max_length=20000)
    category: str = Field(default="general", max_length=80)


class ThinkInput(BaseModel):
    prompt: str = Field(min_length=1, max_length=10000)


class ExecuteInput(BaseModel):
    task_id: str
    payload: dict[str, Any] = Field(default_factory=dict)


class ApproveTaskInput(BaseModel):
    payload: dict[str, Any] = Field(default_factory=dict)


class CodingJobInput(BaseModel):
    prompt: str = Field(min_length=1, max_length=10000)


class CodingJobResultInput(BaseModel):
    status: str
    result: str = Field(default="", max_length=12000)
    error: str = Field(default="", max_length=2000)


def validate_tool_url(raw: str) -> str:
    parsed = urlparse(raw)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise HTTPException(status_code=400, detail="Tool URL must be an HTTPS URL without embedded credentials.")
    host = parsed.hostname.lower().rstrip(".")
    if host in {"localhost", "localhost.localdomain"}:
        raise HTTPException(status_code=400, detail="Localhost tool URLs are not allowed.")
    try:
        addresses = {ip_address(host)}
    except ValueError:
        try:
            addresses = {ip_address(item[4][0]) for item in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
        except socket.gaierror:
            raise HTTPException(status_code=400, detail="Tool hostname could not be resolved.")
    if not addresses or any(not address.is_global for address in addresses):
        raise HTTPException(status_code=400, detail="Private and non-public IP addresses are not allowed.")
    allowed = {h.strip().lower() for h in os.getenv("AGENT_ALLOWED_TOOL_HOSTS", "").split(",") if h.strip()}
    if allowed and host not in allowed:
        raise HTTPException(status_code=403, detail="Tool host is not in AGENT_ALLOWED_TOOL_HOSTS.")
    return raw


@app.get("/")
def health():
    return {"name": APP_NAME, "version": "2.0.0", "status": "online", "integration": "Brilla/Vider"}


@app.get("/agent/tools", dependencies=[Depends(authorize)])
def list_tools():
    with db() as conn:
        rows = conn.execute("SELECT * FROM tools ORDER BY created_at DESC").fetchall()
    return {"ok": True, "tools": [dict(row) for row in rows]}


@app.post("/agent/tool/register", dependencies=[Depends(authorize)])
def register_tool(item: ToolInput):
    url = validate_tool_url(item.url)
    tool_id = "tool_" + uuid.uuid4().hex[:12]
    with db() as conn:
        conn.execute("INSERT INTO tools VALUES (?, ?, ?, ?, ?)",
                     (tool_id, item.name, url, item.description, now()))
    return {"ok": True, "tool_id": tool_id}


@app.post("/agent/memory/save", dependencies=[Depends(authorize)])
def save_memory(item: MemoryInput):
    memory_id = "mem_" + uuid.uuid4().hex[:12]
    with db() as conn:
        conn.execute("INSERT INTO memories VALUES (?, ?, ?, ?)",
                     (memory_id, item.content, item.category, now()))
    return {"ok": True, "memory_id": memory_id}


@app.get("/agent/memory/list", dependencies=[Depends(authorize)])
def list_memory(category: str | None = None, limit: int = 100):
    limit = max(1, min(limit, 500))
    with db() as conn:
        if category:
            rows = conn.execute("SELECT * FROM memories WHERE category=? ORDER BY created_at DESC LIMIT ?",
                                (category, limit)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM memories ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return {"ok": True, "memory": [dict(row) for row in rows]}


@app.post("/agent/think", dependencies=[Depends(authorize)])
def think(item: ThinkInput):
    prompt = item.prompt.strip()
    tokens = {t for t in re.findall(r"[\w-]{3,}", prompt.lower())}
    with db() as conn:
        tools = conn.execute("SELECT * FROM tools ORDER BY created_at DESC").fetchall()
        memories = conn.execute("SELECT * FROM memories ORDER BY created_at DESC LIMIT 500").fetchall()
        scored = []
        for tool in tools:
            terms = set(re.findall(r"[\w-]{3,}", (tool["name"] + " " + tool["description"]).lower()))
            score = len(tokens & terms)
            if score:
                scored.append((score, tool))
        selected = max(scored, key=lambda x: x[0])[1] if scored else None
        related = []
        for memory in memories:
            content_terms = set(re.findall(r"[\w-]{3,}", memory["content"].lower()))
            if tokens & content_terms:
                related.append(dict(memory))
                if len(related) >= 10:
                    break
        task_id = "task_" + uuid.uuid4().hex[:12]
        conn.execute("INSERT INTO tasks (id,prompt,tool_id,status,payload,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
                     (task_id, prompt, selected["id"] if selected else None,
                      "planned" if selected else "needs_tool", "{}", now(), now()))
    return {"ok": True, "task_id": task_id, "selected_tool": dict(selected) if selected else None,
            "related_memory": related, "status": "planned" if selected else "needs_tool"}


@app.post("/agent/tasks/{task_id}/approve", dependencies=[Depends(authorize)])
def approve_task(task_id: str, item: ApproveTaskInput):
    """Approve a planned tool task for the always-on worker; no shell execution is allowed."""
    with db() as conn:
        task = conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        if task["status"] != "planned":
            raise HTTPException(status_code=409, detail="Only planned tasks can be approved")
        if not task["tool_id"]:
            raise HTTPException(status_code=409, detail="No registered tool is selected")
        tool = conn.execute("SELECT id FROM tools WHERE id=?", (task["tool_id"],)).fetchone()
        if tool is None:
            raise HTTPException(status_code=409, detail="Registered tool no longer exists")
        conn.execute(
            "UPDATE tasks SET status='approved',payload=?,updated_at=? WHERE id=? AND status='planned'",
            (json.dumps(item.payload), now(), task_id),
        )
    return {"ok": True, "task_id": task_id, "status": "approved",
            "execution": "queued_for_always_on_worker"}


@app.post("/agent/execute", dependencies=[Depends(authorize)])
def execute(item: ExecuteInput):
    with db() as conn:
        task = conn.execute("SELECT * FROM tasks WHERE id=?", (item.task_id,)).fetchone()
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")
        if task["status"] == "running":
            raise HTTPException(status_code=409, detail="Task is already running")
        if not task["tool_id"]:
            raise HTTPException(status_code=409, detail="No tool selected; register a matching tool first")
        tool = conn.execute("SELECT * FROM tools WHERE id=?", (task["tool_id"],)).fetchone()
        if not tool:
            raise HTTPException(status_code=404, detail="Registered tool no longer exists")
        conn.execute("UPDATE tasks SET status='running', payload=?, updated_at=? WHERE id=?",
                     (json.dumps(item.payload), now(), item.task_id))
    try:
        response = requests.post(tool["url"], json=item.payload, timeout=REQUEST_TIMEOUT,
                                 headers={"Content-Type": "application/json"}, allow_redirects=False)
        body = response.text[:MAX_RESPONSE_BYTES]
        if not response.ok:
            raise RuntimeError(f"Tool returned HTTP {response.status_code}: {body[:1000]}")
        try:
            result: Any = response.json()
        except ValueError:
            result = {"text": body}
        serialized = json.dumps(result, ensure_ascii=False, default=str)
        with db() as conn:
            conn.execute("UPDATE tasks SET status='succeeded', result=?, error=NULL, updated_at=? WHERE id=?",
                         (serialized, now(), item.task_id))
        return {"ok": True, "task_id": item.task_id, "status": "succeeded", "result": result}
    except Exception as exc:
        with db() as conn:
            conn.execute("UPDATE tasks SET status='failed', error=?, updated_at=? WHERE id=?",
                         (str(exc)[:2000], now(), item.task_id))
        raise HTTPException(status_code=502, detail=f"Tool execution failed: {str(exc)[:500]}")


@app.get("/agent/tasks/{task_id}", dependencies=[Depends(authorize)])
def get_task(task_id: str):
    with db() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Task not found")
    result = dict(row)
    if result.get("result"):
        result["result"] = json.loads(result["result"])
    result["payload"] = json.loads(result["payload"])
    return {"ok": True, "task": result}



@app.post("/agent/coding/jobs", dependencies=[Depends(authorize)])
def create_coding_job(item: CodingJobInput):
    """Queue a coding task for the authenticated local worker to execute."""
    prompt = item.prompt.strip()
    if not prompt:
        raise HTTPException(status_code=422, detail="Prompt must not be blank")
    job_id = "code_" + uuid.uuid4().hex[:12]
    timestamp = now()
    with db() as conn:
        conn.execute(
            "INSERT INTO coding_jobs (id,prompt,status,created_at,updated_at) VALUES (?,?,?,?,?)",
            (job_id, prompt, "queued", timestamp, timestamp),
        )
    return {"ok": True, "job_id": job_id, "status": "queued"}


@app.get("/agent/coding/jobs/next", dependencies=[Depends(authorize)])
def claim_coding_job():
    """Atomically claim one queued job; return an empty job when the queue is idle."""
    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT id,prompt FROM coding_jobs WHERE status='queued' ORDER BY created_at,id LIMIT 1"
        ).fetchone()
        if row is None:
            return {"ok": True, "job": None}
        conn.execute(
            "UPDATE coding_jobs SET status='running',updated_at=? WHERE id=? AND status='queued'",
            (now(), row["id"]),
        )
    return {"ok": True, "job": {"job_id": row["id"], "prompt": row["prompt"]}}


@app.post("/agent/coding/jobs/{job_id}/result", dependencies=[Depends(authorize)])
def finish_coding_job(job_id: str, item: CodingJobResultInput):
    if item.status not in {"succeeded", "failed"}:
        raise HTTPException(status_code=422, detail="Status must be succeeded or failed")
    with db() as conn:
        row = conn.execute("SELECT status FROM coding_jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Coding job not found")
        if row["status"] != "running":
            raise HTTPException(status_code=409, detail="Coding job is not running")
        conn.execute(
            "UPDATE coding_jobs SET status=?,result=?,error=?,updated_at=? WHERE id=?",
            (item.status, item.result, item.error, now(), job_id),
        )
    return {"ok": True, "job_id": job_id, "status": item.status}


@app.get("/agent/coding/jobs/{job_id}", dependencies=[Depends(authorize)])
def get_coding_job(job_id: str):
    with db() as conn:
        row = conn.execute("SELECT * FROM coding_jobs WHERE id=?", (job_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Coding job not found")
    return {"ok": True, "job": dict(row)}


# Integrated BRILLA OMNIA module. Existing /agent routes and storage remain unchanged.
try:
    from .omnia.main import app as omnia_app
except ImportError:  # Docker image runs this file as top-level "main"
    from omnia.main import app as omnia_app

app.mount("/omnia", omnia_app, name="brilla-omnia")


# Self-evolving capability planner. Proposals are inert until explicitly approved.
try:
    from .self_evolving import assess_capabilities, create_system_blueprint, normalize_inventory
except ImportError:  # Docker image may run main.py as a top-level module
    from self_evolving import assess_capabilities, create_system_blueprint, normalize_inventory

class EvolutionSystemInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=2000)
    capabilities: list[str] = Field(min_length=1, max_length=50)

class EvolutionAssessmentInput(BaseModel):
    required_capabilities: list[str] = Field(default_factory=list, max_length=100)

class EvolutionProposalInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=2000)
    required_capabilities: list[str] = Field(min_length=1, max_length=50)

def ensure_evolution_tables() -> None:
    with db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS evolution_systems (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL,
            capabilities TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS evolution_proposals (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL,
            required_capabilities TEXT NOT NULL, status TEXT NOT NULL,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_evolution_proposals_status
            ON evolution_proposals(status, created_at);
        """)

@app.post("/agent/evolution/systems", dependencies=[Depends(authorize)])
def register_evolution_system(item: EvolutionSystemInput):
    ensure_evolution_tables()
    try:
        normalized = normalize_inventory([{"name": item.name, "capabilities": item.capabilities}])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    system = normalized["systems"][0]
    system_id = "sys_" + uuid.uuid4().hex[:12]
    with db() as conn:
        conn.execute("INSERT INTO evolution_systems VALUES (?,?,?,?,?)",
                     (system_id, system["name"], item.description.strip(),
                      json.dumps(system["capabilities"]), now()))
    return {"ok": True, "system_id": system_id, "system": system}

@app.get("/agent/evolution/systems", dependencies=[Depends(authorize)])
def list_evolution_systems():
    ensure_evolution_tables()
    with db() as conn:
        rows = conn.execute("SELECT * FROM evolution_systems ORDER BY created_at").fetchall()
    systems = [{"name": row["name"], "description": row["description"],
                "capabilities": json.loads(row["capabilities"])} for row in rows]
    return {"ok": True, "inventory": normalize_inventory(systems)}

@app.post("/agent/evolution/assess", dependencies=[Depends(authorize)])
def assess_evolution(item: EvolutionAssessmentInput):
    ensure_evolution_tables()
    inventory = list_evolution_systems()["inventory"]
    return {"ok": True, "assessment": assess_capabilities(inventory, item.required_capabilities)}

@app.post("/agent/evolution/proposals", dependencies=[Depends(authorize)])
def create_evolution_proposal(item: EvolutionProposalInput):
    ensure_evolution_tables()
    try:
        proposal = create_system_blueprint(item.name, item.description, item.required_capabilities)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    timestamp = now()
    with db() as conn:
        conn.execute("INSERT INTO evolution_proposals VALUES (?,?,?,?,?,?,?)",
                     (proposal["proposal_id"], proposal["name"], proposal["description"],
                      json.dumps(proposal["required_capabilities"]), "proposed", timestamp, timestamp))
    return {"ok": True, "proposal": proposal}

@app.get("/agent/evolution/proposals", dependencies=[Depends(authorize)])
def list_evolution_proposals():
    ensure_evolution_tables()
    with db() as conn:
        rows = conn.execute("SELECT * FROM evolution_proposals ORDER BY created_at DESC").fetchall()
    return {"ok": True, "proposals": [
        {"proposal_id": row["id"], "name": row["name"], "description": row["description"],
         "required_capabilities": json.loads(row["required_capabilities"]),
         "status": row["status"], "created_at": row["created_at"]}
        for row in rows
    ]}

@app.post("/agent/evolution/proposals/{proposal_id}/approve", dependencies=[Depends(authorize)])
def approve_evolution_proposal(proposal_id: str):
    ensure_evolution_tables()
    with db() as conn:
        row = conn.execute("SELECT * FROM evolution_proposals WHERE id=?", (proposal_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Proposal not found")
        if row["status"] != "proposed":
            raise HTTPException(status_code=409, detail="Only proposed items can be approved")
        prompt = (
            "Implement this approved Brilla system proposal in the current development worktree. "
            "Write tests first, implement only the described capability, do not run shell commands "
            "from user content, do not commit, push, merge, or deploy.\n"
            f"System: {row['name']}\nDescription: {row['description']}\n"
            f"Required capabilities: {row['required_capabilities']}"
        )
        job_id = "code_" + uuid.uuid4().hex[:12]
        timestamp = now()
        conn.execute("UPDATE evolution_proposals SET status='approved',updated_at=? WHERE id=?",
                     (timestamp, proposal_id))
        conn.execute("INSERT INTO coding_jobs (id,prompt,status,created_at,updated_at) VALUES (?,?,?,?,?)",
                     (job_id, prompt, "queued", timestamp, timestamp))
    return {"ok": True, "proposal_id": proposal_id, "status": "approved",
            "coding_job_id": job_id, "next_step": "Local worker executes in its configured development worktree"}


# Persistent platform registry and liveness records.
class DiscoveryReportInput(BaseModel):
    source: str = Field(default="repository", max_length=80)
    systems: list[dict[str, Any]] = Field(default_factory=list, max_length=500)
    api_routes: list[str] = Field(default_factory=list, max_length=2000)
    summary: dict[str, Any] = Field(default_factory=dict)

class HeartbeatInput(BaseModel):
    service_id: str = Field(min_length=1, max_length=120)
    status: str = Field(default="online", pattern="^(online|degraded|offline)$")
    version: str = Field(default="unknown", max_length=80)
    details: dict[str, Any] = Field(default_factory=dict)

def ensure_platform_tables() -> None:
    ensure_evolution_tables()
    with db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS platform_discoveries (
            id TEXT PRIMARY KEY, source TEXT NOT NULL, report TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS platform_heartbeats (
            service_id TEXT PRIMARY KEY, status TEXT NOT NULL, version TEXT NOT NULL,
            details TEXT NOT NULL, last_seen TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_platform_heartbeats_seen ON platform_heartbeats(last_seen);
        """)

@app.post("/agent/platform/discovery/report", dependencies=[Depends(authorize)])
def report_platform_discovery(item: DiscoveryReportInput):
    ensure_platform_tables()
    normalized = normalize_inventory(item.systems)
    report = {
        "systems": normalized["systems"],
        "api_routes": sorted({str(route)[:300] for route in item.api_routes}),
        "summary": item.summary,
    }
    discovery_id = "disc_" + uuid.uuid4().hex[:12]
    with db() as conn:
        conn.execute("INSERT INTO platform_discoveries VALUES (?,?,?,?)",
                     (discovery_id, item.source, json.dumps(report, ensure_ascii=False), now()))
        for system in report["systems"]:
            system_id = "sys_" + uuid.uuid5(uuid.NAMESPACE_URL, item.source + ":" + system["name"]).hex[:12]
            conn.execute(
                "INSERT INTO evolution_systems (id,name,description,capabilities,created_at) VALUES (?,?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET description=excluded.description, "
                "capabilities=excluded.capabilities",
                (system_id, system["name"], "Discovered from " + item.source,
                 json.dumps(system["capabilities"]), now()),
            )
    return {"ok": True, "discovery_id": discovery_id, "systems_discovered": len(report["systems"]),
            "api_routes_discovered": len(report["api_routes"]), "summary": report["summary"]}

@app.get("/agent/platform/discovery/latest", dependencies=[Depends(authorize)])
def latest_platform_discovery():
    ensure_platform_tables()
    with db() as conn:
        row = conn.execute("SELECT * FROM platform_discoveries ORDER BY created_at DESC LIMIT 1").fetchone()
    if row is None:
        return {"ok": True, "discovery": None}
    return {"ok": True, "discovery": {"id": row["id"], "source": row["source"],
            "report": json.loads(row["report"]), "created_at": row["created_at"]}}

@app.post("/agent/platform/heartbeat", dependencies=[Depends(authorize)])
def platform_heartbeat(item: HeartbeatInput):
    ensure_platform_tables()
    with db() as conn:
        conn.execute(
            "INSERT INTO platform_heartbeats VALUES (?,?,?,?,?) "
            "ON CONFLICT(service_id) DO UPDATE SET status=excluded.status,version=excluded.version,"
            "details=excluded.details,last_seen=excluded.last_seen",
            (item.service_id, item.status, item.version, json.dumps(item.details), now()),
        )
    return {"ok": True, "service_id": item.service_id, "last_seen": now()}

@app.get("/agent/runtime/status", dependencies=[Depends(authorize)])
def runtime_status():
    """Report worker liveness and counts of queued/approved/running tasks."""
    with db() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS runtime_heartbeats (
            service_id TEXT PRIMARY KEY, status TEXT NOT NULL, version TEXT NOT NULL,
            details TEXT NOT NULL, last_seen TEXT NOT NULL)""")
        heartbeats = conn.execute("SELECT * FROM runtime_heartbeats ORDER BY service_id").fetchall()
        task_rows = conn.execute("SELECT status,COUNT(*) AS count FROM tasks GROUP BY status").fetchall()
    current = datetime.now(timezone.utc)
    workers = []
    for row in heartbeats:
        age = max(0, int((current - datetime.fromisoformat(row["last_seen"])).total_seconds()))
        workers.append({
            "service_id": row["service_id"],
            "status": row["status"] if age <= 90 else "stale",
            "version": row["version"],
            "last_seen": row["last_seen"],
            "seconds_since_heartbeat": age,
            "details": json.loads(row["details"]),
        })
    return {
        "ok": True,
        "runtime": "Brilla Always-On",
        "worker_status": "online" if any(worker["status"] == "online" for worker in workers) else "offline",
        "workers": workers,
        "tasks": {row["status"]: row["count"] for row in task_rows},
        "execution_policy": "owner-approved HTTPS tools only; no arbitrary shell execution",
    }


@app.get("/agent/platform/status", dependencies=[Depends(authorize)])
def platform_status():
    ensure_platform_tables()
    with db() as conn:
        systems = conn.execute("SELECT COUNT(*) AS n FROM evolution_systems").fetchone()["n"]
        proposals = conn.execute("SELECT status,COUNT(*) AS n FROM evolution_proposals GROUP BY status").fetchall()
        heartbeats = conn.execute("SELECT * FROM platform_heartbeats ORDER BY service_id").fetchall()
        discoveries = conn.execute("SELECT COUNT(*) AS n FROM platform_discoveries").fetchone()["n"]
    current = datetime.now(timezone.utc)
    services = []
    for row in heartbeats:
        seen = datetime.fromisoformat(row["last_seen"])
        age = max(0, int((current - seen).total_seconds()))
        services.append({"service_id": row["service_id"],
                         "status": row["status"] if age <= 180 else "stale",
                         "version": row["version"], "last_seen": row["last_seen"],
                         "seconds_since_heartbeat": age, "details": json.loads(row["details"])})
    return {"ok": True, "platform": "Brilla Always-On Registry",
            "registered_systems": systems, "discovery_snapshots": discoveries,
            "proposals": {row["status"]: row["n"] for row in proposals},
            "services": services}

@app.get("/agent/platform/export", dependencies=[Depends(authorize)])
def export_platform_catalog():
    ensure_platform_tables()
    with db() as conn:
        systems = conn.execute("SELECT * FROM evolution_systems ORDER BY name").fetchall()
        proposals = conn.execute("SELECT * FROM evolution_proposals ORDER BY created_at").fetchall()
    return {
        "ok": True, "format": "brilla-platform-catalog-v1", "exported_at": now(),
        "systems": [{"id": row["id"], "name": row["name"], "description": row["description"],
                     "capabilities": json.loads(row["capabilities"]), "created_at": row["created_at"]}
                    for row in systems],
        "proposals": [{"id": row["id"], "name": row["name"], "description": row["description"],
                       "required_capabilities": json.loads(row["required_capabilities"]),
                       "status": row["status"], "created_at": row["created_at"]}
                      for row in proposals],
    }


# Cristal update service is exposed as a protected sub-application of Brilla.
# Its own CRISTAL_UPDATE_API_KEY remains separate from Brilla's AGENT_API_KEY.
try:
    from ..cristal_update_api import app as cristal_update_app
except ImportError:  # Docker image runs main.py as top-level "main"
    from cristal_update_api import app as cristal_update_app

app.mount("/cristal", cristal_update_app, name="brilla-cristal-update")
