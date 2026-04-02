# JuLia Architecture Decision Records

- [ADR-0001: FastAPI backend foundation](ADR-0001-fastapi-backend.md)
- [ADR-0002: Next.js App Router frontend](ADR-0002-nextjs-app-router.md)
- [ADR-0003: Plugin-first runtime architecture](ADR-0003-plugin-first-architecture.md)
- [ADR-0004: WebSocket agent streaming channel](ADR-0004-websocket-agent-streaming.md)
- [ADR-0005: Platform-owned generic agent attachment](ADR-0005-platform-owned-generic-agent-attachment.md)
- [ADR-0006: Agent-brain platform authority and truth boundary](ADR-0006-agent-brain-platform-authority.md)
- [ADR-0007: Personalization ownership and memory boundaries](ADR-0007-personalization-ownership-and-memory-boundaries.md)
- [Forge Beta 0.2 Monetization Doctrine v1](forge-beta-0.2-monetization-doctrine-v1.md)
- [Runtime Spine Doctrine v1](runtime-spine-doctrine-v1.md)
- [Provider Identity Unification Doctrine v1](provider-identity-unification-doctrine-v1.md)

Current runtime ownership baseline (Phase 8): `system/`, `views/`, `tools/`, `agents/`, and `dev/`.
Deprecated compatibility bridges (`core/`, legacy `/api/plugins/*` routes) remain transition-only.
