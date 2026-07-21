"""Safe standard-stream configuration for GUI and frozen Windows builds.

PyInstaller ``console=False`` applications may expose no standard stream at all,
or a stream using the active Windows ANSI code page (often GBK/CP936).  Backend
``print`` calls must never be allowed to abort an OCR task merely because a log
message contains Unicode characters.
"""
from __future__ import annotations

import io
import locale
import os
import sys
from typing import Any, TextIO


class _EncodingSafeWriter:
    """Proxy that replaces characters unsupported by the wrapped stream."""

    def __init__(self, stream: TextIO):
        self._stream = stream

    @property
    def encoding(self) -> str:
        return getattr(self._stream, "encoding", None) or "utf-8"

    def write(self, value: Any) -> int:
        text = str(value)
        try:
            return self._stream.write(text)
        except UnicodeEncodeError:
            encoding = (
                getattr(self._stream, "encoding", None)
                or locale.getpreferredencoding(False)
                or "utf-8"
            )
            safe = text.encode(encoding, errors="replace").decode(
                encoding, errors="replace"
            )
            return self._stream.write(safe)

    def flush(self) -> None:
        try:
            self._stream.flush()
        except Exception:
            pass

    def isatty(self) -> bool:
        try:
            return bool(self._stream.isatty())
        except Exception:
            return False

    def fileno(self) -> int:
        return self._stream.fileno()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._stream, name)


def _configure_stream(stream: TextIO | None) -> TextIO:
    if stream is None:
        return open(os.devnull, "w", encoding="utf-8", errors="replace")

    reconfigure = getattr(stream, "reconfigure", None)
    if callable(reconfigure):
        try:
            reconfigure(encoding="utf-8", errors="replace")
            return stream
        except (AttributeError, OSError, TypeError, ValueError):
            pass

    buffer = getattr(stream, "buffer", None)
    if buffer is not None:
        try:
            return io.TextIOWrapper(
                buffer,
                encoding="utf-8",
                errors="replace",
                line_buffering=True,
            )
        except (AttributeError, OSError, TypeError, ValueError):
            pass

    return _EncodingSafeWriter(stream)


def configure_safe_stdio() -> None:
    """Make stdout/stderr harmless and Unicode-safe for the current process."""
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    os.environ.setdefault("PYTHONUTF8", "1")
    sys.stdout = _configure_stream(sys.stdout)
    sys.stderr = _configure_stream(sys.stderr)
