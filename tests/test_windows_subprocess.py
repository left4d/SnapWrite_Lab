from __future__ import annotations

import subprocess
from unittest.mock import patch

from common.windows_subprocess import prepare_hidden_popen_kwargs


class FakeStartupInfo:
    def __init__(self):
        self.dwFlags = 0
        self.wShowWindow = 99


def test_hidden_flags_are_added_for_normal_child_process():
    kwargs = {}
    with patch.object(subprocess, "STARTUPINFO", FakeStartupInfo, create=True):
        prepare_hidden_popen_kwargs(kwargs)
    assert kwargs["creationflags"] & 0x08000000
    assert kwargs["startupinfo"].dwFlags & 0x00000001
    assert kwargs["startupinfo"].wShowWindow == 0


def test_explicit_new_console_is_preserved():
    kwargs = {"creationflags": 0x00000010}
    with patch.object(subprocess, "STARTUPINFO", FakeStartupInfo, create=True):
        prepare_hidden_popen_kwargs(kwargs)
    assert kwargs == {"creationflags": 0x00000010}
