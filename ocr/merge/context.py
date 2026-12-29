"""Pipeline context and non-competitive merge stages."""
from __future__ import annotations
import os
import re
from dataclasses import dataclass, field
from typing import Callable, List, Optional
from common.common_utils import load_blocks_json, write_blocks_json
from common.schemas import Block
from ocr.tables import separate_tables
from common.text_fixer import apply_text_regex, repair_latex, math_text_parser_check
from common.geometry_utils import deduplicate_consecutive_blocks

@dataclass
class DocumentContext:
    work_dir: str
    prefix: str
    layout_blocks: List[Block] = field(default_factory=list)
    ocr_blocks: List[Block] = field(default_factory=list)
    merged_blocks: List[Block] = field(default_factory=list)
    log: Optional[Callable[[str], None]] = None
    tables: List[Block] = field(default_factory=list)

    @property
    def layout_path(self) -> str:
        return os.path.join(self.work_dir, f"{self.prefix}_layout.json")

    @property
    def ocr_path(self) -> str:
        return os.path.join(self.work_dir, f"{self.prefix}_ocr.json")

    @property
    def out_path(self) -> str:
        return os.path.join(self.work_dir, f"{self.prefix}_sum.json")


class BaseStage:
    def process(self, context: DocumentContext) -> DocumentContext:
        raise NotImplementedError


class Pipeline:
    def __init__(self, stages: List[BaseStage]):
        self.stages = stages

    def run(self, context: DocumentContext) -> Optional[DocumentContext]:
        try:
            for stage in self.stages:
                context = stage.process(context)
                if context is None:
                    return None
            return context
        except Exception as exc:
            message = f"融合管线在处理 {context.prefix} 时失败: {exc}"
            if context.log is not None:
                context.log(message)
            raise RuntimeError(message) from exc


# ==========================================
# 2. 严守职责的业务 Stage
# ==========================================

class DataLoaderStage(BaseStage):
    def process(self, context: DocumentContext) -> Optional[DocumentContext]:
        if not os.path.exists(context.ocr_path) or not os.path.exists(context.layout_path):
            return None

        context.layout_blocks = load_blocks_json(context.layout_path)
        context.ocr_blocks = load_blocks_json(context.ocr_path)
        context.ocr_blocks, context.layout_blocks, context.tables = separate_tables(
            context.ocr_blocks, context.layout_blocks)
        return context


class GeometryDedupStage(BaseStage):
    """职责：仅处理 OCR 连续重影。更保守，避免误删行内公式/相邻文本。"""

    def process(self, context: DocumentContext) -> DocumentContext:
        # 0.90 比原 0.80 更保守；lookback=3 可处理连续重复不一定紧挨着的情况。
        context.ocr_blocks = deduplicate_consecutive_blocks(
            context.ocr_blocks,
            iou_threshold=0.90,
            lookback=3,
        )
        return context


class SemanticRegexStage(BaseStage):
    """职责：仅允许调用 update_content，禁止触碰任何空间属性。"""

    @staticmethod
    def _sanitize_mixed_formula(text: str) -> str:
        """保留公式模型输出中的数学前缀，移除误带入的中文题干与 $ 包围符。"""
        value = str(text or "").strip()
        first_cn = re.search(r"[\u4e00-\u9fff]", value)
        if first_cn and first_cn.start() > 0:
            prefix = value[:first_cn.start()].strip()
            if re.search(r"\\(?:frac|sqrt|sum|int|pm|pi)\b|[=≈≤≥<>+\-*/^_]", prefix):
                value = prefix
        value = value.replace("$", "").strip()
        value = re.sub(
            r"(?<!\\)(cos|sin|tan|log|ln|exp)(?=[A-Za-z(])",
            lambda m: "\\" + m.group(1) + " ",
            value,
        )
        return value.strip(" ;，。")

    @staticmethod
    def _repair_is_non_destructive(original: str, candidate: str) -> bool:
        """禁止 repair_latex 以“语法通过”为由截掉公式主体。"""
        if not candidate or not candidate.strip():
            return False
        important = re.findall(r"\\(?:frac|sqrt|sum|int|pm|pi|omega|alpha|beta|gamma)\b", original)
        if important:
            kept = sum(1 for cmd in important if cmd in candidate)
            if kept / len(important) < 0.60:
                return False
        original_math = len(re.findall(r"[=≈≤≥<>+\-*/^_]|\\[A-Za-z]+", original))
        candidate_math = len(re.findall(r"[=≈≤≥<>+\-*/^_]|\\[A-Za-z]+", candidate))
        if original_math >= 4 and candidate_math < max(2, int(original_math * 0.45)):
            return False
        return True

    def process(self, context: DocumentContext) -> DocumentContext:
        all_blocks = context.layout_blocks + context.ocr_blocks

        for b in all_blocks:
            if b.is_formula and b.content:
                original = self._sanitize_mixed_formula(b.content)
                if original != b.content:
                    b.update_content(original, "mixed_formula_sanitized")
                repaired = None

                # 每个修复等级都从清理后的公式出发；语法通过还不够，必须保留公式主体。
                for current_level in (1, 2, 3):
                    candidate = repair_latex(original, level=current_level)
                    if (
                        math_text_parser_check(candidate)
                        and self._repair_is_non_destructive(original, candidate)
                    ):
                        repaired = candidate
                        break

                if repaired is not None and repaired != original:
                    b.update_content(repaired, "regex_fixed")

            elif b.is_text and b.content:
                b.update_content(apply_text_regex(b.content), "text_regex_fixed")

        return context
