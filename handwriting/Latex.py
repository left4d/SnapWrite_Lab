"""Backward-compatible JSON-to-render-block entry point."""
from __future__ import annotations
import json
from handwriting.reading_order import normalize_blocks_for_render
from .render.context import RenderContext, resolve_variant_dir
from .render.blocks import BaseBlock, FormulaBlock, TextBlock, BlockFactory

def process_json_to_blocks(json_filepath, hw_params=None, render_context: RenderContext = None):
    print(f"🚀 开始读取并解析 JSON: {json_filepath}...")

    with open(json_filepath, 'r', encoding='utf-8') as f:
        data = json.load(f)

    blocks_data = data.get("blocks", [])
    if not isinstance(blocks_data, list):
        raise ValueError("JSON 中的 'blocks' 字段必须是一个列表")

    # sum JSON 的数组顺序不一定等于页面阅读顺序。尤其是 OCR 回收公式时，
    # 公式常被追加到正文块之后，且 union bbox 跨越多行。这里使用 bbox 与
    # metadata.formula_segments 的首个视觉片段重建“从上到下、从左到右”的顺序，
    # 并修正 inline/display 与误判的新段落标记。
    blocks_data = normalize_blocks_for_render(blocks_data)

    print(f"📦 加载 JSON 成功，共 {len(blocks_data)} 个块，已完成几何阅读顺序归一化。")

    context = render_context or RenderContext(hw_params)
    block_objects = []
    for block_info in blocks_data:
        block = BlockFactory.create(block_info, hw_params=context.hw_params)
        if block is not None:
            block_objects.append(block)

    print("\n🎨 开始执行渲染过程...")
    for block in block_objects:
        block.render(context)
        print(f"[{block.content_type.upper()}] {block.debug_info()}")

    print("\n🎉 渲染阶段结束！")
    return block_objects


if __name__ == "__main__":
    json_file = "1.json"
    try:
        blocks = process_json_to_blocks(json_file)
    except FileNotFoundError:
        print(f"❌ 未找到文件: {json_file}。请确保该文件存在于代码同级目录下。")
    except Exception as e:
        print(f"❌ 程序发生错误: {e}")
