"""Validation and conversion of untyped values received from JavaScript."""
from __future__ import annotations

from typing import Any, Dict, Mapping, Tuple


def as_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "y", "on"}:
            return True
        if normalized in {"0", "false", "no", "n", "off"}:
            return False
    return default


def as_int(value: Any, default: int, *, minimum: int | None = None) -> int:
    try:
        result = int(float(value))
    except (TypeError, ValueError):
        result = default
    return max(minimum, result) if minimum is not None else result


def as_float(value: Any, default: float, *, minimum: float | None = None) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        result = default
    return max(minimum, result) if minimum is not None else result


def hex_to_rgba(value: Any, alpha: int = 255) -> Tuple[int, int, int, int]:
    text = str(value or "").strip().lower()
    if text == "transparent":
        return (0, 0, 0, 0)
    if text.startswith("#"):
        text = text[1:]
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) != 6:
        return (0, 0, 0, alpha)
    try:
        return tuple(int(text[index : index + 2], 16) for index in (0, 2, 4)) + (alpha,)
    except ValueError:
        return (0, 0, 0, alpha)


class FrontendParamMapper:
    """Map browser field names to handwriting/OCR engine settings."""

    def map(self, params: Mapping[str, Any] | None) -> Dict[str, Any]:
        source = dict(params or {})
        mapped = dict(source)

        mapped.update(
            {
                "rate": as_float(source.get("rate"), 4.0, minimum=0.1),
                "default_paper_x": as_int(source.get("paper_width"), 1600, minimum=1),
                "default_paper_y": as_int(source.get("paper_height"), 350, minimum=1),
                "default_font_size": as_float(source.get("font_size"), 14.0, minimum=0.1),
                "default_line_spacing": as_float(source.get("line_spacing"), 20.0, minimum=0.1),
                "default_word_spacing": as_float(source.get("word_spacing"), 1.2),
                "default_top_margin": as_float(source.get("margin_top"), 4.0, minimum=0.0),
                "default_bottom_margin": as_float(source.get("margin_bottom"), 4.0, minimum=0.0),
                "default_left_margin": as_float(source.get("margin_left"), 4.0, minimum=0.0),
                "default_right_margin": as_float(source.get("margin_right"), 4.0, minimum=0.0),
                "default_fill": hex_to_rgba(source.get("ink_color", "#000000")),
                "default_background": hex_to_rgba(source.get("bg_color", "#ffffff")),
                "default_line_spacing_sigma": as_float(source.get("line_spacing_sigma"), 1.1, minimum=0.0),
                "default_font_size_sigma": as_float(source.get("font_size_sigma"), 0.1, minimum=0.0),
                "default_word_spacing_sigma": as_float(source.get("word_spacing_sigma"), 1.2, minimum=0.0),
                "default_perturb_x_sigma": as_float(source.get("perturb_x_sigma"), 1.1, minimum=0.0),
                "default_perturb_y_sigma": as_float(source.get("perturb_y_sigma"), 1.1, minimum=0.0),
                "default_perturb_theta_sigma": as_float(source.get("perturb_theta_sigma"), 0.03, minimum=0.0),
                "default_global_slant_sigma": as_float(source.get("global_slant_sigma"), 0.06, minimum=0.0),
                "default_baseline_wave_amp_sigma": as_float(source.get("baseline_wave_amp_sigma"), 0.55, minimum=0.0),
                "default_mesh_warp_enabled": as_bool(source.get("mesh_warp_enabled"), True),
                "default_mesh_warp_strength": min(2.5, as_float(source.get("mesh_warp_strength"), 1.0, minimum=0.0)),
                "default_glyph_rot_range": min(8.0, as_float(source.get("glyph_rotation_range"), 1.8, minimum=0.0)),
                "default_glyph_variants": min(8, as_int(source.get("glyph_variants"), 4, minimum=1)),
                "default_line_supersample_factor": min(8, as_int(source.get("formula_supersample_factor"), 4, minimum=1)),
                "ocr_recover_formulas": as_bool(source.get("ocr_recover_formulas"), True),
                "ocr_mark_code_context": as_bool(source.get("ocr_mark_code_context"), True),
                "ocr_enhance_mode": str(source.get("ocr_enhance_mode") or "unsharp"),
                "ocr_text_min_score": min(1.0, as_float(source.get("ocr_text_min_score"), 0.0, minimum=0.0)),
                "ocr_formula_threshold": min(100, as_int(source.get("ocr_formula_threshold"), 5, minimum=1)),
                "formula_rec_use_ocr_candidates": as_bool(source.get("formula_rec_use_ocr_candidates"), True),
                "formula_rec_retry_on_invalid": as_bool(source.get("formula_rec_retry_on_invalid"), False),
                "formula_rec_crop_pad": min(3.0, as_float(source.get("formula_rec_crop_pad"), 1.0, minimum=0.1)),
                "pipeline_use_doc_orientation": as_bool(source.get("pipeline_use_doc_orientation"), True),
                "pipeline_use_doc_unwarping": as_bool(source.get("pipeline_use_doc_unwarping"), True),
                "merge_breaks": as_bool(source.get("merge_breaks"), True),
                "enhance": as_bool(source.get("enhance"), False),
                "cleanup_source_images": as_bool(source.get("cleanup_source_images"), False),
            }
        )

        if mapped["ocr_enhance_mode"] not in {"unsharp", "contrast", "adaptive_threshold"}:
            mapped["ocr_enhance_mode"] = "unsharp"

        font_path = str(source.get("font_path") or "").strip()
        if font_path:
            mapped["default_font"] = font_path

        ink_min = as_float(source.get("ink_bleed_min"), 0.1, minimum=0.0)
        ink_max = as_float(source.get("ink_bleed_max"), 0.6, minimum=0.0)
        mapped["default_ink_bleed_range"] = tuple(sorted((ink_min, ink_max)))

        pressure_min = as_float(source.get("pressure_min"), 0.9, minimum=0.0)
        pressure_max = as_float(source.get("pressure_max"), 1.0, minimum=0.0)
        mapped["default_pressure_range"] = tuple(sorted((pressure_min, pressure_max)))
        return mapped
