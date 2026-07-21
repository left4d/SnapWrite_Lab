"""Thin pywebview API facade over testable application services."""
from __future__ import annotations

import json
from pathlib import Path
import traceback
from typing import Any, Dict, Iterable, Mapping, Optional

from common.fonts import discover_fonts
from handwriting.generator import HandwriteGenerator
from .params import FrontendParamMapper
from .paths import AppPaths
from .tasks import BackgroundTaskRunner
from .services.config_service import ConfigService
from .services.ocr_service import BatchOcrService
from .services.output_service import OutputService
from .services.render_service import RenderService


class HandwriteApi:
    def __init__(
        self,
        paths: Optional[AppPaths] = None,
        generator: Optional[HandwriteGenerator] = None,
    ):
        self.paths = paths or AppPaths.discover()
        self.paths.ensure_runtime_dirs()
        self._window = None
        self._mapper = FrontendParamMapper()
        self._generator = generator or HandwriteGenerator()
        self._outputs = OutputService(self.paths.outputs_dir)
        self._render = RenderService(self._generator, self.paths.outputs_dir)
        self._ocr = BatchOcrService(self.paths, self._generator)
        self._tasks = BackgroundTaskRunner()

    def bind(self, window) -> None:
        self._window = window

    # Window controls -----------------------------------------------------
    def minimize_window(self):
        if self._window:
            self._window.minimize()

    def maximize_window(self):
        if self._window:
            self._window.maximize()

    def restore_window(self):
        if self._window and hasattr(self._window, "restore"):
            self._window.restore()

    def close_window(self):
        if self._window:
            from threading import Timer

            Timer(0.15, self._window.destroy).start()

    # Dialog helpers ------------------------------------------------------
    @staticmethod
    def _first_dialog_path(result) -> Optional[str]:
        if isinstance(result, str):
            return result
        if isinstance(result, (list, tuple)) and result:
            return str(result[0])
        return None

    def select_ocr_folder(self):
        if not self._window:
            return {"status": "error", "message": "窗口实例不存在"}
        try:
            import webview

            result = self._window.create_file_dialog(webview.FileDialog.FOLDER)
            path = self._first_dialog_path(result)
            return {"status": "success", "path": path} if path else {"status": "canceled"}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def save_config(self, config_data):
        if not self._window:
            return {"status": "error", "message": "窗口实例不存在"}
        try:
            import webview

            result = self._window.create_file_dialog(
                webview.FileDialog.SAVE,
                file_types=("JSON Configuration (*.json)", "All files (*.*)"),
                save_filename="handwrite_config.json",
            )
            path = self._first_dialog_path(result)
            return ConfigService.save(path, config_data) if path else {"status": "canceled"}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def load_config(self):
        if not self._window:
            return {"status": "error", "message": "窗口实例不存在"}
        try:
            import webview

            result = self._window.create_file_dialog(
                webview.FileDialog.OPEN,
                file_types=("JSON Configuration (*.json)", "All files (*.*)"),
            )
            path = self._first_dialog_path(result)
            return ConfigService.load(path) if path else {"status": "canceled"}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    # Frontend logging ----------------------------------------------------
    def send_log(self, message: str, level: str = "info") -> None:
        if not self._window:
            return
        safe_level = level if level in {"info", "success", "warning", "error"} else "info"
        payload = json.dumps(str(message), ensure_ascii=False)
        try:
            self._window.evaluate_js(
                f'if(window.updateTerminal) window.updateTerminal({payload}, "{safe_level}");'
            )
        except Exception as exc:
            print(f"日志推送到前端失败: {exc}")

    def _refresh_preview(self) -> None:
        if self._window:
            try:
                self._window.evaluate_js(
                    "if(window.refreshPreviewManager) window.refreshPreviewManager();"
                )
            except Exception as exc:
                print(f"预览刷新失败: {exc}")

    # Read-only data ------------------------------------------------------
    def get_init_data(self):
        try:
            fonts = [{"name": item.name, "path": item.path} for item in discover_fonts()]
            return {"status": "success", "fonts": fonts}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def get_output_folders(self):
        try:
            return self._outputs.folders()
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def get_folder_pages(self, folder_name):
        try:
            return self._outputs.pages(str(folder_name))
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def get_image_base64(self, folder_name, page_name):
        try:
            return self._outputs.image_base64(str(folder_name), str(page_name))
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def open_output_image(self, folder_name, page_name):
        try:
            return self._outputs.open_image(str(folder_name), str(page_name))
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    # Use cases -----------------------------------------------------------
    def generate_single_text(self, params, text):
        try:
            mapped = self._mapper.map(params)
            result = self._render.generate(mapped, str(text or ""), self.send_log)
            if result.get("status") == "success":
                self._refresh_preview()
            return result
        except Exception as exc:
            self.send_log(f"生成失败: {exc}", "error")
            return {"status": "error", "message": str(exc)}

    def execute_batch_ocr(self, params):
        mapped = self._mapper.map(params)
        mapped["image_folder"] = str((params or {}).get("image_folder") or "")
        mapped["ocr_model_type"] = str((params or {}).get("ocr_model_type") or "PP-OCRv5_mobile")

        def worker() -> None:
            try:
                self._ocr.run(mapped, self.send_log)
                self._refresh_preview()
            except Exception as exc:
                self.send_log(f"任务发生严重错误: {exc}", "error")
                self.send_log(traceback.format_exc(), "error")

        if not self._tasks.start(worker, name="ocr-pipeline"):
            return {"status": "busy", "message": "已有批量任务正在运行"}
        return {"status": "started"}
