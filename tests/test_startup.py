from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch

from app.paths import AppPaths


class _Event:
    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self

    def fire(self):
        for handler in list(self.handlers):
            handler()


class _Window:
    def __init__(self, kwargs):
        self.kwargs = kwargs
        self.events = types.SimpleNamespace(loaded=_Event(), closed=_Event())
        self.shown = not kwargs.get("hidden", False)
        self.destroyed = False
        self.scripts = []

    def evaluate_js(self, script):
        self.scripts.append(script)

    def show(self):
        self.shown = True

    def destroy(self):
        if not self.destroyed:
            self.destroyed = True
            self.events.closed.fire()


class StartupCompositionTests(unittest.TestCase):
    def test_splash_is_created_before_main_window_and_then_replaced(self):
        from app import launcher
        from app.mathjax_service import MathJaxService

        windows = []

        def create_window(**kwargs):
            window = _Window(kwargs)
            windows.append(window)
            return window

        def start(callback, debug=False):
            callback()
            self.assertEqual(len(windows), 2)
            windows[1].events.loaded.fire()
            time.sleep(0.05)

        fake_webview = types.SimpleNamespace(create_window=create_window, start=start)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            web = root / "web"
            web.mkdir()
            (web / "splash.html").write_text("splash", encoding="utf-8")
            (web / "index.html").write_text("main", encoding="utf-8")
            paths = AppPaths(
                root=root,
                web_dir=web,
                render_server=root / "render_server.js",
                outputs_dir=root / "outputs",
                ocr_dir=root / "ocr_temp",
                workspace_dir=root / ".runtime" / "ocr_input",
            )
            (root / "render_server.js").write_text("", encoding="utf-8")

            with patch.dict(sys.modules, {"webview": fake_webview}), \
                 patch.object(launcher.AppPaths, "discover", return_value=paths), \
                 patch.object(MathJaxService, "start", return_value=True), \
                 patch.object(MathJaxService, "stop", return_value=None), \
                 patch.object(launcher.time, "monotonic", side_effect=[0.0, 2.0]):
                launcher.run_desktop(debug=False)

        self.assertIn("splash.html", windows[0].kwargs["url"])
        self.assertTrue(windows[0].destroyed)
        self.assertIn("index.html", windows[1].kwargs["url"])
        self.assertTrue(windows[1].shown)
        self.assertTrue(windows[1].kwargs["hidden"])

    def test_closing_splash_cancels_main_window_creation(self):
        from app import launcher

        windows = []

        def create_window(**kwargs):
            window = _Window(kwargs)
            windows.append(window)
            return window

        def start(callback, debug=False):
            startup_api = windows[0].kwargs["js_api"]
            startup_api.close_startup()
            time.sleep(0.03)
            callback()

        fake_webview = types.SimpleNamespace(create_window=create_window, start=start)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            web = root / "web"
            web.mkdir()
            (web / "splash.html").write_text("splash", encoding="utf-8")
            (web / "index.html").write_text("main", encoding="utf-8")
            paths = AppPaths(
                root=root,
                web_dir=web,
                render_server=root / "render_server.js",
                outputs_dir=root / "outputs",
                ocr_dir=root / "ocr_temp",
                workspace_dir=root / ".runtime" / "ocr_input",
            )
            (root / "render_server.js").write_text("", encoding="utf-8")

            with patch.dict(sys.modules, {"webview": fake_webview}), \
                 patch.object(launcher.AppPaths, "discover", return_value=paths):
                launcher.run_desktop(debug=False)

        self.assertEqual(len(windows), 1)
        self.assertTrue(windows[0].destroyed)

    def test_startup_js_api_exposes_no_window_or_native_objects(self):
        from app import launcher

        windows = []

        def create_window(**kwargs):
            window = _Window(kwargs)
            windows.append(window)
            return window

        def start(callback, debug=False):
            api = windows[0].kwargs["js_api"]
            public_data = [
                name for name in dir(api)
                if not name.startswith("_") and not callable(getattr(api, name))
            ]
            self.assertEqual(public_data, [])
            api.close_startup()
            time.sleep(0.03)

        fake_webview = types.SimpleNamespace(create_window=create_window, start=start)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            web = root / "web"
            web.mkdir()
            (web / "splash.html").write_text("splash", encoding="utf-8")
            paths = AppPaths(
                root=root, web_dir=web, render_server=root / "render_server.js",
                outputs_dir=root / "outputs", ocr_dir=root / "ocr_temp",
                workspace_dir=root / ".runtime" / "ocr_input",
            )
            (root / "render_server.js").write_text("", encoding="utf-8")
            with patch.dict(sys.modules, {"webview": fake_webview}), \
                 patch.object(launcher.AppPaths, "discover", return_value=paths):
                launcher.run_desktop(debug=False)

        self.assertTrue(windows[0].destroyed)


if __name__ == "__main__":
    unittest.main()
