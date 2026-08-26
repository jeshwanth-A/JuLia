# Agent Type (Forge hierarchy)

forgeforacli adds a hierarchy agent-type model on top of OpenCode.

## Law

```text
single = child (executor, cannot allocate)
multi  = parent without parent-access (children only; parallel OK)
super  = parent with parent-access (may allocate multi parents and/or children)
```

- A **parent** may allocate parents (super only) or children.
- A **child** cannot allocate anything.
- Child results return to the allocating parent via the Task tool (`task_result`).

## TUI control (overlay)

```text
/agent-type     # opens DialogAgentType (pick single | multi | super)
```

Same pattern as `/agents` / `/models` — palette slash dispatches a TUI command and
opens a dialog; it does **not** inject a chat prompt.

You can also Tab-cycle primary agents: `single`, `multi`, `super`, `build`, `plan`.

## Native agents

| Name | Mode | Role |
|------|------|------|
| `single` | primary | Child / direct worker; `task` denied |
| `multi` | primary | Parent; Task → `worker`/`reviewer`/`explore`/`general` only |
| `super` | primary | Parent; Task → `multi` + workers/reviewers |
| `worker` | subagent | Leaf executor for multi/super |
| `reviewer` | subagent | Leaf verifier for multi/super |

## Depth

- Default Task depth for `multi` root: **1** (children cannot spawn).
- Default Task depth for `super` root: **3** (super → multi → worker).
- Override with config `subagent_depth`.

## Relation to JuLia

Same product law as JuLia Single / Multi / Super Multi, implemented with OpenCode agents + Task tool instead of JuLia graph services.
