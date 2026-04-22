# A2A Protocol — Validated Specification

Tested against a real A2A client (April 2026). Use this as the reference when building new agents.

---

## Agent Card

**Endpoint:** `GET /.well-known/agent.json`

```json
{
  "name": "Agent Name",
  "description": "What this agent does.",
  "url": "https://your-public-url.railway.app",
  "version": "1.0.0",
  "documentationUrl": "https://your-public-url.railway.app/docs",
  "capabilities": {
    "streaming": true,
    "pushNotifications": false,
    "stateTransitionHistory": false
  },
  "defaultInputModes": ["text"],
  "defaultOutputModes": ["text"],
  "securitySchemes": {
    "ApiKeyAuth": {
      "type": "apiKey",
      "in": "header",
      "name": "X-API-Key"
    }
  },
  "security": [{ "ApiKeyAuth": [] }],
  "skills": [
    {
      "id": "skill-id",
      "name": "Skill Name",
      "description": "What this skill does.",
      "tags": ["tag1", "tag2"],
      "examples": ["Example prompt 1", "Example prompt 2"]
    }
  ]
}
```

**Pitfalls:**
- `authentication` / `schemes` / `credentials` fields are **not** recognised — use `securitySchemes` + `security` (OpenAPI format)
- Set `capabilities.streaming: true` if you implement `message/stream`

---

## Task Endpoint

**Endpoint:** `POST /`  
**Content-Type:** `application/json`  
**Auth header:** `X-API-Key: <your-key>`

All requests and responses are JSON-RPC 2.0.

---

## Methods

### `message/send` — non-streaming

**Request:**
```json
{
  "jsonrpc": "2.0",
  "id": "any-request-id",
  "method": "message/send",
  "params": {
    "id": "task-id",
    "contextId": "context-id",
    "message": {
      "messageId": "msg-id",
      "role": "user",
      "parts": [{ "type": "text", "text": "User message here" }]
    }
  }
}
```

**Response:**
```json
{
  "jsonrpc": "2.0",
  "id": "any-request-id",
  "result": {
    "id": "task-id",
    "contextId": "context-id",
    "status": {
      "state": "completed",
      "timestamp": "2026-04-22T13:15:35.985846+00:00"
    },
    "messages": [
      {
        "messageId": "uuid",
        "role": "user",
        "parts": [{ "type": "text", "text": "User message here" }]
      },
      {
        "messageId": "uuid",
        "role": "agent",
        "parts": [{ "type": "text", "text": "Agent reply here" }]
      }
    ],
    "artifacts": []
  }
}
```

---

### `message/stream` — SSE streaming

**Request:** Same shape as `message/send` but `method` is `"message/stream"`.

**Response:** `Content-Type: text/event-stream`

Three event types are emitted, all as `data: <json>\n\n`:

**1. Working status (first event):**
```json
{
  "jsonrpc": "2.0", "id": "any-request-id",
  "result": {
    "id": "task-id",
    "contextId": "context-id",
    "status": { "state": "working", "timestamp": "..." }
  }
}
```

**2. Text delta (one per token chunk):**
```json
{
  "jsonrpc": "2.0", "id": "any-request-id",
  "result": {
    "id": "task-id",
    "contextId": "context-id",
    "status": { "state": "working", "timestamp": "..." },
    "delta": { "type": "text", "text": "token chunk" }
  }
}
```

**3. Completed task (final event):**
Same shape as `message/send` response — full `messages` array and `state: "completed"`.

---

### `tasks/get`

```json
{ "jsonrpc": "2.0", "id": "1", "method": "tasks/get", "params": { "id": "task-id" } }
```

Returns the Task object or an error if not found.

---

### `tasks/cancel`

```json
{ "jsonrpc": "2.0", "id": "1", "method": "tasks/cancel", "params": { "id": "task-id" } }
```

Returns the Task with `state: "canceled"`. Errors if already in a terminal state.

---

## Key Field Rules

| Field | Rule |
|---|---|
| `contextId` | Groups messages into a conversation (was `sessionId` in older spec — **do not use `sessionId`**) |
| `messageId` | **Required** on every message object in the `messages` array — use a UUID |
| `role` | `"user"` for user messages, `"agent"` for agent replies (not `"assistant"`) |
| `parts[].type` | Always include `"type": "text"` — some clients accept parts without it but not all |
| `state` | Valid values: `"submitted"`, `"working"`, `"completed"`, `"failed"`, `"canceled"` |

---

## Error Response

```json
{
  "jsonrpc": "2.0",
  "id": "any-request-id",
  "error": { "code": -32001, "message": "Human-readable error message" }
}
```

| Code | Meaning |
|---|---|
| `-32700` | Parse error (malformed JSON) |
| `-32600` | Invalid JSON-RPC version |
| `-32601` | Method not found |
| `-32602` | Invalid params (e.g. missing text parts) |
| `-32000` | Agent/server error |
| `-32001` | Task not found |
| `-32002` | Task already in terminal state |

---

## Multi-turn Conversations

Reuse the same `contextId` across calls. The server maintains conversation history per `contextId` and sends the full history to the LLM on each turn.

```
Turn 1: contextId="abc", message="I need a commuter bike"
Turn 2: contextId="abc", message="My budget is $800"   ← agent remembers turn 1
Turn 3: contextId="abc", message="I prefer flat terrain" ← agent remembers turns 1+2
```

---

## FastAPI Implementation Checklist

- [ ] `GET /.well-known/agent.json` returns Agent Card with `securitySchemes` + `security`
- [ ] `POST /` dispatches on `method` field
- [ ] Auth check on `POST /` via `X-API-Key` header (return 401 if wrong)
- [ ] `message/send` and `tasks/send` both routed to the same handler
- [ ] Response Task uses `contextId` (not `sessionId`)
- [ ] Every message in `messages[]` has `messageId` (UUID), `role`, `parts`
- [ ] `role` is `"agent"` not `"assistant"` in responses
- [ ] `message/stream` returns `StreamingResponse` with `media_type="text/event-stream"`
- [ ] SSE response includes `Cache-Control: no-cache` and `X-Accel-Buffering: no` headers
- [ ] `AGENT_URL` env var drives the `url` field in the Agent Card
- [ ] `A2A_API_KEY` env var gates access; unset = open (for local dev)
