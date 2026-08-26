# JuLia

Repo. Not a product. Three **separate** products:

| Folder | What |
| --- | --- |
| `harness/fora` | **Fora** — web/desktop harness |
| `harness/foracli` | Fora CLI harness |
| `harness/forge_test` | Thin harness for Forge |
| `agent/forge` | **Forge** agent |
| `engine/opencode` | complete / provider server |

They do not share Python. They talk JSON over HTTP.

```
python harness/fora/scripts/dev.py dev
python -m agent.forge.forge_server
cd engine/opencode && bun run serve.ts
```

Context: `AGENTS.md` + `glance.md` here, plus a `glance.md` in each product folder.
