"""Formula composition and public image-rendering API."""
from __future__ import annotations

from PIL import Image

from .mathjax import get_layout_from_mathjax
from .nodes import Line
from .profile import Formula, WriterProfile
from .glyph_renderers import GlyphRenderer, StrokeRenderer, InkSimulator, GlyphCache, LineCache

def compose_formula(latex_str, writer: WriterProfile, output_filename="handwritten_result.png",
                    variant_font_paths=None, base_size=60):

    formula = get_layout_from_mathjax(latex_str, base_size=base_size)
    if not formula or (not formula.glyphs and not formula.lines):
        print("❌ 未能获取排版数据")
        return

    for item in formula.glyphs:
        item.y = -item.y
    for item in formula.lines:
        item.y = -item.y

    formula.apply_writer(writer)

    all_elements = formula.glyphs + formula.lines
    min_x = min(item.x for item in all_elements)
    max_x = max((item.x + (item.width if isinstance(item, Line) else 0)) for item in all_elements)
    min_y = min(item.y for item in all_elements)
    max_y = max(item.y for item in all_elements)

    formula_w, formula_h = max_x - min_x, max_y - min_y
    padding_x, padding_y = 60, 80
    canvas_w, canvas_h = int(formula_w + padding_x * 2), int(formula_h + padding_y * 2)

    final_canvas = Image.new("RGBA", (canvas_w, canvas_h), (250, 248, 235, 255))

    # 传入多字形池
    variant_paths = writer.get_variant_font_paths()
    renderer = GlyphRenderer(
        font_path=writer.base_font_path,
        variant_font_paths=variant_paths,
        base_size=base_size  # 🌟 这里向下层传递 base_size
    )

    stroke_renderer = StrokeRenderer()
    simulator = InkSimulator(writer=writer)

    cache = GlyphCache(renderer, simulator, num_variants=4)
    line_cache = LineCache(stroke_renderer, simulator, num_variants=4)

    offset_x = padding_x - min_x
    offset_y = padding_y - min_y

    for node in formula.glyphs:
        base_x = node.x + offset_x
        base_y = node.y + offset_y
        warped_glyph, canvas_size = cache.get_warped_glyph(node.char, node.scale)
        if node.rotation != 0:
            warped_glyph = warped_glyph.rotate(node.rotation, resample=Image.Resampling.BICUBIC, expand=False)
        paste_x = int(base_x - canvas_size // 4)
        paste_y = int(base_y - canvas_size // 2)
        final_canvas.paste(warped_glyph, (paste_x, paste_y), warped_glyph)

    for line in formula.lines:
        base_x = line.x + offset_x
        base_y = line.y + offset_y
        warped_line, pad_x, pad_y = line_cache.get_warped_line(line.width, line.height)
        if line.rotation != 0:
            warped_line = warped_line.rotate(line.rotation, resample=Image.Resampling.BICUBIC, expand=False)
        paste_x = int(base_x - pad_x)
        paste_y = int(base_y - pad_y)
        final_canvas.paste(warped_line, (paste_x, paste_y), warped_line)

    # final_canvas.show()  # 批量渲染时不要弹窗，避免阻塞/拖慢服务
    final_canvas.save(output_filename)
    print(f"✅ 已保存至 {output_filename}")

def render_latex_to_image(latex_str, writer=None, font_path=None, base_size=60,
                          variant_font_paths=None, padding=(60, 80),
                          fill_color=(0, 0, 0, 255), renderer=None, stroke_renderer=None,
                          num_variants=4):
    """Render latex to a transparent handwritten image.

    Optional renderer/stroke_renderer allow callers to reuse initialized font
    resources across many formula blocks. GlyphCache/LineCache still remain
    per-call because they depend on the current WriterProfile randomness.
    """
    if writer is None:
        writer = WriterProfile()

    formula = get_layout_from_mathjax(latex_str, base_size=base_size)
    if not formula or (not formula.glyphs and not formula.lines):
        return None, 0

    for item in formula.glyphs:
        item.y = -item.y
    for item in formula.lines:
        item.y = -item.y

    formula.apply_writer(writer)
    all_elements = formula.glyphs + formula.lines
    min_x = min(n.x for n in all_elements)
    max_x = max((n.x + (n.width if isinstance(n, Line) else 0)) for n in all_elements)
    min_y = min(n.y for n in all_elements)
    max_y = max(n.y for n in all_elements)
    baseline_avg_y = sum(n.y for n in formula.glyphs) / len(formula.glyphs) if formula.glyphs else 0

    formula_w, formula_h = max_x - min_x, max_y - min_y
    pad_x, pad_y = padding
    canvas_w, canvas_h = int(formula_w + pad_x * 2), int(formula_h + pad_y * 2)
    final_canvas = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))

    if renderer is None:
        variant_paths = variant_font_paths if variant_font_paths is not None else writer.get_variant_font_paths()
        renderer = GlyphRenderer(
            font_path=font_path or writer.base_font_path,
            variant_font_paths=variant_paths,
            base_size=base_size,
            fill_color=fill_color,
        )

    if stroke_renderer is None:
        stroke_renderer = StrokeRenderer(fill_color=fill_color)

    simulator = InkSimulator(writer)
    cache = GlyphCache(renderer, simulator, num_variants=num_variants)
    line_cache = LineCache(stroke_renderer, simulator, num_variants=num_variants)

    offset_x, offset_y = pad_x - min_x, pad_y - min_y
    for node in formula.glyphs:
        base_x = node.x + offset_x
        base_y = node.y + offset_y
        warped_glyph, canvas_size = cache.get_warped_glyph(node.char, node.scale)
        if node.rotation != 0:
            warped_glyph = warped_glyph.rotate(node.rotation, resample=Image.Resampling.BICUBIC, expand=False)
        paste_x, paste_y = int(base_x - canvas_size // 4), int(base_y - canvas_size // 2)
        final_canvas.paste(warped_glyph, (paste_x, paste_y), warped_glyph)

    for line in formula.lines:
        base_x = line.x + offset_x
        base_y = line.y + offset_y
        warped_line, line_pad_x, line_pad_y = line_cache.get_warped_line(line.width, line.height)
        if line.rotation != 0:
            warped_line = warped_line.rotate(line.rotation, resample=Image.Resampling.BICUBIC, expand=False)
        paste_x, paste_y = int(base_x - line_pad_x), int(base_y - line_pad_y)
        final_canvas.paste(warped_line, (paste_x, paste_y), warped_line)

    bbox = final_canvas.getbbox()
    if bbox is None:
        return None, 0

    baseline_pixel_y = baseline_avg_y + offset_y
    cropped = final_canvas.crop(bbox)
    baseline = int(baseline_pixel_y - bbox[1])
    return cropped, baseline
