"""Final ordering and serialization stages."""
from __future__ import annotations
from common.common_utils import write_blocks_json
from ocr.reading_order import build_dual_track_flow
from .context import BaseStage, DocumentContext, DataLoaderStage, GeometryDedupStage, SemanticRegexStage

class DualTrackFlowStage(BaseStage):
    """职责：排序、分行，修改 layout_info（不改动坐标和文字内容）。"""

    def process(self, context: DocumentContext) -> DocumentContext:
        context.merged_blocks = build_dual_track_flow(context.merged_blocks + context.tables)
        return context


class FinalizeOutputStage(BaseStage):
    """职责：仅允许调用 set_global_id 和落盘序列化。绝对禁止在此处篡改块的物理属性或识别结果。"""

    def process(self, context: DocumentContext) -> DocumentContext:
        # ========================================================
        # 原有的流水线收尾逻辑 (干净利落，不掺杂任何模型推理或伪造)
        # ========================================================
        for idx, b in enumerate(context.merged_blocks):
            b.set_global_id(idx)

        write_blocks_json(context.out_path, context.merged_blocks, indent=4)

        if context.log is not None:
            context.log(f"成功生成融合文件: {context.out_path}")
        return context
