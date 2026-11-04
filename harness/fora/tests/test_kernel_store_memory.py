"""Fora API memory: tool calls must not parse every kernel record ever written.

Live test 2026-10-08: the API process spiked ~2.3 GB while four tools ran at
once, and four sessions got it OOM-killed. Each `AgentService.run_tool` starts
a kernel turn, and `build_turn_continuity` parsed every turn and observation
file of `session.direct_tool_api` (13k+ files, 239 MB, single files up to
62 MB of `run_script` stdout). Measured on the real folder before the fix:
721 MB tracemalloc peak and 6 s per call; 2.65 GB and 25 s for four in
parallel.
"""

from __future__ import annotations

import json
import os
import tracemalloc
from pathlib import Path

import pytest

from system.contracts.observation_record_v1 import ObservationRecord
from system.contracts.turn_state_v1 import TurnState, TurnStatus
from system.kernel.sandbox import STREAM_CAPTURE_CAP, SandboxManager
from system.kernel.turn_kernel import RECORD_TEXT_CAP, TurnKernel
from system.storage.observation_store import ObservationStore
from system.storage.turn_state_store import TurnStateStore

SESSION = "session.direct_tool_api"


def _seed_kernel(root: Path, *, turns: int, payload_chars: int) -> tuple[list[str], list[str]]:
    """Write turn + observation files the way the stores do, oldest first."""
    turn_store = TurnStateStore(root=root)
    obs_store = ObservationStore(root=root)
    turn_ids: list[str] = []
    obs_ids: list[str] = []
    base = 1_700_000_000
    blob = "x" * payload_chars
    for index in range(turns):
        stamp = f"2026-01-01T00:{index // 60:02d}:{index % 60:02d}+00:00"
        turn = TurnState(
            turn_id=f"turn.seed{index:06d}",
            session_id=SESSION,
            status=TurnStatus.COMPLETE,
            started_at=stamp,
            intent_frame={"tool_call": {"name": "read_file"}},
        )
        turn_path = turn_store._turn_path(SESSION, turn.turn_id)
        turn_path.parent.mkdir(parents=True, exist_ok=True)
        turn_path.write_text(json.dumps(turn.to_dict()), encoding="utf-8")
        obs = ObservationRecord(
            observation_id=f"obs.seed{index:06d}",
            turn_id=turn.turn_id,
            tool_name="run_script",
            timestamp=stamp,
            raw_output={"stdout": blob},
        )
        obs_path = obs_store._observation_path(SESSION, turn.turn_id, obs.observation_id)
        obs_path.parent.mkdir(parents=True, exist_ok=True)
        obs_path.write_text(json.dumps(obs.to_dict()), encoding="utf-8")
        mtime_ns = (base + index) * 1_000_000_000
        os.utime(turn_path, ns=(mtime_ns, mtime_ns))
        os.utime(obs_path, ns=(mtime_ns, mtime_ns))
        turn_ids.append(turn.turn_id)
        obs_ids.append(obs.observation_id)
    return turn_ids, obs_ids


def _peak_bytes(fn) -> tuple[object, int]:
    tracemalloc.start()
    try:
        result = fn()
        _current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return result, peak


def test_turn_start_parses_only_recent_kernel_records(tmp_path: Path) -> None:
    turn_ids, obs_ids = _seed_kernel(tmp_path, turns=1500, payload_chars=8_000)
    kernel = TurnKernel(
        turn_state_store=TurnStateStore(root=tmp_path),
        observation_store=ObservationStore(root=tmp_path),
    )

    started, peak = _peak_bytes(
        lambda: kernel.start_turn(
            session_id=SESSION,
            intent_frame={"entrypoint": "run_tool"},
        )
    )

    # ~12 MB of observations on disk; parsing all of them peaked at ~40 MB.
    assert peak < 8_000_000, f"start_turn peaked at {peak / 1e6:.1f} MB"
    continuity = started.intent_frame["turn_continuity"]
    assert continuity["recent_turn_ids"] == list(reversed(turn_ids[-3:]))
    assert continuity["recent_observation_refs"] == list(reversed(obs_ids[-10:]))


def test_observation_lookup_by_id_skips_the_full_scan(tmp_path: Path) -> None:
    _turn_ids, obs_ids = _seed_kernel(tmp_path, turns=600, payload_chars=8_000)
    store = ObservationStore(root=tmp_path)

    found, peak = _peak_bytes(lambda: store.find_by_observation_id(SESSION, obs_ids[5]))

    assert found is not None and found.observation_id == obs_ids[5]
    assert peak < 2_000_000, f"lookup peaked at {peak / 1e6:.1f} MB"
    assert store.find_by_observation_id(SESSION, "obs.missing") is None


def test_observation_records_store_a_bounded_copy_of_huge_tool_output(tmp_path: Path) -> None:
    kernel = TurnKernel(
        turn_state_store=TurnStateStore(root=tmp_path),
        observation_store=ObservationStore(root=tmp_path),
    )
    turn = kernel.start_turn(session_id=SESSION)
    huge = "line of script output\n" * 250_000  # ~5.5 MB

    records = kernel.record_step_observations(
        session_id=SESSION,
        turn_id=turn.turn_id,
        raw_steps=[
            {
                "tool_calls": [{"name": "run_script", "arguments": {"code": "y" * 3_000_000}}],
                "observations": [
                    {
                        "tool_name": "run_script",
                        "result": {"stdout": huge, "exit_code": 0, "rows": list(range(5_000))},
                        "success": True,
                    }
                ],
            }
        ],
    )

    record = records[0]
    assert len(record.raw_output["stdout"]) < RECORD_TEXT_CAP + 200
    assert "truncated in record" in record.raw_output["stdout"]
    assert record.raw_output["exit_code"] == 0
    assert len(record.raw_output["rows"]) < 2_100
    assert len(record.input_summary["code"]) < RECORD_TEXT_CAP + 200
    files = list((tmp_path).rglob("obs.*.json"))
    assert files and max(path.stat().st_size for path in files) < 300_000


def test_sandbox_keeps_head_and_tail_of_huge_output(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    monkeypatch.delenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", raising=False)
    sandbox = SandboxManager(root_dir=tmp_path)
    code = (
        "import sys\n"
        "sys.stdout.write('FIRST-LINE\\n')\n"
        "chunk = 'z' * 1023 + '\\n'\n"
        "for _ in range(8 * 1024):\n"  # 8 MB
        "    sys.stdout.write(chunk)\n"
        "sys.stdout.write('LAST-LINE\\n')\n"
        "print('JULIA_RESULT: {\"ok\": true}')\n"
    )

    result = sandbox.execute(code, language="python", timeout_seconds=60)

    assert result.exit_code == 0, result.stderr
    assert len(result.stdout) <= STREAM_CAPTURE_CAP + 200
    assert result.stdout.startswith("FIRST-LINE")
    assert "LAST-LINE" in result.stdout
    assert "dropped by the sandbox" in result.stdout
    assert result.result == {"ok": True}


def test_sandbox_small_output_and_timeout_unchanged(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    monkeypatch.delenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", raising=False)
    sandbox = SandboxManager(root_dir=tmp_path)

    ok = sandbox.execute("print('hello\\r\\nworld')", language="python")
    assert ok.exit_code == 0
    assert ok.stdout == "hello\nworld\n"

    slow = sandbox.execute(
        "import time\nprint('started', flush=True)\ntime.sleep(30)",
        language="python",
        timeout_seconds=1,
    )
    assert slow.timed_out is True
    assert slow.exit_code != 0
    assert "started" in slow.stdout


def test_direct_run_tool_does_not_read_old_kernel_records(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import harness.fora.backend.services.agent_service as agent_service_module
    from harness.fora.tests.test_phase2_turn_kernel import _FakeRuntime
    from system.storage.context_store import ContextStore

    kernel_root = tmp_path / "kernel"
    _seed_kernel(kernel_root, turns=800, payload_chars=8_000)
    kernel = TurnKernel(
        turn_state_store=TurnStateStore(root=kernel_root),
        observation_store=ObservationStore(root=kernel_root),
    )
    runtime = _FakeRuntime(context_store=ContextStore(root=tmp_path / "profile"), turn_kernel=kernel)
    monkeypatch.setattr(agent_service_module, "get_runtime", lambda: runtime)
    service = agent_service_module.AgentService(turn_kernel=kernel)

    loaded: list[Path] = []
    real_turn_load = TurnStateStore._load_path
    real_obs_load = ObservationStore._load_path

    def _turn_load(self, path):
        loaded.append(path)
        return real_turn_load(self, path)

    def _obs_load(self, path):
        loaded.append(path)
        return real_obs_load(self, path)

    monkeypatch.setattr(TurnStateStore, "_load_path", _turn_load)
    monkeypatch.setattr(ObservationStore, "_load_path", _obs_load)

    result = service.run_tool("save_view", {"name": "direct"})

    assert result["view_id"] == "view_phase2_tool"
    # Only this call's own turn file is re-read (update/finish), never history.
    assert loaded and all(".seed" not in path.name for path in loaded), loaded[:5]
    assert len(loaded) <= 6
