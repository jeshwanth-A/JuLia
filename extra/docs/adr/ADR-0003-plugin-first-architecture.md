# ADR-0003: Plugin-first runtime architecture

- **Status**: Accepted
- **Date**: 2026-02-15

## Context

JuLia must support flexible runtime capabilities (tools, models, providers, memory, routing, presets) without repeatedly modifying core runtime code.

The runtime already includes:
- manifest validation (`core/plugin_manifest.py`)
- lifecycle management (`core/plugin_manager.py`)
- typed registries (`core/registries/*`)

## Decision

Adopt a **plugin-first architecture** where major capabilities are loaded and configured through plugin manifests and registry entrypoints.

## Consequences

### Positive

- Capability extension does not require modifying core runtime internals.
- Settings schema can be derived from plugin metadata for dynamic settings UIs.
- Presets can atomically apply opinionated override bundles.
- Marketplace and policy controls can operate on a consistent manifest contract.

### Trade-offs

- Plugin lifecycle and dependency handling adds operational complexity.
- Plugin policy enforcement (allowlist/signatures/compatibility) must be explicitly maintained.
- Faulty plugin code can degrade startup unless validated and isolated carefully.

### Rejected alternatives

- Hard-coded capability wiring in core modules: simpler initially, but slows product iteration and ecosystem growth.

