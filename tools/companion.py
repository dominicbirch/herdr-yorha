import hashlib
import json
import os
from pathlib import Path
import stat


def registration(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
        raise ValueError("Choose a regular local launcher.")
    path = path.resolve(strict=True)
    for item in (path, path.parent):
        info = item.stat()
        if info.st_uid != os.getuid() or info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            raise ValueError("Only the owner may change the launcher or its directory.")
    if not os.access(path, os.X_OK):
        raise ValueError("The launcher must be executable.")
    return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def configure(profile, duel, launcher=None, remove=False):
    settings = {"duel": duel}
    if launcher:
        if not duel or remove:
            raise ValueError("Choose a work profile and a single companion setting.")
        settings["companion"] = registration(launcher.expanduser())
    elif duel and not remove and profile.exists():
        previous = json.loads(profile.read_text())
        if not isinstance(previous, dict):
            raise ValueError("Invalid profile. Review the saved settings before updating.")
        if previous.get("duel") is True and "companion" in previous:
            settings["companion"] = previous["companion"]
    return settings


def executable(profile):
    try:
        settings = json.loads(profile.read_text())
        if not isinstance(settings, dict) or settings.get("duel") is not True:
            return None
        expected = settings["companion"]
        path = Path(expected["path"])
        if path.is_absolute() and registration(path) == expected:
            return path
    except (KeyError, OSError, TypeError, ValueError):
        return None


def launch(profile, pet, reasoning="auto"):
    path = executable(profile)
    if not path:
        raise ValueError("No verified local 2B launcher. Check the work profile installation.")
    keys = ("HOME", "LANG", "TERM", "COLORTERM", "DISPLAY", "WAYLAND_DISPLAY",
            "XDG_RUNTIME_DIR", "XDG_SESSION_TYPE", "XAUTHORITY", "DBUS_SESSION_BUS_ADDRESS")
    env = {key: os.environ[key] for key in keys if key in os.environ}
    env["PATH"] = "/usr/local/bin:/usr/bin:/bin"
    env["LOCAL_REASONING"] = reasoning
    os.execve(path, [str(path), "chat", *(["--pet"] if pet else [])], env)
