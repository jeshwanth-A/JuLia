# Forge Final Dev Build — UI Direction

Status: **Frozen**
Phase: 3 — Final response and agent-graph visual direction
Date: 2026-05-08
Author: Gemini 3.1 Pro (UI Direction)
Depends on: Phase 2 runtime contract (`extra/docs/forge-final-runtime-contract.md`)

---

## 0. UI Philosophy

The final Forge UI drops internal technical jargon ("IRB", "taskation", "execution_mode") in favor of calm, intent-driven language. 

**Key Principles:**
1. **Always-On Controls**: Response options are a native part of the chat stream, not a toggleable "IRB" mode.
2. **Calm Truth**: Action logs are summarized into a single human-readable line by default, with technical details hidden behind an expansion toggle.
3. **Multi-Select Capabilities**: The user isn't forced into rigid "Local" vs "Live" silos; they select exactly what the agent is allowed to touch.

---

## 1. Query Bar & Options UI

The Query Options panel is accessed via the settings icon in the query bar. It contains the four orthogonal runtime axes.

### 1.1 Agent Selector
**Component:** Dropdown or Segmented Control
**Label:** Agent Structure
**State:**
- [x] Single Agent (Default)
- [ ] Multi Agent 
- [ ] Super Multi Agent

*(Note: "Advanced Multi Agent" is completely removed from the UI.)*

### 1.2 Capability Multi-Select
**Component:** Checkbox Group
**Label:** Permitted Capabilities
**State:**
- [x] Use Existing Tools
- [x] Create Tools
- [ ] Use Store

### 1.3 Continuation Mode
**Component:** Dropdown
**Label:** Run Policy
**State:**
- Reply once (Default)
- Continue to checkpoint
- Continue until blocked
- Continue until objective complete
- Nonstop

### 1.4 Control Policy
**Component:** Segmented Toggle
**Label:** Decision Policy
**State:** 
- [Forge Chooses] (Default) | [I Choose]

---

## 2. Response Controls (The "IRB" Replacement)

The component formerly known as "IRB" is now simply the "Response Controls" or "Next Actions" block. It renders directly in the chat stream, attached to the agent's response.

### 2.1 Anatomy of Response Controls
```text
┌────────────────────────────────────────────────────────┐
│ ✦ Waiting for your input (Kicker)                      │
│                                                        │
│ Action Truth: Attempted to build tool. Verification    │
│ failed. [View Details ▾]                               │
│                                                        │
│ ┌────────────────────────────────────────────────────┐ │
│ │ 🛠️ Tools require approval                         │ │
│ │                                                    │ │
│ │  create_python_script                  [Medium]    │ │
│ │  Reason: Requires local file write     [Approve]   │ │
│ │                                        [Deny]      │ │
│ └────────────────────────────────────────────────────┘ │
│                                                        │
│ [ Fill with Forge Recommendations ✨ ] [ Submit 🚀 ]   │
└────────────────────────────────────────────────────────┘
```

### 2.2 Action Truth Presentation
**State: Collapsed (Calm)**
- Displays a single sentence summarizing the `next` or `blocked` or `failed` state.
- Icon reflects the state (e.g., 🔴 for failed, 🟢 for verified, ⏳ for planned).

**State: Expanded (Technical)**
- Displays a chronological list of states:
  - `Planned:` Intent to read file.
  - `Attempted:` Executing `read_file`.
  - `Verified:` File read successfully.

### 2.3 Resource Chips/Cards
When files, tools, or programs are attached to a response block, they render as actionable chips.
- **Files:** `📄 utils.py` (Click to open in editor)
- **Programs:** `▶️ build.sh` (Click to open run panel)
- **Tools:** `🔧 analyze_data` (Click to open tool details)
- **Options:** `⚙️ System Settings` (Click to open configuration block)

---

## 3. Nonstop Affordances

When the `Nonstop` continuation mode is active, the UI must provide clear feedback and kill-switches.

### 3.1 Nonstop Run State Indicator
A persistent banner or overlay at the top of the chat or workspace indicating the loop is active.
```text
┌────────────────────────────────────────────────────────┐
│ 🔄 Nonstop Active: "Refactoring authentication module" │
│ Iteration: 4/10 | Budget: $0.14 / $1.00                │
│                                                        │
│                  [ ⏸️ Pause ] [ 🛑 Stop ]              │
└────────────────────────────────────────────────────────┘
```

### 3.2 Nonstop Response Block
During a Nonstop run, the Response Control block automatically proceeds unless paused, but leaves a checkpoint trail.
- If paused by the user, the block converts to `I Choose` mode, allowing the user to `Configure`, `Retry`, or `Resume Nonstop`.

---

## 4. Multi Agent & Super Multi Agent UI

When Multi Agent or Super Multi Agent modes are active, the chat stream needs to represent delegation and parallel execution.

### 4.1 Multi Agent Graph Visualization
Instead of a flat chat transcript, a directed acyclic graph (DAG) or a nested thread view is shown.

**Nested Thread UI (Recommended for Chat):**
```text
👤 Owner Agent: "I will delegate the database schema and the API endpoints."
  ├─ 🤖 Child Agent (DB Expert) [Active 🔄]
  │    ├─ Action Truth: Planned schema creation.
  │    └─ 📄 schema.sql
  │
  ├─ 🤖 Child Agent (API Dev) [Completed ✅]
  │    ├─ Action Truth: Verified endpoints.
  │    └─ 📄 routes.py
  │
  └─ 👤 Owner Agent (Synthesis): "Waiting for DB Expert to finish."
```

### 4.2 Super Multi Agent (Recursive Ownership)
Visually similar to Multi Agent, but Child Agents are labeled as "Sub-Owners" if they spawn their own children.
UI must include a "Command Governance" log showing accepted/rejected commands between agents.
- **Command Log Example:** `Owner Agent requested Sub-Owner to pause. Status: Accepted.`

### 4.3 Guild Preset Editor
Allows the user to define the "persona" or "guidance" for dynamic child agents.
**Location:** Workspace Settings -> Guild
**Form:**
- **Heading:** (e.g., "Frontend Specialist")
- **Default Model:** (Dropdown: e.g., Claude 3.5 Sonnet)
- **Guidance:** (Textarea: e.g., "Always use Tailwind utility classes. Prefer functional components.")

---

## 5. Annotated UI States

### State A: Normal Response (Forge Chooses)
- **Action Truth:** `Planned:` Next steps identified.
- **Resource Chips:** Shows any files modified.
- **Buttons:** `[ Continue ]`
- **Behavior:** If no approval is needed, the `[ Continue ]` button auto-triggers after a short delay (or immediately), leaving the block as a historical record.

### State B: Tool Approval Required
- **Action Truth:** `Blocked:` Tool requires explicit approval.
- **Approval Block:** Lists the tool (e.g., `execute_bash`), the risk level (`High`), and the reason.
- **Buttons:** `[ Approve All & Continue ]` `[ Deny & Stop ]`

### State C: Tool Creation
- **Action Truth:** `Attempted:` Creating new tool `format_json`.
- **Resource Block:** `🔧 format_json (Status: Testing)`
- **Behavior:** The UI streams the test results. Once `Verified`, the tool chip turns green and becomes clickable.

---

*End of UI Direction. This document defines the visual layout and interaction states for Phase 3.*
