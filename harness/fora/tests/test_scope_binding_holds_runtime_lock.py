"""Every production use of ToolManager.access_scope_binding must sit inside
`with runtime.agent_lock:`.

The binding writes the shared ToolManager's scope fields. Each runtime owns
exactly one ToolManager and one agent_lock, so holding that lock is what keeps
two turns from interleaving their bindings. A call added outside the lock would
silently reintroduce the race, so this test reads the source for it.
"""
from __future__ import annotations

import ast
from pathlib import Path

FORA = Path(__file__).resolve().parents[1]
SKIP_PARTS = {"tests", "frontend", "node_modules", "__pycache__"}
DEFINITION = FORA / "tools" / "runtime" / "tool_sandbox.py"
NAME = "access_scope_binding"


def _uses(tree: ast.AST):
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == NAME:
            yield node
        elif isinstance(node, ast.Constant) and node.value == NAME:
            yield node


def _parents(tree: ast.AST):
    parents = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
    return parents


def _under_agent_lock(node, parents) -> bool:
    cur = node
    while cur in parents:
        cur = parents[cur]
        if isinstance(cur, ast.With) and any(
            "agent_lock" in ast.unparse(item.context_expr) for item in cur.items
        ):
            return True
        if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
            # Keep walking: a nested helper is still called inside the outer
            # function's lock only if it is defined there; be strict and stop.
            return False
    return False


def test_all_scope_bindings_hold_agent_lock():
    offenders = []
    checked = 0
    for path in FORA.rglob("*.py"):
        if SKIP_PARTS & set(path.relative_to(FORA).parts) or path == DEFINITION:
            continue
        source = path.read_text(encoding="utf-8")
        if NAME not in source:
            continue
        tree = ast.parse(source)
        parents = _parents(tree)
        for node in _uses(tree):
            checked += 1
            if not _under_agent_lock(node, parents):
                offenders.append(f"{path.relative_to(FORA)}:{node.lineno}")
    assert checked >= 3, "expected the orchestrator and tool API call sites"
    assert not offenders, f"scope binding outside runtime.agent_lock: {offenders}"
