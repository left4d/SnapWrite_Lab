"""Glyph/stroke renderers, ink simulation, and per-document caches."""
from __future__ import annotations

import math
import random
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from handwriting.MeshWarp import GlyphVariantField, MeshWarpEngine
from .cache import load_font_cached, load_variant_font_entry
from .profile import WriterProfile
from handwriting.effects import shear_rgba

class GlyphRenderer:
    def __init__(self, font_path=None, variant_font_paths=None, base_size=60,
                 fill_color=(0, 0, 0, 255)):
        self.base_size = int(max(1, base_size))
        self.fill_color = fill_color

        # 直接加载主字体，不再区分 math_font
        self.main_font = load_font_cached(font_path or "", self.base_size)

        self.variant_fonts = []
        if variant_font_paths:
            for path in variant_font_paths:
                try:
                    self.variant_fonts.append(load_variant_font_entry(path, self.base_size))
                except Exception as e:
                    print(f"⚠️ 无法加载自制多字形字体 {path}: {e}")


    def render_clean(self, char, scale, variant_index=None):
        current_size = int(max(1, self.base_size * scale))

        # 🌟 直接统一使用主字体作为兜底，不再调用 _should_use_math_font
        default_fallback_font = self.main_font

        available_variants = []
        if self.variant_fonts:
            available_variants = [vf['font'] for vf in self.variant_fonts if char in vf['supported_chars']]
        available_variants.append(default_fallback_font)

        if variant_index is not None:
            selected_font = available_variants[variant_index % len(available_variants)]
        else:
            selected_font = random.choice(available_variants)

        if hasattr(selected_font, 'font_variant'):
            current_font = selected_font.font_variant(size=current_size)
        else:
            current_font = selected_font

        canvas_size = int(current_size * 2)
        base_img = Image.new("RGBA", (canvas_size, canvas_size), (255, 255, 255, 0))
        draw = ImageDraw.Draw(base_img)
        draw.text((canvas_size // 4, canvas_size // 2), char, font=current_font, fill=self.fill_color, anchor="ls")
        return base_img, canvas_size

class StrokeRenderer:
    def __init__(self, fill_color=(0, 0, 0, 255), supersample_factor=4, writer=None):
        self.fill_color = fill_color
        self.ss_factor = supersample_factor
        self.writer = writer

    def render_line(self, width: float, thickness: float):
        ss = self.ss_factor
        w = int(max(1, width))
        t = max(1.0, thickness)
        pad_x = int(w * 0.1) + 15
        pad_y = int(t * 5.0) + 15
        canvas_w_hires = (w + pad_x * 2) * ss
        canvas_h_hires = (int(t) + pad_y * 2) * ss
        base_img = Image.new("RGBA", (canvas_w_hires, canvas_h_hires), (255, 255, 255, 0))
        draw = ImageDraw.Draw(base_img)
        num_points = max(10, int(w / 4))
        top_points = []
        bottom_points = []
        if self.writer:
            wave_freq = random.uniform(*self.writer.line_wave_freq_range)
            wave_amp = random.uniform(*self.writer.line_wave_amp_range)
        else:
            wave_freq = random.uniform(0.05, 0.15)
            wave_amp = random.uniform(0.5, 1.5)
            
        for i in range(num_points + 1):
            progress = i / num_points
            x = pad_x + progress * w
            dist_to_edge = min(progress, 1.0 - progress)
            edge_threshold = 0.3
            if dist_to_edge < edge_threshold:
                wobble_factor = math.pow((edge_threshold - dist_to_edge) / edge_threshold, 2)
            else:
                wobble_factor = 0.1
            noise_y = random.uniform(-0.2, 0.2)
            raw_wobble = math.sin(x * wave_freq) * wave_amp + noise_y
            wobble = raw_wobble * wobble_factor
            y_center = pad_y + wobble
            taper = 1.0 - 0.2 * (abs(progress - 0.5) * 2)
            thickness_noise = random.uniform(-0.5, 0.5)
            current_thickness = max(0.5, (t + thickness_noise * wobble_factor) * taper)
            px = x * ss
            py_top = (y_center - current_thickness / 2) * ss
            py_bottom = (y_center + current_thickness / 2) * ss
            top_points.append((px, py_top))
            bottom_points.append((px, py_bottom))
        polygon_points = top_points + bottom_points[::-1]
        draw.polygon(polygon_points, fill=self.fill_color)
        final_w = w + pad_x * 2
        final_h = int(t) + pad_y * 2
        smooth_img = base_img.resize((final_w, final_h), Image.Resampling.LANCZOS)
        return smooth_img, pad_x, pad_y

class InkSimulator:
    def __init__(self, writer: WriterProfile):
        self.writer = writer

    def warp(self, clean_img: Image.Image) -> Image.Image:
        var_img = clean_img.copy()
        var_img = shear_rgba(var_img, self.writer.global_slant)
        angle = random.uniform(-self.writer.glyph_rot_range, self.writer.glyph_rot_range)
        if angle != 0:
            var_img = var_img.rotate(angle, resample=Image.Resampling.BICUBIC, expand=False)
        blur_radius = random.uniform(*self.writer.ink_bleed_range)
        if blur_radius > 0:
            bleed_img = var_img.filter(ImageFilter.GaussianBlur(radius=blur_radius))
            var_img = Image.alpha_composite(bleed_img, var_img)
        alpha_factor = random.uniform(*self.writer.pressure_range)
        if alpha_factor < 1.0:
            var_img = var_img.point(lambda p: int(p * alpha_factor))
        return var_img

class GlyphCache:
    def __init__(self, renderer, simulator, num_variants=4):
        self.renderer = renderer
        self.simulator = simulator
        self.num_variants = num_variants

        self.field_gen = GlyphVariantField(self.simulator.writer)
        self.mesh_warper = MeshWarpEngine()

        self._cache = {}

    def get_warped_glyph(self, char, scale):
        scale_key = round(scale, 2)
        key = (char, scale_key)

        if key not in self._cache:
            self._cache[key] = []

            for i in range(self.num_variants):
                # 🌟 核心：传入变体索引 i，底层探测如果有多个骨架，会自动轮询返回不同的骨架！
                clean_img, canvas_size = self.renderer.render_clean(char, scale, variant_index=i)

                # 墨水晕染
                ink_img = self.simulator.warp(clean_img)

                # 生成专属网格变形场；关闭开关或强度为 0 时保持原图。
                field = self.field_gen.get_field(char, scale)
                if field is None:
                    final_warped_img = ink_img
                else:
                    ink_arr = np.array(ink_img)
                    warped_arr = self.mesh_warper.warp(ink_arr, field)
                    final_warped_img = Image.fromarray(warped_arr, 'RGBA')

                self._cache[key].append((final_warped_img, canvas_size))

        return random.choice(self._cache[key])

class LineCache:
    def __init__(self, renderer: StrokeRenderer, simulator: InkSimulator, num_variants=4):
        self.renderer = renderer
        self.simulator = simulator
        self.num_variants = num_variants
        self._cache = {}

    def get_warped_line(self, width: float, thickness: float):
        key = (round(width, 1), round(thickness, 1))
        if key not in self._cache:
            self._cache[key] = []
            for _ in range(self.num_variants):
                clean_img, pad_x, pad_y = self.renderer.render_line(width, thickness)
                warped_img = self.simulator.warp(clean_img)
                self._cache[key].append((warped_img, pad_x, pad_y))
        return random.choice(self._cache[key])
