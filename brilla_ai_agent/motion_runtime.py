"""Persistent, approval-gated Motion runtime for Brilla.

The runtime stores agent state and action proposals in the existing SQLite database.
Planning is deterministic scaffolding: it does not call an LLM or claim to execute work.
Actions remain inert until an authenticated user explicitly approves them.
"""
from __future__ import annotations

import sqlite3
import uuid
from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field


def initialize_motion_tables(conn: sqlite3.Connection) -> None:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS motion_agents (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        purpose TEXT NOT NULL,
        goal TEXT NOT NULL DEFAULT '',
        tool_id TEXT,
        status TEXT NOT NULL DEFAULT 'stopped',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS motion_actions (
        id TEXT PRIMARY KEY,
        agent_id TEXT NOT NULL,
        goal TEXT NOT NULL,
        proposal TEXT NOT NULL,
        status TEXT NOT NULL,
        result TEXT NOT NULL DEFAULT '',
        error TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(agent_id) REFERENCES motion_agents(id)
    );
    CREATE INDEX IF NOT EXISTS idx_motion_actions_status
        ON motion_actions(status, created_at, id);
    CREATE INDEX IF NOT EXISTS idx_motion_actions_agent
        ON motion_actions(agent_id, created_at);
    CREATE TABLE IF NOT EXISTS motion_data (
        id TEXT PRIMARY KEY,
        agent_id TEXT NOT NULL,
        content TEXT NOT NULL,
        source TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(agent_id) REFERENCES motion_agents(id)
    );
    """)
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(motion_agents)").fetchall()}
    if "tool_id" not in columns:
        conn.execute("ALTER TABLE motion_agents ADD COLUMN tool_id TEXT")
    conn.commit()


def create_agent(conn: sqlite3.Connection, name: str, purpose: str, timestamp: str, tool_id: str | None = None) -> dict[str, Any]:
    name = name.strip()
    purpose = purpose.strip()
    if not name or len(name) > 120:
        raise ValueError("agent name must contain 1-120 characters")
    if not purpose or len(purpose) > 2000:
        raise ValueError("agent purpose must contain 1-2000 characters")
    if tool_id:
        if not _registered_tool_exists(conn, tool_id):
            raise ValueError("Registered tool not found")
    agent_id = "mot_" + uuid.uuid4().hex[:12]
    conn.execute(
        "INSERT INTO motion_agents (id,name,purpose,goal,tool_id,status,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)",
        (agent_id, name, purpose, "", tool_id, "stopped", timestamp, timestamp),
    )
    conn.commit()
    return {"id": agent_id, "name": name, "purpose": purpose, "goal": "", "tool_id": tool_id, "status": "stopped"}


def _registered_tool_exists(conn: sqlite3.Connection, tool_id: str) -> bool:
    try:
        return conn.execute("SELECT 1 FROM tools WHERE id=?", (tool_id,)).fetchone() is not None
    except sqlite3.OperationalError:
        return False


def assign_agent_tool(conn: sqlite3.Connection, agent_id: str, tool_id: str, timestamp: str) -> dict[str, Any]:
    if not _registered_tool_exists(conn, tool_id):
        raise LookupError("Registered tool not found")
    cursor = conn.execute("UPDATE motion_agents SET tool_id=?,updated_at=? WHERE id=?", (tool_id, timestamp, agent_id))
    conn.commit()
    if cursor.rowcount == 0:
        raise LookupError("Agent not found")
    return {"agent_id": agent_id, "tool_id": tool_id}


def set_agent_goal(conn: sqlite3.Connection, agent_id: str, goal: str, timestamp: str) -> dict[str, Any]:
    goal = goal.strip()
    if not goal or len(goal) > 2000:
        raise ValueError("goal must contain 1-2000 characters")
    cursor = conn.execute(
        "UPDATE motion_agents SET goal=?,updated_at=? WHERE id=?",
        (goal, timestamp, agent_id),
    )
    conn.commit()
    if cursor.rowcount == 0:
        raise LookupError("Agent not found")
    return {"agent_id": agent_id, "goal": goal}


def plan_cycle(conn: sqlite3.Connection, agent_id: str, timestamp: str) -> dict[str, Any]:
    agent = conn.execute("SELECT * FROM motion_agents WHERE id=?", (agent_id,)).fetchone()
    if agent is None:
        raise LookupError("Agent not found")
    if not agent["goal"]:
        raise ValueError("Set an agent goal before planning a cycle")
    action_id = "mact_" + uuid.uuid4().hex[:12]
    proposal = "Review the goal and prepare a bounded next step for human review: " + agent["goal"]
    conn.execute(
        "INSERT INTO motion_actions (id,agent_id,goal,proposal,status,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
        (action_id, agent_id, agent["goal"], proposal, "proposed", timestamp, timestamp),
    )
    conn.commit()
    return {"action_id": action_id, "agent_id": agent_id, "proposal": proposal, "status": "proposed"}


def approve_action(conn: sqlite3.Connection, action_id: str, timestamp: str) -> dict[str, Any]:
    cursor = conn.execute(
        "UPDATE motion_actions SET status='queued',updated_at=? WHERE id=? AND status='proposed'",
        (timestamp, action_id),
    )
    conn.commit()
    if cursor.rowcount == 0:
        row = conn.execute("SELECT status FROM motion_actions WHERE id=?", (action_id,)).fetchone()
        if row is None:
            raise LookupError("Action not found")
        raise ValueError("Only proposed actions can be approved")
    return {"action_id": action_id, "status": "queued"}


def claim_next_action(conn: sqlite3.Connection, timestamp: str) -> dict[str, Any]:
    conn.execute("BEGIN IMMEDIATE")
    row = conn.execute(
        "SELECT * FROM motion_actions WHERE status='queued' ORDER BY created_at,id LIMIT 1"
    ).fetchone()
    if row is None:
        conn.commit()
        raise ValueError("No approved action is queued")
    cursor = conn.execute(
        "UPDATE motion_actions SET status='running',updated_at=? WHERE id=? AND status='queued'",
        (timestamp, row["id"]),
    )
    if cursor.rowcount != 1:
        conn.rollback()
        raise ValueError("Action was claimed by another worker")
    conn.commit()
    agent = conn.execute("SELECT a.id,a.name,a.purpose,a.tool_id,t.name AS tool_name,t.url AS tool_url "
                         "FROM motion_agents a LEFT JOIN tools t ON t.id=a.tool_id WHERE a.id=?",
                         (row["agent_id"],)).fetchone()
    if agent is None or not agent["tool_id"] or not agent["tool_url"]:
        conn.execute("UPDATE motion_actions SET status='failed',error=?,updated_at=? WHERE id=?",
                     ("No registered tool assigned to this agent", timestamp, row["id"]))
        conn.commit()
        raise ValueError("Approved action has no registered tool assigned to its agent")
    return {
        "action_id": row["id"], "agent_id": row["agent_id"], "agent_name": agent["name"],
        "agent_purpose": agent["purpose"], "tool_id": agent["tool_id"],
        "tool_name": agent["tool_name"], "tool_url": agent["tool_url"],
        "goal": row["goal"], "proposal": row["proposal"], "status": "running",
    }


def complete_action(
    conn: sqlite3.Connection, action_id: str, status: str, result: str, error: str, timestamp: str
) -> dict[str, Any]:
    if status not in {"succeeded", "failed"}:
        raise ValueError("status must be succeeded or failed")
    cursor = conn.execute(
        "UPDATE motion_actions SET status=?,result=?,error=?,updated_at=? WHERE id=? AND status='running'",
        (status, result[:12000], error[:2000], timestamp, action_id),
    )
    conn.commit()
    if cursor.rowcount == 0:
        row = conn.execute("SELECT status FROM motion_actions WHERE id=?", (action_id,)).fetchone()
        if row is None:
            raise LookupError("Action not found")
        raise ValueError("Action must be running before a result can be recorded")
    return {"action_id": action_id, "status": status}


class CreateMotionAgentInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    purpose: str = Field(min_length=1, max_length=2000)
    tool_id: str | None = Field(default=None, max_length=100)


class AssignMotionToolInput(BaseModel):
    tool_id: str = Field(min_length=1, max_length=100)


class MotionGoalInput(BaseModel):
    goal: str = Field(min_length=1, max_length=2000)


class MotionDataInput(BaseModel):
    content: str = Field(min_length=1, max_length=20000)
    source: str = Field(default="api", max_length=120)


class MotionActionResultInput(BaseModel):
    status: str
    result: str = Field(default="", max_length=12000)
    error: str = Field(default="", max_length=2000)


def build_motion_router(
    db_factory: Callable[[], sqlite3.Connection],
    clock: Callable[[], str],
    authorize: Callable[..., Any],
) -> APIRouter:
    router = APIRouter(prefix="/agent/motion", tags=["MOTION"])

    def ensure() -> None:
        with db_factory() as conn:
            initialize_motion_tables(conn)

    @router.post("/agents", dependencies=[Depends(authorize)])
    def create_motion_agent(item: CreateMotionAgentInput):
        ensure()
        try:
            with db_factory() as conn:
                agent = create_agent(conn, item.name, item.purpose, clock(), item.tool_id)
            return {"ok": True, "agent": agent}
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    @router.post("/agents/{agent_id}/tool", dependencies=[Depends(authorize)])
    def assign_motion_tool(agent_id: str, item: AssignMotionToolInput):
        ensure()
        try:
            with db_factory() as conn:
                return {"ok": True, **assign_agent_tool(conn, agent_id, item.tool_id, clock())}
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @router.get("/agents", dependencies=[Depends(authorize)])
    def list_motion_agents():
        ensure()
        with db_factory() as conn:
            rows = conn.execute("SELECT * FROM motion_agents ORDER BY created_at,id").fetchall()
        return {"ok": True, "agents": [dict(row) for row in rows]}

    @router.post("/agents/{agent_id}/goal", dependencies=[Depends(authorize)])
    def update_motion_goal(agent_id: str, item: MotionGoalInput):
        ensure()
        try:
            with db_factory() as conn:
                return {"ok": True, **set_agent_goal(conn, agent_id, item.goal, clock())}
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    @router.post("/agents/{agent_id}/data", dependencies=[Depends(authorize)])
    def receive_motion_data(agent_id: str, item: MotionDataInput):
        ensure()
        data_id = "mdat_" + uuid.uuid4().hex[:12]
        with db_factory() as conn:
            exists = conn.execute("SELECT 1 FROM motion_agents WHERE id=?", (agent_id,)).fetchone()
            if exists is None:
                raise HTTPException(status_code=404, detail="Agent not found")
            conn.execute(
                "INSERT INTO motion_data VALUES (?,?,?,?,?)",
                (data_id, agent_id, item.content, item.source, clock()),
            )
            conn.commit()
        return {"ok": True, "data_id": data_id}

    @router.post("/agents/{agent_id}/cycle", dependencies=[Depends(authorize)])
    def create_motion_cycle(agent_id: str):
        ensure()
        try:
            with db_factory() as conn:
                return {"ok": True, **plan_cycle(conn, agent_id, clock())}
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc))

    @router.post("/actions/{action_id}/approve", dependencies=[Depends(authorize)])
    def approve_motion_action(action_id: str):
        ensure()
        try:
            with db_factory() as conn:
                return {"ok": True, **approve_action(conn, action_id, clock())}
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc))

    @router.get("/actions/next", dependencies=[Depends(authorize)])
    def next_motion_action():
        ensure()
        try:
            with db_factory() as conn:
                return {"ok": True, "action": claim_next_action(conn, clock())}
        except ValueError:
            return {"ok": True, "action": None}

    @router.post("/actions/{action_id}/result", dependencies=[Depends(authorize)])
    def record_motion_result(action_id: str, item: MotionActionResultInput):
        ensure()
        try:
            with db_factory() as conn:
                result = complete_action(conn, action_id, item.status, item.result, item.error, clock())
            return {"ok": True, **result}
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc))

    @router.get("/status", dependencies=[Depends(authorize)])
    def motion_status():
        ensure()
        with db_factory() as conn:
            agents = conn.execute("SELECT COUNT(*) FROM motion_agents").fetchone()[0]
            actions = conn.execute(
                "SELECT status,COUNT(*) AS count FROM motion_actions GROUP BY status"
            ).fetchall()
        return {"ok": True, "runtime": "MOTION", "agents": agents,
                "actions": {row["status"]: row["count"] for row in actions},
                "execution_policy": "approval_required"}

    return router
