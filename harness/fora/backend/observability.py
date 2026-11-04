"""Request-scoped observability helpers for the FastAPI backend."""

from __future__ import annotations

from datetime import datetime, timezone
import math
import os
from pathlib import Path
import shutil
import socket
from typing import Any, Dict, Tuple

from fastapi import Request
from fastapi.responses import PlainTextResponse
from starlette.routing import Match
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    Info,
    generate_latest,
)

from harness.fora.backend.services.auth_service import (
    _auth_mode,
    _smtp_from_email,
    _smtp_host,
    is_desktop_mode,
    is_production_mode,
    validate_auth_guardrails,
)
from harness.fora.backend.services.opencode_engine_service import (
    _host as _opencode_host,
    _port as _opencode_port,
    is_opencode_healthy,
)
from harness.fora.backend.services.persistence_service import PersistenceService

try:
    import sentry_sdk
    from sentry_sdk.integrations.fastapi import FastApiIntegration
except Exception:  # pragma: no cover - optional dependency.
    sentry_sdk = None  # type: ignore[assignment]
    FastApiIntegration = None  # type: ignore[assignment]


SERVICE_NAME = str(os.getenv("JULIA_SERVICE_NAME") or "forge-api").strip() or "forge-api"
_INITIALIZED = False
_SENTRY_ENABLED = False
_PROBE_ROUTES = frozenset({"/health", "/ready", "/api/health", "/api/monitor", "/metrics"})
_DEPENDENCY_STATUS = Gauge(
    "forge_dependency_health",
    "Dependency health status for the Forge API backend (1=healthy, 0=unhealthy).",
    labelnames=("dependency", "critical"),
)
_OBSERVABILITY_COMPONENT = Gauge(
    "forge_observability_component_configured",
    "Whether each observability component is configured (1=yes, 0=no).",
    labelnames=("component",),
)
_SLO_TARGET = Gauge(
    "forge_slo_target",
    "Configured backend SLO targets exposed as metrics for dashboards and alerting.",
    labelnames=("signal",),
)
_INFLIGHT_REQUESTS = Gauge(
    "forge_api_inflight_requests",
    "Current number of in-flight HTTP requests handled by the Forge API.",
)
_REQUESTS_TOTAL = Counter(
    "forge_api_requests_total",
    "HTTP requests handled by the Forge API.",
    labelnames=("method", "route", "status_code", "status_class", "slo"),
)
_REQUEST_DURATION = Histogram(
    "forge_api_request_duration_seconds",
    "HTTP request duration for the Forge API.",
    labelnames=("method", "route", "slo"),
    buckets=(0.025, 0.05, 0.1, 0.25, 0.5, 0.75, 1.0, 2.5, 5.0, 10.0),
)
_EXCEPTIONS_TOTAL = Counter(
    "forge_api_exceptions_total",
    "Unhandled application exceptions captured by the Forge API.",
    labelnames=("exception_type",),
)
_BUILD_INFO = Info(
    "forge_build_info",
    "Static build metadata for the Forge API process.",
)


def _utc_now() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _environment_name() -> str:
    return (
        str(
            os.getenv("JULIA_ENV")
            or os.getenv("APP_ENV")
            or os.getenv("ENV")
            or os.getenv("PYTHON_ENV")
            or "development"
        )
        .strip()
        .lower()
        or "development"
    )


def _release_name() -> str:
    return (
        str(
            os.getenv("FORGE_RELEASE_TAG")
            or os.getenv("RELEASE_TAG")
            or os.getenv("GIT_SHA")
            or "0.1.0"
        )
        .strip()
        or "0.1.0"
    )


def _truthy_env(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    token = str(raw).strip().lower()
    if token in {"1", "true", "yes", "on"}:
        return True
    if token in {"0", "false", "no", "off"}:
        return False
    return default


def _float_env(name: str, default: float) -> float:
    raw = str(os.getenv(name, str(default))).strip()
    try:
        value = float(raw)
    except ValueError:
        return default
    return value if math.isfinite(value) else default


def _int_env(name: str, default: int) -> int:
    raw = str(os.getenv(name, str(default))).strip()
    try:
        return int(raw)
    except ValueError:
        return default


def _status_class(status_code: int) -> str:
    bucket = int(status_code) // 100
    return f"{bucket}xx"


_ALLOWED_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"})


def _route_template(request: Request) -> str:
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    if isinstance(path, str) and path.strip():
        return path
    router = getattr(request.scope.get("app"), "router", None)
    for candidate in getattr(router, "routes", None) or []:
        try:
            match, _ = candidate.matches(request.scope)
        except Exception:
            continue
        candidate_path = getattr(candidate, "path", None)
        if match == Match.FULL and isinstance(candidate_path, str) and candidate_path.strip():
            return candidate_path
    return "<unmatched>"


def is_slo_route(route: str) -> bool:
    return route not in _PROBE_ROUTES


def record_request_start() -> None:
    _INFLIGHT_REQUESTS.inc()


def record_request_finish(
    *,
    method: str,
    route: str,
    status_code: int,
    duration_seconds: float,
) -> None:
    slo_included = "true" if is_slo_route(route) else "false"
    method = method.upper()
    if method not in _ALLOWED_METHODS:
        method = "OTHER"
    try:
        _REQUESTS_TOTAL.labels(
            method=method,
            route=route,
            status_code=str(int(status_code)),
            status_class=_status_class(status_code),
            slo=slo_included,
        ).inc()
        _REQUEST_DURATION.labels(
            method=method,
            route=route,
            slo=slo_included,
        ).observe(max(0.0, duration_seconds))
    finally:
        _INFLIGHT_REQUESTS.dec()


def record_exception(exc: Exception) -> None:
    _EXCEPTIONS_TOTAL.labels(exception_type=type(exc).__name__).inc()


def initialize_observability() -> None:
    global _INITIALIZED
    if _INITIALIZED:
        return
    _BUILD_INFO.info(
        {
            "service": SERVICE_NAME,
            "environment": _environment_name(),
            "release": _release_name(),
        }
    )
    _SLO_TARGET.labels(signal="availability_percent").set(
        _float_env("JULIA_SLO_AVAILABILITY_TARGET", 99.9)
    )
    _SLO_TARGET.labels(signal="latency_p95_seconds").set(
        _float_env("JULIA_SLO_P95_LATENCY_MS", 750.0) / 1000.0
    )
    _SLO_TARGET.labels(signal="error_rate_ratio").set(
        _float_env("JULIA_SLO_ERROR_RATE_TARGET", 0.01)
    )
    _initialize_error_tracking()
    refresh_component_metrics()
    refresh_dependency_metrics()
    _INITIALIZED = True


def _initialize_error_tracking() -> None:
    global _SENTRY_ENABLED

    dsn = str(
        os.getenv(
            "JULIA_SENTRY_DSN",
            "https://302da2db7da08d704f5e42f67a000e71@o4512094888198144.ingest.us.sentry.io/4512094961729536",
        )
    ).strip()
    if not dsn or sentry_sdk is None:
        _SENTRY_ENABLED = False
        return

    integrations = []
    if FastApiIntegration is not None:
        integrations.append(FastApiIntegration(transaction_style="endpoint"))
    sentry_sdk.init(
        dsn=dsn,
        environment=_environment_name(),
        release=_release_name(),
        traces_sample_rate=max(0.0, _float_env("JULIA_SENTRY_TRACES_SAMPLE_RATE", 0.0)),
        profiles_sample_rate=max(
            0.0, _float_env("JULIA_SENTRY_PROFILES_SAMPLE_RATE", 0.0)
        ),
        send_default_pii=False,
        integrations=integrations,
    )
    _SENTRY_ENABLED = True


def refresh_component_metrics() -> None:
    _OBSERVABILITY_COMPONENT.labels(component="structured_logging").set(1)
    _OBSERVABILITY_COMPONENT.labels(component="metrics").set(1)
    _OBSERVABILITY_COMPONENT.labels(component="error_tracking").set(
        1 if _SENTRY_ENABLED else 0
    )
    _OBSERVABILITY_COMPONENT.labels(component="centralized_logs").set(
        1 if _truthy_env("FORGE_ENABLE_OBSERVABILITY_STACK", True) else 0
    )


def capture_exception(exc: Exception, *, request_id: str | None = None) -> None:
    record_exception(exc)
    if not _SENTRY_ENABLED or sentry_sdk is None:
        return
    with sentry_sdk.push_scope() as scope:
        if request_id:
            scope.set_tag("request_id", request_id)
        scope.set_tag("service", SERVICE_NAME)
        sentry_sdk.capture_exception(exc)


def _dependency_result(
    *,
    status: str,
    critical: bool,
    **payload: Any,
) -> Dict[str, Any]:
    token = str(status).strip().lower()
    if token not in {"ok", "degraded", "fail"}:
        token = "fail"
    return {"status": token, "critical": critical, **payload}


def _persistence_dependency() -> Dict[str, Any]:
    try:
        persistence = PersistenceService()
    except Exception as exc:
        return _dependency_result(
            status="fail",
            critical=True,
            mode=str(os.getenv("JULIA_PERSISTENCE_MODE") or "auto").strip().lower()
            or "auto",
            error=str(exc),
        )
    using_supabase = bool(persistence.using_supabase)
    if is_production_mode() and not using_supabase:
        status = "fail"
    elif using_supabase:
        status = "ok"
    elif is_desktop_mode() and persistence.mode == "sqlite":
        status = "ok"
    else:
        status = "degraded"
    return _dependency_result(
        status=status,
        critical=True,
        mode=getattr(persistence, "mode", "auto"),
        using_supabase=using_supabase,
    )


def _auth_dependency() -> Dict[str, Any]:
    try:
        validate_auth_guardrails()
    except Exception as exc:
        if is_production_mode():
            return _dependency_result(
                status="fail",
                critical=True,
                mode=_auth_mode(),
                error=str(exc),
            )
        return _dependency_result(
            status="degraded",
            critical=False,
            mode=_auth_mode(),
            error=str(exc),
        )
    return _dependency_result(status="ok", critical=True, mode=_auth_mode())


def _smtp_dependency() -> Dict[str, Any]:
    configured = bool(_smtp_host() and _smtp_from_email())
    if configured:
        status = "ok"
    elif is_production_mode():
        status = "fail"
    else:
        status = "degraded"
    return _dependency_result(
        status=status,
        critical=is_production_mode() and not is_desktop_mode(),
        configured=configured,
        host_configured=bool(_smtp_host()),
        from_email_configured=bool(_smtp_from_email()),
    )


def _opencode_dependency() -> Dict[str, Any]:
    healthy = is_opencode_healthy()
    if healthy:
        status = "ok"
    elif is_production_mode():
        status = "fail"
    else:
        status = "degraded"
    return _dependency_result(
        status=status,
        critical=is_production_mode(),
        healthy=healthy,
        host=_opencode_host(),
        port=_opencode_port(),
    )


def _storage_dependency() -> Dict[str, Any]:
    try:
        user_root = _user_state_root()
        disk = shutil.disk_usage(user_root)
        threshold = max(1, _int_env("JULIA_DISK_FREE_MIN_BYTES", 2 * 1024 * 1024 * 1024))
        if int(disk.free) <= threshold:
            status = "fail" if is_production_mode() else "degraded"
        else:
            status = "ok"
        return _dependency_result(
            status=status,
            critical=is_production_mode(),
            user_state_root=str(user_root),
            disk_free_bytes=int(disk.free),
            disk_total_bytes=int(disk.total),
            disk_threshold_bytes=threshold,
        )
    except Exception as exc:
        return _dependency_result(
            status="fail",
            critical=is_production_mode(),
            error=str(exc),
        )


def _user_state_root() -> Path:
    from system.kernel.paths import USER_STATE_ROOT, ensure_canonical_roots

    ensure_canonical_roots()
    return USER_STATE_ROOT


def collect_dependency_snapshot() -> Dict[str, Dict[str, Any]]:
    dependencies = {
        "persistence": _persistence_dependency(),
        "auth": _auth_dependency(),
        "smtp": _smtp_dependency(),
        "opencode": _opencode_dependency(),
        "storage": _storage_dependency(),
    }
    return dependencies


def refresh_dependency_metrics() -> Dict[str, Dict[str, Any]]:
    dependencies = collect_dependency_snapshot()
    for dependency, payload in dependencies.items():
        _DEPENDENCY_STATUS.labels(
            dependency=dependency,
            critical="true" if bool(payload.get("critical")) else "false",
        ).set(1 if str(payload.get("status")) in {"ok", "degraded"} else 0)
    return dependencies


def _readiness_status(dependencies: Dict[str, Dict[str, Any]]) -> str:
    has_degraded = False
    for payload in dependencies.values():
        status = str(payload.get("status", "fail")).strip().lower()
        critical = bool(payload.get("critical"))
        if critical and status == "fail":
            return "fail"
        if status != "ok":
            has_degraded = True
    return "degraded" if has_degraded else "ok"


def build_liveness_payload() -> Dict[str, Any]:
    return {
        "status": "ok",
        "service": SERVICE_NAME,
        "signal": "liveness",
        "mode": "desktop" if is_desktop_mode() else _environment_name(),
        "environment": _environment_name(),
        "release": _release_name(),
        "timestamp": _utc_now(),
    }


def build_health_payload() -> Tuple[int, Dict[str, Any]]:
    initialize_observability()
    refresh_component_metrics()
    dependencies = refresh_dependency_metrics()
    readiness = _readiness_status(dependencies)
    ready = readiness != "fail"
    payload = {
        "status": "ok" if ready else "fail",
        "service": SERVICE_NAME,
        "signal": "service",
        "mode": "desktop" if is_desktop_mode() else _environment_name(),
        "environment": _environment_name(),
        "release": _release_name(),
        "timestamp": _utc_now(),
        "ready": ready,
        "readiness": readiness,
        "dependencies": dependencies,
        "observability": {
            "request_ids": True,
            "structured_logs": True,
            "metrics_path": "/metrics",
            "error_tracking_enabled": _SENTRY_ENABLED,
            "central_logs_enabled": _truthy_env("FORGE_ENABLE_OBSERVABILITY_STACK", True),
            "dashboard_stack_enabled": _truthy_env(
                "FORGE_ENABLE_OBSERVABILITY_STACK", True
            ),
        },
        "slo": {
            "availability_target_percent": _float_env(
                "JULIA_SLO_AVAILABILITY_TARGET", 99.9
            ),
            "latency_p95_target_ms": _float_env("JULIA_SLO_P95_LATENCY_MS", 750.0),
            "error_rate_target_ratio": _float_env(
                "JULIA_SLO_ERROR_RATE_TARGET", 0.01
            ),
            "source_of_truth": {
                "metrics": "/metrics",
                "dashboards": "grafana",
                "alerts": "prometheus+alertmanager",
            },
        },
    }
    return (200 if ready else 503), payload


def _directory_size_bytes(path: Path, *, max_depth: int = 2, max_entries: int = 4_000) -> int:
    """Fast shallow directory size for monitor refresh (not exact accounting)."""
    if not path.exists():
        return 0
    total = 0
    count = 0

    def walk(current: Path, depth: int) -> None:
        nonlocal total, count
        if count >= max_entries:
            return
        try:
            with os.scandir(current) as it:
                for entry in it:
                    if count >= max_entries:
                        return
                    count += 1
                    try:
                        if entry.is_file(follow_symlinks=False):
                            total += int(entry.stat(follow_symlinks=False).st_size)
                        elif entry.is_dir(follow_symlinks=False) and depth < max_depth:
                            walk(Path(entry.path), depth + 1)
                    except OSError:
                        continue
        except OSError:
            return

    if path.is_file():
        try:
            return max(0, int(path.stat().st_size))
        except OSError:
            return 0
    walk(path, 0)
    return max(0, total)


def _path_snapshot(path: Path, *, deep: bool = True, max_depth: int = 2) -> Dict[str, Any]:
    exists = path.exists()
    size = _directory_size_bytes(path, max_depth=max_depth) if exists and deep else 0
    return {
        "path": str(path),
        "exists": exists,
        "bytes": size if deep else None,
        "size_approx": bool(deep and exists),
    }


def _system_memory_snapshot() -> Dict[str, Any]:
    try:
        import psutil  # type: ignore

        vm = psutil.virtual_memory()
        return {
            "source": "psutil",
            "total_bytes": int(vm.total),
            "available_bytes": int(vm.available),
            "used_bytes": int(vm.used),
            "percent": float(vm.percent),
        }
    except Exception:
        pass

    # Windows fallback without extra deps.
    try:
        import ctypes
        import sys

        if sys.platform.startswith("win"):

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                total = int(stat.ullTotalPhys)
                avail = int(stat.ullAvailPhys)
                used = max(0, total - avail)
                pct = float(stat.dwMemoryLoad)
                return {
                    "source": "windows",
                    "total_bytes": total,
                    "available_bytes": avail,
                    "used_bytes": used,
                    "percent": pct,
                }
    except Exception:
        pass

    return {
        "source": "unavailable",
        "total_bytes": None,
        "available_bytes": None,
        "used_bytes": None,
        "percent": None,
    }


def build_monitor_payload() -> Dict[str, Any]:
    """Structured app vs system snapshot for the Monitor UI."""
    initialize_observability()
    status_code, health = build_health_payload()
    dependencies = dict(health.get("dependencies") or {})

    from system.kernel.paths import (
        LOCAL_PROFILE_ROOT,
        PACKAGES_INSTALLED_ROOT,
        PROJECT_ROOT,
        USER_CACHE_ROOT,
        USER_FILES_ROOT,
        USER_LOGS_ROOT,
        USER_ROOT,
        USER_SESSIONS_ROOT,
        USER_STATE_ROOT,
        USER_VISIONS_ROOT,
        ensure_canonical_roots,
    )

    ensure_canonical_roots()

    try:
        disk = shutil.disk_usage(USER_STATE_ROOT)
    except OSError:
        try:
            disk = shutil.disk_usage(USER_STATE_ROOT.anchor or ".")
        except OSError:
            disk = None

    storage_dep = dependencies.get("storage") or {}
    opencode_dep = dependencies.get("opencode") or {}
    persistence_dep = dependencies.get("persistence") or {}
    auth_dep = dependencies.get("auth") or {}

    # Shallow sizes only — exact tree walks are too slow for live refresh.
    app_roots = {
        "state": _path_snapshot(USER_STATE_ROOT, max_depth=1),
        "cache": _path_snapshot(USER_CACHE_ROOT, max_depth=1),
        "sessions": _path_snapshot(USER_SESSIONS_ROOT, max_depth=1),
        "files": _path_snapshot(USER_FILES_ROOT, max_depth=1),
        "visions": _path_snapshot(USER_VISIONS_ROOT, max_depth=1),
        "logs": _path_snapshot(USER_LOGS_ROOT, max_depth=1),
        "packages_installed": _path_snapshot(PACKAGES_INSTALLED_ROOT, max_depth=1),
        "profile": _path_snapshot(LOCAL_PROFILE_ROOT, max_depth=1),
        "user_root": _path_snapshot(USER_ROOT, deep=False),
    }
    app_bytes = sum(
        int(item.get("bytes") or 0)
        for key, item in app_roots.items()
        if key not in {"user_root"} and isinstance(item, dict)
    )

    memory = _system_memory_snapshot()
    disk_total = int(disk.total) if disk else None
    disk_used = int(disk.used) if disk else None
    disk_free = int(disk.free) if disk else None
    disk_used_pct = (
        round((disk_used / disk_total) * 100, 2) if disk_total else None
    )

    return {
        "checked_at": _utc_now(),
        "http_status": status_code,
        "overall": {
            "status": health.get("status"),
            "readiness": health.get("readiness"),
            "ready": health.get("ready"),
            "service": health.get("service"),
            "release": health.get("release"),
            "environment": health.get("environment"),
            "mode": health.get("mode"),
        },
        "app": {
            "product": "Fora",
            "engine_lineage": "JuLia / Forge",
            "release": health.get("release"),
            "environment": health.get("environment"),
            "api_mode": health.get("mode"),
            "project_root": str(PROJECT_ROOT),
            "profile_root": str(LOCAL_PROFILE_ROOT),
            "persistence": {
                "status": persistence_dep.get("status"),
                "mode": persistence_dep.get("mode"),
                "using_supabase": persistence_dep.get("using_supabase"),
                "critical": persistence_dep.get("critical"),
            },
            "auth": {
                "status": auth_dep.get("status"),
                "mode": auth_dep.get("mode"),
                "critical": auth_dep.get("critical"),
            },
            "engine": {
                "status": opencode_dep.get("status"),
                "healthy": opencode_dep.get("healthy"),
                "host": opencode_dep.get("host"),
                "port": opencode_dep.get("port"),
            },
            "storage": {
                "label": "App data (JuLia profile)",
                "total_bytes": app_bytes,
                "roots": app_roots,
                "user_state_root": str(
                    storage_dep.get("user_state_root") or USER_STATE_ROOT
                ),
            },
            "shell_modes": {
                "dev": "Full builder shell",
                "publish": "Difference-filtered public shell",
            },
        },
        "system": {
            "hostname": socket.gethostname(),
            "disk": {
                "total_bytes": disk_total,
                "used_bytes": disk_used,
                "free_bytes": disk_free,
                "used_percent": disk_used_pct,
                "threshold_bytes": storage_dep.get("disk_threshold_bytes"),
                "status": storage_dep.get("status"),
                "mount_hint": str(USER_STATE_ROOT.anchor or USER_STATE_ROOT),
            },
            "memory": memory,
        },
        "dependencies": dependencies,
        "observability": health.get("observability"),
        "slo": health.get("slo"),
        "health": health,
    }


def metrics_response() -> PlainTextResponse:
    initialize_observability()
    refresh_component_metrics()
    refresh_dependency_metrics()
    return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)


__all__ = [
    "build_health_payload",
    "build_liveness_payload",
    "build_monitor_payload",
    "capture_exception",
    "initialize_observability",
    "is_slo_route",
    "metrics_response",
    "record_exception",
    "record_request_finish",
    "record_request_start",
    "route_template",
]


def route_template(request: Request) -> str:
    return _route_template(request)
