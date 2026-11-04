from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from harness.fora.backend.services import local_directory_picker


def test_pick_local_directory_uses_zenity_when_available(
    monkeypatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(
        local_directory_picker.shutil,
        "which",
        lambda name: "/usr/bin/zenity" if name == "zenity" else None,
    )
    monkeypatch.setattr(
        local_directory_picker.subprocess,
        "run",
        lambda *_args, **_kwargs: SimpleNamespace(
            returncode=0,
            stdout=f"{tmp_path}\n",
        ),
    )

    assert local_directory_picker.pick_local_directory() == str(tmp_path.resolve())


def test_pick_local_directory_returns_none_when_user_cancels(monkeypatch) -> None:
    monkeypatch.setattr(
        local_directory_picker.shutil,
        "which",
        lambda name: "/usr/bin/zenity" if name == "zenity" else None,
    )
    monkeypatch.setattr(
        local_directory_picker.subprocess,
        "run",
        # A real CompletedProcess (capture_output=True) always has stderr; an
        # empty one with exit 1 is zenity's "user cancelled".
        lambda *_args, **_kwargs: SimpleNamespace(returncode=1, stdout="", stderr=""),
    )
    tkinter_called = False

    def fail_if_tkinter_is_called() -> None:
        nonlocal tkinter_called
        tkinter_called = True
        return None

    monkeypatch.setattr(local_directory_picker, "_pick_with_tkinter", fail_if_tkinter_is_called)

    assert local_directory_picker.pick_local_directory() is None
    assert not tkinter_called
