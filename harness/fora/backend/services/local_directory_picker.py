"""Open a native directory picker for the local Dev web experience."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Sequence


PICKER_TITLE = "Attach project directory"


def _run_picker_command(command: Sequence[str]) -> tuple[bool, str | None]:
    """Run an installed native picker.

    The first tuple item distinguishes a missing/failed picker from a normal
    user cancellation. That lets callers fall through to another local
    picker implementation without reopening a dialog after cancellation.
    """

    if not shutil.which(command[0]):
        return False, None

    try:
        result = subprocess.run(
            list(command),
            check=False,
            capture_output=True,
            text=True,
            timeout=300,
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        return False, None

    if result.returncode != 0:
        if result.returncode in (1, 255) and not str(result.stderr or "").strip():
            return True, None
        return False, None

    selected = str(result.stdout or "").rstrip("\r\n")
    return True, selected or None


def _normalize_selected_directory(selected: str | None) -> str | None:
    if not selected:
        return None
    path = Path(selected).expanduser().resolve()
    if not path.is_dir():
        raise ValueError("The selected project directory does not exist.")
    return str(path)


def _pick_with_tkinter() -> str | None:
    try:
        import tkinter as tk
        from tkinter import filedialog
    except (ImportError, ModuleNotFoundError) as exc:
        raise RuntimeError("No local directory picker is available.") from exc

    try:
        root = tk.Tk()
        try:
            root.withdraw()
            root.attributes("-topmost", True)
            root.update()
            return filedialog.askdirectory(
                parent=root,
                title=PICKER_TITLE,
                mustexist=True,
            ) or None
        finally:
            root.destroy()
    except tk.TclError as exc:
        raise RuntimeError(
            "Unable to open a local directory picker. Check that Fora is running "
            "in a graphical desktop session."
        ) from exc


def pick_local_directory() -> str | None:
    """Return an absolute directory selected on the local Dev host.

    This is intentionally a local-only helper. It is called by the Dev API,
    so the browser never receives or needs to expose a filesystem path itself.
    """

    commands: list[list[str]] = []
    if sys.platform == "darwin":
        commands.append(
            [
                "osascript",
                "-e",
                'POSIX path of (choose folder with prompt "Attach project directory")',
            ]
        )
    elif os.name == "nt":
        commands.append(
            [
                "powershell.exe",
                "-NoProfile",
                "-STA",
                "-Command",
                (
                    "Add-Type -AssemblyName System.Windows.Forms; "
                    "$dialog = New-Object System.Windows.Forms.FolderBrowserDialog; "
                    f"$dialog.Description = '{PICKER_TITLE}'; "
                    "if ($dialog.ShowDialog() -eq "
                    "[System.Windows.Forms.DialogResult]::OK) { $dialog.SelectedPath }"
                ),
            ]
        )
    else:
        commands.extend(
            [
                ["zenity", "--file-selection", "--directory", f"--title={PICKER_TITLE}"],
                ["kdialog", "--getexistingdirectory", "--title", PICKER_TITLE],
                ["yad", "--file", "--directory", f"--title={PICKER_TITLE}"],
            ]
        )

    for command in commands:
        installed, selected = _run_picker_command(command)
        if installed:
            return _normalize_selected_directory(selected)

    return _normalize_selected_directory(_pick_with_tkinter())
