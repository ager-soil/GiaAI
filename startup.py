"""Local startup greeting helpers for Gia."""
from pathlib import Path
from datetime import datetime


def greeting_for_local_time(now=None):
    """Choose a greeting from the computer's local clock."""
    current = now or datetime.now().astimezone()
    hour = current.hour
    if 5 <= hour < 12:
        return "Good morning, sir."
    if 12 <= hour < 17:
        return "Good afternoon, sir."
    if 17 <= hour < 21:
        return "Good evening, sir."
    return "Good night, sir."



def ensure_packaged_windows_startup_entry():
    """Launch the installed Gia executable automatically at Windows sign-in.

    Source checkouts are deliberately not registered: their folder may move.
    The packaged executable has a stable install location.
    """
    import os
    import sys

    if os.name != "nt" or not getattr(sys, "frozen", False):
        return False

    appdata = os.environ.get("APPDATA")
    if not appdata:
        return False

    startup_folder = (
        Path(appdata)
        / "Microsoft"
        / "Windows"
        / "Start Menu"
        / "Programs"
        / "Startup"
    )
    startup_folder.mkdir(parents=True, exist_ok=True)
    launcher = startup_folder / "Gia.cmd"
    executable = Path(sys.executable).resolve()
    command = f'@echo off\r\nstart "" "{executable}"\r\n'
    temporary = launcher.with_suffix(".tmp")
    temporary.write_text(command, encoding="utf-8")
    temporary.replace(launcher)
    return True


def remove_packaged_windows_startup_entry():
    """Remove Gia's automatic sign-in launcher (used by the uninstaller)."""
    import os

    appdata = os.environ.get("APPDATA")
    if os.name != "nt" or not appdata:
        return False
    launcher = (
        Path(appdata)
        / "Microsoft"
        / "Windows"
        / "Start Menu"
        / "Programs"
        / "Startup"
        / "Gia.cmd"
    )
    try:
        launcher.unlink()
        return True
    except FileNotFoundError:
        return False
