"""run_script output over the capture cap keeps the final result line whole."""
from __future__ import annotations

import json

import pytest

from system.kernel.sandbox import STREAM_CAPTURE_CAP, SandboxManager

# Python source that prints lots of output, then one long JSON result line whose
# bytes straddle the head/tail cut (the cap is split half head, half tail).
SCRIPT = """
import json, sys
filler = "x" * 99 + "\\n"
for _ in range(%(rows)d):
    sys.stdout.write(filler)
payload = {"ok": True, "blob": "y" * %(blob)d, "n": 7}
sys.stdout.write("JULIA_RESULT:" + json.dumps(payload) + "\\n")
"""


@pytest.mark.parametrize(
    "blob,trailing_noise",
    [
        (700_000, False),  # the result line alone is longer than the tail half
        (20_000, True),  # a short result line followed by more than the tail half
    ],
)
def test_result_line_is_not_split_by_truncation(monkeypatch, tmp_path, blob, trailing_noise):
    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    monkeypatch.delenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", raising=False)
    # Output well over the cap, so the middle is dropped.
    rows = (STREAM_CAPTURE_CAP * 2) // 100
    code = SCRIPT % {"rows": rows, "blob": blob}
    if trailing_noise:
        # Plenty of output after the result line pushes it out of the tail.
        code += 'for _ in range(%d):\n    sys.stdout.write("z" * 99 + "\\n")\n' % (
            (STREAM_CAPTURE_CAP // 100) * 2
        )
    result = SandboxManager(root_dir=tmp_path).execute(code, language="python", timeout_seconds=60)
    assert result.exit_code == 0, result.stderr
    assert "bytes of output dropped" in result.stdout
    assert result.result == {"ok": True, "blob": "y" * blob, "n": 7}
    assert isinstance(result.result, dict)
    json.dumps(result.result)
