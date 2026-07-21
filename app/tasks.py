"""Small single-job background executor for the desktop API."""
from __future__ import annotations

from threading import Lock, Thread
from typing import Callable, Optional


class BackgroundTaskRunner:
    def __init__(self):
        self._lock = Lock()
        self._thread: Optional[Thread] = None

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def start(self, target: Callable[[], None], *, name: str = "background-task") -> bool:
        with self._lock:
            if self.running:
                return False

            def guarded() -> None:
                try:
                    target()
                finally:
                    with self._lock:
                        self._thread = None

            self._thread = Thread(target=guarded, name=name, daemon=True)
            self._thread.start()
            return True
