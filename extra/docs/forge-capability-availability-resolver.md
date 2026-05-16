# Forge Capability Availability Resolver Contract

**Status:** Final
**Phase:** 11 (Forge Final Dev Build)
**Date:** 2026-05-08

---

## 1. Goal and Doctrine

Forge's capability discovery is no longer based on vague "patternization" or "repetition-to-abstraction." Capability resolution is now a deterministic decision model: **The Capability Availability Resolver**.

When Forge encounters a task or intent, it does not wait for the user to repeat themselves three times before offering a tool. Instead, it asks:
1. What capability is needed to fulfill this intent?
2. Is that capability available?
3. If not, how can it be obtained under the currently permitted capability modes?

This contract defines how Forge traverses capability options and how it surfaces those choices to the user.

---

## 2. The Lookup Order

When a task requires a capability (e.g., fetching a URL, running a database query, editing an image), Forge evaluates availability in a strict deterministic order.

### Step 1: Selected Existing Tools
Forge first checks the built-in system tools and any existing Forge-domain tools that match the required intent.
- **Enabled if:** `Use Existing Tools` is selected in `Permitted Capabilities`.

### Step 2: Selected Project Tools
If no existing global tool matches, Forge checks for scoped project tools (e.g., dynamic tools previously created in this project).
- **Enabled if:** `Use Existing Tools` is selected in `Permitted Capabilities`.

### Step 3: Selected Store / Package Tools
If the project lacks the capability, Forge searches the connected package/store registry for installed capabilities.
- **Enabled if:** `Use Store` is selected in `Permitted Capabilities`.

### Step 4: Generated Tool Option
If no existing tool exists across global, project, or store scopes, Forge determines if a dynamic tool can be generated to satisfy the intent (e.g., creating a Python handler script).
- **Enabled if:** `Create Tools` is selected in `Permitted Capabilities`.

---

## 3. Control Policy Surfacing

The way Forge acts upon the lookup result depends strictly on the active **Control Policy**.

### Forge Chooses
When `Control Policy` is set to `Forge Chooses`, Forge acts autonomously to resolve capability gaps:
- **Found:** Auto-invokes the found tool (subject to normal confirmation policy).
- **Generated:** If `Create Tools` is allowed, Forge automatically generates the tool, runs its `test_tool` validation, and proceeds to use it if the test passes.
- **Blocked:** If all scopes are exhausted and `Create Tools` is disabled, Forge halts and emits a `blocked` state in the action truth, prompting the user.

### I Choose
When `Control Policy` is set to `I Choose`, Forge halts at the decision boundary instead of executing:
- **Found:** Surfaces a response control offering the found tool for execution approval.
- **Generated:** Surfaces a response control suggesting the creation of a new project tool, detailing the proposed blueprint.
- **Store:** Surfaces a suggestion to install/use a matching store capability.

---

## 4. Signals: Repetition, Failures, and Task Shape

While patternization is no longer the primary driver, runtime signals still influence *when* Forge triggers the resolver for capability enhancement:

- **Repeated Work:** If Forge performs the same low-level file/command sequence repeatedly in a session, it signals an opportunity for a bundled capability. The resolver will evaluate if `Create Tools` is allowed and suggest a macro-tool.
- **Failures / Unavailable Tools:** When a required tool is missing, and the lookup order exhausts all allowed options, this is a hard signal. The resolver outputs an explicit capability gap, and the response control suggests adjusting `Permitted Capabilities`.
- **Task Shape:** Complex, ambiguous intents (e.g., "analyze this repository's security") signal the resolver to look for high-level store packages or suggest generating a specialized evaluation tool before attempting a messy manual implementation.

---

## 5. Action-Truth Output

Every availability decision must be recorded in the Action Truth. A missing capability is not a silent failure; it is a tracked state.

**Resolver Output Mapping:**

| Scenario | Action Truth State | Description |
| :--- | :--- | :--- |
| Resolving capability | `planned` | "Evaluating capability requirements for task..." |
| Capability Found | `attempted` | "Located existing tool: `[tool_name]`" |
| Capability Missing (Forge Chooses + Create Tools) | `attempted` | "Capability missing. Generating project tool..." |
| Capability Generated | `verified` | "Tool `[tool_name]` generated and passed testing." |
| Capability Blocked (No options available) | `blocked` | "Missing required capability. Adjust Permitted Capabilities to proceed." |
| Surfacing Choices (I Choose) | `next` | "Awaiting capability selection from user." |

### Response Resources
The outcome of the Capability Availability Resolver is embedded in the Response Envelope under the `forge_irb_v2` schema. Missing capabilities or generation suggestions are presented via standard **Options** and **Tools** resource chips.

---
*End of Contract. Proceed to Phase 12 for implementation.*
