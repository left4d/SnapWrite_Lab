"""Batch OCR -> formula/layout merge -> handwriting orchestration."""
from __future__ import annotations

from pathlib import Path
import shutil
from typing import Any, Callable, Mapping

from app.paths import AppPaths
from app.progress import ComfortTicker
from handwriting.generator import HandwriteGenerator
from .image_workspace import organize_source_folder, prepare_image_workspace

LogCallback = Callable[[str, str], None]


class BatchOcrService:
    def __init__(self, paths: AppPaths, generator: HandwriteGenerator):
        self.paths = paths
        self.generator = generator

    @staticmethod
    def _reset_directory(path: Path) -> None:
        if path.exists():
            shutil.rmtree(path)
        path.mkdir(parents=True, exist_ok=True)

    def run(self, params: Mapping[str, Any], log: LogCallback) -> None:
        source_folder = str(params.get("image_folder") or "").strip()
        if not source_folder:
            raise ValueError("未提供图片目录")

        params = dict(params)
        ai = None
        if "ai_ocr" in params:
            from .ai_ocr import VisionClient
            ai = VisionClient(params.pop("ai_ocr"))

        self.paths.ensure_runtime_dirs()
        log("====================================", "info")
        log("启动批量 OCR 与手写生成管线...", "success")
        log(f"源图片目录: {source_folder}", "info")

        cleanup_enabled = bool(params.get("cleanup_source_images", False))
        if cleanup_enabled:
            log("已启用『批处理前整理源图片』。该操作会修改源目录，并将旧文件备份到 del。", "warning")
            with ComfortTicker(
                log,
                (
                    "正在整理源图片，文件较多时磁盘读写会持续一会儿，请放心等待。",
                    "仍在转换和归档图片，程序没有卡住。",
                ),
                initial_delay=8,
                interval=15,
            ):
                result = organize_source_folder(source_folder)
            if result.performed:
                log(
                    f"源图片整理完成：生成 {result.normalized_count} 张数字 PNG，"
                    f"归档 {result.archived_count} 个旧文件。",
                    "success",
                )
                log(f"源文件备份位置: {result.backup_dir}", "info")
            else:
                log(result.reason, "warning")
        else:
            log("源目录整理已关闭：本次不会修改原始图片文件。", "info")

        log("正在复制并规范化图片到独立工作区...", "info")
        with ComfortTicker(
            log,
            (
                "正在准备图片工作区，图片较多或文件较大时会稍慢。",
                "仍在读取和转换图片，请保持窗口开启。",
            ),
            initial_delay=10,
            interval=18,
        ):
            images = prepare_image_workspace(source_folder, self.paths.workspace_dir)
        log(f"工作区准备完成，共 {len(images)} 张图片。", "success")

        self._reset_directory(self.paths.ocr_dir)
        self.paths.outputs_dir.mkdir(parents=True, exist_ok=True)

        if ai:
            log("开始 AI 识别，跳过本地 OCR、公式和版面模型。", "info")
            for index, image in enumerate(images, 1):
                log(f"AI 正在识别 {image.name}（{index}/{len(images)}）", "info")
                try:
                    ai.recognize(image, self.paths.ocr_dir / f"{image.stem}_sum.json")
                except ValueError as exc:
                    raise ValueError(f"{image.name} 识别失败：{exc}") from None
        else:
            self._run_local(params, log)
        self._render(params, log)

    def _run_local(self, params: Mapping[str, Any], log: LogCallback) -> None:
        # Importing paddlex is expensive.  Keep it out of desktop startup and
        # apply dependency guards only when the user actually starts OCR.
        from app.bootstrap import patch_paddlex_dependency_guards

        patch_paddlex_dependency_guards()
        from ocr.paddleEnter import batch_ocr
        from ocr.FormulaRec import batch_layout
        from ocr.merge_json import process_directory
        from ocr.model_manager import model_manager, sync_ocr_runtime_params

        sync_ocr_runtime_params(dict(params))
        log(
            "识别参数："
            f"增强方式={params.get('ocr_enhance_mode', 'unsharp')}，"
            f"最低文字置信度={float(params.get('ocr_text_min_score', 0.0)):.2f}，"
            f"数学信号阈值={int(params.get('ocr_formula_threshold', 5))}，"
            f"OCR 公式补召回={'开' if params.get('formula_rec_use_ocr_candidates', True) else '关'}，"
            f"无效公式重试={'开' if params.get('formula_rec_retry_on_invalid', False) else '关'}",
            "info",
        )
        log("正在预热排版、公式与 OCR 模型...", "warning")
        with ComfortTicker(
            log,
            (
                "模型正在初始化，首次加载或切换模型会慢一些；程序仍在运行。",
                "正在把模型加载到内存或显存中，请耐心等待。",
                "模型预热仍在继续，期间终端没有其他输出属于正常现象。",
            ),
            initial_delay=10,
            interval=18,
        ):
            model_manager.get_layout_model()
            model_manager.get_pure_formula_model()
            model_manager.get_pipeline_model()
        log("模型加载完成。", "success")

        model_type = str(params.get("ocr_model_type", "PP-OCRv5_mobile"))
        mapped_type = "server" if "server" in model_type.lower() else "mobile"
        log("开始逐页文字 OCR 识别...", "info")
        with ComfortTicker(
            log,
            (
                "正在逐页识别文字，图片较多时需要一些时间。",
                "OCR 仍在运行，复杂页面会比纯文本页面更慢。",
                "程序正在持续处理图片，请放心等待。",
            ),
            initial_delay=12,
            interval=20,
        ):
            batch_ocr(
                input_dir=str(self.paths.workspace_dir),
                output_dir=str(self.paths.ocr_dir),
                pattern=r"^\d+\.png$",
                recursive=False,
                merge_breaks=bool(params.get("merge_breaks", True)),
                enhance=bool(params.get("enhance", False)),
                enhance_mode=str(params.get("ocr_enhance_mode", "unsharp") or "unsharp"),
                model_type=mapped_type,
            )
        log("文字 OCR 完成，开始公式与版面分析。", "success")

        with ComfortTicker(
            log,
            (
                "正在分析公式和版面，这通常是整个流程最耗时的阶段。",
                "显卡与 CPU 正在持续计算，进度暂时停留属于正常现象。",
                "仍在识别复杂公式和页面结构，请放心等待。",
            ),
            initial_delay=10,
            interval=18,
        ):
            batch_layout(
                input_dir=str(self.paths.workspace_dir),
                output_dir=str(self.paths.ocr_dir),
                pattern=r"^\d+\.png$",
                recursive=False,
            )

        log("正在融合 OCR 与版面数据...", "info")
        with ComfortTicker(
            log,
            (
                "正在合并文字、公式和阅读顺序，数据量较大时需要一些时间。",
                "融合阶段仍在进行，程序没有停止响应。",
            ),
            initial_delay=10,
            interval=18,
        ):
            process_directory(
                str(self.paths.ocr_dir),
                log=lambda message: log(message, "success"),
            )

    def _render(self, params: Mapping[str, Any], log: LogCallback) -> None:
        log("识别完成，开始生成手写图片...", "info")
        log(
            f"视觉参数：全局斜体={float(params.get('default_global_slant_sigma', 0.0)):.3f}，"
            f"基线波浪={float(params.get('default_baseline_wave_amp_sigma', 0.0)):.2f}，"
            f"单字旋转={float(params.get('default_glyph_rot_range', 1.8)):.1f}°，"
            f"网格变形={float(params.get('default_mesh_warp_strength', 1.0)):.2f}",
            "info",
        )
        with ComfortTicker(
            log,
            (
                "正在把识别结果转换为手写图片，复杂公式会增加处理时间。",
                "手写渲染仍在继续，图片数量较多时请耐心等待。",
                "正在生成字形、墨迹和版面效果，程序仍在正常工作。",
            ),
            initial_delay=10,
            interval=18,
        ):
            self.generator.generate_from_folder(
                str(self.paths.ocr_dir),
                dict(params),
                lambda message: log(message, "info"),
                output_root=str(self.paths.outputs_dir),
            )
        log("全部批量任务执行完毕。", "success")
