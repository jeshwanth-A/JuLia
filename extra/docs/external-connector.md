# JuLia External Connector

JuLia Phase 6 exposes an external connector so outside runtimes can drive JuLia without bypassing JuLia-owned state, permissions, tools, or audit records.

## Canonical transport

The canonical transport is the WebSocket session protocol `julia.external.v1`.

- WebSocket session: `/ws/connectors/external`
- Manifest discovery: `/api/connectors/external/manifest`
- One-shot invoke helper: `/api/connectors/external/invoke`

The WebSocket transport is the primary connector surface. The HTTP invoke route exists for discovery, simple integrations, and testing.

## Agent REST bridge

Phase 4 also exposes a REST bridge that external brains can use when a plain HTTP
integration is simpler than the WebSocket manifest/invoke surface:

- `POST /api/agent/respond`
- `POST /api/agent/tool-call`
- `GET /api/agent/tools`
- `GET /api/agent/context`
- `GET /api/agent/health`
- `POST /api/agent/lifecycle/{action}`

Supported lifecycle actions are currently `enable`, `disable`, and `switch`.
`pause` and `resume` are exposed honestly as unimplemented.

## Authentication

- HTTP: `Authorization: Bearer <token>`
- WebSocket: bearer header, `token` query parameter, `access_token` query parameter, or the `julia_access_token` cookie
- Local development can still use JuLia's existing dev-bypass behavior on the WebSocket surface outside production

## Message envelope

Client invoke message:

```json
{
  "type": "invoke",
  "request_id": "req-1",
  "operation": "query.respond",
  "payload": {
    "text": "Summarize the active JuLia agent.",
    "persist": false
  }
}
```

Server result message:

```json
{
  "protocol": "julia.external.v1",
  "type": "result",
  "request_id": "req-1",
  "operation": "query.respond",
  "result": {
    "response": "...",
    "steps": []
  }
}
```

## Supported operation groups

- `connector.*` for discovery
- `query.*` for prompt/response flow
- `tool.*` for JuLia-controlled tool execution
- `agent.*` for lifecycle management
- `tools.*` for tool CRUD
- `views.*` for saved-view CRUD and apply
- `visions.*` for vision CRUD

Use the manifest endpoint for the authoritative machine-readable operation list and payload schemas.

Files and items are currently exposed to external brains through the agent tool
discovery bridge:

- discover via `GET /api/agent/tools`
- execute via `POST /api/agent/tool-call`

That keeps file/item CRUD behind the same JuLia-managed tool contracts that the
embedded and external brains share.

## Built-in reference external adapter

JuLia now registers a built-in `reference_external` adapter in the adapter
registry. It is a first-class external adapter, not a fallback wrapper:

- mode: `external`
- orchestration: external runtime decides, JuLia executes tools
- health: reported honestly as `connected`, `degraded`, `disconnected`,
  `misconfigured`, or `unauthorized`
- configuration: `engine_url`, `settings_ref`, optional `api_key`, and timeout
  controls

The reference adapter expects the external runtime to expose:

- `POST /agent/respond`
- `POST /agent/tool-call`
- `GET /agent/health`

The runtime receives JuLia tool schemas and workspace context on each turn, and
tool execution always remains JuLia-owned.

JuLia also ships a built-in `codex` adapter. It is a real external brain with
its own orchestration loop, while JuLia remains the authority for tool
execution, persistence, permissions, and audit records.

There is no product-labeled `opencode` fallback adapter on the JuLia agent
surface anymore. JuLia still uses the embedded workspace engine under
`dev/engine` for chat/model execution; that engine is derived from OpenCode,
and the compatibility/internal naming remains unchanged where needed.

## Authority boundaries

- JuLia remains the platform authority
- External runtimes do not execute tools directly; they request tool execution through JuLia
- Agent lifecycle, tool CRUD, file CRUD, item CRUD, view CRUD, and vision CRUD all flow through JuLia backend services or the shared JuLia tool bridge
- Connector-driven CRUD inherits the active agent capability envelope; revoked
  permissions return an explicit API error instead of bypassing policy.
- Connector-driven CRUD is written to JuLia action logs as agent-driven
  operations so audit records stay truthful at cutover.
- Connector responses expose adapter manifests and capability metadata without leaking secret-bearing settings values

## Reference client

A reference TypeScript connector client lives at `dev/engine/reference-connector.ts`.

It demonstrates:

- manifest discovery
- session startup
- connector invocation over WebSocket
- agent listing
- prompt/response dispatch

## Adding a new external adapter

1. Subclass `BaseExternalAdapter` in `agents/implementations/external/` and keep
   JuLia as the tool executor.
2. Expose an honest `get_settings_schema()` and declare any secret fields through
   the adapter manifest metadata so JuLia can mask them in API responses.
3. Register the adapter in `dev/backend/runtime.py` through the adapter
   registry instead of hardcoded service branching.
4. Add regression coverage for manifest discovery, health reporting, query
   dispatch, tool execution, and connection failure handling.
5. Regenerate the frozen API artifacts with `python dev/scripts/export_openapi.py`
   or `cd dev/frontend && npm run contracts:sync`.

