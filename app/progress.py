"""Low-noise comfort messages for long-running desktop stages."""
from __future__ import annotations

from contextlib import AbstractContextManager
from threading import Event, Thread
from time import monotonic
from typing import Callable, Iterable, Optional

LogCallback = Callable[[str, str], None]


def _format_elapsed(seconds: float) -> str:
    total = max(0, int(seconds))
    minutes, secs = divmod(total, 60)
    if minutes:
        return f"{minutes} 分 {secs} 秒"
    return f"{secs} 秒"


class ComfortTicker(AbstractContextManager["ComfortTicker"]):
    """Emit reassuring status messages only when a stage takes noticeably long.

    The ticker is intentionally quiet for fast stages.  Once ``initial_delay``
    elapses it cycles through the supplied messages at ``interval`` seconds and
    appends elapsed time, so users can tell the process is still alive without
    flooding the terminal.
    """

    def __init__(
        self,
        log: LogCallback,
        messages: Iterable[str],
        *,
        initial_delay: float = 12.0,
        interval: float = 18.0,
        level: str = "warning",
    ) -> None:
        self._log = log
        self._messages = tuple(str(message) for message in messages if str(message).strip())
        self._initial_delay = max(0.0, float(initial_delay))
        self._interval = max(0.1, float(interval))
        self._level = level
        self._stop = Event()
        self._thread: Optional[Thread] = None
        self._started_at = 0.0

    def __enter__(self) -> "ComfortTicker":
        if not self._messages:
            return self
        self._started_at = monotonic()
        self._thread = Thread(target=self._run, name="comfort-ticker", daemon=True)
        self._thread.start()
        return self

    def _run(self) -> None:
        if self._stop.wait(self._initial_delay):
            return
        index = 0
        while not self._stop.is_set():
            elapsed = _format_elapsed(monotonic() - self._started_at)
            try:
                self._log(f"{self._messages[index % len(self._messages)]}（已持续 {elapsed}）", self._level)
            except Exception:
                # Progress text must never interrupt the actual processing stage.
                pass
            index += 1
            if self._stop.wait(self._interval):
                return

    def close(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()
        return None
