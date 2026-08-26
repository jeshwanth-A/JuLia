# forge_test

Standalone Fora-like harness for working on Forge. Does not import or edit JuLia.

```bash
JuLia/harness/forge_test/run                  # http://127.0.0.1:7300
JuLia/harness/forge_test/run --port 7300
```

Pick **Agent** (default `forge`) and **Engine** (default `opencode`), then **Apply & start**. Chat only talks to the agent (`POST /v1/letter`). Tab toggles response view and the node graph.

When JuLia is listen-ready, Apply & start wraps the engine onto the agent from `JuLia/agent/*/MANIFEST.json` and `JuLia/engine/*/MANIFEST.json`. Until then, point at a stub:

```bash
python3 JuLia/harness/forge_test/stub_agent.py   # prints a URL
JuLia/harness/forge_test/run --agent-url http://127.0.0.1:PORT
```

Tests (stdlib harness + JuLia venv pytest):

```bash
cd JuLia/harness/forge_test && ../../.venv/bin/python -m pytest tests -q
```
