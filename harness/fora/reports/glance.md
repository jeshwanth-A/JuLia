# Fora session reports — Definitive Project Context

> This folder’s context file. Files for an **existing** agent to drain.
> Not a product. Not a new agent. Not Forge.

## Snapshot

| Fact | Value |
| --- | --- |
| Last audited | 2026-08-17 |
| Folder | `JuLia/harness/fora/reports/` |
| Product | Fora Dev session-feedback inbox |
| Primary action | `@` this folder (or `inbox/`) and ask an existing agent to drain reports |
| Latest change | Pair installed. Agents must verify each issue still exists, fix it, delete the report only if fixed. |

## How To Read This File

1. **Stable baseline** — Dev **feedback** writes one markdown file per report into `inbox/`.
2. **Current snapshot** — inbox starts empty except `README.md`.

## Part 1: What This Actually Is

Jashu hits Fora issues while using **Dev**. The session heading **feedback** button copies the session, takes a note, and writes:

`inbox/YYYY-MM-DDTHHMMSSZ-<slug>.md`

Each file has the note on top and the session transcript under `## Session` (tool/error lines included). Those files are gitignored. `inbox/README.md` stays in git.

An existing agent (Grok, Codex, etc.) reads the pile, fixes Fora (or Forge/engine if that is what broke), and removes the file when the issue is gone.

This folder also still contains leftover manufacturing `report_generator.py`. That is **not** the session inbox.

## Part 2: Who Uses This

- **Jashu in Dev** — files reports from the session heading.
- **An existing coding agent** — `@JuLia/harness/fora/reports` or `@…/reports/inbox`, then drain.

Publish Fora has no feedback button.

## Part 3: Core Concepts

- **Report** — one markdown file in `inbox/`.
- **Verify** — the issue is still in the live tree, not only in the old transcript.
- **Fix** — change the real product, then prove it.
- **Delete** — remove that `.md` only after the issue is gone (fixed now, or already gone).

## Part 4: How The Main Flow Works

```
Dev session heading → feedback
  → copy session + note box
  → Submit
  → POST /api/dev/session-reports (Dev-only)
  → session_report.py writes inbox/*.md
  → later: existing agent reads inbox
       → still there? fix, verify, delete
       → already gone? delete
       → cannot finish? leave the file
```

## Part 5: Map

| Path | What |
| --- | --- |
| `inbox/*.md` | Live reports (gitignored except README) |
| `inbox/README.md` | How Jashu files a report |
| `../session_report.py` | Writer used by the API |
| `../backend/routers/session_reports.py` | `POST /api/dev/session-reports` |
| `report_generator.py` | Leftover manufacturing HTML/JSON generator — ignore for this inbox |

## Development Workflow

File a report from Fora Dev. Drain with an existing agent pointed at this folder. After a Fora code fix, update `../glance.md`. Hub **Fora (dev)** must be restarted once for the new POST route to load (API runs with reload off).

## Known Risks

- Inbox markdown can contain session secrets. Do not commit those files.
- A report can be stale. Always re-check before coding.
- Do not “fix” leftover manufacturing `report_generator.py` unless a report is actually about that file.

## Quick Reference

| Question | Answer |
| --- | --- |
| New agent? | No. Files only. |
| Where are the issues? | `inbox/*.md` |
| Still there? | Check live tree first. |
| Fixed? | Delete that report. |
| Not fixed? | Leave the file. |
