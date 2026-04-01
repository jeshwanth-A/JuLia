# ADR: Provider Identity Unification Doctrine — v1

Status: **Frozen**
Date: 2026-03-31
Scope: Freezes the JuLia-first product-language contract, the internal-compatibility rule, the About-section attribution boundary, the model-support boundary, and the raw-ID visibility rules before any provider-identity cleanup implementation begins.

Master plan reference: `JuLia/extra/jplan/julia-provider-identity-unification-plan.md`
Companion doctrines:
- `JuLia/extra/docs/adr/runtime-spine-doctrine-v1.md`
- `JuLia/extra/docs/adr/julia-behavior-doctrine-v1.md`

---

## 1  Source of Truth

This ADR, together with `julia-provider-identity-unification-plan.md`, is the **active source of truth** for the provider-identity unification track.

The source of authority is:

1. **Current code** — what is actually committed and importable in the repository today.
2. **This ADR and the master plan** — for product-language decisions and cleanup scope.
3. **The root `LICENSE`** — for license attribution truth.

Earlier internal discussions, issue threads, and partial notes **do not override** the decisions frozen here.

---

## 2  Frozen Product-Language Contract

### 2.1  JuLia-First Public Rule

**JuLia is the only user-facing runtime and product identity in normal UI flows.**

This means:

- Chat, status text, warnings, offline states, generation states, setup flows, and settings must present JuLia as the product.
- No competing product identity (including "OpenCode") may appear as a user-facing product name in the default/normal workspace experience.
- Help text, slash-command descriptions, and error messages must use JuLia-first wording.

### 2.2  Internal-Compatibility Rule

**Internal implementation names remain unchanged for this pass.**

The following are explicitly out of scope for renaming:

| Surface | Examples | Reason |
|---|---|---|
| Internal hook/module names | `useOpenCodeContext`, `OpenCodeProvider`, `OpenCodeProviderAuthMethod`, `OpenCodeProviderDirectoryItem` | Internal code identity; renaming is a separate refactor with its own risk surface. |
| Engine directory | `dev/engine/` | Implementation directory; not user-facing. |
| Environment variables | `NEXT_PUBLIC_OPENCODE_URL`, `JULIA_AUTOSTART_OPENCODE`, `JULIA_OPENCODE_HOST`, `JULIA_OPENCODE_PORT` | Changing env vars is a deployment-contract change, not a branding change. |
| Test mocks and fixtures | `vi.mock("@/hooks/OpenCodeProvider", ...)` | Follows from the hook/module naming freeze. |

Internal names may use "OpenCode" freely. Only **user-visible copy** is subject to the JuLia-first rule.

---

## 3  Current Inventory of OpenCode-Branded User-Facing Surfaces

The following surfaces currently expose "OpenCode" as a user-facing product name and are targeted for cleanup in Phases 1–4.

### 3.1  Settings Tab (`SettingsTab.tsx`)

| Location | Current Copy | Target Copy (Phase 3) |
|---|---|---|
| Provider card title (line 698) | `OpenCode Providers` | JuLia-first wording (e.g. "Model Connections") |
| Provider card description (line 700) | `Connect providers for OpenCode chat models (/, @, #). JuLia API auto-starts this engine in local dev.` | JuLia-first wording |
| Offline error (line 500) | `OpenCode engine is offline. Ensure JuLia API is running and wait a few seconds for auto-start.` | JuLia-first wording |
| Load error (line 517) | `Failed to load OpenCode provider settings.` | JuLia-first wording |
| Empty state (line 817) | `No OpenCode providers connected yet.` | JuLia-first wording |

### 3.2  Agent Status Bar (`chat/AgentStatusBar.tsx`)

| Location | Current Copy | Target Copy (Phase 2) |
|---|---|---|
| Connection indicator (line 91) | `OpenCode connected` / `OpenCode disconnected` | JuLia-first wording (e.g. "Engine connected" / "Engine offline") |

### 3.3  Provider Setup Dialog (`chat/ProviderSetupDialog.tsx`)

| Location | Current Copy | Target Copy (Phase 2) |
|---|---|---|
| Dialog description (line 190) | `OpenCode is online but no model is usable yet. Connect one provider to enable...` | JuLia-first wording |

### 3.4  README.md

| Location | Current Copy | Target Copy (Phase 4) |
|---|---|---|
| Tree comment (line 44) | `# OpenCode engine runtime` | Implementation-accurate comment (e.g. "Embedded engine runtime") |
| Agent section (lines 105–106) | `The OpenCode service under dev/engine remains available as a workspace engine...` | JuLia-first provenance wording |
| Prerequisites (line 113) | `Bun (for the OpenCode engine)` | JuLia-first wording |
| Env table (lines 149–151, 161) | Multiple `OpenCode` references in variable descriptions | Factual but JuLia-first env descriptions |
| Section heading (line 178) | `### OpenCode engine` | JuLia-first section heading |
| Auto-start note (line 186) | `JULIA_AUTOSTART_OPENCODE=true` reference in prose | Keep env var name, reframe surrounding prose |

### 3.5  Surfaces That Are Already Clean

- `LICENSE` — correctly states `MIT License`, `Copyright (c) 2026 JuLia contributors`. No OpenCode branding. ✓
- Root-level README naming section (lines 263–271) — already states the JuLia-first naming rule. ✓
- Agent chat panel (`AgentChatPanel.tsx`) — no OpenCode branding in user-facing copy. ✓
- Query bar (`QueryBar.tsx`) — no OpenCode branding in user-facing copy. ✓

---

## 4  Frozen About-Section Content Contract

Settings will include a dedicated **About** section (implemented in Phase 3) with the following content contract.

### 4.1  Required Content Blocks

1. **Product overview**: One sentence explaining what JuLia is (web-first CAD assistant with agent-assisted design workflows).
2. **Embedded engine provenance**: One sentence noting that JuLia includes an embedded engine surface under `dev/engine` derived from OpenCode (MIT-licensed open source).
3. **License reference**: Statement that JuLia is available under the MIT License with a pointer to the root `LICENSE` file.
4. **Repository link**: Link or reference to the project repository.

### 4.2  Wording Rules

- **Factual only.** No invented legal guarantees, warranty statements, or compliance claims beyond what the MIT license text itself provides.
- **Compact.** The About section should be readable in under 15 seconds. It is not a docs page.
- **Provenance, not promotion.** The OpenCode mention is a factual provenance note, not a product recommendation or endorsement.
- **No version numbers** in the About section. Version information, if needed, should come from build metadata, not hardcoded copy.

### 4.3  Frozen Template

The following is the frozen content template. Implementation may adjust formatting but must preserve the semantic content:

```
JuLia is a web-first CAD assistant with agent-assisted design workflows,
durable runtime records, and verification gates.

The workspace chat engine under dev/engine is derived from OpenCode, an
MIT-licensed open-source project.

JuLia is available under the MIT License. See the LICENSE file in the
repository root for the full license text.
```

---

## 5  Frozen Model-Support Boundary

### 5.1  No Provider Expansion in This Pass

The provider-identity unification track **does not expand** the set of models or providers that JuLia chat supports. The current model support boundary (whatever the embedded engine already supports through its provider directory) remains unchanged.

### 5.2  Current Boundary

JuLia workspace chat delegates model execution to the embedded engine under `dev/engine`. The engine exposes:

- A provider directory (listing all available providers and their models).
- Provider auth methods (API key and OAuth flows).
- Session streaming for connected providers/models.

This pass only changes **how these providers and models are described** to the user, not **which providers and models are available**.

---

## 6  Frozen Raw-ID Visibility Rules

### 6.1  Where Raw Provider/Model IDs Are Allowed

Raw provider tokens (e.g., `anthropic`, `openai/gpt-4o`) **may** appear in:

- The agent status bar model/provider selectors (these are operational controls for advanced users).
- The Settings provider-management detail view (connecting, disconnecting, viewing auth state).
- The provider setup dialog provider/model list (selecting which provider to connect).
- Debug/developer surfaces.
- Logs and error messages where the raw token is operationally useful for troubleshooting.

### 6.2  Where Raw Provider/Model IDs Must NOT Be Primary

Raw provider tokens must **not** appear as:

- The primary heading, title, or label of a settings section (e.g., "OpenCode Providers" must become JuLia-first).
- The primary description text of what the workspace does (e.g., "Connect providers for OpenCode chat models" must become JuLia-first).
- Status bar connection labels (e.g., "OpenCode connected" must become JuLia-first).
- Help text or onboarding copy that frames a non-JuLia product as the primary runtime.

### 6.3  Rule Summary

> In normal flows, the user sees JuLia. In detail/advanced flows, the user may also see raw provider and model identifiers where they are operationally useful.

---

## 7  License and Provenance Inventory

These surfaces carry license, provenance, or attribution content that must remain truthful throughout the cleanup.

| Surface | Current State | Constraint |
|---|---|---|
| `LICENSE` (root) | MIT License, Copyright 2026 JuLia contributors | Must not be modified by this track. |
| `README.md` naming section (lines 263–271) | States JuLia-first naming rule, lists compatibility identifiers | May be refined but must remain truthful. |
| `README.md` engine references | References `dev/engine` as `OpenCode engine runtime` | May be reworded to JuLia-first provenance but must not falsely claim JuLia authored the engine. |
| `extra/reference/opencode-upstream/` | Upstream OpenCode reference material | Must not be modified. This is reference material, not user-facing product copy. |
| `extra/docs/adr/` (this directory) | Architecture decision records | This ADR adds provenance documentation. Existing ADRs must not be retroactively altered. |

---

## 8  Exit Criteria Checklist

- [x] The JuLia-first language contract is frozen (§2.1).
- [x] The internal-name compatibility rule is frozen (§2.2).
- [x] The About-section attribution block is frozen (§4).
- [x] The no-provider-expansion rule for this pass is frozen (§5).
- [x] The raw-ID visibility rules are frozen (§6).
- [x] The existing repo/license/provenance surfaces are inventoried (§3, §7).

---

## 9  Phase Dependencies

```
Phase 0 (this ADR)  ──►  Phase 1 (shared runtime vocabulary layer)
                            ──►  Phase 2 (workspace chat cleanup)     ┐
                            ──►  Phase 3 (settings + About section)   ├──►  Phase 5 (verification)
                            ──►  Phase 4 (docs + README alignment)    ┘
```

Strict serial: 0 → 1.
Parallel after 1: 2 ∥ 3 ∥ 4.
Serial after parallel: 5.

No implementation work begins until this Phase 0 checkpoint is stable and approved.

---

*Document version: 1.0 — Phase 0 provider-identity unification freeze*
