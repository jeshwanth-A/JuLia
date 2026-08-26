# Session feedback inbox

Dev-only reports from the session heading **feedback** button.

Each file is one report: your note, then a copy of the session (including tool/error lines).

Contract for agents: [`../AGENTS.md`](../AGENTS.md) + [`../glance.md`](../glance.md).

## Use

1. In Fora Dev, open a session that went wrong.
2. Click **feedback** (next to export). The session is copied; write what broke.
3. Click **Submit**. A markdown file lands here.
4. Point an **existing** agent at `JuLia/harness/fora/reports` (or this inbox) and ask it to drain the reports.

The agent must:

- confirm each issue is still in the live tree
- fix it if it is
- **delete that report file only if the issue is gone**
- leave the file if it cannot reproduce or finish the fix

Do not add a new agent. These are just files.

Inbox `*.md` reports are gitignored so transcripts stay local. Keep this README.
