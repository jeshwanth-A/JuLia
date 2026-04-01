# JuLia Provider Identity Unification Plan

Status: Executed (all phases completed)
Owner: JuLia core team
Mode: Make JuLia the only user-facing runtime identity while keeping the embedded OpenCode engine and internal compatibility wiring intact.

## Progress Board

- `6/6 phases complete`

## Score Board

- Current score: `90/100`
- Target final score: `90/100`
- Planned score change by phase:
  - `Phase 0` `+6` -> `42/100`
  - `Phase 1` `+14` -> `56/100`
  - `Phase 2` `+12` -> `68/100`
  - `Phase 3` `+12` -> `80/100`
  - `Phase 4` `+6` -> `86/100`
  - `Phase 5` `+4` -> `90/100`

---

## Mission

Remove the split-product confusion where the workspace feels like JuLia on top of a separate OpenCode product surface.

After this plan:

1. JuLia is the only default product identity shown to users in chat, settings, status text, and setup flows.
2. The embedded engine remains in place as an internal implementation surface, not a competing user-facing product label.
3. Provider and model management are explained as JuLia runtime/model connections, with raw provider tokens shown only in advanced/detail contexts where they are operationally useful.
4. The current JuLia chat support boundary remains stable for this pass so branding cleanup does not get mixed with provider expansion work.
5. Settings includes a clear About section that states provenance, references the MIT license, and reduces attribution/legal ambiguity.
6. Public docs align with the product boundary used by the workspace UI.

---

## Scope

### In scope

- User-facing workspace copy that currently exposes OpenCode as a separate product identity.
- Shared frontend model/provider presentation rules and runtime terminology helpers.
- Settings provider-management wording and the new About section.
- README and user-facing docs that explain the runtime boundary.
- Focused regression coverage for updated copy, About content, and model/provider presentation behavior.

### Out of scope

- Renaming internal engine directories such as `dev/engine`.
- Renaming internal hook/module names such as `useOpenCode` or `OpenCodeProvider` in this pass.
- Renaming compatibility environment variables such as `NEXT_PUBLIC_OPENCODE_URL` and `JULIA_AUTOSTART_OPENCODE` in this pass.
- Expanding JuLia chat to support every provider/model already available through the embedded engine.
- Replacing or deleting the embedded OpenCode-derived engine implementation.
- Legal review beyond factual attribution, provenance, and license referencing in product copy.

---

## Phase 0 - Product Boundary and Attribution Freeze

Completion checkbox: [x]

Primary purpose:

Freeze the exact product-language contract and attribution boundary before any implementation begins.

Frozen output: `JuLia/extra/docs/adr/provider-identity-unification-doctrine-v1.md`

Recommended model: `opus(4.6 thinking)`

Concrete work:

- Freeze the top-level public rule: JuLia is the only user-facing runtime/product identity in normal UI flows.
- Freeze the internal-compatibility rule: internal implementation names remain unchanged for this pass.
- Freeze the current JuLia chat model support boundary so the cleanup does not drift into provider expansion.
- Freeze the About-section content contract:
  - JuLia overview
  - embedded engine provenance note
  - MIT license note
  - pointer to root `LICENSE`
  - factual wording only, with no invented legal guarantees
- Freeze how raw provider/model IDs may still appear:
  - allowed in advanced/detail contexts
  - not allowed as the default primary language of the workspace
- Inventory the existing repo/license/provenance surfaces that must remain truthful.

Repository targets:

- `JuLia/extra/jplan/julia-provider-identity-unification-plan.md` (this file)
- `JuLia/LICENSE`
- `JuLia/README.md`
- workspace/settings surfaces that expose provider/runtime identity

Exit criteria:

- The JuLia-first language contract is frozen.
- The internal-name compatibility rule is frozen.
- The About-section attribution block is frozen.
- The no-provider-expansion rule for this pass is frozen.

Serial dependency:

This phase is strictly serial and must finish before any implementation work.

---

## Phase 1 - Shared Runtime Vocabulary and Presentation Layer

Completion checkbox: [x]

Primary purpose:

Create one stable frontend vocabulary layer so user-facing runtime language and provider/model presentation stop being scattered across components.

Recommended model: `gpt xhigh`

Concrete work:

- Centralize user-facing runtime labels, empty states, status text, and error wording used by the workspace.
- Centralize the rule that the normal UI is JuLia-first while advanced/detail surfaces may still expose raw provider/model tokens.
- Centralize provider/model formatting helpers so components stop hardcoding token rendering rules independently.
- Centralize the current JuLia-compatible model filter so later provider expansion is a single follow-up change instead of a distributed refactor.
- Keep the underlying engine APIs, provider auth flow, and internal hook/module names unchanged.
- Define the shared wording for the provider setup path so later phases can reuse one stable terminology set.

Repository targets:

- `JuLia/dev/frontend/src/hooks/OpenCodeProvider.tsx`
- shared frontend helper/util files introduced or updated for runtime vocabulary
- model/provider formatting call sites consumed by workspace UI

Exit criteria:

- There is one stable source of truth for user-facing runtime terminology.
- Provider/model formatting rules are centralized.
- The JuLia support-boundary rule is centralized and reusable.
- No component needs to invent its own product naming rules after this phase.

Serial dependency:

This phase is strictly serial after Phase 0 and must be frozen before UI cleanup lanes begin.

---

## Phase 2 - Workspace Chat and Setup Surface Cleanup

Completion checkbox: [x]

Primary purpose:

Make the workspace chat feel like JuLia end to end instead of JuLia plus a separate OpenCode-branded setup/runtime surface.

Recommended model: `3.1`

Concrete work:

- Replace OpenCode-branded copy in chat, status text, warnings, offline states, and generation states with JuLia-first wording.
- Update the provider setup dialog so it explains model connection as a JuLia runtime setup step rather than an OpenCode product flow.
- Update slash-command/help copy that currently frames OpenCode as the end-user product.
- Preserve advanced/detail visibility for raw provider/model tokens only where operationally useful.
- Keep the current actual model support boundary unchanged in behavior.
- Update related workspace tests to reflect the new language contract.

Repository targets:

- `JuLia/dev/frontend/src/components/workspace/AgentChatPanel.tsx`
- `JuLia/dev/frontend/src/components/workspace/QueryBar.tsx`
- `JuLia/dev/frontend/src/components/workspace/chat/ProviderSetupDialog.tsx`
- related workspace tests

Exit criteria:

- Chat and setup flows read as JuLia-first throughout.
- OpenCode is no longer presented as a competing user-facing product in workspace chat flows.
- Existing setup behavior still works without backend contract changes.

Parallel dependency:

This phase may run in parallel with Phases 3 and 4 only after Phase 1 is complete and frozen.

---

## Phase 3 - Settings Terminology and About Section

Completion checkbox: [x]

Primary purpose:

Make Settings match the JuLia-first product boundary and add a clear About section covering provenance and MIT licensing.

Recommended model: `3.1`

Concrete work:

- Replace Settings wording that currently exposes OpenCode as a separate user-facing product identity.
- Reframe provider-management UI as JuLia model/runtime connections while keeping advanced operational detail available where needed.
- Add a dedicated About section in Settings.
- Include factual About content covering:
  - what JuLia is
  - that it includes an embedded engine surface derived from OpenCode work
  - that the repository carries an MIT license
  - where to find the root `LICENSE`
- Keep the wording factual and compact so it reduces confusion without over-claiming legal conclusions.
- Add or update tests covering About-section rendering and revised settings copy.

Repository targets:

- `JuLia/dev/frontend/src/components/workspace/SettingsTab.tsx`
- any extracted settings/About helper component created during implementation
- related settings tests

Exit criteria:

- Settings reads as JuLia-first.
- The About section is present and visible.
- Provenance and MIT license reference text are included.
- The change reduces attribution/legal ambiguity for end users.

Parallel dependency:

This phase may run in parallel with Phases 2 and 4 only after Phase 1 is complete and frozen.

---

## Phase 4 - Documentation and Public Repo Copy Alignment

Completion checkbox: [x]

Primary purpose:

Align the README and user-facing docs with the same product boundary enforced in the UI.

Recommended model: `gpt xhigh`

Concrete work:

- Update README wording so it clearly states:
  - JuLia is the product/runtime identity
  - the engine under `dev/engine` is an embedded implementation surface
  - compatibility/internal naming remains unchanged where necessary
- Remove or revise user-facing docs wording that implies JuLia contains a second end-user product called OpenCode.
- Preserve truthful technical documentation where OpenCode remains relevant as implementation provenance or internal engine architecture.
- Add concise provenance wording where docs discuss the embedded engine in a user-facing context.

Repository targets:

- `JuLia/README.md`
- user-facing docs under `JuLia/extra/docs/`

Exit criteria:

- README and user-facing docs match the JuLia-first product boundary.
- Docs no longer imply a split end-user product identity.
- Internal implementation provenance remains truthful.

Parallel dependency:

This phase may run in parallel with Phases 2 and 3 only after Phase 1 is complete and frozen.

---

## Phase 5 - Verification and Freeze

Completion checkbox: [x]

Primary purpose:

Verify the cleanup, lock regressions, and freeze the new product-language boundary.

Recommended model: `gpt xhigh`

Concrete work:

- Run focused frontend tests for changed workspace and settings surfaces.
- Run lint/build for touched frontend surfaces and fix regressions introduced by the cleanup.
- Do a final wording consistency pass across chat, setup, settings, and About content.
- Confirm that internal compatibility surfaces remain unchanged in this pass.
- Confirm docs and product copy no longer present OpenCode as a separate user-facing product inside JuLia.

Repository targets:

- frontend tests covering workspace/settings changes
- frontend lint/build verification
- README/docs verification from Phase 4

Exit criteria:

- Tests covering touched surfaces pass.
- Lint/build pass for the relevant frontend verification path.
- JuLia-first terminology is consistent across implemented surfaces.
- The phase output is stable enough to freeze before any later provider-expansion work begins.

Serial dependency:

This phase is strictly serial after Phases 2, 3, and 4 are complete and frozen.

---

## How to execute it

Strict serial order:

1. Phase 0
2. Phase 1

Parallel lanes begin:

- Only after Phase 1 is fully complete and frozen.

Lanes that can run together:

- Phase 2
- Phase 3
- Phase 4

What must be stable before parallel lanes start:

- The JuLia-first product-language contract.
- The internal-name compatibility rule.
- The About-section attribution/provenance wording contract.
- The centralized provider/model presentation rules.
- The centralized JuLia-supported-model boundary.

What must be stable before the final phase starts:

- Phases 2, 3, and 4 must all be complete.
- User-facing wording must be frozen across chat, setup, settings, and docs.

Single model to use for each phase:

- Phase 0: `opus(4.6 thinking)`
- Phase 1: `gpt xhigh`
- Phase 2: `3.1`
- Phase 3: `3.1`
- Phase 4: `gpt xhigh`
- Phase 5: `gpt xhigh`
