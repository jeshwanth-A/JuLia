# New Node System — Current Truth (shipped)

> **Target:** JuLia (`agent/forge/` + `harness/fora/`)  
> **Status:** Live on the letter path (not leftover inline ReAct)  
> **Date:** 2026-09-17  
> **Do not confuse with the original G0/P0/C0 proposal.** That caste is gone.

This file is **what the tree does now**, not a wishlist.

---

## 1. Shape

- Human is `U0`. Root is always `n0`. Children are `n0.0`, `n0.1`, `n0.0.0`, …
- Identity is dotted position. No God / Parent / Child rank.
- **Single** session: `n0` only. Tools + letters to `U0`. Cannot create children.
- **Multi** session: any node may create direct children, letter parent / direct children / `U0`, delete a direct child (cascade).
- Skip-level letters are dropped (`n0` cannot letter `n0.0.1`).
- You always talk to `n0`. `n0` (or any node) may letter you; that does not wait for a reply.
- Old G0/P0/C0 runs are wiped on the next letter.

---

## 2. Activation

A node speaks only when **activated**: a letter arrived, or a tool result arrived.

**One pulse may emit letters and tools together.** Letters fire immediately (children enqueue). Tools start at once.

Same node: **one think at a time**. New letters and landed tool results ride an explicit **train** (inbox with ids). While the node is thinking, arrivals are parked and shown as queued. When the think **ends**, the next pulse dumps **everything ready** (context budget 12). `done` is refused while the train is nonempty. Different nodes may think at the same time.

User follow-up while `n0` is busy: **parked**, not abort. View work shows `train: N waiting`.

Letter targets: parent, direct children, `U0`. Down-letter may set/change that child’s model + thinking (sticky until the next letter that names a pair).

---

## 3. Live Node Status (LNS)

On every pulse the node gets a compact digest of **itself + descendants only**. Parent internals and sibling branches are hidden.

LNS includes: topology, current model/thinking per node, recent letters on the subtree + parent boundary, tool ledger (running / done / error).

It is a **digest**, not a full transcript.

---

## 4. Tools (Fora)

- Every `run_tool` in a hop **starts immediately**, in parallel.
- A fast call is **not** held behind a slower call (other node or same node).
- When Fora posts results, it sends **every call that has already finished in that moment** (bundle what’s ready). Still-running calls ride a later post.
- Results are tagged to the asking node (`n0.0::c1`). Only that node’s transcript gets them.
- After a result lands, **that node continues** (next think). It does not wait for the rest of its own in-flight tools from that breath.

---

## 5. Done

The run is finished when: no in-flight activation, no in-flight tools, empty mailboxes, all agent nodes idle/done/stopped/error.

Don’t Stop / Ultimate: no pulse / node / depth caps. Stop button still kills the turn.

---

## 6. Options (Fora)

- Agent structure: **Single** | **Multi**
- **Model headings:** named rows (heading + model + thinking). Self = query-bar model. `n0` sees these and may allocate on a down-letter.
- Query-bar model is `n0`’s model. A node does not change its own model; parent does via letter.

---

## 7. What this is not (yet)

- Not two overlapping `complete()` calls on the **same** node (`n0#1` / `n0#2`). That is a rejected fork, not a gap. Related work rides the train; independent work is a **child**.
- Not mid-token LNS (board updates at events: letter in, pulse start, tool result, ops applied).
- Prompt file-ownership is not a lock. Two nodes can still clobber the same path.

---

## 8. CRUD (wire)

```text
{"op":"create","heading":"backend","model":"cp/…","thinking":"high","text":"own backend/"}
{"op":"letter","to":"n0.0","text":"…","model":"cp/…","thinking":"low"}
{"op":"delete","to":"n0.1"}
{"op":"up","text":"…","speech":"…","done":true}
```

Create may include a task; that also letters the new child. `stop` maps to delete.
