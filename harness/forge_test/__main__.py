"""python JuLia/harness/forge_test/__main__.py — thin Fora-like harness."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server import main

if __name__ == "__main__":
    main()
