# Forge Agenting

Source of truth for multi-mind agenting and human talk in JuLia (Forge).

**Principle:** lowest logic, highest intelligence.  
Runtime is a **mailroom**, not a flow controller.

---

## Two channels only

```
                    YOU (human)
                      ↑
                     IRB          ← how hierarchy talks to you
                      ↑
              top of hierarchy    ← only node that addresses you
                      ↑  reports
                   parents
                      ↑
                   children       ← work; report one hop up
```

| Channel | Who | What |
|---------|-----|------|
| **Down** | boss → direct report | orders / create nodes (CRUD blueprints) |
| **Up (hierarchy)** | report → boss | results / blockers / ask_up |
| **Up (human)** | **top only** → you | **IRB** (`create_irb` / `ask_user`) |

**You do not control flow with Talk/Design/Build routers.**  
Models decide when to work, spawn, or ask.  
You only wire the wires.

---

## Hierarchy modes

| Mode | Root | Can spawn |
|------|------|-----------|
| **Child** | Child | nothing (leaf; is also top for that run) |
| **Parent** | Parent | children |
| **God** | God | parents (and act lower) |

Legacy: `single_agent`→child, `multi_agent`→parent, `super_multi_agent`→god.

Physics:

1. Separate context per node  
2. One boss  
3. Command one hop down  
4. Report one hop up  
5. Act self or lower only  
6. No mid-call interrupt  
7. Runtime stamps, routes, schedules — does not invent strategy  

**User query for each node turn = charter/objective only.**  
Role packet (blueprints menu) lives in `hierarchy_instructions` system context — never as the classified user query (avoids false “destructive” from the word delete in menus).

---

## Talking to the human = IRB

When the **top** needs a decision from you, it emits **`create_irb`** (alias `ask_user`).

- Field types (fixed UI controls): **choose** (dropdown) | **configuration** (text/number/etc.) | **toggle** (+ rare tool approval)  
- That becomes `forge_irb_v2` on the assistant message  
- **The model fills `recommended_state` when creating the IRB** (Forge’s recommendations)  
- Form **`state` starts empty** (I choose) so the human can edit  
- Simple card: **IRB 01** · **Fill with Forge Recommendations** · **edit** / **submit**  
- Fill copies `recommended_state` → `state` (local only)  
- Submit returns to **hierarchy top** with the chosen state  
- Session may have many IRBs (01, 02, …) as separate artifacts  

**Non-top** cannot open an IRB. They `create_report` with `ask_up`; top may then `create_irb`.

Runtime **must not invent** IRBs for “design keywords,” route pickers, next-move theater, or OpenCode failures.

---

## CRUD blueprints (optional menus)

Agents may emit:

```hierarchy
{"blueprints":[ ... ]}
```

| Blueprint | Who | Meaning |
|-----------|-----|---------|
| `create_node` | parent/god | spawn lower |
| `create_order` | boss | order direct report |
| `create_report` | any non-root | report up |
| `create_irb` / `ask_user` | **top only** | talk to human |
| `update_*` / `retire_node` / `cancel_order` | boss | change/cancel |

Illegal hops are dropped.

---

## Explicit non-goals

- Capturing / cultivating / leases / owners graph UI  
- Forced design-options IRB from keywords  
- Forced chat-vs-tools product routers as the authority  
- Manual “Choose How Forge Continues” preflight  
- Nonstop as default chat chrome  

Soft recovery (don’t ship “Completed N workspace tools” as an answer) is UX hygiene, not flow control.

---

## Implementation map

| Piece | Location |
|-------|----------|
| Hierarchy contract | `system/contracts/hierarchy_agent_v1.py` |
| Hierarchy runtime + `create_irb` | `dev/backend/services/hierarchy_agent_service.py` |
| Parent / God wrappers | `multi_agent_service.py` / `super_multi_agent_service.py` |
| Modes | `system/contracts/runtime_axes_v1.py` |
| IRB contract | `system/contracts/forge_irb_v2.py` |
| IRB apply / build | `dev/backend/services/agent_service.py` |
| Tree UI | `HierarchyTreeView.tsx` |
| IRB UI | `ForgeIrb.tsx` |

Schemas: `hierarchy_run_v1` (optional `pending_irb`), `forge_irb_v2`.

---

## Doctrine

> **Models decide. Runtime routes.**  
> Hierarchy talks among itself one hop at a time.  
> Only the top talks to the human.  
> How they talk to the human is IRB.

*Aligned with hierarchy + top→IRB redesign; no keyword flow control.*
