"""Backward-compatible handwriting layout orchestration."""
from __future__ import annotations
import json
import os
from PIL import Image
from handwriting.Latex import process_json_to_blocks
from .layout_config import _build_layout_params
from .layout_engine import LayoutEngine

def _append_formula_item(page_items, block):
    if not block.image:
        return

    page_idx = getattr(block, 'page_index', 0)
    img_to_paste = block.image
    if getattr(block, 'scale_factor', 1.0) != 1.0:
        new_w = int(img_to_paste.width * block.scale_factor)
        new_h = int(img_to_paste.height * block.scale_factor)
        img_to_paste = img_to_paste.resize((new_w, new_h), Image.Resampling.LANCZOS)
    page_items.setdefault(page_idx, []).append((img_to_paste, int(block.x), int(block.y)))


def _collect_page_items(blocks):
    """Convert arranged blocks to page-indexed paste commands once.

    The old code scanned all blocks for every output page. That is fine for a
    demo, but it becomes O(page_count * block_count * char_count). This helper
    makes page generation O(total_items).
    """
    page_items = {}
    for block in blocks:
        if getattr(block, "content_type", None) == "table":
            for page, image, x, y in getattr(block, "placements", ()):
                page_items.setdefault(page, []).append((image, x, y))
        elif block.is_formula:
            _append_formula_item(page_items, block)
        elif block.is_text:
            for char_info in block.chars_positions:
                if len(char_info) == 5:
                    p_idx, char, char_img, x, y = char_info
                    if char_img:
                        page_items.setdefault(p_idx, []).append((char_img, int(x), int(y)))
    return page_items


def Layout(json_file="1.json", output_path="layout_preview.png", page_width=1600, page_height=2400):
    print(f"🚀 正在调用底层引擎解析并渲染 {json_file}...")
    blocks = process_json_to_blocks(json_file)

    if not blocks:
        print("❌ 没有提取到任何可排版的块。")
        return

    print("\n📐 开始计算流式布局坐标...")
    engine = LayoutEngine(page_width=page_width, page_height=page_height)
    engine.arrange(blocks)

    print("\n🎨 开始在最终画布上拼贴排版结果(测试仅输出第1页)...")
    paper = Image.new("RGBA", (page_width, page_height), (250, 250, 245, 255))
    page_items = _collect_page_items(blocks)
    for img, x, y in page_items.get(0, []):
        paper.paste(img, (x, y), img)

    paper.save(output_path)
    print(f"\n🎉 测试完成！结果已保存至: {output_path}")


def generate_image_from_json(json_file, target_dir, hw_params):
    """暴露给 main.py 的标准调用接口：支持多页输出"""
    print(f"🚀 正在调用底层引擎解析并渲染 {json_file}...")

    layout_params = _build_layout_params(hw_params)

    blocks = process_json_to_blocks(json_file, layout_params)
    if not blocks:
        print("❌ 没有提取到任何可排版的块。")
        return False

    page_width = layout_params.get("default_paper_x", 1600)
    page_height = layout_params.get("default_paper_y", 2400)
    margins = {
        'left': layout_params.get("default_left_margin", 50),
        'right': layout_params.get("default_right_margin", 50),
        'top': layout_params.get("default_top_margin", 50),
        'bottom': layout_params.get("default_bottom_margin", 50)
    }
    font_size = layout_params.get("default_font_size", 35)
    line_spacing = layout_params.get("default_line_spacing", int(font_size * 1.5))

    print("\n📐 开始计算流式布局坐标 (含自动分页检测)...")
    engine = LayoutEngine(
        page_width=page_width,
        page_height=page_height,
        margins=margins,
        default_font_size=font_size,
        default_line_spacing=line_spacing  # 🌟 传入进引擎
    )
    engine.arrange(blocks)

    page_items = _collect_page_items(blocks)
    total_pages = (max(page_items.keys()) + 1) if page_items else 1

    print(f"\n🎨 开始拼贴排版结果，共需生成 {total_pages} 页...")
    bg_color = layout_params.get("default_background", (250, 250, 245, 255))
    os.makedirs(target_dir, exist_ok=True)

    for page_idx in range(total_pages):
        paper = Image.new("RGBA", (page_width, page_height), bg_color)
        for img, x, y in page_items.get(page_idx, []):
            paper.paste(img, (x, y), img)

        output_rate = float(layout_params.get("_output_rate", 1.0) or 1.0)
        if output_rate != 1.0:
            final_size = (
                max(1, int(round(page_width * output_rate))),
                max(1, int(round(page_height * output_rate))),
            )
            paper = paper.resize(final_size, Image.Resampling.LANCZOS)

        output_path = os.path.join(target_dir, f"{page_idx + 1}.png")
        paper.save(output_path)
        print(f"📄 第 {page_idx + 1} 页已保存至: {output_path}")

    print(f"\n🎉 智能排版完成！全部 {total_pages} 页已保存。")
    return True


if __name__ == "__main__":
    Layout(json_file="1.json")
