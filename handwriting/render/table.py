"""Render a table as individual rows so page breaks keep cells together."""
from __future__ import annotations

import re
from itertools import accumulate

from PIL import Image, ImageDraw

from common.tables import normalize_rows
from .blocks import BaseBlock, FormulaBlock, TextBlock
from .context import RenderContext


def _glyphs(value, context):
    for part in re.split(r"(\$[^$\n]+\$|\n)", value):
        if not part:
            continue
        if part == "\n":
            yield None
            continue
        if part.startswith("$") and part.endswith("$") and len(part) > 2:
            formula = FormulaBlock("cell", part[1:-1])
            image = formula.render(context)
            if image and image.getbbox():
                image = image.crop(image.getbbox())
                yield image, image.width
                continue
        text = TextBlock("cell", part)
        text.render(context)
        for char in text.rendered_chars:
            image = char["img"]
            yield image, max(image.width, int(char["width"]), 1)


def _wrap(glyphs, limit, size):
    lines = []
    line, width, height = [], 0, size
    for glyph in glyphs:
        if glyph is None or (line and width + glyph[1] > limit):
            lines.append((line, width, height))
            line, width, height = [], 0, size
        if glyph is None:
            continue
        image, advance = glyph
        if image.width > limit:
            image = image.resize((limit, max(1, round(image.height * limit / image.width))),
                                 Image.Resampling.LANCZOS)
        advance = min(advance, limit)
        line.append((image, width + (advance - image.width) // 2))
        width += advance
        height = max(height, image.height)
    lines.append((line, width, height))
    return lines


class TableBlock(BaseBlock):
    def __init__(self, block_id, rows, hw_params=None):
        super().__init__(block_id, "table", "table")
        self.rows = normalize_rows(rows)
        self.hw_params = hw_params
        self.images = []
        self.placements = []

    @property
    def block_type(self):
        return "table"

    def render(self, context=None):
        context = context or RenderContext(self.hw_params)
        params = context.hw_params
        size = max(10, int(context.base_size))
        pad, stroke = max(3, size // 3), max(1, round(size / 24))
        available = int(params.get("default_paper_x", 1600) - params.get("default_left_margin", 50)
                        - params.get("default_right_margin", 50))
        columns = len(self.rows[0])
        # Preserve a legible minimum cell width before fitting very wide grids.
        budget = max(columns * size * 2, available - columns * 2 * pad - stroke)
        cells = [[list(_glyphs(value, context)) for value in row] for row in self.rows]
        preferred = [max(2 * size, max(sum(g[1] for g in cell if g) for cell in col))
                     for col in zip(*cells)]
        extra = sum(preferred) - columns * 2 * size
        ratio = min(1, (budget - columns * 2 * size) / max(1, extra))
        widths = [2 * size + int((w - 2 * size) * ratio) for w in preferred]
        edges = [0, *accumulate(w + 2 * pad for w in widths)]
        self.images.clear()
        for row in cells:
            wrapped = [_wrap(cell, width, size) for cell, width in zip(row, widths)]
            heights = [sum(line[2] for line in lines) + (len(lines)-1) * pad for lines in wrapped]
            height = max(heights) + 2 * pad
            image = Image.new("RGBA", (edges[-1] + stroke, height + stroke))
            draw = ImageDraw.Draw(image)
            draw.rectangle((0, 0, image.width-1, image.height-1), outline=context.fill_color, width=stroke)
            for edge in edges[1:-1]:
                draw.line((edge, 0, edge, height), fill=context.fill_color, width=stroke)
            for i, lines in enumerate(wrapped):
                y = (height - heights[i]) // 2
                for glyphs, width, line_height in lines:
                    x = edges[i] + pad + (widths[i] - width) // 2
                    for glyph, offset in glyphs:
                        image.alpha_composite(glyph, (x + offset, y + (line_height - glyph.height) // 2))
                    y += line_height + pad
            self.images.append(image)
        self._width = self.images[0].width
        self._height = sum(row.height for row in self.images)
        self.stroke = stroke

    def place(self, engine, y, page):
        self.placements.clear()
        bottom = engine.page_height - engine.margin_bottom
        capacity = max(1, bottom - engine.margin_top)
        scale = min(1, max(1, engine.max_content_width) / self.width,
                    capacity / max(row.height for row in self.images))
        width = max(1, int(self.width * scale))
        x = int(engine.margin_left + (engine.max_content_width - width) / 2)
        if y > engine.margin_top:
            y += engine.default_line_spacing / 2
        for index, row in enumerate(self.images):
            if scale < 1:
                row = row.resize((width, max(1, int(row.height * scale))), Image.Resampling.LANCZOS)
            if index:
                y -= max(1, int(self.stroke * scale))
            if y + row.height > bottom:
                page += 1
                y = engine.margin_top
            self.placements.append((page, row, x, int(y)))
            y += row.height
        return y + engine.default_line_spacing / 2, page
