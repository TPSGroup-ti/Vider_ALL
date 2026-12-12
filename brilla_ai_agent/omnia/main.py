from __future__ import annotations

import os
import secrets
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from .core import OmniaCore, ApprovalRequired, PermissionDenied
from .connectors.openai_compatible import OpenAICompatibleConnector
import requests
import json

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


@app.get("/providers", dependencies=[Depends(auth)])
def list_providers(capability: str | None = None):
    if capability:
        return {"providers": core.discover_providers(capability)}
    with core._lock:
        rows = core._conn.execute("SELECT * FROM providers ORDER BY name").fetchall()
    return {"providers": [core._provider_dict(row) for row in rows]}


@app.post("/providers", dependencies=[Depends(auth)])
def register_provider(item: ProviderInput, actor: str = Depends(creator)):
    try:
        return {"ok": True, "provider": core.register_provider(**item.model_dump(), actor=actor)}
    except (ValueError, PermissionDenied) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/tasks", dependencies=[Depends(auth)])
def create_task(item: TaskInput, x_requester: str = Header(default="creator", alias="X-REQUESTER")):
    return {"ok": True, "task": core.create_task(item.prompt, capability=item.capability, requester=x_requester)}


@app.post("/tasks/{task_id}/approve", dependencies=[Depends(auth)])
def approve_task(task_id: str, actor: str = Depends(creator)):
    try:
        return core.approve_task(task_id, actor=actor)
    except PermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=404 if isinstance(exc, KeyError) else 409, detail=str(exc)) from exc


@app.post("/tasks/{task_id}/execute", dependencies=[Depends(auth)])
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


@app.get("/tasks/{task_id}", dependencies=[Depends(auth)])
def get_task(task_id: str):
    task = core.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"task": task}


@app.post("/memory", dependencies=[Depends(auth)])
def save_memory(item: MemoryInput, actor: str = Depends(creator)):
    return {"ok": True, "memory": core.save_memory(item.content, category=item.category, actor=actor)}


@app.get("/memory", dependencies=[Depends(auth)])
def search_memory(q: str, limit: int = 10):
    return {"memory": core.search_memory(q, limit)}


@app.get("/audit", dependencies=[Depends(auth), Depends(creator)])
def audit(limit: int = 100):
    return {"events": core.audit_events(limit)}


@app.put("/policy", dependencies=[Depends(auth)])
def update_policy(item: PolicyInput, actor: str = Depends(creator)):
    try:
        return core.set_policy("global", allow_auto_execution=item.allow_auto_execution, actor=actor)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


from .knowledge import KnowledgeStore
from .connectors.mcp_http import MCPHTTPClient
from .evaluation import evaluate_candidates

knowledge = KnowledgeStore(core)


class KnowledgeDocumentInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=500000)
    source: str = Field(default="user", max_length=200)
    embedding: list[float] | None = None


class GraphRelationInput(BaseModel):
    source: str = Field(min_length=1, max_length=200)
    relation: str = Field(min_length=1, max_length=100)
    target: str = Field(min_length=1, max_length=200)
    source_type: str = Field(default="concept", max_length=80)
    target_type: str = Field(default="concept", max_length=80)


class MCPToolsInput(BaseModel):
    endpoint: str = Field(min_length=10, max_length=1000)
    api_key_env: str | None = Field(default=None, pattern=r"^[A-Z][A-Z0-9_]{2,100}$")


class MCPCallInput(MCPToolsInput):
    tool_name: str = Field(min_length=1, max_length=200)
    arguments: dict = Field(default_factory=dict)


class EvaluationCandidate(BaseModel):
    provider: str = Field(default="unknown", max_length=120)
    answer: str = Field(min_length=1, max_length=30000)


class EvaluationInput(BaseModel):
    prompt: str = Field(min_length=1, max_length=12000)
    candidates: list[EvaluationCandidate] = Field(min_length=1, max_length=12)


def mcp_client() -> MCPHTTPClient:
    hosts = {host.strip().lower() for host in os.getenv("OMNIA_MCP_ALLOWED_HOSTS", "").split(",") if host.strip()}
    return MCPHTTPClient(allowed_hosts=hosts, timeout=int(os.getenv("OMNIA_REQUEST_TIMEOUT", "45")))


@app.post("/knowledge/documents", dependencies=[Depends(auth)])
def add_knowledge_document(item: KnowledgeDocumentInput, actor: str = Depends(creator)):
    try:
        return {"ok": True, "document": knowledge.add_document(**item.model_dump(), actor=actor)}
    except (ValueError, PermissionDenied) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/knowledge/search", dependencies=[Depends(auth)])
def search_knowledge(q: str, limit: int = 8):
    return {"results": knowledge.search(q, limit=limit)}


@app.post("/knowledge/graph/relations", dependencies=[Depends(auth)])
def add_graph_relation(item: GraphRelationInput, actor: str = Depends(creator)):
    try:
        return {"ok": True, "relation": knowledge.add_relation(**item.model_dump(), actor=actor)}
    except (ValueError, PermissionDenied) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/knowledge/graph", dependencies=[Depends(auth)])
def get_knowledge_graph(entity: str | None = None):
    return knowledge.graph(entity)


@app.post("/mcp/tools", dependencies=[Depends(auth)])
def discover_mcp_tools(item: MCPToolsInput, actor: str = Depends(creator)):
    try:
        tools = mcp_client().list_tools(item.endpoint, api_key_env=item.api_key_env)
        core._audit(actor, "mcp.tools_discovered", item.endpoint, {"count": len(tools)})
        return {"tools": tools}
    except (ValueError, RuntimeError, requests.RequestException) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/mcp/calls", dependencies=[Depends(auth)])
def request_mcp_call(item: MCPCallInput, actor: str = Depends(creator)):
    try:
        return {"ok": True, "request": knowledge.create_mcp_call(
            endpoint=item.endpoint, tool_name=item.tool_name, arguments=item.arguments,
            api_key_env=item.api_key_env, actor=actor
        )}
    except (ValueError, PermissionDenied) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/mcp/calls/{call_id}/approve", dependencies=[Depends(auth)])
def approve_mcp_call(call_id: str, actor: str = Depends(creator)):
    call = knowledge.get_mcp_call(call_id)
    if not call:
        raise HTTPException(status_code=404, detail="MCP request not found")
    if call["status"] != "awaiting_approval":
        raise HTTPException(status_code=409, detail="MCP request is not awaiting approval")
    try:
        discovered = mcp_client().list_tools(call["endpoint"], api_key_env=call["api_key_env"])
        if not any(tool.get("name") == call["tool_name"] for tool in discovered):
            raise HTTPException(status_code=409, detail="Requested tool is not exposed by the MCP server")
        knowledge.mark_mcp_call(call_id, actor=actor, status="executing")
        result = mcp_client().call_tool(
            call["endpoint"], call["tool_name"], json.loads(call["arguments"]),
            api_key_env=call["api_key_env"]
        )
        return {"ok": True, "request": knowledge.mark_mcp_call(
            call_id, actor=actor, status="succeeded", result=result
        )}
    except HTTPException:
        raise
    except Exception as exc:
        knowledge.mark_mcp_call(call_id, actor=actor, status="failed", result={"error": str(exc)[:500]})
        raise HTTPException(status_code=502, detail="MCP tool execution failed; see audit log") from exc


@app.post("/evaluate", dependencies=[Depends(auth)])
def evaluate_multi_agent(item: EvaluationInput, actor: str = Depends(creator)):
    try:
        results = evaluate_candidates(item.prompt, [candidate.model_dump() for candidate in item.candidates])
        core._audit(actor, "agents.evaluated", "multi-agent", {"candidate_count": len(results)})
        return {"results": results, "evaluation_type": "heuristic_not_fact_verification"}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class EmbeddedKnowledgeDocumentInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=500000)
    source: str = Field(default="user", max_length=200)
    endpoint: str = Field(min_length=10, max_length=500)
    model: str = Field(min_length=1, max_length=120)
    api_key_env: str = Field(pattern=r"^[A-Z][A-Z0-9_]{2,100}$")


@app.post("/knowledge/documents/embed", dependencies=[Depends(auth)])
def add_embedded_knowledge_document(item: EmbeddedKnowledgeDocumentInput, actor: str = Depends(creator)):
    try:
        endpoint = core._validate_endpoint(item.endpoint)
        embedded = connector.embed(endpoint=endpoint, model=item.model,
                                   api_key_env=item.api_key_env, text=item.text)
        document = knowledge.add_document(title=item.title, text=item.text, source=item.source,
                                          embedding=embedded["embedding"], actor=actor)
        return {"ok": True, "document": document,
                "embedding": {"model": embedded["model"], "dimensions": len(embedded["embedding"]),
                              "usage": embedded.get("usage")}}
    except (ValueError, PermissionDenied) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Embedding provider request failed") from exc


from .orchestration import MultiAgentOrchestrator
orchestrator = MultiAgentOrchestrator(core, connector)


class MultiAgentRequestInput(BaseModel):
    prompt: str = Field(min_length=1, max_length=12000)
    capability: str = Field(min_length=1, max_length=80)
    provider_ids: list[str] | None = Field(default=None, max_length=12)


class KnowledgeSearchInput(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    embedding: list[float] | None = None
    limit: int = Field(default=8, ge=1, le=50)


@app.post("/agents/requests", dependencies=[Depends(auth)])
def request_multi_agent_run(item: MultiAgentRequestInput, actor: str = Depends(creator)):
    try:
        return {"ok": True, "run": orchestrator.request(
            item.prompt, capability=item.capability, actor=actor, provider_ids=item.provider_ids
        )}
    except (ValueError, PermissionDenied) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/agents/requests/{run_id}", dependencies=[Depends(auth)])
def get_multi_agent_run(run_id: str):
    run = orchestrator.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Multi-agent run not found")
    return {"run": run}


@app.post("/agents/requests/{run_id}/approve", dependencies=[Depends(auth)])
def approve_multi_agent_run(run_id: str, actor: str = Depends(creator)):
    try:
        return {"ok": True, "run": orchestrator.approve_and_run(run_id, actor=actor)}
    except PermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/knowledge/search", dependencies=[Depends(auth)])
def search_knowledge_hybrid(item: KnowledgeSearchInput):
    try:
        return {"results": knowledge.search(item.query, embedding=item.embedding, limit=item.limit)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/mcp/calls/{call_id}", dependencies=[Depends(auth), Depends(creator)])
def get_mcp_call_request(call_id: str):
    request = knowledge.get_mcp_call(call_id)
    if not request:
        raise HTTPException(status_code=404, detail="MCP request not found")
    request["arguments"] = json.loads(request["arguments"])
    return {"request": request}


# Bounded cognitive task graph. This layer plans and tracks work; it does not grant
# itself tool access or execute external actions without the existing creator gates.
from .cognitive_runtime import CognitiveRuntime, PlanValidationError

cognition = CognitiveRuntime(os.getenv("OMNIA_DB_PATH", "data/omnia.db"), creator_id=CREATOR_ID)


class CognitivePlanInput(BaseModel):
    goal: str = Field(min_length=1, max_length=4000)
    steps: list[dict] = Field(min_length=1, max_length=20)


class CognitiveStepResultInput(BaseModel):
    result: dict = Field(default_factory=dict)


@app.post("/cognition/plans", dependencies=[Depends(auth)])
def create_cognitive_plan(item: CognitivePlanInput, actor: str = Depends(creator)):
    try:
        return {"ok": True, "plan": cognition.create_plan(item.goal, item.steps, actor=actor)}
    except (PlanValidationError, PermissionDenied) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/cognition/plans/{plan_id}", dependencies=[Depends(auth)])
def get_cognitive_plan(plan_id: str):
    plan = cognition.get_plan(plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="Cognitive plan not found")
    return {"plan": plan}


@app.post("/cognition/plans/{plan_id}/approve", dependencies=[Depends(auth)])
def approve_cognitive_plan(plan_id: str, actor: str = Depends(creator)):
    try:
        return {"ok": True, "plan": cognition.approve_plan(plan_id, actor=actor)}
    except PermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/cognition/plans/{plan_id}/next", dependencies=[Depends(auth)])
def claim_cognitive_step(plan_id: str, actor: str = Depends(creator)):
    try:
        return {"ok": True, "step": cognition.claim_next_step(plan_id, actor=actor)}
    except PermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/cognition/plans/{plan_id}/steps/{step_id}/complete", dependencies=[Depends(auth)])
def complete_cognitive_step(plan_id: str, step_id: str, item: CognitiveStepResultInput,
                            actor: str = Depends(creator)):
    try:
        return {"ok": True, "plan": cognition.complete_step(
            plan_id, step_id, actor=actor, result=item.result
        )}
    except PermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


# BRILLA SKYNET v1 — opt-in federation control plane.
# This registry only discovers and authenticates consenting peers. It does not
# install agents, propagate code, or remotely execute commands.
from .federation import FederationRegistry, FederationPermissionError

federation = FederationRegistry(
    os.getenv("OMNIA_FEDERATION_DB_PATH", os.getenv("OMNIA_DB_PATH", "data/omnia.db")),
    creator_id=CREATOR_ID,
)


class FederationPeerInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    endpoint: str = Field(min_length=10, max_length=500)
    capabilities: list[str] = Field(min_length=1, max_length=30)
    consent_version: str = Field(min_length=1, max_length=40)
    consent_acknowledged: bool


class FederationStateInput(BaseModel):
    enabled: bool


def federation_peer(token: str | None = Header(default=None, alias="X-FEDERATION-TOKEN")):
    try:
        return federation.authenticate_node(token or "")
    except FederationPermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@app.get("/federation/status", dependencies=[Depends(auth)])
def federation_status():
    return federation.status()


@app.get("/federation/peers", dependencies=[Depends(auth)])
def federation_peers(capability: str | None = None):
    return {"peers": federation.discover(capability)}


@app.post("/federation/peers", dependencies=[Depends(auth)])
def register_federation_peer(item: FederationPeerInput, actor: str = Depends(creator)):
    if item.consent_acknowledged is not True:
        raise HTTPException(status_code=400, detail="Explicit peer consent is required")
    try:
        return {"ok": True, **federation.register(
            actor=actor, name=item.name, endpoint=item.endpoint,
            capabilities=item.capabilities, consent_version=item.consent_version
        )}
    except FederationPermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/federation/heartbeat", dependencies=[Depends(auth)])
def federation_heartbeat(peer: dict = Depends(federation_peer),
                         token: str = Header(default="", alias="X-FEDERATION-TOKEN")):
    try:
        return {"ok": True, "peer": federation.heartbeat(token)}
    except FederationPermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@app.post("/federation/peers/{node_id}/revoke", dependencies=[Depends(auth)])
def revoke_federation_peer(node_id: str, actor: str = Depends(creator)):
    try:
        return {"ok": True, "peer": federation.revoke(actor=actor, node_id=node_id)}
    except FederationPermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/federation/self/revoke", dependencies=[Depends(auth)])
def revoke_self_federation_peer(peer: dict = Depends(federation_peer)):
    try:
        return {"ok": True, "peer": federation.revoke(actor=peer["id"], node_id=peer["id"])}
    except FederationPermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@app.put("/federation/state", dependencies=[Depends(auth)])
def set_federation_state(item: FederationStateInput, actor: str = Depends(creator)):
    try:
        return {"ok": True, **federation.set_enabled(actor=actor, enabled=item.enabled)}
    except FederationPermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@app.get("/federation/audit", dependencies=[Depends(auth), Depends(creator)])
def federation_audit(limit: int = 100):
    return {"events": federation.audit_events(limit)}

// BRILLA AGI Cognitive Architecture 1.0 — bounded, auditable cognitive services.
from .reasoning import GeneralReasoner
from .learning import ContinuousLearner
from .memory_engine import LongTermMemory
from .planning import AutonomousPlanner, PlanValidationError as AGIPlanValidationError
from .self_improvement import SelfImprovementEngine
from .scientific import ScientificDiscovery
from .safety_governance import SafetyGovernance

agi_db_path = os.getenv("OMNIA_AGI_DB_PATH", os.getenv("OMNIA_DB_PATH", "data/omnia_agi.db"))
agi_reasoner = GeneralReasoner()
agi_learner = ContinuousLearner(agi_db_path, owner_id=CREATOR_ID)
agi_memory = LongTermMemory(agi_db_path)
agi_planner = AutonomousPlanner(agi_db_path, owner_id=CREATOR_ID)
agi_improvement = SelfImprovementEngine()
agi_science = ScientificDiscovery(agi_db_path, owner_id=CREATOR_ID)
agi_governance = SafetyGovernance(agi_db_path, owner_id=CREATOR_ID)


class AGIReasonInput(BaseModel):
    question: str = Field(min_length=1, max_length=12000)
    evidence: list[dict] = Field(default_factory=list, max_length=100)
    constraints: list[str] = Field(default_factory=list, max_length=30)


class AGIFeedbackInput(BaseModel):
    task_id: str = Field(min_length=1, max_length=120)
    feedback: str = Field(min_length=1, max_length=10000)
    rating: int = Field(ge=1, le=5)
    consent: bool


class AGIMemoryInput(BaseModel):
    content: str = Field(min_length=1, max_length=50000)
    source: str = Field(min_length=1, max_length=500)
    category: str = Field(default="general", max_length=80)
    tags: list[str] = Field(default_factory=list, max_length=30)


class AGIPlanInput(BaseModel):
    goal: str = Field(min_length=1, max_length=4000)
    steps: list[dict] = Field(min_length=1, max_length=100)


class AGIImprovementInput(BaseModel):
    change_id: str = Field(min_length=1, max_length=200)
    baseline_score: float
    candidate_score: float
    tests_passed: bool
    human_approved: bool = False


class AGIHypothesisInput(BaseModel):
    statement: str = Field(min_length=1, max_length=2000)
    rationale: str = Field(min_length=1, max_length=4000)


class AGIObservationInput(BaseModel):
    observation: str = Field(min_length=1, max_length=4000)
    supports: bool
    source: str = Field(min_length=1, max_length=500)


class AGIGovernanceInput(BaseModel):
    action: str = Field(min_length=1, max_length=120)
    environment: str = Field(min_length=1, max_length=40)
    risk: str
    reversible: bool
    external_system: bool = False
    owner_consent: bool = False


@app.post("/agi/reason", dependencies=[Depends(auth)])
def agi_reason(item: AGIReasonInput):
    try:
        return {"reasoning": agi_reasoner.analyze(
            item.question, evidence=item.evidence, constraints=item.constraints
        )}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/agi/learning/feedback", dependencies=[Depends(auth)])
def agi_record_feedback(item: AGIFeedbackInput, actor: str = Depends(creator)):
    try:
        return {"ok": True, "insight": agi_learner.record_feedback(
            task_id=item.task_id, feedback=item.feedback, rating=item.rating,
            actor=actor, consent=item.consent
        )}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/agi/learning/{insight_id}/approve", dependencies=[Depends(auth)])
def agi_approve_learning(insight_id: str, actor: str = Depends(creator)):
    try:
        return {"ok": True, "insight": agi_learner.approve_insight(insight_id, actor=actor)}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/agi/memory", dependencies=[Depends(auth)])
def agi_remember(item: AGIMemoryInput, actor: str = Depends(creator)):
    try:
        return {"ok": True, "memory": agi_memory.remember(
            item.content, source=item.source, category=item.category, tags=item.tags
        )}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/agi/memory/search", dependencies=[Depends(auth)])
def agi_search_memory(q: str, limit: int = 10):
    try:
        return {"results": agi_memory.search(q, limit=limit)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/agi/plans", dependencies=[Depends(auth)])
def agi_create_plan(item: AGIPlanInput, actor: str = Depends(creator)):
    try:
        return {"ok": True, "plan": agi_planner.create_plan(item.goal, item.steps, actor=actor)}
    except (AGIPlanValidationError, PermissionError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/agi/plans/{plan_id}/approve", dependencies=[Depends(auth)])
def agi_approve_plan(plan_id: str, actor: str = Depends(creator)):
    try:
        return {"ok": True, "plan": agi_planner.approve_plan(plan_id, actor=actor)}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/agi/plans/{plan_id}/next", dependencies=[Depends(auth)])
def agi_claim_next_step(plan_id: str, actor: str = Depends(creator)):
    try:
        return {"ok": True, "step": agi_planner.claim_next_step(plan_id, actor=actor)}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/agi/improvements/evaluate", dependencies=[Depends(auth)])
def agi_evaluate_improvement(item: AGIImprovementInput, actor: str = Depends(creator)):
    return {"evaluation": agi_improvement.evaluate_change(**item.model_dump())}


@app.post("/agi/discovery/hypotheses", dependencies=[Depends(auth)])
def agi_register_hypothesis(item: AGIHypothesisInput, actor: str = Depends(creator)):
    try:
        return {"ok": True, "hypothesis": agi_science.register_hypothesis(
            item.statement, rationale=item.rationale, actor=actor
        )}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/agi/discovery/hypotheses/{hypothesis_id}/observations", dependencies=[Depends(auth)])
def agi_record_observation(hypothesis_id: str, item: AGIObservationInput,
                           actor: str = Depends(creator)):
    try:
        return {"ok": True, "observation": agi_science.record_observation(
            hypothesis_id, observation=item.observation, supports=item.supports,
            source=item.source, actor=actor
        )}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/agi/discovery/hypotheses/{hypothesis_id}/assessment", dependencies=[Depends(auth)])
def agi_assess_hypothesis(hypothesis_id: str):
    try:
        return {"assessment": agi_science.assess(hypothesis_id)}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/agi/governance/evaluate", dependencies=[Depends(auth)])
def agi_evaluate_governance(item: AGIGovernanceInput, actor: str = Depends(creator)):
    try:
        return {"decision": agi_governance.evaluate(**item.model_dump(), actor=actor)}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
