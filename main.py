"""Minimal compatibility entry point for the SnapWrite desktop application.

Heavy OCR and rendering modules are deliberately imported only after the HTML
startup window is visible. This keeps packaged startup responsive.
"""
from __future__ import annotations

__all__ = ["HandwriteApi", "run_desktop", "main"]


def run_desktop(debug: bool = False) -> None:
    from app.launcher import run_desktop as _run_desktop

    _run_desktop(debug=debug)


def main() -> None:
    run_desktop(debug=False)


def __getattr__(name: str):
    if name == "HandwriteApi":
        from app.api import HandwriteApi

        return HandwriteApi
    raise AttributeError(name)


if __name__ == "__main__":
    main()
