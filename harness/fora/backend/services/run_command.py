"""Named-run command helpers: rewrite, validate, setup policy, busy-port detect."""

from __future__ import annotations

from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
import re
import shlex
import socket
import subprocess
from typing import Any

ON_SETUP_VALUES = ("ask", "auto", "never")
ON_SETUP_AUTO_ALIASES = {
    "fora",
    "auto",
    "auto_approve",
    "auto-approve",
    "approve",
    "yes",
    "true",
    "1",
}
ON_SETUP_NEVER_ALIASES = {
    "decline",
    "deny",
    "off",
    "none",
    "never",
    "no",
    "false",
    "0",
}
ON_SETUP_ASK_ALIASES = {"ask", "prompt", "confirm"}

PYTHON_MODULE_CLIS = frozenset(
    {"uvicorn", "gunicorn", "pytest", "flask", "httpie"}
)
_SCRIPT_SUFFIXES = (".py", ".js", ".mjs", ".cjs", ".sh", ".ts")
_PYTHON_INVOKERS = frozenset({"python", "python3", "py"})
_NODE_INVOKERS = frozenset({"node", "nodejs"})
_SHELL_INVOKERS = frozenset({"bash", "sh"})

_ADDR_IN_USE_RE = re.compile(
    r"address already in use|eaddrinuse|port is already|already in use|"
    r"errno 98|errno 48",
    re.IGNORECASE,
)
_NOT_FOUND_RE = re.compile(
    r"(?:/bin/sh:\s*\d+:\s*)?([A-Za-z0-9_.-]+):\s*(?:not found|command not found)",
    re.IGNORECASE,
)
_NO_MODULE_RE = re.compile(
    r"No module named ['\"]([^'\"]+)['\"]",
    re.IGNORECASE,
)
_MODULE_NOT_FOUND_BARE_RE = re.compile(
    r"ModuleNotFoundError:\s+['\"]?([A-Za-z0-9_.-]+)",
    re.IGNORECASE,
)
_PORT_RES = (
    re.compile(r"--port(?:\s+|=)(\d{2,5})\b", re.IGNORECASE),
    re.compile(r"(?:^|\s)-p(?:\s+|=)(\d{2,5})\b"),
    re.compile(r"\bPORT=(\d{2,5})\b"),
    re.compile(r"http\.server\s+(\d{2,5})\b", re.IGNORECASE),
    re.compile(
        r"https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\]):(\d{2,5})\b",
        re.IGNORECASE,
    ),
)
_CONNECTOR_RE = re.compile(r"(\s*(?:&&|\|\||;)\s*)")
_SAFE_PKG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_SCRIPT_PORT_RES = (
    re.compile(
        r"""environ\.get\(\s*['"]PORT['"]\s*,\s*(\d{2,5})""",
        re.IGNORECASE,
    ),
    re.compile(r"""\bport\s*=\s*int\([^)]*?(\d{2,5})""", re.IGNORECASE),
    re.compile(r"""\b(?:PORT|port)\s*=\s*(\d{2,5})\b"""),
)
_SS_PID_RE = re.compile(r"pid=(\d+)")
COMMON_SERVER_PORTS = (8000, 8080, 3000, 5000, 5173, 4173, 8787, 8888)


@dataclass
class RunPortPlan:
    port: int | None
    action: str  # start | reuse | pass
    env: dict[str, str] = field(default_factory=dict)


def normalize_on_setup(value: Any) -> str:
    """Map ask / auto / never. `fora` and Ultimate-style aliases become auto."""
    token = str(value or "").strip().lower()
    if token in ON_SETUP_ASK_ALIASES:
        return "ask"
    if token in ON_SETUP_NEVER_ALIASES:
        return "never"
    if token in ON_SETUP_AUTO_ALIASES or not token:
        return "auto"
    return "auto"


def rewrite_python_module_clis(command: str) -> str:
    """Turn bare `uvicorn` / `pytest` into `python3 -m …` (not path binaries)."""
    source = str(command or "").strip()
    if not source:
        return source
    parts = _CONNECTOR_RE.split(source)
    rewritten: list[str] = []
    for part in parts:
        if _CONNECTOR_RE.fullmatch(part):
            rewritten.append(part)
            continue
        stripped = part.strip()
        if not stripped:
            rewritten.append(part)
            continue
        try:
            tokens = shlex.split(stripped)
        except ValueError:
            tokens = stripped.split()
        if not tokens:
            rewritten.append(part)
            continue
        first = tokens[0]
        name = Path(first).name.lower()
        if (
            name in PYTHON_MODULE_CLIS
            and "/" not in first
            and not first.startswith(".")
        ):
            lead = part[: len(part) - len(part.lstrip())]
            rewritten.append(f"{lead}python3 -m {stripped}")
        else:
            rewritten.append(part)
    return "".join(rewritten)


def extract_run_port(command: str, output: str = "") -> int | None:
    text = f"{command}\n{output}"
    for pattern in _PORT_RES:
        match = pattern.search(text)
        if not match:
            continue
        try:
            port = int(match.group(1))
        except (TypeError, ValueError):
            continue
        if 1 <= port <= 65535:
            return port
    return None


def command_script_paths(command: str, cwd: Path | str) -> list[Path]:
    """Existing script files named by the command, relative to cwd."""
    root = Path(cwd).expanduser().resolve()
    source = str(command or "").strip()
    try:
        tokens = shlex.split(source)
    except ValueError:
        tokens = source.split()
    found: list[Path] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        candidate = None
        if _is_invoker(token, _PYTHON_INVOKERS | _NODE_INVOKERS | _SHELL_INVOKERS):
            index += 1
            while index < len(tokens) and tokens[index].startswith("-"):
                flag = tokens[index]
                if flag in {"-m", "-c", "-W"} and index + 1 < len(tokens):
                    index += 2
                    continue
                index += 1
            if index < len(tokens) and not tokens[index].startswith("-"):
                maybe = tokens[index]
                if maybe.endswith(_SCRIPT_SUFFIXES):
                    candidate = maybe
            index += 1
        else:
            if token.endswith(_SCRIPT_SUFFIXES) and not token.startswith("-"):
                candidate = token
            index += 1
        if not candidate:
            continue
        path = Path(candidate)
        full = path if path.is_absolute() else (root / path)
        try:
            if full.is_file():
                found.append(full.resolve())
        except OSError:
            continue
    return found


def peek_script_port(command: str, cwd: Path | str) -> int | None:
    """Read a default port out of the entry script (PORT env default, port = 8000)."""
    for path in command_script_paths(command, cwd):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")[:80_000]
        except OSError:
            continue
        for pattern in _SCRIPT_PORT_RES:
            match = pattern.search(text)
            if not match:
                continue
            try:
                port = int(match.group(1))
            except (TypeError, ValueError):
                continue
            if 1 <= port <= 65535:
                return port
    return None


def resolve_run_port(
    command: str,
    output: str = "",
    *,
    cwd: Path | str | None = None,
) -> int | None:
    port = extract_run_port(command, output)
    if port:
        return port
    if cwd is not None:
        peeked = peek_script_port(command, cwd)
        if peeked:
            return peeked
    return None


def port_is_listening(port: int, host: str = "127.0.0.1") -> bool:
    try:
        with socket.create_connection((host, int(port)), timeout=0.25):
            return True
    except OSError:
        return False


def next_free_port(start: int, *, limit: int = 40) -> int:
    begin = max(1024, int(start))
    for port in range(begin, begin + max(1, limit)):
        if port_is_listening(port):
            continue
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("127.0.0.1", port))
            sock.close()
            return port
        except OSError:
            continue
    raise RuntimeError(f"No free port near {start}")


def listening_pid_on_port(port: int) -> int | None:
    port = int(port)
    try:
        completed = subprocess.run(
            ["ss", "-ltnp"],
            capture_output=True,
            text=True,
            timeout=2,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if completed.returncode != 0:
        return None
    marker = re.compile(rf":{port}(?:\s|$)")
    for line in completed.stdout.splitlines():
        if not marker.search(line):
            continue
        match = _SS_PID_RE.search(line)
        if match:
            return int(match.group(1))
    return None


def listener_belongs_to_run(port: int, cwd: Path | str, command: str) -> bool:
    """True when the process bound to port looks like this project command."""
    pid = listening_pid_on_port(port)
    if pid is None:
        return False
    root = Path(cwd).expanduser().resolve()
    proc = Path("/proc") / str(pid)
    try:
        proc_cwd = (proc / "cwd").resolve()
    except OSError:
        proc_cwd = None
    try:
        cmdline = (proc / "cmdline").read_bytes().replace(b"\x00", b" ").decode(
            "utf-8", errors="replace"
        )
    except OSError:
        cmdline = ""
    scripts = command_script_paths(command, root)
    names = [path.name for path in scripts]
    if names and any(name in cmdline for name in names):
        return True
    if proc_cwd == root and names:
        return True
    return False


def apply_port_to_command(command: str, port: int) -> str:
    source = str(command or "")
    if re.search(r"--port(?:\s+|=)\d{2,5}", source, re.IGNORECASE):
        return re.sub(
            r"--port(?:\s+|=)\d{2,5}",
            f"--port {int(port)}",
            source,
            count=1,
            flags=re.IGNORECASE,
        )
    return source


def plan_run_port(
    command: str,
    cwd: Path | str,
    *,
    output: str = "",
) -> RunPortPlan:
    """Reuse this app if it is already listening; otherwise start, relocating if needed."""
    port = resolve_run_port(command, output, cwd=cwd)
    if port is None:
        return RunPortPlan(port=None, action="pass")
    if listener_belongs_to_run(port, cwd, command):
        return RunPortPlan(port=port, action="reuse")
    if not port_is_listening(port):
        return RunPortPlan(port=port, action="start")
    for candidate in range(port, port + 40):
        if listener_belongs_to_run(candidate, cwd, command):
            return RunPortPlan(port=candidate, action="reuse")
    try:
        free = next_free_port(port + 1)
    except RuntimeError:
        return RunPortPlan(port=None, action="pass")
    return RunPortPlan(port=free, action="start", env={"PORT": str(free)})


def is_address_in_use_output(output: str) -> bool:
    return bool(_ADDR_IN_USE_RE.search(str(output or "")))


def missing_module_name(output: str) -> str | None:
    text = str(output or "")
    match = _NO_MODULE_RE.search(text)
    if match:
        return match.group(1).split(".")[0]
    match = _MODULE_NOT_FOUND_BARE_RE.search(text)
    if match:
        name = match.group(1)
        if name.lower() != "no":
            return name.split(".")[0]
    match = _NOT_FOUND_RE.search(text)
    if match:
        name = Path(match.group(1)).name
        if name in PYTHON_MODULE_CLIS or _SAFE_PKG_RE.match(name):
            return name
    return None


def _is_invoker(token: str, names: frozenset[str]) -> bool:
    name = Path(token).name.lower()
    if name in names:
        return True
    if "python" in names and name.startswith("python"):
        return True
    return False


def missing_script_report(command: str, cwd: Path | str) -> dict[str, str] | None:
    """If the command names a missing script, return path + a nearby suggestion."""
    root = Path(cwd).expanduser().resolve()
    source = str(command or "").strip()
    try:
        tokens = shlex.split(source)
    except ValueError:
        tokens = source.split()
    if not tokens:
        return None

    candidates: list[str] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if _is_invoker(token, _PYTHON_INVOKERS | _NODE_INVOKERS | _SHELL_INVOKERS):
            index += 1
            while index < len(tokens) and tokens[index].startswith("-"):
                flag = tokens[index]
                if flag in {"-m", "-c", "-W"} and index + 1 < len(tokens):
                    index += 2
                    continue
                index += 1
            if index < len(tokens) and not tokens[index].startswith("-"):
                maybe = tokens[index]
                if maybe.endswith(_SCRIPT_SUFFIXES):
                    candidates.append(maybe)
            index += 1
            continue
        if token.endswith(_SCRIPT_SUFFIXES) and not token.startswith("-"):
            candidates.append(token)
        index += 1

    for relative in candidates:
        path = Path(relative)
        full = path if path.is_absolute() else (root / path)
        try:
            if full.exists():
                continue
        except OSError:
            continue
        return {
            "path": relative,
            "closest": _closest_file(full),
        }
    return None


def _closest_file(missing: Path) -> str:
    parent = missing.parent
    try:
        if not parent.is_dir():
            return ""
        names = [entry.name for entry in parent.iterdir() if entry.is_file()]
    except OSError:
        return ""
    if not names:
        return ""
    suffix = missing.suffix.lower()
    pool = [name for name in names if Path(name).suffix.lower() == suffix] or names
    target = missing.name.lower()
    best = max(
        pool,
        key=lambda name: SequenceMatcher(None, name.lower(), target).ratio(),
    )
    return str(parent / best)


def infer_setup_command(
    cwd: Path | str,
    *,
    missing_module: str | None = None,
    command: str = "",
) -> str | None:
    root = Path(cwd)
    if (root / "requirements.txt").is_file():
        return "python3 -m pip install -r requirements.txt"
    source = str(command or "")
    looks_node = bool(
        re.search(r"\b(npm|npx|node|yarn|pnpm)\b", source)
        or (root / "package.json").is_file()
        and missing_module is None
    )
    if (root / "package.json").is_file() and looks_node:
        return "npm install"
    module = str(missing_module or "").strip()
    if module and _SAFE_PKG_RE.match(module):
        return f"python3 -m pip install {shlex.quote(module)}"
    return None


def format_missing_script_error(report: dict[str, str]) -> str:
    path = report.get("path") or "that file"
    closest = str(report.get("closest") or "").strip()
    if closest:
        return (
            f"create_run refused: {path} does not exist on disk. "
            f"Closest: {closest}"
        )
    return f"create_run refused: {path} does not exist on disk."
