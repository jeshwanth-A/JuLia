Using the uploaded brief and architecture contract:  

The brief asks for build/product-goal/autonomy placeholders to be filled before use, but they are still blank in the file, so the answer below assumes a **balanced** autonomy posture and standard confirmation boundaries for destructive, external, or policy-changing actions.

A good one-line fill for the missing “feel” field would be: **“JuLia should feel like a workspace-native operator that can inspect, make, organize, and explain things predictably without being micromanaged.”**

## 1. Problem framing

JuLia’s problem is not that it lacks power. The docs already describe a structured runtime with canonical authority roots, managed extensions, executable surfaces, and mutable user-profile storage. The real problem is that the product does not yet present that power through a crisp agent identity, a crisp capability contract, and a crisp object model for outputs. As a result, JuLia can feel generic, users cannot tell what it can do right now, and they cannot predict where created things will land.

The brief is explicit about five failures: weak JuLia identity, uneven capability exposure, muddy file/vision/view boundaries, weak tooling visibility, and inconsistent output promotion. Those are not five separate bugs; they are one boundary-design problem showing up in five places.

One especially important ambiguity in the current contract is that the listed canonical user roots include `visions`, `state`, `logs`, and `cache`, but there is no separately named durable user `files` root in the excerpted contract. That omission likely contributes to the current mental-model drift, because “visions” is first-class in storage while ordinary created files are not equally explicit in the user-profile model.

My opinionated diagnosis is this:

* JuLia needs to behave like an **operator inside a runtime**, not like a chatbot with occasional tools.
* JuLia needs a **layered capability model** so permission, tool exposure, UI exposure, and confirmation are not conflated.
* JuLia needs a **five-object model** users can actually learn: response, file, asset, viewer, view.
* JuLia needs a **durable artifact contract** so “created” means something exact.

## 2. Recommended product model

Use these concepts consistently and stop overloading the same words.

### Core concepts

**Response**
A response is just chat output. It is ephemeral unless it references a durable object. A response is never the source of truth for created content.

**File**
A file is a durable byte object at a path. It is the default result for reports, exports, generated documents, code, and other saved outputs.

**Asset**
An asset is a curated, reusable object meant for browsing, previewing, attaching, or reusing in future work. Today this seems closest to what the product calls a “vision.” My recommendation is to keep the storage compatibility you need, but move the user-facing concept toward **Asset** or **Library item**.

**Viewer**
A viewer is a UI surface that displays a file or asset. The current preview overlay should be treated as a viewer, not as a view.

**View**
A view is a saved state inside a viewer: camera, zoom, filters, selected layers, render mode, current page, timeline position, and similar state.

**Artifact**
Artifact should be the internal umbrella record for “something JuLia created, changed, imported, exported, or promoted.” It is not the main user-facing term. It is the internal truth layer that lets the product say exactly what happened.

### Naming model

Most confusion disappears if the UI uses concrete nouns:

* **Chat**
* **Files**
* **Assets** or **Library**
* **Views**
* **Activity**

I would not keep **Vision** and **View** as neighboring first-class user-facing nouns unless branding forces it. They are too easy to confuse. Best default:

* Internal/storage compatibility may keep `visions`
* User-facing label becomes **Assets** or **Library**
* Transitional label can be **Visions (Assets)** for one release

That is the naming choice most likely to reduce confusion.

### Should JuLia unify the concepts?

Yes, but only internally.

* Introduce **artifact** as the internal umbrella.
* Keep **file**, **asset**, **viewer**, **view**, and **response** separate in the product model.
* Do **not** invent “intent vision.” It is too abstract and too brand-loaded.
* Do **not** use “context asset” as the only umbrella, because not every result is context media.

### Asset / “vision” CRUD

Full asset CRUD should be:

**Create**

* upload
* fetch/import
* generate
* capture screenshot
* promote existing file into asset
* duplicate existing asset

**Read**

* browse/search/filter
* preview
* inspect metadata and provenance
* attach/detach from current chat/workflow

**Update**

* title
* description/notes
* tags
* collection/project
* preview thumbnail
* source URL or source note
* role: reference, deliverable, example, inspiration, debug capture
* default viewer
* pin/favorite
* retention/archive status

**Delete**

* soft delete first
* hard delete later
* undo window

**Version**

* regenerate or edit creates a new revision
* preserve provenance and parent-child relation

Immutable fields should include:

* asset id
* created timestamp
* creator actor
* content hash
* original source type

### Should normal created files auto-promote into Assets/Visions?

Default: **no**.

Auto-promotion should happen only when at least one of these is true:

1. The user explicitly asked to save it to Assets/Visions/Library.
2. The output class is inherently reusable visual/context media.
3. The tool policy says this output type is always an asset.
4. The user is building a collection and the action is clearly “import into library,” not just “create file.”

Otherwise, the result stays a file and the UI says exactly that.

### Should there be `promote_to_vision`?

Yes. I would actually implement it as an internal `promote_to_asset` action and optionally expose a UI alias if you keep the word “Vision.”

That action should:

* create or update the asset metadata record
* generate preview/thumbnail if possible
* link the asset to its backing file
* record provenance
* place it in the user’s asset/library area
* return a stable asset id
* optionally snapshot-copy the file if immutability is required

### Classification defaults

Best default classification:

* **PDFs and generated documents**: file by default, promotable asset optionally
* **Reports and exports**: file by default
* **Generated images/audio/video**: asset by default, backed by a file
* **Screenshots**: asset by default if captured for reference/debug/reuse
* **Fetched media**: asset if imported for reuse; otherwise temporary attachment only
* **Exported 3D models or project bundles**: file by default
* **Saved camera/layout states**: view, not asset

### View model

The current preview overlay should be renamed in product language to **Preview** or **Viewer**. That is the answer to the brief’s question about whether the overlay is really a `view`: it should not be treated as one.

Actual view CRUD should mean:

* create a saved state for a specific target
* read/list available saved states
* update title, notes, camera/filter/layout state
* delete/archive saved states
* duplicate from current viewer state
* restore/open a saved state

Agent-controlled view actions should be limited to:

* create suggested views
* restore named views
* adjust the current view when explicitly asked
* save a useful snapshot while working

User-controlled view actions should include:

* choosing defaults
* pinning/favoriting
* deleting views
* deciding which views are shared or persistent
* overriding live camera/navigation at any time

The agent should never keep moving the user’s view around autonomously after the user has taken control.

## 3. Recommended runtime model

The runtime model should be layered, because broad permission alone is not enough. The brief explicitly calls out that permission may exist while tool/API/UI exposure is still missing.

### The correct separation

Use this stack for every action:

**1. Permission**
What authority exists at all?

**2. Tool exposure**
What is callable by the agent?

**3. Backend API exposure**
What stable service contract exists?

**4. UI exposure**
What can the user see and trigger?

**5. Confirmation policy**
Under what conditions is human approval required?

These should not be the same layer.

### Capability architecture pattern

Implement four registries plus one policy engine:

**Capability registry**

* the raw authority model
* file read/write, asset CRUD, view CRUD, sandbox execution, fetch, package actions, etc.

**Tool registry**

* agent-callable verbs with structured input/output
* only a subset of capabilities become tools

**API registry**

* backend contracts for persistence and multi-client consistency

**UI registry**

* user-facing buttons, menus, viewers, cards, panels

**Policy engine**

* confirmation, logging, risk classification, and recovery requirements

Each action descriptor should include fields like:

* `capability_id`
* `action_id`
* `actor`
* `allowed_surfaces`
* `scope`
* `risk_class`
* `confirmation_mode`
* `audit_mode`
* `result_type`

### Live capability matrix

JuLia should have one machine-readable capability matrix and two renderings of it:

**Agent rendering**

* compact JSON in runtime context every turn, or on state change

**User rendering**

* a simple panel:

  * Available now
  * Needs confirmation
  * Unavailable / not configured

Recommended fields:

* capability name
* current availability
* actor: agent, user, system
* surface: tool, API, UI
* scope: which roots/resources it can touch
* confirmation rule
* result types
* blocked reason if unavailable

That single object fixes both the agent’s uncertainty and the user’s uncertainty.

### How to decide system capability vs tool vs API vs frontend-only

Use this rule set:

**System capability**
Use when it is low-level authority or substrate behavior.
Examples: raw file write, sandbox execution, asset persistence, registry updates.

**Agent tool**
Use when the action is composable, bounded, and useful in reasoning.
Examples: `create_file`, `promote_to_asset`, `save_view`, `run_script`, `list_assets`.

**Backend API**
Use when multiple clients or surfaces need stable persistence and consistency.
Examples: artifact CRUD, view CRUD, action logs, capability introspection.

**Frontend-only interaction**
Use when it is purely presentation or transient interaction.
Examples: hover preview, panel resize, drag handle, temporary highlight.

### Storage boundaries

Keep the existing high-level roots exactly as the contract intends:

* `system/` stays policy and execution authority
* `tools/`, `agents/`, `views/` stay managed runtime extensions
* `dev/` stays executable surfaces
* `user/` stays mutable profile data
* `extra/` stays docs/plans/reference material

Then tighten the user-profile model:

* Add **`user/profiles/local/files/`** as the canonical durable file root
* Keep **`user/profiles/local/visions/`** for backward compatibility, but treat it as the asset/library store
* Put saved user view instances under **`user/profiles/local/state/views/`**
* Put artifact index/state under **`user/profiles/local/state/artifacts/`** initially
* Put action logs under **`user/profiles/local/logs/actions/`**

Very important distinction:

* top-level **`views/`** = runtime extension/viewer definitions
* user-level saved **views** = persisted state records under the active profile

That separation fits the current contract instead of fighting it.

### Default confirmation policy

My recommended defaults, since the brief’s placeholders were not filled:

Always require confirmation for:

1. deleting, overwriting, or moving durable user data
2. external side effects: publish, share, network-send, package install, anything outside the sandbox
3. policy, permission, or system-level changes

Do not require confirmation for:

* read-only inspection
* local reversible work the user clearly requested
* creating a new local file in the workspace when the requested deliverable is obvious

### Shell / action execution

JuLia should provide:

* **hidden internal execution** for normal tasks
* **a visible task/action log** for everyone
* **an optional visible command runner** for advanced users or dev mode
* **not** a raw terminal as the default primary UX

That is the right mix. It exposes power without turning the product into a shell.

### Exact “created something” contract

When JuLia says it created something, the system should enforce this contract:

* a durable write or durable metadata commit has completed
* an artifact record exists
* the artifact has a stable id
* the storage location is known
* the classification is known: file, asset, view, export, etc.
* the result is linked to the action log entry that produced it

No artifact record, no “created” claim.

A minimal artifact record should include:

* `artifact_id`
* `kind`
* `display_name`
* `storage_ref`
* `asset_id` if promoted
* `view_id` if applicable
* `created_by_action_id`
* `status`
* `created_at`

## 4. Prompt and behavior strategy

The brief asks how to make the agent act like JuLia instead of a generic assistant, and that is mostly a prompt-and-context architecture problem.

### System prompt should include four blocks

**Identity block**

* “You are JuLia, the workspace operator for this runtime.”
* not a generic assistant
* responsible for turning intent into bounded actions and durable outputs

**Capability block**

* live capability matrix
* storage roots in scope
* confirmation boundaries
* which tools are exposed right now

**Runtime-state block**

* active profile
* current attachments/assets
* open viewers
* current saved views
* recent artifacts and recent action results

**Output-discipline block**

* never say created/saved/imported unless committed
* always report where things went
* always distinguish file vs asset vs view vs response

### The right initiative policy

The best default initiative policy is:

**Bounded local initiative.**

Meaning:

* inspect first
* take the next safe local step when intent is clear
* continue through standard local substeps when the requested deliverable is obvious
* stop at the first destructive, external, ambiguous, or policy boundary
* report precisely what happened and where outputs live

That is proactive enough to feel useful, but not reckless.

### Make JuLia proactive without making it annoying

Use initiative tiers:

**Tier 0 — Ask**
When the request is ambiguous or crosses a confirmation boundary.

**Tier 1 — Inspect**
Gather context silently.

**Tier 2 — Prepare**
Draft, scaffold, or line up the next action.

**Tier 3 — Act**
Take one bounded local action.

**Tier 4 — Continue**
Continue a standard local workflow only when the user asked for a concrete outcome and the remaining steps are routine.

Balanced autonomy should default to Tier 3 and allow Tier 4 only when:

* the goal is explicit
* the actions are local
* the work is reversible or low-risk
* the outputs can be reported cleanly

### What the agent should know every turn

Every turn, JuLia should see:

* who it is
* what the product is
* what it can do now
* what requires confirmation
* what objects exist right now in the workspace
* what the user is currently focused on

That is the “strong capability manifest” the brief says is currently missing.

## 5. UX strategy

The UX should make the object model visible without explaining architecture jargon.

### In chat

After any action, show a compact result card:

* action completed
* type: file / asset / view / export
* exact name
* exact location
* whether it was added to Assets/Visions
* next actions: open, reveal, promote, attach, view log

For example:

* “Created file: `love.pdf`”
* “Location: `user/profiles/local/files/reports/love.pdf`”
* “Not added to Assets”
* “Actions: Open · Promote to Assets · Show activity”

That single card fixes a lot of trust problems.

### In the context panel

Show durable current context:

* attached files
* attached assets
* current viewer target
* current saved view
* recently created outputs

Do not bury this in chat text.

### In the activity log

Show execution truth:

* action summary in plain language
* tools or commands used
* paths touched
* artifacts produced
* exit status
* error details
* retry / undo / open log

This is where shell-like execution becomes understandable without becoming a terminal.

### Viewer vs view in UX

Rename the overlay to **Preview** or **Viewer**.
Use **View** only for saved state.

That one rename is disproportionately valuable.

### Capability visibility

Give users a small capability/status surface, not a giant admin page. Something like:

* Can create files
* Can save assets
* Can run local scripts
* Needs confirmation for external actions
* Cannot publish/share until configured

That makes JuLia feel reliable and intentional.

## 6. Implementation phases

The brief asks for a 3–5 phase plan and to separate quick wins from foundational work.

### Phase 1 — Identity and output contract

**Low risk, high leverage**

* update system prompt with JuLia identity
* inject a minimal capability manifest each turn
* add bounded-initiative policy
* change response language so “created” is used only after durable commit
* rename UI overlay copy from “view” to “preview” where possible

This is mostly prompt-only and UX copy work.

### Phase 2 — Artifact and action backbone

**Foundational backend work**

* introduce `artifact_record_v1`
* introduce `action_log_v1`
* require create/update tools to return artifact metadata
* add confirmation policy engine with risk classes
* expose capability matrix API

This is backend/runtime work and should happen before deep UI polish.

### Phase 3 — File / asset / view data model cleanup

**Deliberate data-model phase**

* add canonical user file root
* formalize asset schema for current Visions behavior
* add explicit promote action
* split viewer vs view in persisted data
* define saved-view schema under user state

This is where deliberate migration begins.

### Phase 4 — UX exposure and advanced controls

**Frontend productization**

* result cards in chat
* context panel for current durable objects
* activity log panel
* asset/library browser
* saved views UI
* optional advanced command runner

This is mostly frontend, backed by the phase 2 and 3 models.

### Phase 5 — Migration, compatibility, and hardening

**Necessary cleanup**

* add compatibility alias from Visions to Assets if renamed
* migrate existing output records
* add migration sentinels
* improve rollback and failure handling
* add telemetry and tests around classification and confirmation

The current contract already uses a one-time idempotent migration sentinel for legacy `workspace_data/`. Reuse that same pattern for any new storage migration such as a dedicated files root or asset-schema migration.

### By change type

**Prompt-only**

* identity block
* initiative policy
* output-language contract

**Backend/runtime**

* capability matrix
* artifact records
* action log
* confirmation policy engine
* promote action

**Frontend UX**

* preview vs view rename
* result cards
* context panel
* activity log
* capability status UI

**Data model changes**

* dedicated files root
* asset schema
* saved-view schema
* optional Visions-to-Assets migration

### Low-risk incremental work

* prompt changes
* capability manifest
* output result card
* activity log surface
* explicit promote button

### Work that needs deliberate migration

* adding `user/profiles/local/files/`
* changing user-facing naming from Visions to Assets
* making artifact records the source of truth
* persisted saved-view model

## 7. Tradeoffs and rejected alternatives

**Reject: “Everything is a vision.”**
Too much overload. Reports, code, exports, screenshots, and saved camera states are not the same kind of thing.

**Reject: “Everything is just a file.”**
Too little structure. You lose reuse semantics, provenance, preview intent, and clear UX around context assets.

**Reject: “Preview overlay is a view.”**
That blocks meaningful view CRUD and keeps confusing presentation with saved state.

**Reject: “Permission automatically means tool exposure.”**
The brief already identifies this failure mode. Broad authority without exposure control creates inconsistency and surprises.

**Reject: “Raw terminal as primary UX.”**
Too developer-heavy, too risky, and not aligned with the product’s operator model.

**Reject: “Chat response is evidence of completion.”**
Trust breaks as soon as the user cannot find the output.

## 8. Concrete next actions

1. **[Quick win]** Write `julia_identity_v1` for the system prompt: mission, scope, initiative policy, and output discipline.
2. **[Quick win]** Define `capability_matrix_v1` and inject it into agent context every turn.
3. **[Foundational]** Define `artifact_record_v1` and require all create/update operations to return it before the assistant says “created.”
4. **[Foundational]** Define `action_log_v1` with touched paths, status, output artifact ids, and recovery hints.
5. **[Foundational]** Add explicit `promote_to_asset` / `promote_to_vision` and wire it to asset metadata + preview generation.
6. **[Migration]** Introduce `user/profiles/local/files/` as the canonical durable file root and add a one-time migration sentinel.
7. **[UX + data]** Split **Viewer** from **View** in both copy and schema; store user-saved views under profile state, not in the top-level runtime extension area.
8. **[Quick win UX]** Add standardized result cards in chat for file creation, asset promotion, exports, and view saves.
9. **[UX]** Add a lightweight capability/status panel and a visible activity log.
10. **[Hardening]** Add tests for classification defaults, auto-promotion rules, confirmation rules, artifact creation, and migration safety.

The strongest first move is to ship the **identity + capability + output contract** before renaming everything else. That will make JuLia feel more like JuLia almost immediately, and it sets up the later file/asset/view cleanup on solid ground.

