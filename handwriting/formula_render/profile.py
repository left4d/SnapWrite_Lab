"""Formula domain aggregate and randomized writer profile."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import List

from .cache import scan_variant_font_paths
from .nodes import MathNode, Glyph, Line, MathGroup, Fraction, Root, Script

class Formula:
    def __init__(self, root: MathNode):
        self.root = root
        self.glyphs: List[Glyph] = []
        self.lines: List[Line] = []
        self._collect(self.root)

    def _collect(self, node: MathNode):
        if isinstance(node, Glyph):
            self.glyphs.append(node)
        elif isinstance(node, Line):
            self.lines.append(node)
        elif isinstance(node, MathGroup):
            for child in node.children:
                self._collect(child)

    def apply_writer(self, writer: 'WriterProfile'):
        all_elements = self.glyphs + self.lines
        if not all_elements:
            return

        def apply_group_rotations(group: MathGroup):
            if isinstance(group, (Fraction, Root, Script)):
                group_glyphs = []
                group_lines = []
                group.collect_glyphs_and_lines(group_glyphs, group_lines)
                elements = group_glyphs + group_lines
                if elements:
                    cx = sum(n.x for n in elements) / len(elements)
                    cy = sum(n.y for n in elements) / len(elements)
                    group_rot = random.uniform(-writer.group_rot_bound, writer.group_rot_bound)
                    for n in elements:
                        dx, dy = n.x - cx, n.y - cy
                        n.x = cx + dx * math.cos(group_rot) - dy * math.sin(group_rot)
                        n.y = cy + dx * math.sin(group_rot) + dy * math.cos(group_rot)
                        n.rotation += group_rot * (180.0 / math.pi)
            for child in group.children:
                if isinstance(child, MathGroup):
                    apply_group_rotations(child)

        apply_group_rotations(self.root)

        min_x = min(n.x for n in all_elements)
        for node in all_elements:
            rel_x = node.x - min_x
            node.x += rel_x * (writer.spacing_variance - 1.0)
            # Italic shear is applied to rendered glyph/line images so the same
            # parameter also affects ordinary text.
            waviness = math.sin(rel_x * writer.wave_freq + writer.wave_phase) * writer.wave_amp
            node.y += (rel_x * writer.baseline_slope) + waviness

@dataclass
class WriterProfile:
    # --- 原有的行为参数 ---
    group_rot_bound: float = field(default_factory=lambda: random.uniform(0.01, 0.03))
    baseline_slope: float = field(default_factory=lambda: random.uniform(-0.015, 0.015))
    wave_amp: float = field(default_factory=lambda: random.uniform(0.5, 2.0))
    wave_freq: float = field(default_factory=lambda: random.uniform(0.01, 0.03))
    wave_phase: float = field(default_factory=lambda: random.uniform(0.0, 2.0 * math.pi))
    global_slant: float = field(default_factory=lambda: random.uniform(-0.08, 0.03))
    spacing_variance: float = field(default_factory=lambda: random.uniform(0.98, 1.03))
    ink_bleed_range: tuple = (0.0, 0.0)
    pressure_range: tuple = (0.8, 1.0)
    glyph_rot_range: float = 4.0

    # --- 新增：为 Latex.py 补齐缺失的字段 ---
    mesh_warp_enabled: bool = True
    mesh_warp_strength: float = 1.0
    mesh_warp_grid_rows: int = 4
    mesh_warp_grid_cols: int = 4
    mesh_warp_jitter: float = 1.0
    mesh_warp_smoothness: float = 1.0
    line_wave_amp_range: tuple = (0.5, 1.5)
    line_wave_freq_range: tuple = (0.05, 0.15)
    line_noise_range: tuple = (-0.2, 0.2)
    line_thickness_noise_range: tuple = (-0.5, 0.5)
    line_edge_threshold: float = 0.3
    line_taper_strength: float = 0.2

    # 🌟 修改：默认置空，由外部动态传入
    base_font_path: str = ""
    variant_font_dir: str = ""

    def get_variant_font_paths(self) -> List[str]:
        """自动扫描专属目录下的所有多字形 TTF 文件，结果走全局缓存。"""
        return list(scan_variant_font_paths(self.variant_font_dir))
