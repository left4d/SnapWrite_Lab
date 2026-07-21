"""Collision/NMS behavior split by responsibility."""
from __future__ import annotations
from common.schemas import Block
import re
from common.text_classifier import has_natural_language, is_math_heavy, norm_text, text_similarity
from common.geometry_utils import box_area, get_overlap_metrics
from .context import BaseStage, DocumentContext

class CollisionQualityMixin:
    @classmethod
    def _source_priority(cls, block: Block) -> float:
        """来源先验只作轻微加权，避免来源标签不准时造成误杀。"""
        detector = str(getattr(block.provenance, "detector", "") or "").lower()
        recognizer = str(getattr(block.provenance, "recognizer", "") or "").lower()
        source = str(block.metadata.get("source", "") if block.metadata else "").lower()
        joined = " ".join([detector, recognizer, source])

        if cls._is_layout_math_shell(block):
            return 0.65
        if "layout" in joined:
            return 0.28
        if "formula" in joined or "latex" in joined:
            return 0.24
        if "ocr" in joined:
            return 0.10
        return 0.0

    @classmethod
    def _quality_score(cls, block: Block) -> float:
        """
        综合质量分：有内容 > 置信度 > 来源轻微先验 > 类型轻微先验 > 内容长度。
        注意：公式不再拥有压倒性优先级，只在 display_formula / 有效公式时略微加权。
        """
        text = str(block.content or "").strip()
        rescued_shell = cls._is_layout_math_shell(block)
        has_content = 1.0 if text else (0.75 if rescued_shell else 0.0)
        score = max(0.0, min(float(block.score or 0.0), 1.0))
        length_bonus = min(len(text), 120) / 120.0

        type_bonus = 0.0
        if block.is_display_formula:
            type_bonus += 0.18
        elif block.is_formula:
            type_bonus += 0.10
        if rescued_shell:
            type_bonus += 0.55
        if block.is_paragraph and cls._has_natural_language(text) and not rescued_shell:
            type_bonus += 0.10

        # 空公式/空文本主动降权；但被 OCR 数学结构挽救出的 layout 公式壳不能在这里被打掉。
        if not text and not rescued_shell:
            type_bonus -= 0.40

        return has_content * 2.0 + score + cls._source_priority(block) + type_bonus + length_bonus * 0.20

    @classmethod
    def _prefer(cls, a: Block, b: Block) -> Block:
        return a if cls._quality_score(a) >= cls._quality_score(b) else b

    @classmethod
    def _same_type_duplicate(cls, a: Block, b: Block) -> bool:
        m = get_overlap_metrics(a.bbox, b.bbox)
        if m["inter"] <= 0:
            return False

        sim = cls._text_similarity(a.content, b.content)
        same_content_type = a.content_type == b.content_type
        same_layout_type = a.layout_type == b.layout_type

        # 框整体很像：同内容类型即可判重复。
        if m["iou"] >= cls.SAME_TYPE_IOU_DUP and same_content_type:
            return True

        # 高包含 + 面积相近 + 中心接近：避免小块在大块内被误判。
        if (
            m["io_min"] >= cls.SAME_TYPE_IOA_DUP
            and m["area_ratio"] >= 0.62
            and m["center_dist_norm"] <= 0.20
            and (same_layout_type or sim >= 0.60)
        ):
            return True

        # 文本很像 + 投影高度重合：处理 OCR 抖动框。
        if sim >= 0.86 and m["x_overlap"] >= 0.82 and m["y_overlap"] >= 0.82:
            return True

        return False

    @classmethod
    def _looks_like_inline_child(cls, formula_block: Block, text_block: Block) -> bool:
        """
        判断“小公式/小符号在大正文框内部”的情况。
        这类情况是误伤高发区，默认让二者共存。
        """
        m = get_overlap_metrics(formula_block.bbox, text_block.bbox)
        if m["inter"] <= 0:
            return False

        formula_area = box_area(formula_block.bbox)
        text_area = box_area(text_block.bbox)
        if formula_area <= 0 or text_area <= 0:
            return False

        formula_inside_text = m["ioa1"] >= 0.82 if formula_area <= text_area else m["ioa2"] >= 0.82
        small_vs_text = min(formula_area, text_area) / max(formula_area, text_area) <= cls.INLINE_AREA_RATIO_MAX
        text_is_sentence = cls._has_natural_language(str(text_block.content or ""))

        return bool(formula_inside_text and small_vs_text and text_is_sentence)

    @classmethod
    def _cross_type_duplicate(cls, a: Block, b: Block) -> bool:
        """跨类型只有在明显是同一目标的重复识别时才竞争。"""
        if not ((a.is_formula and b.is_text) or (a.is_text and b.is_formula)):
            return False

        formula_block = a if a.is_formula else b
        text_block = b if a.is_formula else a

        if cls._looks_like_inline_child(formula_block, text_block):
            return False

        m = get_overlap_metrics(a.bbox, b.bbox)
        if m["inter"] <= 0:
            return False

        text = str(text_block.content or "").strip()
        formula = str(formula_block.content or "").strip()
        text_math_heavy = cls._is_math_heavy(text)
        sim = cls._text_similarity(text, formula)

        # 几何上接近同一框，且 OCR 文本像公式/与 LaTeX 内容相似。
        same_target_geometry = (
                m["iou"] >= cls.CROSS_TYPE_IOU_DUP
                or (
                        m["io_min"] >= cls.CROSS_TYPE_IOA_DUP
                        and m["area_ratio"] >= 0.55
                        and m["center_dist_norm"] <= 0.24
                )
                or (
                    # 新增规则：专治 OCR 纵向漂移。
                    # 只要水平方向高度重合 (>= 0.85)，且垂直方向有一半以上的交集 (>= 0.50)，认定为同位竞争
                        m["x_overlap"] >= 0.85
                        and m["y_overlap"] >= 0.50
                        and m["area_ratio"] >= 0.40
                )
        )
        if same_target_geometry and (text_math_heavy or sim >= 0.50):
            return True

        # 文本完全落入公式框且是短数学噪声/空内容，通常是公式 OCR 伴生碎片。
        text_inside_formula = m["ioa1"] >= 0.90 if box_area(text_block.bbox) <= box_area(formula_block.bbox) else m["ioa2"] >= 0.90
        if text_inside_formula and not cls._has_natural_language(text) and (text_math_heavy or len(text) <= 6):
            return True

        return False

    @classmethod
    def _is_formula_rec_output(cls, block: Block) -> bool:
        """判断公式块是否来自公式识别阶段，而不是 merge 阶段伪转换。"""
        if not getattr(block, "is_formula", False):
            return False
        recognizer = str(getattr(getattr(block, "provenance", None), "recognizer", "") or "").lower()
        detector = str(getattr(getattr(block, "provenance", None), "detector", "") or "").lower()
        meta = cls._metadata(block)
        return bool(
            "formula_rec" in recognizer
            or meta.get("formula_recognized")
            or meta.get("layout_text_math_sent_to_formula_rec")
            or detector in {"layout_text_math", "ocr_recovered"}
        )

    @classmethod
    def _formula_candidate_priority(cls, block: Block) -> float:
        meta = cls._metadata(block)
        try:
            return float(meta.get("formula_candidate_priority", 0.0) or 0.0)
        except Exception:
            return 0.0

    @classmethod
    def _formula_rescue_mode(cls, block: Block) -> str:
        return str(cls._metadata(block).get("formula_rescue_mode", "") or "").lower()

    @classmethod
    def _formula_prose_penalty(cls, block: Block) -> float:
        """
        公式结果中的自然语言惩罚。

        仅用于处理“大抢救框包住小正确公式”的冲突，不参与一般公式排序。
        """
        text = str(getattr(block, "content", "") or "")
        if not text:
            return 0.0

        chinese_count = len(re.findall(r"[\u4e00-\u9fff]", text))
        stripped = re.sub(r"\\[A-Za-z]+", " ", text)
        stripped = re.sub(r"[{}_^&=+\-*/<>0-9]", " ", stripped)
        long_words = [
            w for w in re.findall(r"[A-Za-z]{4,}", stripped)
            if w.lower() not in {
                "begin", "end", "aligned", "array", "matrix",
                "limits", "mathrm", "mathbf", "text",
            }
        ]
        return chinese_count * 2.0 + len(long_words)
