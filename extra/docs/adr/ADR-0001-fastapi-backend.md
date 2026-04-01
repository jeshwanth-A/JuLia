# ADR-0001: FastAPI backend foundation

- **Status**: Accepted
- **Date**: 2026-02-15

## Context

JuLia requires a Python-native API layer that can:
- reuse existing `core/` runtime modules without rewrites
- expose typed REST routes and generated OpenAPI contracts
- support async-friendly middleware, auth, and websocket integration

## Decision

Use **FastAPI** as the JuLia backend framework (`dev/backend`).

## Consequences

### Positive

- Native Python integration with existing JuLia runtime and plugin manager.
- Automatic OpenAPI schema generation for frontend contract sync.
- Clear dependency-injected service boundaries in routers.
- Built-in WebSocket support for agent streaming endpoints.

### Trade-offs

- Dependency on Python web stack operational constraints.
- OpenAPI-generated artifacts must be regenerated when route contracts change.

### Rejected alternatives

- Flask: lighter baseline, but weaker typed request/response ergonomics out of the box.
- Node-only backend: would duplicate or port Python runtime logic and increase divergence risk.

