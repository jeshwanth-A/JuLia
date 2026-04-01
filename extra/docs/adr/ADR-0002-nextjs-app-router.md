# ADR-0002: Next.js App Router frontend

- **Status**: Accepted
- **Date**: 2026-02-15

## Context

JuLia's frontend needs:
- modern React ergonomics with route-level composition
- strong TypeScript support
- server/client boundary controls
- first-class compatibility with API contract generation workflows

## Decision

Use **Next.js (App Router)** for the JuLia web frontend (`dev/frontend`).

## Consequences

### Positive

- Structured route system for workspace, settings, projects, and plugins.
- Native support for server/client component boundaries where needed.
- Strong TypeScript + ecosystem compatibility for UI primitives and app state.
- Works cleanly with generated API contracts consumed by frontend code.

### Trade-offs

- Requires maintaining Next.js-specific configuration and runtime constraints.
- Build-time behavior can differ from pure client-side React apps.

### Rejected alternatives

- Plain Vite SPA: simpler runtime model, but weaker built-in routing and SSR-ready structure.
- Desktop-only GUI continuation: conflicts with JuLia's web-first product direction.

