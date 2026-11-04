"""Script generation helpers for one-shot capability extension."""

from __future__ import annotations

import ast
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from system.kernel.sandbox import ExecutionResult, SandboxManager


logger = logging.getLogger(__name__)


class ScriptForge:
    """Build and execute short scripts to satisfy ad-hoc goals."""

    def __init__(
        self,
        sandbox: Optional[SandboxManager] = None,
        *,
        max_script_chars: int = 30_000,
    ):
        self.sandbox = sandbox or SandboxManager()
        self.max_script_chars = max(2000, int(max_script_chars))

    def forge(self, goal: str, context: Dict[str, Any]) -> str:
        """Generate script text for a goal and context."""
        request = " ".join(str(goal or "").split())
        payload = self._normalize_context(dict(context or {}))
        lower = request.lower()

        if "csv" in lower and "json" in lower:
            if lower.index("json") < lower.index("csv"):
                return self._template_json_to_csv(payload)
            return self._template_csv_to_json(payload)
        if "json" in lower and "csv" in lower:
            return self._template_json_to_csv(payload)
        if "image" in lower and "base64" in lower:
            return self._template_image_to_base64(payload)

        return self._template_generic(request, payload)

    def validate(self, code: str, language: str = "python") -> Tuple[bool, List[str]]:
        """Validate generated script before execution."""
        script = str(code or "")
        if not script.strip():
            return False, ["Script is empty"]
        if len(script) > self.max_script_chars:
            return False, [f"Script exceeds max length ({self.max_script_chars} chars)"]

        token = str(language or "python").strip().lower()
        if token in {"python", "py"}:
            try:
                ast.parse(script)
            except SyntaxError as exc:
                return False, [f"Python syntax error: {exc}"]
        return True, []

    def forge_and_run(
        self,
        goal: str,
        context: Dict[str, Any],
        *,
        language: str = "python",
        timeout_seconds: int = 30,
        max_memory_mb: int = 512,
        allowed_paths: Optional[List[Path]] = None,
        env: Optional[Dict[str, str]] = None,
        network_enabled: Optional[bool] = None,
    ) -> ExecutionResult:
        """Generate + validate + execute script in sandbox."""
        language_token = str(language or "python").strip().lower()
        if language_token not in {"python", "python3", "py"}:
            return ExecutionResult(
                stdout="",
                stderr=f"Unsupported language for ScriptForge: {language}",
                exit_code=2,
                timed_out=False,
                duration_seconds=0.0,
                language=language,
                result=None,
            )

        try:
            code = self.forge(goal=goal, context=context)
        except (TypeError, ValueError) as exc:
            return ExecutionResult(
                stdout="",
                stderr=str(exc),
                exit_code=2,
                timed_out=False,
                duration_seconds=0.0,
                language=language,
                result=None,
            )
        ok, errors = self.validate(code, language=language)
        if not ok:
            return ExecutionResult(
                stdout="",
                stderr="; ".join(errors),
                exit_code=2,
                timed_out=False,
                duration_seconds=0.0,
                language=language,
                result=None,
            )

        allowed: List[Path] = []
        for path in list(allowed_paths or []):
            try:
                allowed.append(Path(path).expanduser().resolve())
            except Exception:
                continue

        for key, value in dict(context or {}).items():
            key_token = str(key).strip().lower()
            if key_token not in {"source_path", "target_path"} or not isinstance(
                value, str
            ):
                continue
            token = value.strip()
            if not token:
                continue
            try:
                candidate = Path(token).expanduser()
                target = (
                    candidate
                    if key_token == "source_path" or candidate.is_dir()
                    else candidate.parent
                )
                resolved = target.resolve()
            except (OSError, RuntimeError, ValueError):
                continue
            if resolved not in allowed:
                allowed.append(resolved)

        return self.sandbox.execute(
            code=code,
            language=language,
            timeout_seconds=timeout_seconds,
            max_memory_mb=max_memory_mb,
            allowed_paths=allowed,
            env=env,
            network_enabled=network_enabled,
        )

    def _template_csv_to_json(self, context: Dict[str, Any]) -> str:
        source_path = str(context.get("source_path", "")).strip()
        target_path = str(context.get("target_path", "")).strip()
        if not source_path:
            raise ValueError("source_path required")
        return (
            "import csv\n"
            "import json\n"
            "from pathlib import Path\n\n"
            f"source_path = Path({source_path!r}) if {bool(source_path)!r} else None\n"
            f"target_path = Path({target_path!r}) if {bool(target_path)!r} else None\n"
            "if source_path is None:\n"
            "    raise ValueError('source_path required')\n"
            "if not source_path.exists():\n"
            "    raise FileNotFoundError(f'CSV source not found: {source_path}')\n"
            "with source_path.open('r', encoding='utf-8', newline='') as handle:\n"
            "    reader = csv.DictReader(handle)\n"
            "    rows = list(reader)\n"
            "if target_path is not None:\n"
            "    target_path.parent.mkdir(parents=True, exist_ok=True)\n"
            "    target_path.write_text(json.dumps(rows, indent=2), encoding='utf-8')\n"
            "result = {'success': True, 'rows': len(rows), 'target_path': str(target_path) if target_path is not None else None}\n"
            "print('JULIA_RESULT:' + json.dumps(result))\n"
        )

    def _template_json_to_csv(self, context: Dict[str, Any]) -> str:
        source_path = str(context.get("source_path", "")).strip()
        target_path = str(context.get("target_path", "")).strip()
        if not source_path:
            raise ValueError("source_path required")
        return (
            "import csv\n"
            "import json\n"
            "from pathlib import Path\n\n"
            f"source_path = Path({source_path!r}) if {bool(source_path)!r} else None\n"
            f"target_path = Path({target_path!r}) if {bool(target_path)!r} else None\n"
            "if source_path is None:\n"
            "    raise ValueError('source_path required')\n"
            "if not source_path.exists():\n"
            "    raise FileNotFoundError(f'JSON source not found: {source_path}')\n"
            "rows = json.loads(source_path.read_text(encoding='utf-8'))\n"
            "if not isinstance(rows, list):\n"
            "    raise ValueError('JSON payload must be a list of objects')\n"
            "fieldnames = []\n"
            "for row in rows:\n"
            "    if isinstance(row, dict):\n"
            "        for key in row.keys():\n"
            "            if key not in fieldnames:\n"
            "                fieldnames.append(str(key))\n"
            "if target_path is not None:\n"
            "    target_path.parent.mkdir(parents=True, exist_ok=True)\n"
            "    with target_path.open('w', encoding='utf-8', newline='') as handle:\n"
            "        writer = csv.DictWriter(handle, fieldnames=fieldnames)\n"
            "        writer.writeheader()\n"
            "        for row in rows:\n"
            "            writer.writerow(row if isinstance(row, dict) else {})\n"
            "result = {'success': True, 'rows': len(rows), 'target_path': str(target_path) if target_path is not None else None}\n"
            "print('JULIA_RESULT:' + json.dumps(result))\n"
        )

    def _template_image_to_base64(self, context: Dict[str, Any]) -> str:
        source_path = str(context.get("source_path", "")).strip()
        if not source_path:
            raise ValueError("source_path required")
        return (
            "import base64\n"
            "import json\n"
            "from pathlib import Path\n\n"
            f"source_path = Path({source_path!r}) if {bool(source_path)!r} else None\n"
            "if source_path is None:\n"
            "    raise ValueError('source_path required')\n"
            "if not source_path.exists():\n"
            "    raise FileNotFoundError(f'Image source not found: {source_path}')\n"
            "payload = base64.b64encode(source_path.read_bytes()).decode('ascii')\n"
            "result = {'success': True, 'base64': payload, 'size': len(payload)}\n"
            "print('JULIA_RESULT:' + json.dumps(result))\n"
        )

    def _template_generic(self, goal: str, context: Dict[str, Any]) -> str:
        compact_goal = str(goal or "unspecified goal")
        context_json = json.dumps(context, ensure_ascii=True, default=str)
        return (
            "import json\n\n"
            f"goal = {compact_goal!r}\n"
            f"context = json.loads({context_json!r})\n"
            "result = {\n"
            "    'success': True,\n"
            "    'goal': goal,\n"
            "    'context_keys': sorted(list(context.keys())),\n"
            "    'note': 'Generated generic ScriptForge fallback script',\n"
            "}\n"
            "print('JULIA_RESULT:' + json.dumps(result))\n"
        )

    def _normalize_context(self, context: Dict[str, Any]) -> Dict[str, Any]:
        normalized: Dict[str, Any] = {}
        for key, value in context.items():
            token = str(key)
            if "path" in token.lower() and isinstance(value, str) and value.strip():
                try:
                    normalized[token] = str(Path(value).expanduser().resolve())
                    continue
                except (OSError, RuntimeError, ValueError) as exc:
                    logger.debug(
                        "Unable to normalize context path '%s': %s", token, exc
                    )
            normalized[token] = value
        return normalized
