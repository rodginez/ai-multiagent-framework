"""
A2A (Agent-to-Agent) server for the Bike Chooser Agent.

Implements the Google A2A protocol v0.2:
  - GET  /.well-known/agent.json  →  Agent Card
  - POST /                        →  JSON-RPC 2.0 task endpoint

Supported methods:
  tasks/send    — send a user message and get a reply (non-streaming)
  tasks/get     — retrieve an existing task by ID
  tasks/cancel  — cancel a pending/working task

Session state is kept in-memory; each sessionId maintains its own
conversation history for multi-turn interactions.

Usage:
    uvicorn bike_agent.a2a_server:app --host 0.0.0.0 --port 8080
"""

import os
import uuid
from datetime import datetime, timezone
from typing import Any

import anthropic
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader

from bike_agent.agent import BikeChooserAgent

load_dotenv()

# ---------------------------------------------------------------------------
# App & agent setup
# ---------------------------------------------------------------------------

app = FastAPI(title="Bike Chooser A2A Agent")

_client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
_agent = BikeChooserAgent(_client)

# Optional: set A2A_API_KEY env var to require callers to send X-API-Key header.
# Leave unset to allow unauthenticated access (fine for testing).
_A2A_API_KEY = os.getenv("A2A_API_KEY")
_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

# ---------------------------------------------------------------------------
# In-memory stores
# ---------------------------------------------------------------------------

# session_id → list of Claude message dicts  {"role": "user"/"assistant", "content": str}
_sessions: dict[str, list[dict]] = {}

# task_id → task object (A2A Task schema)
_tasks: dict[str, dict] = {}

# ---------------------------------------------------------------------------
# Agent Card
# ---------------------------------------------------------------------------

AGENT_URL = os.getenv("AGENT_URL", "http://localhost:8080")

AGENT_CARD = {
    "name": "Bike Chooser Agent",
    "description": (
        "A conversational AI agent that helps you choose the perfect bicycle "
        "based on your needs, budget, terrain, and riding style."
    ),
    "url": AGENT_URL,
    "version": "1.0.0",
    "documentationUrl": f"{AGENT_URL}/docs",
    "capabilities": {
        "streaming": False,
        "pushNotifications": False,
        "stateTransitionHistory": False,
    },
    "defaultInputModes": ["text"],
    "defaultOutputModes": ["text"],
    "securitySchemes": {
        "ApiKeyAuth": {
            "type": "apiKey",
            "in": "header",
            "name": "X-API-Key",
        }
    },
    "security": [{"ApiKeyAuth": []}],
    "skills": [
        {
            "id": "bike-recommendation",
            "name": "Bike Recommendation",
            "description": (
                "Guides users through a friendly conversation to understand "
                "their cycling needs and recommends the best bike for them."
            ),
            "tags": ["bikes", "cycling", "recommendations", "shopping"],
            "examples": [
                "I need a bike for my daily commute of 10 km",
                "What's the best mountain bike under $1,000?",
                "I want to start road cycling — where do I begin?",
                "Help me choose between a gravel bike and a hybrid",
            ],
        }
    ],
}


@app.get("/.well-known/agent.json")
async def agent_card() -> dict:
    return AGENT_CARD


# ---------------------------------------------------------------------------
# A2A helpers
# ---------------------------------------------------------------------------

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _extract_text(parts: list[dict]) -> str:
    """Pull plain text out of A2A message parts."""
    return " ".join(
        p["text"] for p in parts if p.get("type") == "text" and p.get("text")
    ).strip()


def _make_task(task_id: str, session_id: str, state: str, agent_text: str | None = None) -> dict:
    """Build an A2A Task object."""
    messages: list[dict] = []
    conversation = _sessions.get(session_id, [])

    for msg in conversation:
        role = msg["role"]  # "user" or "assistant"
        a2a_role = "user" if role == "user" else "agent"
        messages.append({
            "role": a2a_role,
            "parts": [{"type": "text", "text": msg["content"]}],
        })

    task: dict[str, Any] = {
        "id": task_id,
        "sessionId": session_id,
        "status": {
            "state": state,
            "timestamp": _now(),
        },
        "messages": messages,
        "artifacts": [],
    }
    return task


def _rpc_result(rpc_id: Any, result: Any) -> dict:
    return {"jsonrpc": "2.0", "id": rpc_id, "result": result}


def _rpc_error(rpc_id: Any, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": code, "message": message}}


# ---------------------------------------------------------------------------
# JSON-RPC 2.0 dispatcher
# ---------------------------------------------------------------------------

def _check_auth(request: Request) -> bool:
    if not _A2A_API_KEY:
        return True
    return request.headers.get("X-API-Key") == _A2A_API_KEY


@app.post("/")
async def jsonrpc_handler(request: Request) -> JSONResponse:
    if not _check_auth(request):
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(_rpc_error(None, -32700, "Parse error"), status_code=400)

    rpc_id = body.get("id")
    method = body.get("method", "")
    params = body.get("params", {})

    if body.get("jsonrpc") != "2.0":
        return JSONResponse(_rpc_error(rpc_id, -32600, "Invalid JSON-RPC version"))

    if method in ("message/send", "tasks/send"):
        return JSONResponse(await _handle_tasks_send(rpc_id, params))
    if method == "tasks/get":
        return JSONResponse(_handle_tasks_get(rpc_id, params))
    if method == "tasks/cancel":
        return JSONResponse(_handle_tasks_cancel(rpc_id, params))

    return JSONResponse(_rpc_error(rpc_id, -32601, f"Method not found: {method}"))


# ---------------------------------------------------------------------------
# Method handlers
# ---------------------------------------------------------------------------

async def _handle_tasks_send(rpc_id: Any, params: dict) -> dict:
    task_id = params.get("id") or str(uuid.uuid4())
    session_id = params.get("sessionId") or str(uuid.uuid4())
    message = params.get("message", {})
    parts = message.get("parts", [])

    user_text = _extract_text(parts)
    if not user_text:
        return _rpc_error(rpc_id, -32602, "Message must contain at least one text part")

    # Append user turn to session history
    if session_id not in _sessions:
        _sessions[session_id] = []
    _sessions[session_id].append({"role": "user", "content": user_text})

    # Call the agent
    try:
        agent_reply = _agent.process(_sessions[session_id])
    except Exception as exc:
        _tasks[task_id] = _make_task(task_id, session_id, "failed")
        return _rpc_error(rpc_id, -32000, f"Agent error: {exc}")

    # Append assistant turn
    _sessions[session_id].append({"role": "assistant", "content": agent_reply})

    task = _make_task(task_id, session_id, "completed", agent_reply)
    _tasks[task_id] = task
    return _rpc_result(rpc_id, task)


def _handle_tasks_get(rpc_id: Any, params: dict) -> dict:
    task_id = params.get("id")
    if not task_id:
        return _rpc_error(rpc_id, -32602, "Missing required param: id")
    task = _tasks.get(task_id)
    if task is None:
        return _rpc_error(rpc_id, -32001, f"Task not found: {task_id}")
    return _rpc_result(rpc_id, task)


def _handle_tasks_cancel(rpc_id: Any, params: dict) -> dict:
    task_id = params.get("id")
    if not task_id:
        return _rpc_error(rpc_id, -32602, "Missing required param: id")
    task = _tasks.get(task_id)
    if task is None:
        return _rpc_error(rpc_id, -32001, f"Task not found: {task_id}")
    if task["status"]["state"] in ("completed", "failed", "canceled"):
        return _rpc_error(rpc_id, -32002, f"Task already in terminal state: {task['status']['state']}")
    task["status"] = {"state": "canceled", "timestamp": _now()}
    return _rpc_result(rpc_id, task)
