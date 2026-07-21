"""Document-level handwriting render context and caches."""
from __future__ import annotations
import os
import random
import re
from PIL import Image, ImageFont
from handwriting.effects import sample_positive_amplitude, sample_signed_strength
from handwriting.FormulaRender import GlyphCache, GlyphRenderer, InkSimulator, StrokeRenderer, WriterProfile, load_font_cached, render_latex_to_image

def resolve_variant_dir(font_path: str) -> str:
    """从 Glyph_1.ttf / writer_10.ttf 等文件名推导 Writer_x 多字形目录。"""
    font_filename = os.path.basename(font_path or "")
    match = re.search(r'(\d+)', font_filename)
    if not match:
        return ""
    return os.path.join("ttf_library", f"Writer_{match.group(1)}")


def _build_default_hw_params():
    from handwriting.template_factory import build_template_params

    return build_template_params()


def _as_range(params, key, default):
    value = params.get(key, default)
    try:
        if isinstance(value, (list, tuple)) and len(value) == 2:
            lo, hi = float(value[0]), float(value[1])
            return (lo, hi) if lo <= hi else (hi, lo)
    except Exception:
        pass
    return default


def _rand_from_range(params, key, default):
    lo, hi = _as_range(params, key, default)
    return random.uniform(lo, hi)


def _get_float(params, key, default):
    try:
        return float(params.get(key, default))
    except Exception:
        return float(default)


def _get_int(params, key, default):
    try:
        return int(params.get(key, default))
    except Exception:
        return int(default)


class RenderContext:
    """Document-level renderer cache.

    原代码在每个 TextBlock.render() 里重新创建 WriterProfile、GlyphRenderer、
    InkSimulator、GlyphCache，并且每个字符重新 ImageFont.truetype()。这里把这些
    初始化提升到文档级，减少大量重复初始化，同时保留字符级随机大小、位置扰动。
    """

    def __init__(self, hw_params=None, num_variants=4):
        self.hw_params = hw_params if hw_params is not None else _build_default_hw_params()

        rate = self.hw_params.get("rate", 1)
        self.rate = rate
        self.font_path = self.hw_params.get("default_font", "comic.ttf")
        self.fill_color = self.hw_params.get("default_fill", (0, 0, 0, 255))
        self.base_size = int(self.hw_params.get("default_font_size", 40) * rate)
        self.size_sigma = self.hw_params.get("default_font_size_sigma", 0) * rate
        self.theta_sigma = self.hw_params.get("default_perturb_theta_sigma", 0.03)
        self.y_sigma = self.hw_params.get("default_perturb_y_sigma", 1.1) * rate
        self.num_variants = max(1, _get_int(self.hw_params, "default_glyph_variants", num_variants))
        self.stroke_supersample_factor = max(1, _get_int(self.hw_params, "default_line_supersample_factor", 4))
        self.variant_dir = resolve_variant_dir(self.font_path)

        # One direction per document makes the setting read as a true global slant.
        self.global_slant_strength = abs(_get_float(
            self.hw_params, "default_global_slant_sigma", 0.06
        ))
        self.document_global_slant = sample_signed_strength(self.global_slant_strength)

        self.text_writer = self.new_writer()
        self.text_renderer = GlyphRenderer(
            font_path=self.font_path,
            variant_font_paths=self.text_writer.get_variant_font_paths(),
            base_size=self.base_size,
            fill_color=self.fill_color,
        )
        self.text_simulator = InkSimulator(writer=self.text_writer)
        self.text_cache = GlyphCache(self.text_renderer, self.text_simulator, num_variants=self.num_variants)

        # 公式也可以复用字体渲染器；公式自身的 WriterProfile 仍然每个公式随机生成。
        self.formula_renderer = self.text_renderer
        self.stroke_renderer = StrokeRenderer(
            fill_color=self.fill_color,
            supersample_factor=self.stroke_supersample_factor,
            writer=self.text_writer,
        )

        self.empty_img = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
        self._metric_cache = {}

    def new_writer(self) -> WriterProfile:
        params = self.hw_params
        rate = self.rate

        # 这些值集中由 core.py 的 template_params 控制。保留随机采样，避免整页过于机械。
        group_rot_sigma = _get_float(params, "default_group_rot_bound_sigma", self.theta_sigma)
        baseline_slope_sigma = _get_float(params, "default_baseline_slope_sigma", 0.0055) * rate
        baseline_wave_amp_sigma = _get_float(params, "default_baseline_wave_amp_sigma", 0.55) * rate

        return WriterProfile(
            group_rot_bound=abs(random.gauss(0, group_rot_sigma)),
            baseline_slope=random.gauss(0, baseline_slope_sigma),
            wave_amp=sample_positive_amplitude(baseline_wave_amp_sigma),
            wave_freq=_rand_from_range(params, "default_baseline_wave_freq_range", (0.01, 0.03)),
            wave_phase=random.uniform(0.0, 2.0 * 3.141592653589793),
            global_slant=self.document_global_slant,
            spacing_variance=_rand_from_range(params, "default_spacing_variance_range", (0.98, 1.03)),
            ink_bleed_range=_as_range(params, "default_ink_bleed_range", (0.0, 0.0)),
            pressure_range=_as_range(params, "default_pressure_range", (0.8, 1.0)),
            glyph_rot_range=abs(_get_float(params, "default_glyph_rot_range", self.theta_sigma * 60)),
            mesh_warp_enabled=bool(params.get("default_mesh_warp_enabled", True)),
            mesh_warp_strength=_get_float(params, "default_mesh_warp_strength", 1.0),
            mesh_warp_grid_rows=_get_int(params, "default_mesh_warp_grid_rows", 4),
            mesh_warp_grid_cols=_get_int(params, "default_mesh_warp_grid_cols", 4),
            mesh_warp_jitter=_get_float(params, "default_mesh_warp_jitter", 1.0),
            mesh_warp_smoothness=_get_float(params, "default_mesh_warp_smoothness", 1.0),
            line_wave_amp_range=_as_range(params, "default_line_wave_amp_range", (0.5, 1.5)),
            line_wave_freq_range=_as_range(params, "default_line_wave_freq_range", (0.05, 0.15)),
            line_noise_range=_as_range(params, "default_line_noise_range", (-0.2, 0.2)),
            line_thickness_noise_range=_as_range(params, "default_line_thickness_noise_range", (-0.5, 0.5)),
            line_edge_threshold=_get_float(params, "default_line_edge_threshold", 0.3),
            line_taper_strength=_get_float(params, "default_line_taper_strength", 0.2),
            base_font_path=self.font_path,
            variant_font_dir=self.variant_dir,
        )

    def get_metric(self, char: str, size: int):
        """Return logical width/height/baseline for one char using cached fonts."""
        size = int(max(10, size))
        key = (char, size)
        cached = self._metric_cache.get(key)
        if cached is not None:
            return cached

        try:
            metric_font = load_font_cached(self.font_path, size)
            ascent, descent = metric_font.getmetrics()
        except Exception:
            metric_font = ImageFont.load_default()
            try:
                ascent, descent = metric_font.getmetrics()
            except Exception:
                ascent, descent = int(size * 0.8), int(size * 0.2)

        logical_height = ascent + descent
        logical_baseline = ascent

        try:
            if hasattr(metric_font, "getlength"):
                logical_width = int(metric_font.getlength(char))
            else:
                bbox = metric_font.getbbox(char)
                logical_width = bbox[2] - bbox[0] if bbox else size
        except Exception:
            logical_width = size

        logical_width = max(logical_width, size // 2)
        result = (logical_width, logical_height, logical_baseline)
        self._metric_cache[key] = result
        return result
