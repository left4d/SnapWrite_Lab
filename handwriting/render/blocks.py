"""Renderable block domain objects and factory."""
from __future__ import annotations
from abc import ABC, abstractmethod
import random
import re

from PIL import Image, ImageFont
from handwriting.FormulaRender import StrokeRenderer
from .context import RenderContext, load_font_cached, render_latex_to_image

class BaseBlock(ABC):
    def __init__(self, block_id, content_type, layout_type):
        self.id = block_id
        self.content_type = content_type
        self.layout_type = layout_type
        self._image = None
        self._width = 0
        self._height = 0
        self.x = 0
        self.y = 0
        self.scale_factor = 1.0
        self.is_new_paragraph = False
        self.is_display_formula = False
        self.line_id = -1

    @property
    @abstractmethod
    def block_type(self):
        return self.content_type

    @abstractmethod
    def render(self, context: RenderContext = None):
        pass

    def debug_info(self):
        return f"ID={self.id}"

    @property
    def width(self):
        return self._width

    @property
    def height(self):
        return self._height

    @property
    def image(self):
        return self._image

    @property
    def is_formula(self) -> bool:
        return self.content_type == "formula"

    @property
    def is_text(self) -> bool:
        return self.content_type == "text"


# ==========================================
# 2. 公式块实现
# ==========================================
class FormulaBlock(BaseBlock):
    def __init__(self, block_id, latex, fontset='cm', hw_params=None,
                 content_type="formula", layout_type="display_formula"):
        super().__init__(block_id, content_type, layout_type)
        self.latex = latex
        self.fontset = fontset
        self.hw_params = hw_params
        self._baseline = 0

    @property
    def block_type(self):
        return self.content_type

    @property
    def baseline(self):
        return self._baseline

    def debug_info(self):
        return f"ID={self.id} W={self.width} H={self.height}"

    def render(self, context: RenderContext = None):
        if not self.latex:
            return None

        context = context or RenderContext(self.hw_params)
        self.hw_params = context.hw_params

        try:
            line_spacing = self.hw_params.get("default_line_spacing", 40) * context.rate
            pad_x = int(line_spacing * 1.5)
            pad_y = int(line_spacing * 2.0)

            writer = context.new_writer()
            img, baseline = render_latex_to_image(
                latex_str=self.latex,
                writer=writer,
                font_path=context.font_path,
                base_size=context.base_size,
                padding=(pad_x, pad_y),
                fill_color=context.fill_color,
                renderer=context.formula_renderer,
                stroke_renderer=StrokeRenderer(
                    fill_color=context.fill_color,
                    supersample_factor=context.stroke_supersample_factor,
                    writer=writer,
                ),
                num_variants=context.num_variants,
            )

            if img is None or img.width == 0:
                print(f"⚠️ 公式 ID={self.id} 排版语法存在冲突，尝试降级渲染...")
                safe_latex = re.sub(r'\\begin\{[^}]+\}', '', self.latex)
                safe_latex = re.sub(r'\\end\{[^}]+\}', '', safe_latex)
                safe_latex = safe_latex.replace(r'\\', r' \quad ')
                safe_latex = safe_latex.replace('&', '')
                img, baseline = render_latex_to_image(
                    latex_str=safe_latex,
                    writer=writer,
                    font_path=context.font_path,
                    base_size=context.base_size,
                    padding=(pad_x, pad_y),
                    fill_color=context.fill_color,
                    renderer=context.formula_renderer,
                    stroke_renderer=context.stroke_renderer,
                    num_variants=context.num_variants,
                )

            if img is not None and img.width > 0:
                self._image = img
                self._baseline = baseline
                self._width, self._height = img.size
            else:
                self._image = None
                self._width = self._height = 0
                self._baseline = 0

        except Exception as e:
            print(f"❌ 渲染公式出错 (ID={self.id}): {e}")
            self._image = None
            self._width = self._height = 0
            self._baseline = 0

        return self._image


# ==========================================
# 3. 文本块实现
# ==========================================
class TextBlock(BaseBlock):
    def __init__(self, block_id, text, hw_params=None,
                 content_type="text", layout_type="paragraph"):
        super().__init__(block_id, content_type, layout_type)
        self.text = text
        self.hw_params = hw_params
        self.rendered_chars = []
        self.chars_positions = []

    @property
    def block_type(self):
        return self.content_type

    def debug_info(self):
        return f"ID={self.id} LEN={len(self.text)}"

    def render(self, context: RenderContext = None):
        self.rendered_chars.clear()
        self.chars_positions.clear()

        context = context or RenderContext(self.hw_params)
        self.hw_params = context.hw_params
        base_size = context.base_size

        for char in self.text:
            cur_size = int(random.gauss(base_size, context.size_sigma)) if context.size_sigma else base_size
            cur_size = max(10, cur_size)
            scale = cur_size / base_size if base_size else 1.0

            logical_width, logical_height, logical_baseline = context.get_metric(char, cur_size)

            # 从文档级 GlyphCache 取图：相同字符/相近 scale 不再反复渲染和网格变形。
            warped_glyph, canvas_size = context.text_cache.get_warped_glyph(char, scale)
            ink_bbox = warped_glyph.getbbox()
            if ink_bbox:
                char_img = warped_glyph.crop(ink_bbox)
                ink_left = ink_bbox[0] - (canvas_size // 4)
                ink_top = ink_bbox[1] - (canvas_size // 2) + logical_baseline
            else:
                char_img = context.empty_img
                ink_left, ink_top = 0, 0

            self.rendered_chars.append({
                "char": char,
                "img": char_img,
                "width": logical_width,
                "height": logical_height,
                "baseline": logical_baseline,
                "ink_left": ink_left,
                "ink_top": ink_top,
            })


# ==========================================
# 4. Block 工厂类
# ==========================================
class BlockFactory:
    @staticmethod
    def create(block_info, hw_params=None):
        content_type = block_info.get("content_type", "text")
        layout_type = block_info.get("layout_type", "paragraph")
        b_id = block_info.get("id", "unknown")

        layout_info = block_info.get("layout_info", {})
        is_new_paragraph = layout_info.get("is_new_paragraph", False)
        is_display_formula = layout_info.get("is_display_formula", False)
        line_id = layout_info.get("line_id", -1)

        if content_type == "table" and block_info.get("metadata", {}).get("rows"):
            from .table import TableBlock
            block = TableBlock(b_id, block_info["metadata"]["rows"], hw_params)
        elif content_type == "formula":
            block = FormulaBlock(
                b_id,
                block_info.get("content", ""),
                hw_params=hw_params,
                content_type=content_type,
                layout_type=layout_type,
            )
        else:
            block = TextBlock(
                b_id,
                block_info.get("content", ""),
                hw_params=hw_params,
                content_type=content_type,
                layout_type=layout_type,
            )

        block.is_new_paragraph = is_new_paragraph
        block.is_display_formula = is_display_formula
        block.line_id = line_id
        return block
