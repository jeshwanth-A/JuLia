from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]


def pick_default_prompt() -> Path:
    candidates = [
        SCRIPT_DIR / "prod1.md",
        REPO_ROOT / "production-hardening-pass.md",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate

    markdown_files = sorted(SCRIPT_DIR.glob("*.md"))
    if markdown_files:
        return markdown_files[0]

    raise FileNotFoundError("No markdown prompt files found.")


def resolve_prompt_path(value: str | None) -> Path:
    if not value:
        return pick_default_prompt()

    raw = Path(value)
    candidates = []

    if raw.is_absolute():
        candidates.append(raw)
    else:
        candidates.extend(
            [
                Path.cwd() / raw,
                SCRIPT_DIR / raw,
                REPO_ROOT / raw,
            ]
        )

    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()

    raise FileNotFoundError(f"Prompt file not found: {value}")


def find_opencode() -> str:
    for name in ("opencode", "opencode.cmd", "opencode.exe"):
        match = shutil.which(name)
        if match:
            return match
    raise FileNotFoundError(
        "Could not find 'opencode' on PATH. Install it or open the shell where it is available."
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run opencode with a markdown prompt file from this repo."
    )
    parser.add_argument(
        "prompt",
        nargs="?",
        help="Prompt file path. Defaults to prod1.md if present.",
    )
    parser.add_argument(
        "--model",
        default="github-copilot/gpt-5.4",
        help="Model to pass to opencode.",
    )
    parser.add_argument(
        "--variant",
        default="xhigh",
        help="Variant to pass to opencode.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    try:
        prompt_path = resolve_prompt_path(args.prompt)
        prompt_text = prompt_path.read_text(encoding="utf-8").strip()
        opencode = find_opencode()
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if not prompt_text:
        print(f"Error: prompt file is empty: {prompt_path}", file=sys.stderr)
        return 1

    cmd = [
        opencode,
        "run",
        "-m",
        args.model,
        "--variant",
        args.variant,
        "--dir",
        str(REPO_ROOT),
        prompt_text,
    ]

    print(f"Repo:   {REPO_ROOT}")
    print(f"Prompt: {prompt_path}")
    print(f"Model:  {args.model}")
    print(f"Variant:{args.variant}")

    completed = subprocess.run(cmd)
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
