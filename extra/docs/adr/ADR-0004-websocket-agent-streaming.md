# ADR-0004: WebSocket agent streaming channel

- **Status**: Accepted
- **Date**: 2026-02-15

## Context

JuLia agent interactions involve progressive updates:
- status transitions
- intermediate reasoning/tool steps
- mesh refresh payloads
- final responses

Polling-only REST flows would add latency and create excessive request overhead for interactive sessions.

## Decision

Use a dedicated **WebSocket channel** (`/ws/agent`) with versioned protocol envelopes for interactive agent communication.

## Consequences

### Positive

- Low-latency streaming for step-by-step agent updates.
- Single channel supports status, step, mesh, response, and error events.
- Protocol versioning (`1.0`/`1.1`) allows incremental compatibility evolution.

### Trade-offs

- Requires additional client connection lifecycle management.
- Authentication and protocol negotiation logic must be handled explicitly for websocket handshakes.
- Error and retry semantics differ from traditional HTTP request-response flow.

### Rejected alternatives

- REST-only polling: higher latency, noisy traffic, weaker UX for progressive agent output.
- SSE-only transport: one-way event stream is less flexible for bidirectional command patterns (`query`, `ping`, `reset`).

