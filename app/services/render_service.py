"""Single-text handwriting generation use case."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, Mapping

from app.progress import ComfortTicker
from handwriting.generator import HandwriteGenerator


class RenderService:
    def __init__(self, generator: HandwriteGenerator, outputs_dir: Path):
        self.generator = generator
        self.preview_dir = outputs_dir / "temp_preview"

    def generate(
        self,
        params: Mapping[str, Any],
        text: str,
        log: Callable[[str, str], None],
    ) -> Dict[str, Any]:
        if not str(text or "").strip():
            return {"status": "error", "message": "请输入需要生成的文本"}
        log("====================================", "info")
        log("启动单次手写生成任务...", "info")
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
                "正在生成字形、墨迹与版面效果，内容较长时会多等一会儿。",
                "手写图片仍在渲染，复杂公式或高倍率输出会更慢。",
                "程序正在继续生成页面，请放心等待。",
            ),
            initial_delay=8,
            interval=16,
        ):
            self.generator.modify_template_params(**dict(params))
            images = self.generator.generate_image(str(text), str(self.preview_dir))
        log(f"任务结束，共生成 {len(images)} 页图片。", "success")
        return {"status": "success", "images": list(images.values())}
