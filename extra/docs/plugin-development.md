# JuLia Plugin Development Guide

This guide documents the runtime plugin contract implemented by:
- `core/plugin_manifest.py`
- `core/plugin_manager.py`
- `core/registries/*`

## 1) Plugin package layout

Each plugin is a folder under `plugins/installed/<plugin-id>/`:

```text
plugins/
  installed/
    my-plugin/
      plugin.json
      main.py
```

`main.py` is optional for `preset` plugins (presets use `overrides` only).

## 2) `plugin.json` schema

The manifest is validated by `PluginManifest.from_dict(...)`.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| `id` | string | Yes | Kebab-case; regex `^[a-z0-9]+(?:-[a-z0-9]+)*$` |
| `name` | string | Yes | Human-readable plugin name |
| `version` | string | Yes | Plugin version token |
| `description` | string | Yes | Plugin description |
| `type` | string | Yes | `tool`, `model`, `memory`, `router`, `card`, `loop`, `preset`, `provider` |
| `author` | string | No | Display/ownership metadata |
| `entry` | string | Required unless `type=preset` | Relative path to plugin entrypoint (default: `main.py`) |
| `auto_install` | bool | No | Auto-enables plugin during bootstrap |
| `removable` | bool | No | If false, uninstall API rejects removal |
| `requires` | string[] | No | Dependency plugin IDs loaded first |
| `python_requires` | string[] | No | Reserved for package dependency metadata |
| `settings` | object | No | Settings namespace + schema for dynamic settings UI |
| `hooks` | object | No | Event hook flags consumed by runtime |
| `overrides` | object | No | Preset setting overrides (`type=preset`) |
| `icon` | string | No | Optional icon key/path |
| `marketplace` | object | No | Optional commercial metadata used by marketplace APIs |

### `settings` payload

```json
{
  "namespace": "tools",
  "schema": [
    {
      "key": "max_iterations",
      "type": "int",
      "label": "Max ReAct iterations",
      "description": "Maximum cycles per turn",
      "default": 5,
      "min": 1,
      "max": 20,
      "group": "Behavior"
    }
  ]
}
```

Supported setting types (`core/plugin_manifest.py`):
- `bool`
- `int`
- `float`
- `string`
- `secret`
- `choice`
- `multi_choice`
- `color`
- `path`

## 3) Load/unload lifecycle

Runtime lifecycle is managed by `PluginManager`:

1. **Discover**  
   `discover()` scans `*/plugin.json` under plugin root.
2. **Enable list resolution**  
   `load_enabled_plugins()` resolves enabled IDs from settings (or auto-install defaults).
3. **Load plugin**  
   `load(plugin_id)`:
   - resolves dependencies from `requires`
   - imports entry module
   - calls `register(registry)`
4. **Unload plugin**  
   `unload(plugin_id)` calls optional `unregister(registry)`.
5. **Toggle state**  
   `enable()` / `disable()` update `plugins.enabled` and `plugins.disabled` in settings.
6. **Preset application**  
   `apply_preset(preset_id)` merges `overrides` and writes `plugins.active_preset`.

## 4) Available APIs inside plugin entrypoints

### Common registry API (all non-tool registries)

Backed by `BaseRegistry`:

- `register(name: str, value: Any) -> None`
- `unregister(name: str) -> None`
- `get(name: str) -> Optional[Any]`
- `has(name: str) -> bool`
- `list_names() -> list[str]`
- `list_items() -> dict[str, Any]`

### Tool registry API

Backed by `ToolRegistry` + `ToolManager`:

- `register(tool: ToolDefinition) -> None`
- `unregister(name: str) -> None`
- `get(name: str) -> ToolDefinition | None`
- `list_names() -> list[str]`
- `list_items() -> dict[str, ToolDefinition]`

Tool plugin implementations can use:
- `JuLia.core.tool_manager.ToolDefinition`
- `JuLia.core.tool_manager.ParamSchema`

## 5) Example walkthrough: `echo-summary` tool plugin

### Step 1: create folder

```text
plugins/installed/echo-summary/
  plugin.json
  main.py
```

### Step 2: add manifest (`plugin.json`)

```json
{
  "id": "echo-summary",
  "name": "Echo Summary",
  "version": "0.1.0",
  "description": "Adds a simple tool that echoes compact request summaries.",
  "author": "JuLia Team",
  "type": "tool",
  "entry": "main.py",
  "auto_install": false,
  "removable": true,
  "requires": [],
  "python_requires": [],
  "settings": {
    "namespace": "echo_summary",
    "schema": [
      {
        "key": "max_chars",
        "type": "int",
        "label": "Maximum summary length",
        "default": 120,
        "min": 20,
        "max": 1000,
        "group": "Behavior"
      }
    ]
  }
}
```

### Step 3: add entrypoint (`main.py`)

```python
from JuLia.core.tool_manager import ParamSchema, ToolDefinition


def _echo_summary(args):
    text = " ".join(str(args.get("text", "")).split())
    max_chars = int(args.get("max_chars", 120))
    if not text:
        return {"summary": ""}
    return {"summary": text[:max(1, max_chars)]}


def register(tool_registry):
    tool_registry.register(
        ToolDefinition(
            name="echo_summary",
            description="Returns a compact summary of the provided text.",
            parameters={
                "text": ParamSchema(type="string", description="Input text", required=True),
                "max_chars": ParamSchema(type="integer", description="Output cap", default=120),
            },
            handler=_echo_summary,
            category="utility",
        )
    )


def unregister(tool_registry):
    tool_registry.unregister("echo_summary")
```

### Step 4: enable and verify

- `POST /api/plugins/echo-summary/enable`
- `GET /api/plugins/echo-summary`
- `POST /api/agent/tool` with `{"name":"echo_summary","args":{"text":"..."}}`

If you need marketplace metadata, run:

```bash
cd JuLia
python scripts/seed_marketplace.py
```

