"""Desktop application composition root with an HTML startup window."""
from __future__ import annotations

import json
from threading import Event, Lock, Timer
import time
from typing import Any

from .bootstrap import configure_third_party_noise_filters
from .paths import AppPaths
from common.stdio import configure_safe_stdio
from common.windows_subprocess import configure_hidden_subprocesses


def _js_string(value: Any) -> str:
    return json.dumps(str(value), ensure_ascii=False)


def run_desktop(debug: bool = False) -> None:
    configure_safe_stdio()
    configure_hidden_subprocesses()
    configure_third_party_noise_filters()

    try:
        import webview
    except ImportError as exc:
        raise RuntimeError("桌面界面需要安装 pywebview。") from exc

    paths = AppPaths.discover()
    splash_path = paths.web_dir / "splash.html"
    if not splash_path.is_file():
        raise FileNotFoundError(f"启动页面不存在: {splash_path}")

    started_at = time.monotonic()
    state: dict[str, Any] = {"mathjax": None, "main": None, "error": None}
    cancel_event = Event()
    reveal_lock = Lock()
    revealed = False

    class StartupApi:
        """Minimal JS bridge containing methods only.

        Never attach a pywebview ``Window`` (or any native GUI object) as a
        public attribute.  pywebview inspects public API members recursively;
        exposing a Window makes the bridge walk into WinForms/WebView2 COM
        objects and can trigger recursion and non-UI-thread access errors.
        """

        __slots__ = ()

        def close_startup(self):
            cancel_event.set()
            # Let the JS bridge serialize the plain result before destroying
            # its own WebView.  No native Window object is exposed to JS.
            schedule(0.01, close_requested_window)
            return {"status": "closing"}

    startup_api = StartupApi()
    splash = webview.create_window(
        title="手写模拟实验室",
        url=str(splash_path),
        width=430,
        height=270,
        min_size=(430, 270),
        resizable=False,
        frameless=True,
        easy_drag=True,
        on_top=True,
        background_color="#f4f6f2",
        js_api=startup_api,
    )

    def schedule(delay: float, callback) -> None:
        timer = Timer(max(0.0, float(delay)), callback)
        timer.daemon = True
        timer.start()

    def close_requested_window() -> None:
        """Close windows after the JS bridge has returned a plain result."""
        if not is_cancelled():
            return
        main_window = state.get("main")
        if main_window is not None:
            try:
                main_window.destroy()
            except Exception:
                pass
        try:
            splash.destroy()
        except Exception:
            pass

    def on_splash_closed(*_args) -> None:
        # A normal splash-to-main transition destroys this window too.
        # Only treat an early close as a user cancellation.
        if not revealed:
            cancel_event.set()

    splash.events.closed += on_splash_closed

    def is_cancelled() -> bool:
        return cancel_event.is_set()

    def update_splash(message: str, detail: str = "", progress: int | None = None) -> None:
        if is_cancelled():
            return
        payload = _js_string(message)
        detail_payload = _js_string(detail)
        progress_value = "null" if progress is None else str(max(0, min(100, int(progress))))
        try:
            splash.evaluate_js(
                "window.SnapWriteSplash && "
                f"window.SnapWriteSplash.update({payload}, {detail_payload}, {progress_value});"
            )
        except Exception:
            # The first update can race the WebView loaded event. The HTML already
            # contains a useful default status, so this is safe to ignore.
            pass

    def reveal_main() -> None:
        nonlocal revealed
        if is_cancelled():
            try:
                if state.get("main") is not None:
                    state["main"].destroy()
            except Exception:
                pass
            return
        with reveal_lock:
            if revealed:
                return
            revealed = True
        try:
            update_splash("启动完成", "正在进入工作台…", 100)
            if state["main"] is not None:
                state["main"].show()
        finally:
            try:
                splash.destroy()
            except Exception:
                pass

    def fail_startup(exc: BaseException) -> None:
        if is_cancelled():
            return
        state["error"] = exc
        message = str(exc) or exc.__class__.__name__
        try:
            splash.evaluate_js(
                "window.SnapWriteSplash && "
                f"window.SnapWriteSplash.fail({_js_string('启动失败')}, {_js_string(message)});"
            )
        except Exception:
            pass

    def initialize_application() -> None:
        try:
            update_splash("正在准备工作目录", "检查模型、字体与输出路径", 18)
            paths.ensure_runtime_dirs()
            if is_cancelled():
                return

            update_splash("正在加载本地服务", "准备公式渲染引擎", 35)
            from .mathjax_service import MathJaxService

            mathjax = MathJaxService(paths.render_server)
            state["mathjax"] = mathjax
            mathjax.start()
            if is_cancelled():
                mathjax.stop()
                return

            update_splash("正在初始化后端", "装配识别、排版与渲染服务", 58)
            from .api import HandwriteApi

            api = HandwriteApi(paths=paths)
            if is_cancelled():
                return

            update_splash("正在构建主界面", "加载本地 HTML、主题与交互组件", 78)
            main_window = webview.create_window(
                title="手写模拟实验室",
                url=str(paths.web_dir / "index.html"),
                width=1150,
                height=720,
                min_size=(980, 640),
                frameless=True,
                easy_drag=False,
                hidden=True,
                background_color="#f4f6f2",
                js_api=api,
            )
            state["main"] = main_window
            api.bind(main_window)
            if is_cancelled():
                main_window.destroy()
                return

            def on_loaded(*_args) -> None:
                update_splash("界面资源加载完成", "正在进行最后检查", 94)
                minimum_visible_seconds = 0.85
                delay = max(0.0, minimum_visible_seconds - (time.monotonic() - started_at))
                schedule(delay, reveal_main)

            main_window.events.loaded += on_loaded
            # Fallback for WebView runtimes that miss a very fast local-file loaded event.
            schedule(8.0, reveal_main)
        except BaseException as exc:  # keep splash visible with a readable failure
            fail_startup(exc)

    try:
        webview.start(initialize_application, debug=debug)
    finally:
        mathjax = state.get("mathjax")
        if mathjax is not None:
            mathjax.stop()


def main() -> None:
    run_desktop(debug=False)
