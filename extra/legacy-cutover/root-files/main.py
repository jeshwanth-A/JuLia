#!/usr/bin/env python3
"""JuLia package entry point."""

from __future__ import annotations

import os

import uvicorn

def main() -> None:
    host = str(os.getenv("JULIA_HOST", "0.0.0.0")).strip() or "0.0.0.0"
    port = int(str(os.getenv("JULIA_PORT", "8000")).strip() or 8000)
    uvicorn.run("dev.backend.main:app", host=host, port=port)


if __name__ == "__main__":
    main()

