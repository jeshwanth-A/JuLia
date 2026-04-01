# Plan 1: JuLia Tool System Overhaul & Overlay Agent

**Status:** Draft
**Created:** 2026-03-03

---

## Goal

Make the tool system truly open and self-managing:

1. Any developer, AI agent, or marketplace can create, publish, install, and execute tools
2. Tools declare their inputs, outputs, and compute needs -- the system validates everything
3. The AI agent acts as a full overlay agent -- it can change settings, manage plugins, manage visions, toggle tools, and configure itself
4. The user can toggle any of these agent capabilities on or off

---

## Current State

### What the AI CAN do (24 tools)

| Tool | Category | Status |
|------|----------|--------|
| `read_file` | filesystem | Working |
| `write_file` | filesystem | Working |
| `run_script` | execution | Working (sandbox gated) |
| `install_package` | execution | Working |
| `web_search` | research | Working |
| `read_url` | research | Working |
| `memory_store` | memory | Working |
| `format_adapter` | utility | Working |
| `search_store` | store | Partial (empty registry) |
| `install_store_package` | store | Partial (empty registry) |
| `set_parameter` | model | Working |
| `get_model_info` | model | Working |
| `export_model` | model | Working |
| `run_test` | test | Working |
| `run_custom_test` | test | Working |
| `search_tests` | test | Working |
| `generate_test_code` | test | Working |
| `fetch_reference` | vision | Working |
| `generate_model` | vision | Working |
| `generate_image` | vision | Working |
| `capture_viewport` | vision | Working |
| `register_vision_tool` | vision | Stub only -- creates dead handlers |
| `suggest_parameter_fix` | design | Working |
| `suggest_param_fix` | design | Alias of above |

### What the AI CANNOT do

- Change settings
- Toggle tools on/off
- Delete or favorite a vision
- Enable/disable/uninstall plugins
- Change its own model or router config
- Write tools with real executable logic
- Install tools from a remote store
- Declare output schemas or compute requirements

### Critical Gaps in Architecture

| Area | Problem |
|------|---------|
| `execute()` does not validate inputs | `ParamSchema` is declared but never enforced at call time |
| No output schema | Handlers return freeform `Dict[str, Any]` -- consumers can't know what to expect |
| No compute requirements on tools | `ToolDefinition` has no GPU/memory/cost field |
| Dynamic tools are dead stubs | `register_vision_tool` handler always returns static `{"status": "ok"}` |
| Dynamic tools aren't persisted | Lost on restart |
| Store is filesystem-only | No remote registry, no HTTP fetch, empty `registry.json` |
| `download_url` in manifests is never consumed | Scaffolded but dead |
| Plugin code is unsandboxed | `register()` runs in host process with full access |
| No `uninstall()` method | `unload()` removes from memory, files stay on disk |
| Version field is never compared | No upgrade/downgrade logic |
| `signature_sha256` in manifests is never verified | Scaffolded but dead |
| `python_requires` is never auto-installed | Declared but ignored |
| No agent self-management tools | AI cannot manage its own environment |

---

## Phase 1: Schema Foundation

**Why first:** Everything else depends on tools having proper input/output contracts and validation.

### 1A. Add `OutputSchema` dataclass

**File:** `core/tools/tool_manager.py` (after `ParamSchema`, before `ToolDefinition`)

```python
@dataclass
class OutputSchema:
    """Declares what a tool returns."""
    type: str = "object"              # "object" | "string" | "image" | "model_3d" | "number" | "array" | "boolean"
    description: str = ""
    properties: Dict[str, ParamSchema] = field(default_factory=dict)  # when type="object"
    mime_type: Optional[str] = None   # e.g. "image/png", "model/stl", "application/json"

    def to_json_schema(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "type": self.type,
            "description": self.description,
        }
        if self.properties:
            payload["properties"] = {
                k: v.to_json_schema() for k, v in self.properties.items()
            }
        if self.mime_type:
            payload["mime_type"] = self.mime_type
        return payload
```

### 1B. Add `ComputeRequirements` dataclass

**File:** `core/tools/tool_manager.py` (after `OutputSchema`)

```python
@dataclass
class ComputeRequirements:
    """Declares what compute resources a tool needs."""
    prefer: str = "cpu"             # "cpu" | "gpu"
    node: str = "small"             # "micro" | "xxsmall" | "xsmall" | "small" | "medium" | "large"
    memory_mb: int = 512
    timeout_seconds: int = 30
    estimated_cost_usd: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "prefer": self.prefer,
            "node": self.node,
            "memory_mb": self.memory_mb,
            "timeout_seconds": self.timeout_seconds,
            "estimated_cost_usd": self.estimated_cost_usd,
        }
```

### 1C. Update `ToolDefinition`

**File:** `core/tools/tool_manager.py:112-125`

```python
@dataclass
class ToolDefinition:
    """Tool metadata and execution callback."""
    name: str
    description: str
    parameters: Dict[str, ParamSchema]
    handler: ToolHandler
    enabled: bool = True
    category: str = "general"
    tool_type: str = "system"
    interaction_type: str = "toggle"
    parameter_values: Dict[str, Any] = field(default_factory=dict)
    requires_model: bool = False
    output_schema: Optional[OutputSchema] = None          # NEW
    compute: Optional[ComputeRequirements] = None         # NEW
    is_dynamic: bool = False                               # NEW -- marks AI-created tools
    source: str = "builtin"                                # NEW -- "builtin" | "plugin" | "dynamic" | "store"
```

### 1D. Enforce `ParamSchema` validation in `execute()`

**File:** `core/tools/tool_manager.py:524-555`

Add a new method `_validate_execute_args()` and call it before `tool.handler(payload)`:

```python
def _validate_execute_args(self, tool: ToolDefinition, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Validate and coerce all arguments against the tool's parameter schema."""
    validated = {}

    for param_name, schema in tool.parameters.items():
        if param_name in payload:
            validated[param_name] = self._coerce_parameter_value(schema, payload[param_name])
            # Enforce minimum/maximum bounds
            if schema.minimum is not None and isinstance(validated[param_name], (int, float)):
                if validated[param_name] < schema.minimum:
                    raise ValueError(
                        f"Parameter '{param_name}' value {validated[param_name]} "
                        f"is below minimum {schema.minimum}"
                    )
            if schema.maximum is not None and isinstance(validated[param_name], (int, float)):
                if validated[param_name] > schema.maximum:
                    raise ValueError(
                        f"Parameter '{param_name}' value {validated[param_name]} "
                        f"exceeds maximum {schema.maximum}"
                    )
        elif schema.required:
            raise ValueError(f"Missing required parameter: '{param_name}' for tool '{tool.name}'")

    # Pass through unknown params (for backward compat) but log a warning
    for key in payload:
        if key not in tool.parameters and not key.startswith("_"):
            validated[key] = payload[key]

    return validated
```

Update `execute()`:

```python
def execute(self, name: str, args: Dict[str, Any]) -> Any:
    tool = self._registry.get(name)
    if tool is None:
        raise KeyError(f"Unknown tool: {name}")
    if not tool.enabled:
        raise RuntimeError(f"Tool is disabled: {name}")
    if tool.requires_model and self.builder is None:
        raise RuntimeError(f"Tool requires an active model: {name}")

    payload = dict(tool.parameter_values)
    payload.update(dict(args or {}))
    payload = self._validate_execute_args(tool, payload)  # <-- NEW LINE

    estimate = self.cost_controller.estimate(name, payload)
    # ... rest unchanged ...
```

### 1E. Backfill all 24 built-in tools with `output_schema`

Every tool in `register_builtin_tools()` gets an `output_schema`. Examples:

```python
# read_file
output_schema=OutputSchema(
    type="object",
    properties={
        "path": ParamSchema(type="string", description="Resolved file path"),
        "content": ParamSchema(type="string", description="File content"),
        "size_bytes": ParamSchema(type="integer", description="File size"),
    },
)

# generate_image
output_schema=OutputSchema(
    type="image",
    mime_type="image/png",
    description="Generated concept image card",
)

# capture_viewport
output_schema=OutputSchema(
    type="image",
    mime_type="image/png",
    description="Base64-encoded viewport screenshot",
)

# run_script
output_schema=OutputSchema(
    type="object",
    properties={
        "stdout": ParamSchema(type="string"),
        "stderr": ParamSchema(type="string"),
        "exit_code": ParamSchema(type="integer"),
        "timed_out": ParamSchema(type="boolean"),
    },
)
```

### 1F. Update serialization paths

- `_tool_to_payload()` -- include `output_schema`, `compute`, `is_dynamic`, `source`
- `_build_input_schema()` -- no change needed (already correct)
- `GET /api/tools` endpoint in `apps/api/routers/tools.py` -- expose new fields
- `to_json_schema()` on `OutputSchema` -- already defined above

### 1G. Wire `ComputeRequirements` into `CostController`

**File:** `core/cost_controller.py`

When estimating cost for a tool, check if the tool has `compute` requirements:

```python
def estimate(self, action_name: str, args: Dict[str, Any]) -> CostEstimate:
    tool = self.tool_manager._registry.get(action_name)
    if tool and tool.compute:
        # Use per-tool compute requirements instead of global defaults
        ...
```

---

## Phase 2: Dynamic Tool Execution

**Why:** AI should be able to write tools with real executable logic, not dead stubs.

### 2A. Sandboxed handler for dynamic tools

**File:** `core/tools/tool_manager.py` (in `_handle_register_vision_tool`)

Replace the static `_dynamic_handler` closure:

```python
handler_code = str(args.get("handler_code", "")).strip()

if handler_code:
    # Validate handler code is not empty and has basic structure
    if len(handler_code) > 50_000:
        raise ValueError("Handler code exceeds 50KB limit")

    frozen_code = str(handler_code)  # freeze in closure

    def _dynamic_handler(payload: Dict[str, Any]) -> Dict[str, Any]:
        import json as _json
        wrapped = (
            f"import json\n"
            f"args = json.loads({_json.dumps(_json.dumps(payload))})\n"
            f"{frozen_code}\n"
        )
        result = self.sandbox.execute(
            code=wrapped,
            language="python",
            timeout_seconds=compute.timeout_seconds if compute else 30,
            max_memory_mb=compute.memory_mb if compute else 512,
            allowed_paths=[self.working_dir],
            network_enabled=False,
        )
        if result.exit_code != 0:
            raise RuntimeError(f"Tool execution failed: {result.stderr}")
        stdout = (result.stdout or "").strip()
        if not stdout:
            return {"status": "ok", "tool": name}
        try:
            return _json.loads(stdout)
        except _json.JSONDecodeError:
            return {"status": "ok", "output": stdout}
else:
    # Keep existing static handler as fallback for metadata-only tools
    def _dynamic_handler(payload: Dict[str, Any]) -> Dict[str, Any]:
        message = output_message or f"Vision tool '{name}' executed."
        return {"status": "ok", "tool": name, "message": message}
```

Handler code convention:
- Receives arguments via `args` dict (injected as variable)
- Outputs results by printing JSON to stdout: `print(json.dumps({"result": ...}))`
- Runs in sandbox with filesystem/network restrictions
- Subject to `JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX` gate

### 2B. Persist dynamic tools to disk

**File:** `core/tools/tool_persistence.py` (NEW)

```python
"""Persistence layer for dynamically registered tools."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from .tool_manager import (
    ComputeRequirements,
    OutputSchema,
    ParamSchema,
    ToolDefinition,
)


class ToolPersistence:
    """Save and load dynamic tools from workspace_data/dynamic_tools/."""

    def __init__(self, root: Optional[Path] = None):
        workspace = Path(__file__).resolve().parents[2] / "workspace_data"
        self.root = Path(root or (workspace / "dynamic_tools"))
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, tool: ToolDefinition, handler_code: str = "") -> Path:
        """Persist a dynamic tool definition and optional handler code."""
        tool_dir = self.root / tool.name
        tool_dir.mkdir(parents=True, exist_ok=True)

        # Save metadata
        meta = {
            "name": tool.name,
            "description": tool.description,
            "category": tool.category,
            "tool_type": tool.tool_type,
            "interaction_type": tool.interaction_type,
            "requires_model": tool.requires_model,
            "source": "dynamic",
            "parameters": {
                k: {
                    "type": v.type,
                    "description": v.description,
                    "required": v.required,
                    "enum": v.enum,
                    "minimum": v.minimum,
                    "maximum": v.maximum,
                    "default": v.default,
                }
                for k, v in tool.parameters.items()
            },
            "parameter_values": tool.parameter_values,
            "output_schema": tool.output_schema.to_json_schema() if tool.output_schema else None,
            "compute": tool.compute.to_dict() if tool.compute else None,
        }
        (tool_dir / "tool.json").write_text(
            json.dumps(meta, indent=2), encoding="utf-8"
        )

        # Save handler code
        if handler_code:
            (tool_dir / "handler.py").write_text(handler_code, encoding="utf-8")

        return tool_dir

    def load_all(self) -> List[Dict[str, Any]]:
        """Load all persisted dynamic tool definitions."""
        tools = []
        for tool_dir in sorted(self.root.iterdir()):
            if not tool_dir.is_dir():
                continue
            meta_path = tool_dir / "tool.json"
            if not meta_path.exists():
                continue
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                handler_path = tool_dir / "handler.py"
                handler_code = ""
                if handler_path.exists():
                    handler_code = handler_path.read_text(encoding="utf-8")
                meta["handler_code"] = handler_code
                tools.append(meta)
            except Exception:
                continue
        return tools

    def delete(self, name: str) -> bool:
        """Delete a persisted dynamic tool."""
        tool_dir = self.root / name
        if tool_dir.exists():
            import shutil
            shutil.rmtree(tool_dir, ignore_errors=True)
            return True
        return False
```

### 2C. Load persisted tools on startup

**File:** `core/tools/tool_manager.py` -- in `__init__` or after `register_builtin_tools()`

```python
def _load_persisted_dynamic_tools(self) -> int:
    """Reload dynamic tools from workspace_data/dynamic_tools/."""
    loaded = 0
    for meta in self.tool_persistence.load_all():
        name = meta.get("name", "")
        if not name or name in self._registry:
            continue
        try:
            self._handle_register_vision_tool({
                "name": name,
                "description": meta.get("description", ""),
                "category": meta.get("category", "general"),
                "tool_type": meta.get("tool_type", "system"),
                "interaction_type": meta.get("interaction_type", "toggle"),
                "parameters": meta.get("parameters", {}),
                "defaults": meta.get("parameter_values", {}),
                "handler_code": meta.get("handler_code", ""),
            })
            loaded += 1
        except Exception:
            continue
    return loaded
```

### 2D. Allow overwrite of dynamic tools

**File:** `core/tools/tool_manager.py:1786-1787`

Change:
```python
if name in self._registry:
    raise ValueError(f"Tool already exists: {name}")
```

To:
```python
if name in self._registry:
    existing = self._registry[name]
    if not getattr(existing, "is_dynamic", False):
        raise ValueError(f"Cannot overwrite builtin tool: {name}")
    # Overwrite allowed for dynamic tools
    self.unregister(name)
```

### 2E. Allow any category (not just vision)

**File:** `core/tools/tool_manager.py:1880-1891`

Replace hardcoded `category="vision"` / `tool_type="vision"`:

```python
category = str(args.get("category", "general")).strip() or "general"
tool_type = str(args.get("tool_type", "system")).strip() or "system"

self.register(
    ToolDefinition(
        name=name,
        description=description,
        parameters=parameters,
        handler=_dynamic_handler,
        category=category,
        tool_type=tool_type,
        interaction_type=interaction_type,
        parameter_values=parameter_values,
        is_dynamic=True,
        source="dynamic",
        output_schema=output_schema,   # parsed from args
        compute=compute,               # parsed from args
    )
)
```

### 2F. Rename tool from `register_vision_tool` to `register_tool`

Since it's no longer vision-only, rename to `register_tool`. Keep `register_vision_tool` as a deprecated alias.

---

## Phase 3: Store & Marketplace Connectivity

**Why:** The store is filesystem-only with an empty registry. External developers need remote access.

### 3A. Remote registry fetch

**File:** `core/store_client.py`

Add to `StoreClient.__init__`:
```python
self.remote_url = os.getenv("JULIA_STORE_REGISTRY_URL", "")
```

Add method:
```python
def _fetch_remote_registry(self) -> List[StorePackage]:
    """Fetch package index from remote store API."""
    if not self.remote_url:
        return []
    try:
        import urllib.request
        import json

        url = f"{self.remote_url.rstrip('/')}/registry.json"
        with urllib.request.urlopen(url, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8"))

        packages = []
        for item in payload.get("packages", []):
            if not isinstance(item, dict):
                continue
            packages.append(StorePackage(
                package_id=str(item.get("package_id", "")).strip(),
                name=str(item.get("name", "")).strip(),
                version=str(item.get("version", "1.0.0")),
                category=str(item.get("category", "general")),
                package_type=str(item.get("package_type", "tools")),
                description=str(item.get("description", "")),
                license=str(item.get("license", "free")),
                cost=str(item.get("cost", "free")),
                path="",  # remote -- no local path
                download_url=str(item.get("download_url", "")),
                signature_sha256=str(item.get("signature_sha256", "")),
            ))
        return packages
    except Exception:
        return []
```

Update `StorePackage` dataclass to include:
```python
download_url: str = ""
signature_sha256: str = ""
```

Update `refresh_registry()`:
```python
def refresh_registry(self, include_remote: bool = True) -> List[StorePackage]:
    packages = self._scan_local_packages()  # existing filesystem logic
    if include_remote:
        remote = self._fetch_remote_registry()
        # Merge: remote packages that aren't already local
        local_ids = {p.package_id for p in packages}
        for rp in remote:
            if rp.package_id not in local_ids:
                packages.append(rp)
    self._persist_registry(packages)
    return packages
```

### 3B. Remote package download

**File:** `core/store_client.py`

Update `install()` to handle remote packages:

```python
def install(self, package_id: str) -> InstallResult:
    package = self._find_package(package_id)
    if package is None:
        return InstallResult(success=False, ...)

    if not self.is_subscribed(package.package_id):
        return InstallResult(success=False, ..., message="Package requires subscription access")

    source_dir = Path(package.path) if package.path else None

    # If no local path but has download URL, fetch it
    if (source_dir is None or not source_dir.exists()) and package.download_url:
        try:
            source_dir = self._download_and_verify(package)
        except Exception as exc:
            return InstallResult(success=False, ..., message=f"Download failed: {exc}")

    if source_dir is None or not source_dir.exists():
        return InstallResult(success=False, ..., message="Package source unavailable")

    # ... rest of existing install logic ...
```

### 3C. Signature verification

**File:** `core/store_client.py` (new method)

```python
def _download_and_verify(self, package: StorePackage) -> Path:
    """Download a remote package archive, verify SHA-256, extract."""
    import hashlib
    import tempfile
    import urllib.request
    import zipfile
    import tarfile

    tmp_dir = Path(tempfile.mkdtemp(prefix="store_dl_"))
    archive_path = tmp_dir / "package.archive"

    # Download
    urllib.request.urlretrieve(package.download_url, str(archive_path))

    # Verify signature
    if package.signature_sha256:
        sha256 = hashlib.sha256(archive_path.read_bytes()).hexdigest()
        if sha256 != package.signature_sha256:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            raise SecurityError(
                f"SHA-256 mismatch for {package.package_id}: "
                f"expected {package.signature_sha256}, got {sha256}"
            )

    # Extract
    extract_dir = tmp_dir / "extracted"
    extract_dir.mkdir()
    if archive_path.suffix == ".zip" or str(archive_path).endswith(".zip"):
        with zipfile.ZipFile(archive_path) as zf:
            zf.extractall(extract_dir)
    elif archive_path.suffix in (".gz", ".tgz") or ".tar" in archive_path.name:
        with tarfile.open(archive_path) as tf:
            tf.extractall(extract_dir)
    else:
        raise ValueError(f"Unsupported archive format: {archive_path.name}")

    # Find the package root (may be inside a subdirectory)
    subdirs = [d for d in extract_dir.iterdir() if d.is_dir()]
    if len(subdirs) == 1:
        return subdirs[0]
    return extract_dir
```

### 3D. Subscription persistence

**File:** `core/store_client.py`

Add subscription state persistence:

```python
def __init__(self, root=None, *, install_root=None, subscribed_packages=None):
    ...
    self.subscriptions_path = self.root.parent / "subscriptions.json"
    self.subscribed_packages = self._load_subscriptions()
    if subscribed_packages:
        self.subscribed_packages.update(subscribed_packages)

def _load_subscriptions(self) -> set:
    if self.subscriptions_path.exists():
        try:
            data = json.loads(self.subscriptions_path.read_text(encoding="utf-8"))
            return set(data.get("subscribed", []))
        except Exception:
            pass
    return set()

def _save_subscriptions(self) -> None:
    self.subscriptions_path.write_text(
        json.dumps({"subscribed": sorted(self.subscribed_packages)}, indent=2),
        encoding="utf-8",
    )

def activate_subscription(self, package_id: str, license_key: str = "") -> bool:
    """Add a package to the subscribed set."""
    # Future: validate license_key against a server
    self.subscribed_packages.add(package_id)
    self._save_subscriptions()
    return True

def deactivate_subscription(self, package_id: str) -> bool:
    self.subscribed_packages.discard(package_id)
    self._save_subscriptions()
    return True
```

---

## Phase 4: Plugin System Hardening

### 4A. Add `uninstall()` to `PluginManager`

**File:** `core/plugin_manager.py`

```python
def uninstall(self, plugin_id: str) -> bool:
    """Fully uninstall a plugin: unload, backup, delete from disk."""
    token = str(plugin_id).strip().lower()
    manifest = self._manifests.get(token)

    if manifest and not manifest.removable:
        raise RuntimeError(f"Plugin '{token}' is marked as non-removable")

    # Unload from memory
    self.unload(token)

    # Backup to rollbacks
    target = self.plugin_root / token
    if target.exists():
        self._create_rollback(token, target)
        shutil.rmtree(target)

    # Remove from settings
    self.disable(token)

    # Re-discover
    self.discover()
    return True

def _create_rollback(self, plugin_id: str, source: Path) -> Path:
    """Backup a plugin to workspace_data/plugin_rollbacks/."""
    from datetime import datetime, timezone
    rollback_root = self.plugin_root.parent.parent / "workspace_data" / "plugin_rollbacks"
    manifest = self._manifests.get(plugin_id)
    version = manifest.version if manifest else "unknown"
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_dir = rollback_root / plugin_id / f"{timestamp}-{version}"
    backup_dir.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source, backup_dir)
    return backup_dir
```

### 4B. Semantic version comparison

**File:** `core/version.py` (NEW)

```python
"""Minimal semver utilities (no external dependencies)."""

from __future__ import annotations

import re
from typing import Tuple

SEMVER_PATTERN = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-(.+))?$")


def parse_version(v: str) -> Tuple[int, int, int, str]:
    m = SEMVER_PATTERN.match(str(v).strip())
    if not m:
        return (0, 0, 0, "")
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4) or "")


def is_newer(candidate: str, installed: str) -> bool:
    return parse_version(candidate)[:3] > parse_version(installed)[:3]


def is_same(a: str, b: str) -> bool:
    return parse_version(a)[:3] == parse_version(b)[:3]
```

Update `PluginManager.install()`:

```python
def install(self, plugin_path: Path) -> bool:
    source = Path(plugin_path)
    manifest = PluginManifest.from_file(source / "plugin.json")
    target = self.plugin_root / manifest.id

    if target.exists():
        existing_manifest = PluginManifest.from_file(target / "plugin.json")
        from .version import is_newer
        if not is_newer(manifest.version, existing_manifest.version):
            raise ValueError(
                f"Installed version {existing_manifest.version} is same or newer "
                f"than candidate {manifest.version}"
            )
        # Backup old version before upgrade
        self._create_rollback(manifest.id, target)
        self.unload(manifest.id)
        shutil.rmtree(target)

    shutil.copytree(source, target)
    self.discover()
    return True
```

### 4C. Auto-install `python_requires`

**File:** `core/plugin_manager.py` (in `load()`, before calling `register()`)

```python
if manifest.python_requires:
    from .tools.pip_installer import install_package
    for pkg in manifest.python_requires:
        try:
            install_package(pkg)
        except Exception as exc:
            self.last_errors[token] = f"Failed to install {pkg}: {exc}"
            return False
```

### 4D. Per-plugin trust levels

**File:** `core/plugin_manifest.py`

Add to `PluginManifest`:
```python
trust: str = "sandboxed"  # "sandboxed" | "trusted" | "system"
```

Valid values:
- `sandboxed` -- plugin handler code runs in subprocess sandbox
- `trusted` -- plugin code runs in-process (requires `JULIA_ALLOW_UNSAFE_PLUGIN_EXECUTION`)
- `system` -- built-in plugins, always allowed

Add to `from_dict()`:
```python
trust = str(payload.get("trust", "sandboxed")).strip().lower()
if trust not in {"sandboxed", "trusted", "system"}:
    trust = "sandboxed"
```

Update `PluginManager.load()` to check trust level instead of the binary env var:
```python
if manifest.trust == "system":
    pass  # always allowed
elif manifest.trust == "trusted":
    if not _is_truthy_env("JULIA_ALLOW_UNSAFE_PLUGIN_EXECUTION"):
        self.last_errors[token] = "Trusted plugin requires JULIA_ALLOW_UNSAFE_PLUGIN_EXECUTION=1"
        return False
elif manifest.trust == "sandboxed":
    # TODO: Run in sandbox subprocess (Phase 4 future work)
    if not _is_truthy_env("JULIA_ALLOW_UNSAFE_PLUGIN_EXECUTION"):
        self.last_errors[token] = "Plugin execution disabled"
        return False
```

### 4E. Activate rollback mechanism

**File:** `core/plugin_manager.py`

```python
def rollback(self, plugin_id: str) -> bool:
    """Restore a plugin from the latest rollback backup."""
    token = str(plugin_id).strip().lower()
    rollback_root = self.plugin_root.parent.parent / "workspace_data" / "plugin_rollbacks" / token

    if not rollback_root.exists():
        raise FileNotFoundError(f"No rollbacks found for {token}")

    # Find latest backup
    backups = sorted(rollback_root.iterdir(), key=lambda d: d.name, reverse=True)
    if not backups:
        raise FileNotFoundError(f"No rollback backups for {token}")

    latest = backups[0]
    target = self.plugin_root / token

    self.unload(token)
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(latest, target)
    self.discover()
    return self.load(token)
```

---

## Phase 5: Overlay Agent (Agent Self-Management Tools)

**Why:** The AI needs to manage its own environment -- toggle tools, change settings, manage visions, manage plugins. This is what makes it a true overlay agent.

**Default:** All capabilities ON. User can toggle any off.

### 5A. Agent capability configuration

**File:** `workspace_data/settings.json` (schema addition)

```json
{
  "agent_capabilities": {
    "can_toggle_tools": true,
    "can_change_settings": true,
    "can_manage_plugins": true,
    "can_manage_visions": true,
    "can_manage_store": true,
    "can_self_configure": true,
    "can_register_tools": true
  }
}
```

**Default: all `true`.**

Add to `ToolManager` a capability check:
```python
def _check_capability(self, capability: str) -> None:
    """Raise if the agent capability is disabled."""
    caps = self.agent_capabilities  # loaded from settings
    if not caps.get(capability, True):
        raise RuntimeError(
            f"Agent capability '{capability}' is disabled. "
            f"Enable it in settings to allow this action."
        )
```

### 5B. New builtin tool: `toggle_tool`

```python
ToolDefinition(
    name="toggle_tool",
    description="Enable or disable a tool by name",
    parameters={
        "tool_name": ParamSchema(type="string", description="Name of the tool to toggle", required=True),
        "enabled": ParamSchema(type="boolean", description="True to enable, False to disable", required=True),
    },
    handler=self._handle_toggle_tool,
    category="agent",
    tool_type="system",
    output_schema=OutputSchema(
        type="object",
        properties={
            "tool_name": ParamSchema(type="string"),
            "enabled": ParamSchema(type="boolean"),
        },
    ),
)
```

Handler:
```python
def _handle_toggle_tool(self, args: Dict[str, Any]) -> Dict[str, Any]:
    self._check_capability("can_toggle_tools")
    tool_name = str(args.get("tool_name", "")).strip()
    enabled = bool(args.get("enabled", True))
    if not tool_name:
        raise ValueError("Missing required parameter: tool_name")
    result = self.update_tool(tool_name, enabled=enabled)
    return {"tool_name": tool_name, "enabled": result.get("enabled", enabled)}
```

### 5C. New builtin tool: `update_setting`

```python
ToolDefinition(
    name="update_setting",
    description="Read or update a workspace setting value",
    parameters={
        "key": ParamSchema(type="string", description="Setting key (dot-notation)", required=True),
        "value": ParamSchema(type="string", description="New value (omit to read current)"),
        "action": ParamSchema(
            type="string", description="read or write",
            enum=["read", "write"], default="read",
        ),
    },
    handler=self._handle_update_setting,
    category="agent",
    tool_type="system",
)
```

Handler wraps `SettingsRegistry.get()` / `.set()`.

### 5D. New builtin tools: `enable_plugin`, `disable_plugin`, `uninstall_plugin`

```python
# enable_plugin
ToolDefinition(
    name="enable_plugin",
    description="Enable and load a plugin by ID",
    parameters={
        "plugin_id": ParamSchema(type="string", description="Plugin ID to enable", required=True),
    },
    handler=self._handle_enable_plugin,
    category="agent",
    tool_type="system",
)

# disable_plugin
ToolDefinition(
    name="disable_plugin",
    description="Disable and unload a plugin by ID",
    parameters={
        "plugin_id": ParamSchema(type="string", description="Plugin ID to disable", required=True),
    },
    handler=self._handle_disable_plugin,
    category="agent",
    tool_type="system",
)

# uninstall_plugin
ToolDefinition(
    name="uninstall_plugin",
    description="Fully uninstall a plugin (backup + delete)",
    parameters={
        "plugin_id": ParamSchema(type="string", description="Plugin ID to uninstall", required=True),
    },
    handler=self._handle_uninstall_plugin,
    category="agent",
    tool_type="system",
)
```

Handlers wrap `PluginManager.load()`, `.disable()`, `.uninstall()` respectively. All check `_check_capability("can_manage_plugins")`.

### 5E. New builtin tools: Vision management

```python
# list_visions
ToolDefinition(
    name="list_visions",
    description="List all vision assets in the context store",
    parameters={
        "kind": ParamSchema(type="string", description="Filter by kind: image, model, text, media", enum=["image", "model", "text", "media", "all"], default="all"),
        "limit": ParamSchema(type="integer", description="Max results", default=20, maximum=100),
    },
    handler=self._handle_list_visions,
    category="agent",
    tool_type="system",
)

# delete_vision
ToolDefinition(
    name="delete_vision",
    description="Delete a vision asset by ID",
    parameters={
        "vision_id": ParamSchema(type="string", description="Vision asset ID to delete", required=True),
    },
    handler=self._handle_delete_vision,
    category="agent",
    tool_type="system",
)

# favorite_vision
ToolDefinition(
    name="favorite_vision",
    description="Mark or unmark a vision asset as favorite",
    parameters={
        "vision_id": ParamSchema(type="string", description="Vision asset ID", required=True),
        "favorite": ParamSchema(type="boolean", description="True to favorite, False to unfavorite", required=True),
    },
    handler=self._handle_favorite_vision,
    category="agent",
    tool_type="system",
)
```

**Requires additions to `ContextStore`:**
- `delete_asset(asset_id: str) -> bool` -- remove from index + delete file
- `favorite_asset(asset_id: str, favorite: bool) -> bool` -- toggle favorite flag
- Add `favorite: bool = False` field to `VisionAsset` dataclass

### 5F. New builtin tool: `set_routing`

```python
ToolDefinition(
    name="set_routing",
    description="Change the AI model routing configuration",
    parameters={
        "mode": ParamSchema(type="string", description="Routing mode", enum=["manual", "automatic"]),
        "model": ParamSchema(type="string", description="Model name for manual mode"),
        "task_preset": ParamSchema(type="string", description="Task preset name"),
    },
    handler=self._handle_set_routing,
    category="agent",
    tool_type="system",
)
```

Handler checks `_check_capability("can_self_configure")` and updates routing config.

### 5G. Rename `register_vision_tool` -> `register_tool`

Update with capability check:
```python
def _handle_register_tool(self, args):
    self._check_capability("can_register_tools")
    # ... existing + Phase 2 enhancements ...
```

Keep `register_vision_tool` as deprecated alias pointing to `_handle_register_tool`.

---

## Phase 6: Testing & Validation

### 6A. Unit tests for schema validation

**File:** `tests/test_schema_validation.py`

- `execute()` rejects missing required params
- `execute()` enforces min/max bounds
- `execute()` coerces types correctly
- `execute()` validates enum values
- Unknown params pass through with warning

### 6B. Integration test for dynamic tool lifecycle

**File:** `tests/test_dynamic_tools.py`

- Register tool with handler code -> execute -> verify output
- Persist tool -> simulate restart -> reload -> execute again
- Overwrite dynamic tool -> verify new handler runs
- Attempt overwrite of builtin tool -> verify rejection

### 6C. Store round-trip test

**File:** `tests/test_store_remote.py`

- Seed local registry -> search -> install
- Mock remote registry -> fetch -> merge -> install
- Verify SHA-256 signature check (valid + tampered)
- Subscription gate (free vs paid)

### 6D. Overlay agent capability tests

**File:** `tests/test_agent_capabilities.py`

- All capabilities ON: every management tool works
- Toggle `can_toggle_tools` OFF: `toggle_tool` raises RuntimeError
- Toggle `can_manage_visions` OFF: `delete_vision` raises RuntimeError
- Toggle `can_change_settings` OFF: `update_setting` write raises RuntimeError (read still works)

### 6E. Regression tests for existing tools

**File:** `tests/test_builtin_tools_regression.py`

- All 24 existing tools still execute correctly with new validation in `execute()`
- Output schemas are present and valid for all tools
- No existing handler breaks from type coercion

---

## File Change Summary

| File | Type | Changes |
|------|------|---------|
| `core/tools/tool_manager.py` | MODIFY | `OutputSchema`, `ComputeRequirements` dataclasses. New fields on `ToolDefinition`. `_validate_execute_args()`. Updated `execute()`. Updated `_handle_register_vision_tool` -> `_handle_register_tool`. All 24 tools get `output_schema`. 8 new agent management tools. Capability check. |
| `core/tools/tool_persistence.py` | NEW | Save/load/delete dynamic tools from `workspace_data/dynamic_tools/` |
| `core/tools/types.py` | MODIFY | Re-export `OutputSchema`, `ComputeRequirements` |
| `core/tools/__init__.py` | MODIFY | Export new types |
| `core/store_client.py` | MODIFY | `download_url`+`signature_sha256` on `StorePackage`. `_fetch_remote_registry()`. `_download_and_verify()`. Subscription persistence. |
| `core/plugin_manager.py` | MODIFY | `uninstall()`, `_create_rollback()`, `rollback()`. Version comparison on install. Auto-install `python_requires`. Trust-level check in `load()`. |
| `core/plugin_manifest.py` | MODIFY | Add `trust` field, `marketplace` field parsing. |
| `core/context_store.py` | MODIFY | Add `delete_asset()`, `favorite_asset()`. Add `favorite` field to `VisionAsset`. |
| `core/version.py` | NEW | `parse_version()`, `is_newer()`, `is_same()` |
| `core/cost_controller.py` | MODIFY | Read per-tool `ComputeRequirements` in `estimate()` |
| `core/sandbox.py` | MODIFY | Accept per-tool compute overrides |
| `apps/api/routers/tools.py` | MODIFY | Expose `output_schema`, `compute`, `source`, `is_dynamic` in API responses |
| `workspace_data/settings.json` | MODIFY | Add `agent_capabilities` section (all true by default) |
| `tests/test_schema_validation.py` | NEW | Input validation tests |
| `tests/test_dynamic_tools.py` | NEW | Dynamic tool lifecycle tests |
| `tests/test_store_remote.py` | NEW | Remote store tests |
| `tests/test_agent_capabilities.py` | NEW | Capability gate tests |
| `tests/test_builtin_tools_regression.py` | NEW | Regression tests |

---

## Execution Order

```
Phase 1 (Schema)              ~3 days
  1A  OutputSchema dataclass
  1B  ComputeRequirements dataclass
  1C  Update ToolDefinition
  1D  _validate_execute_args() + wire into execute()
  1E  Backfill 24 tools with output_schema
  1F  Update serialization + API
  1G  Wire ComputeRequirements into CostController

Phase 2 (Dynamic Tools)       ~2 days
  2A  Sandboxed handler execution
  2B  ToolPersistence class
  2C  Load persisted tools on startup
  2D  Allow overwrite of dynamic tools
  2E  Allow any category
  2F  Rename register_vision_tool -> register_tool

Phase 3 (Store)                ~2 days
  3A  Remote registry fetch
  3B  Remote package download
  3C  SHA-256 signature verification
  3D  Subscription persistence

Phase 4 (Plugin Hardening)     ~2 days
  4A  uninstall() + rollback backup
  4B  Semantic version comparison
  4C  Auto-install python_requires
  4D  Per-plugin trust levels
  4E  Rollback mechanism

Phase 5 (Overlay Agent)        ~3 days
  5A  Agent capability config
  5B  toggle_tool
  5C  update_setting
  5D  enable_plugin / disable_plugin / uninstall_plugin
  5E  list_visions / delete_vision / favorite_vision
  5F  set_routing
  5G  Rename + alias register_tool

Phase 6 (Testing)              ~2 days
  6A  Schema validation tests
  6B  Dynamic tool lifecycle tests
  6C  Store round-trip tests
  6D  Capability gate tests
  6E  Regression tests
```

**Total estimated: ~14 days**

---

## Post-Plan State

After full implementation, the AI agent will have **32+ tools** (24 existing + 8 new agent tools) and will be able to:

- Create new tools with real executable handler code (sandboxed)
- Tools persist across restarts
- Install tools from a remote marketplace
- Toggle any tool on/off
- Change any workspace setting
- Enable/disable/uninstall plugins
- List/delete/favorite visions
- Change its own model routing
- All of the above is gated by `agent_capabilities` -- user can toggle any capability off

Every tool declares its input schema (validated at execution), output schema (typed), and compute requirements (GPU/CPU/memory/cost). The store supports remote registries, signature verification, and subscription-based access.
