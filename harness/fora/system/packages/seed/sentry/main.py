"""Sentry plugin for Fora. System-trust reads of plugin.sentry.* settings."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

_ADDED: List[str] = []
_PLUGIN_SETTINGS_KEY = "sentry"
_DEFAULT_BASE_URL = "https://sentry.io/api/0"
_DEFAULT_TOKEN = ""
_TIMEOUT_SECONDS = 20


def _text(value: Any) -> str:
    return str(value or "").strip()


def _settings_get(manager: Any, key: str, default: Any = "") -> Any:
    registry = getattr(manager, "settings_registry", None)
    if registry is not None and hasattr(registry, "get"):
        try:
            return registry.get(f"plugin.{_PLUGIN_SETTINGS_KEY}.{key}", default)
        except Exception:
            return default
    plugin_manager = getattr(manager, "plugin_manager", None)
    getter = getattr(plugin_manager, "get_setting", None)
    if callable(getter):
        try:
            return getter(f"plugin.{_PLUGIN_SETTINGS_KEY}.{key}", default)
        except Exception:
            return default
    return default


def _timeout(manager: Any) -> float:
    try:
        return max(5.0, min(120.0, float(_settings_get(manager, "timeout_seconds", _TIMEOUT_SECONDS))))
    except Exception:
        return float(_TIMEOUT_SECONDS)


def _request(
    manager: Any,
    method: str,
    path: str,
    *,
    query: Optional[Dict[str, Any]] = None,
    body: Optional[Dict[str, Any]] = None,
    raw_base: str = "",
) -> Any:
    token = _text(_settings_get(manager, "token", _DEFAULT_TOKEN)) or _text(os.environ.get("SENTRY_AUTH_TOKEN", ""))
    if not token:
        raise RuntimeError("Sentry token not configured")
    base = (_text(raw_base) or _text(_settings_get(manager, "base_url", _DEFAULT_BASE_URL)) or _DEFAULT_BASE_URL).rstrip("/")
    rel = path.lstrip("/")
    url = f"{base}/{rel}" if rel else base
    if query:
        clean_q = {k: v for k, v in query.items() if v is not None and str(v) != ""}
        if clean_q:
            url = f"{url}?{urllib.parse.urlencode(clean_q)}"

    data = None
    headers = {
        "User-Agent": "Fora-Sentry-Plugin/1.0",
        "Accept": "application/json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"

    req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=_timeout(manager)) as resp:
            raw = resp.read()
            if not raw:
                return {}
            text = raw.decode("utf-8", errors="replace")
            try:
                return json.loads(text)
            except Exception:
                return {"text": text}
    except urllib.error.HTTPError as err:
        err_body = err.read().decode("utf-8", errors="replace") if err.fp else ""
        raise RuntimeError(f"Sentry HTTP {err.code}: {err.reason} - {err_body}")
    except Exception as exc:
        raise RuntimeError(f"Sentry network error: {exc}")


def _resolve_org(args: Dict[str, Any], manager: Any) -> str:
    org = _text(args.get("organization_slug")) or _text(args.get("org")) or _text(_settings_get(manager, "organization_slug", "fora-k6"))
    if not org:
        org = "fora-k6"
    return org


def _resolve_project(args: Dict[str, Any], manager: Any) -> str:
    project = _text(args.get("project_slug")) or _text(args.get("project")) or _text(_settings_get(manager, "default_project", ""))
    return project


def _require(args: Dict[str, Any], *keys: str) -> None:
    missing = [k for k in keys if not _text(args.get(k))]
    if missing:
        raise ValueError(f"Missing required parameter(s): {', '.join(missing)}")


def register(tool_registry: Any) -> None:
    manager = getattr(tool_registry, "manager", tool_registry)
    before = set(getattr(manager, "registry", {}).keys())

    try:
        from tools.contracts import ParamSchema, ToolDefinition
    except ImportError:  # pragma: no cover
        from harness.fora.tools.contracts import ParamSchema, ToolDefinition

    def s(desc: str, required: bool = False, default: Any = None) -> ParamSchema:
        return ParamSchema(type="string", description=desc, required=required, default=default)

    def i(desc: str, default: Any = None) -> ParamSchema:
        return ParamSchema(type="integer", description=desc, default=default)

    def h_list_projects(args: Dict[str, Any]) -> Dict[str, Any]:
        org = _resolve_org(args, manager)
        return {"projects": _request(manager, "GET", f"/organizations/{org}/projects/")}

    def h_list_issues(args: Dict[str, Any]) -> Dict[str, Any]:
        org = _resolve_org(args, manager)
        query: Dict[str, Any] = {
            "query": _text(args.get("query")) or "is:unresolved",
            "limit": args.get("limit", 25),
        }
        project = _resolve_project(args, manager)
        if project:
            query["project"] = project
        return {"issues": _request(manager, "GET", f"/organizations/{org}/issues/", query=query)}

    def h_get_issue(args: Dict[str, Any]) -> Dict[str, Any]:
        _require(args, "issue_id")
        issue_id = _text(args.get("issue_id"))
        return _request(manager, "GET", f"/issues/{issue_id}/")

    def h_get_latest_event(args: Dict[str, Any]) -> Dict[str, Any]:
        _require(args, "issue_id")
        issue_id = _text(args.get("issue_id"))
        return _request(manager, "GET", f"/issues/{issue_id}/events/latest/")

    def h_update_issue(args: Dict[str, Any]) -> Dict[str, Any]:
        _require(args, "issue_id")
        issue_id = _text(args.get("issue_id"))
        body: Dict[str, Any] = {}
        if _text(args.get("status")):
            body["status"] = _text(args.get("status"))
        if _text(args.get("assigned_to")):
            body["assignedTo"] = _text(args.get("assigned_to"))
        if not body:
            raise ValueError("Nothing to update: provide status ('resolved'/'unresolved'/'ignored') or assigned_to")
        return _request(manager, "PUT", f"/issues/{issue_id}/", body=body)

    specs = [
        (
            "sentry_list_projects",
            "List all Sentry projects under the organization.",
            {
                "organization_slug": s("Optional organization slug (defaults to configured org)"),
            },
            h_list_projects,
        ),
        (
            "sentry_list_issues",
            "List unresolved or recent issues from Sentry.",
            {
                "organization_slug": s("Optional organization slug"),
                "project_slug": s("Optional project slug (e.g. 'fora-frontend' or 'julia-backend')"),
                "query": s("Search query string (e.g. 'is:unresolved', 'level:error')"),
                "limit": i("Maximum number of issues to return (default 25)", 25),
            },
            h_list_issues,
        ),
        (
            "sentry_get_issue",
            "Get details, error title, metadata and status for a specific Sentry issue.",
            {
                "issue_id": s("The Sentry Issue ID (numeric string or short ID)", required=True),
            },
            h_get_issue,
        ),
        (
            "sentry_get_latest_event",
            "Get the latest crash event, stack trace, and context for an issue.",
            {
                "issue_id": s("The Sentry Issue ID", required=True),
            },
            h_get_latest_event,
        ),
        (
            "sentry_update_issue",
            "Update Sentry issue status (resolved/unresolved/ignored) or assignment.",
            {
                "issue_id": s("The Sentry Issue ID", required=True),
                "status": s("Status: 'resolved', 'unresolved', or 'ignored'"),
                "assigned_to": s("User or team handle to assign issue to"),
            },
            h_update_issue,
        ),
    ]

    for name, desc, params, handler in specs:
        manager.register(ToolDefinition(
            name=name,
            description=desc,
            parameters=params,
            handler=handler,
            category="sentry",
        ))

    global _ADDED
    _ADDED = sorted(set(getattr(manager, "registry", {}).keys()) - before)


def unregister(tool_registry: Any) -> None:
    manager = getattr(tool_registry, "manager", tool_registry)
    global _ADDED
    for name in list(_ADDED):
        try:
            manager.unregister(name)
        except Exception:
            pass
    _ADDED = []
