"""Windows child-process policy for desktop and frozen builds.

Some third-party libraries probe optional tools with commands such as ``where``.
In a PyInstaller ``console=False`` application those short-lived commands can
briefly create a black console window.  This module installs a conservative
``subprocess.Popen`` wrapper that hides child windows unless the caller
explicitly requests a new or detached console.
"""
from __future__ import annotations

import copy
import os
import subprocess
from typing import Any, MutableMapping

_PATCHED = False
_ORIGINAL_POPEN = subprocess.Popen

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
_CREATE_NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0x00000010)
_DETACHED_PROCESS = getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
_STARTF_USESHOWWINDOW = getattr(subprocess, "STARTF_USESHOWWINDOW", 0x00000001)
_SW_HIDE = 0


def prepare_hidden_popen_kwargs(kwargs: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    """Add Windows no-window flags unless a visible console was requested.

    The function is separated from the monkey patch so it can be regression
    tested without launching a process.
    """
    flags = int(kwargs.get("creationflags", 0) or 0)
    if flags & (_CREATE_NEW_CONSOLE | _DETACHED_PROCESS):
        return kwargs

    kwargs["creationflags"] = flags | _CREATE_NO_WINDOW

    startupinfo = kwargs.get("startupinfo")
    if startupinfo is None:
        startupinfo = subprocess.STARTUPINFO()
    else:
        startupinfo = copy.copy(startupinfo)
    startupinfo.dwFlags |= _STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = _SW_HIDE
    kwargs["startupinfo"] = startupinfo
    return kwargs


def _is_ccache_probe(popenargs: tuple[Any, ...], kwargs: MutableMapping[str, Any]) -> bool:
    command = kwargs.get("args")
    if command is None and popenargs:
        command = popenargs[0]
    if isinstance(command, (list, tuple)):
        text = " ".join(map(str, command))
    else:
        text = str(command or "")
    lowered = text.lower().replace("\\", "/")
    return "ccache" in lowered and any(token in lowered for token in ("where", "which", "command -v"))


def configure_hidden_subprocesses() -> bool:
    """Hide implicit Windows child consoles for the current Python process."""
    global _PATCHED
    if os.name != "nt" or _PATCHED:
        return False

    original = subprocess.Popen

    class HiddenPopen(original):  # type: ignore[misc, valid-type]
        _snapwrite_hidden_subprocess = True

        def __init__(self, *popenargs: Any, **kwargs: Any):
            prepare_hidden_popen_kwargs(kwargs)
            if _is_ccache_probe(popenargs, kwargs) and kwargs.get("stderr") is None:
                kwargs["stderr"] = subprocess.DEVNULL
            super().__init__(*popenargs, **kwargs)

    HiddenPopen.__name__ = original.__name__
    HiddenPopen.__qualname__ = original.__qualname__
    HiddenPopen.__module__ = original.__module__
    subprocess.Popen = HiddenPopen  # type: ignore[assignment]
    _PATCHED = True
    return True


def is_hidden_subprocess_policy_active() -> bool:
    return bool(getattr(subprocess.Popen, "_snapwrite_hidden_subprocess", False))
