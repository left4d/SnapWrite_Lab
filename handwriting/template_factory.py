"""Handright template construction and handwriting default resolution."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from config.defaults import get_default_template_params
from common.tools import BasicTools


def resolve_default_font() -> str:
    """Return the first available bundled font, or an empty string."""
    try:
        _, paths = BasicTools.get_ttf_file_path()
    except (FileNotFoundError, OSError):
        return ""
    return paths[0] if paths else ""


def build_template_params(overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    params = get_default_template_params()
    if not params.get("default_font"):
        params["default_font"] = resolve_default_font()
    if overrides:
        params.update(overrides)
    return params


def final_pixels(value: Any, default: float = 0.0, minimum: int = 0) -> int:
    """Convert GUI units to final image pixels (one UI unit = ten pixels)."""
    try:
        result = float(value) * 10.0
    except (TypeError, ValueError):
        result = float(default) * 10.0
    return max(minimum, int(round(result)))


def create_handright_template(params: Dict[str, Any]):
    """Build a handright.Template lazily so importing handwriting stays cheap."""
    try:
        from handright import Template
        from PIL import Image, ImageFont
    except ImportError as exc:
        raise RuntimeError("基础手写模式需要安装 handright 与 Pillow。") from exc

    font_path = str(params.get("default_font") or "")
    if not font_path or not Path(font_path).is_file():
        raise FileNotFoundError(
            "未找到可用字体。请将 .ttf 文件放入 ttf_library，或通过前端选择字体。"
        )

    rate = max(0.0001, float(params.get("rate", 1.0)))
    return Template(
        background=Image.new(
            mode="RGBA",
            size=(
                int(float(params.get("default_paper_x", 1600)) * rate),
                int(float(params.get("default_paper_y", 350)) * rate),
            ),
            color=params.get("default_background", (0, 0, 0, 0)),
        ),
        font=ImageFont.truetype(
            font_path,
            size=final_pixels(params.get("default_font_size", 14), 14, 1),
        ),
        line_spacing=final_pixels(params.get("default_line_spacing", 20), 20, 1),
        fill=params.get("default_fill", (0, 0, 0, 255)),
        left_margin=final_pixels(params.get("default_left_margin", 4), 4, 0),
        top_margin=final_pixels(params.get("default_top_margin", 4), 4, 0),
        right_margin=final_pixels(params.get("default_right_margin", 4), 4, 0),
        bottom_margin=final_pixels(params.get("default_bottom_margin", 4), 4, 0),
        word_spacing=final_pixels(params.get("default_word_spacing", 1.2), 1.2, -10_000),
        line_spacing_sigma=final_pixels(params.get("default_line_spacing_sigma", 1.1), 1.1, 0),
        font_size_sigma=final_pixels(params.get("default_font_size_sigma", 0.1), 0.1, 0),
        word_spacing_sigma=final_pixels(params.get("default_word_spacing_sigma", 1.2), 1.2, 0),
        start_chars=params.get("default_start_chars", "“（[<"),
        end_chars=params.get("default_end_chars", "，。; ；"),
        perturb_x_sigma=float(params.get("default_perturb_x_sigma", 1.1)),
        perturb_y_sigma=float(params.get("default_perturb_y_sigma", 1.1)),
        perturb_theta_sigma=float(params.get("default_perturb_theta_sigma", 0.03)),
    )
