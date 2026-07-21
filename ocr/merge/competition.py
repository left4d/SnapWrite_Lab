"""Collision/NMS behavior split by responsibility."""
from __future__ import annotations
from typing import Optional

from common.schemas import Block
import re
from common.text_classifier import has_natural_language, is_math_heavy, norm_text, text_similarity
from common.geometry_utils import box_area, get_overlap_metrics
from .context import BaseStage, DocumentContext

class FormulaCompetitionMixin:
    @classmethod
    def _whole_formula_competition(cls, a: Block, b: Block) -> Optional[Block]:
        """
        完整公式画布与局部公式块竞争。

        ocr_formula_canvas 是由整张二维公式的 OCR 碎片并集形成的候选。
        当它覆盖或包住 layout_text_math、tau、0 等局部结果时，应保留整体公式。
        """
        if not (
            getattr(a, "is_formula", False)
            and getattr(b, "is_formula", False)
            and getattr(a, "bbox", None)
            and getattr(b, "bbox", None)
        ):
            return None

        source_a = str(
            cls._metadata(a).get("formula_candidate_source", "") or ""
        )
        source_b = str(
            cls._metadata(b).get("formula_candidate_source", "") or ""
        )
        whole_sources = {"ocr_formula_canvas", "ocr_formula_segments", "global_formula_union", "ocr_local_formula_island"}

        if source_a not in whole_sources and source_b not in whole_sources:
            return None

        whole = a if source_a in whole_sources else b
        other = b if whole is a else a

        metrics = get_overlap_metrics(whole.bbox, other.bbox)
        inter = float(metrics.get("inter", 0.0) or 0.0)
        if inter <= 0:
            return None

        whole_area = box_area(whole.bbox)
        other_area = box_area(other.bbox)
        if whole_area <= 0 or other_area <= 0:
            return None

        other_cx = (other.bbox[0] + other.bbox[2]) / 2.0
        other_cy = (other.bbox[1] + other.bbox[3]) / 2.0
        other_center_inside = (
            whole.bbox[0] <= other_cx <= whole.bbox[2]
            and whole.bbox[1] <= other_cy <= whole.bbox[3]
        )
        overlap_other = inter / max(other_area, 1.0)

        whole_priority = cls._formula_candidate_priority(whole)
        other_priority = cls._formula_candidate_priority(other)

        if (
            whole_priority >= other_priority
            and (other_center_inside or overlap_other >= 0.45)
        ):
            return whole

        return None

    @classmethod
    def _rescue_formula_competition(cls, a: Block, b: Block) -> Optional[Block]:
        """
        处理 OCR rescue 公式之间的“外扩重影框”。

        典型情况：priority=1.2 的纵向大框包住 priority=1.5 的横向正确公式。
        返回胜者；无法可靠判断时返回 None。
        """
        if not (getattr(a, "is_formula", False) and getattr(b, "is_formula", False)):
            return None

        ma = cls._metadata(a)
        mb = cls._metadata(b)
        if ma.get("formula_candidate_source") != "ocr_math_rescue":
            return None
        if mb.get("formula_candidate_source") != "ocr_math_rescue":
            return None
        if not getattr(a, "bbox", None) or not getattr(b, "bbox", None):
            return None

        metrics = get_overlap_metrics(a.bbox, b.bbox)
        if metrics.get("inter", 0.0) <= 0:
            return None

        area_a = box_area(a.bbox)
        area_b = box_area(b.bbox)
        if area_a <= 0 or area_b <= 0:
            return None

        smaller = min(area_a, area_b)
        larger = max(area_a, area_b)
        containment = metrics.get("inter", 0.0) / max(smaller, 1.0)
        area_ratio = smaller / max(larger, 1.0)

        # 只处理明显的“大框包小框”；普通相邻/部分重叠公式不干预。
        if containment < 0.82 or area_ratio > 0.45:
            return None

        pa = cls._formula_candidate_priority(a)
        pb = cls._formula_candidate_priority(b)
        if abs(pa - pb) >= 0.05:
            return a if pa > pb else b

        mode_a = cls._formula_rescue_mode(a)
        mode_b = cls._formula_rescue_mode(b)
        if mode_a != mode_b:
            if mode_a == "horizontal" and mode_b == "vertical":
                return a
            if mode_b == "horizontal" and mode_a == "vertical":
                return b

        penalty_a = cls._formula_prose_penalty(a)
        penalty_b = cls._formula_prose_penalty(b)
        if abs(penalty_a - penalty_b) >= 2.0:
            return a if penalty_a < penalty_b else b

        return None

    @classmethod
    def _is_pathological_formula(cls, block: Block) -> bool:
        """
        识别并丢弃 FormulaRec 循环输出或整页误识别结果。

        即使旧 layout.json 已经含有坏公式，重新运行 merge_json.py
        也能恢复 OCR 正文。
        """
        if not getattr(block, "is_formula", False):
            return False

        text = str(getattr(block, "content", "") or "").strip()
        if not text:
            return False

        meta = cls._metadata(block)
        source = str(meta.get("formula_candidate_source", "") or "")
        empty_text_count = len(re.findall(r"\\text\s*\{\s*\}", text))
        begin_envs = sorted(re.findall(r"\\begin\s*\{([A-Za-z*]+)\}", text))
        end_envs = sorted(re.findall(r"\\end\s*\{([A-Za-z*]+)\}", text))

        if len(text) > 5000:
            return True
        if source in {"global_fallback", "ocr_math_rescue", "ocr_formula_canvas", "ocr_formula_segments", "ocr_local_formula_island"} and len(text) > 1800:
            return True
        if empty_text_count > 8:
            return True
        if re.search(r"(?:\\text\s*\{\s*\}){4,}", text):
            return True
        if re.search(r"(?:\\(?:quad|cup|cap|mid)\s*){10,}", text):
            return True
        if text.count("{") != text.count("}"):
            return True
        if begin_envs != end_envs:
            return True

        if source == "global_fallback":
            chinese_count = len(re.findall(r"[\u4e00-\u9fff]", text))
            if chinese_count >= 8:
                return True

        return False

    @classmethod
    def _ocr_text_can_be_absorbed_by_formula(cls, formula_block: Block, other: Block) -> bool:
        """
        公式只能吸收 OCR 数学碎片，不能吸收自然语言正文。
        """
        text = str(getattr(other, "content", "") or "").strip()
        if not text:
            return True

        if re.search(r"[\u4e00-\u9fff]", text):
            return False
        if cls._has_natural_language(text):
            return False

        source = str(
            cls._metadata(formula_block).get("formula_candidate_source", "") or ""
        )
        if source == "global_fallback" and not cls._is_math_heavy(text):
            return False

        if source == "ocr_local_formula_island":
            compact = re.sub(r"\s+", "", text)
            if len(compact) <= 14 and not re.search(r"[\u4e00-\u9fff]", text):
                return True

        return True

    @classmethod
    def _recognized_formula_should_absorb(cls, formula_block: Block, other: Block) -> bool:
        """真正由 FormulaRec 输出的公式块，可以吸收其内部 OCR 子碎片。"""
        if not cls._is_formula_rec_output(formula_block):
            return False

        # FormulaRec 公式之间必须进入公式竞争，不能把另一个公式当作 OCR 小碎片吸收。
        if getattr(other, "is_formula", False) and cls._is_formula_rec_output(other):
            return False

        if not getattr(formula_block, "bbox", None) or not getattr(other, "bbox", None):
            return False
        m = get_overlap_metrics(formula_block.bbox, other.bbox)
        if m["inter"] <= 0:
            return False

        formula_area = box_area(formula_block.bbox)
        other_area = box_area(other.bbox)
        if formula_area <= 0 or other_area <= 0:
            return False

        center_inside = cls._center_inside(other.bbox, formula_block.bbox, cls.LAYOUT_MATH_CHILD_CENTER_MARGIN)
        other_inside_formula = (m["ioa2"] >= 0.62) if formula_area >= other_area else (m["ioa1"] >= 0.62)
        much_smaller = other_area / max(formula_area, 1.0) <= 0.55

        # 只吸收 OCR 小碎片/空 layout 壳，不吸收相邻大段正文。
        other_detector = str(getattr(getattr(other, "provenance", None), "detector", "") or "").lower()
        other_is_ocr = "ocr" in other_detector
        other_is_empty_layout = cls._is_empty(other) and "layout" in other_detector

        if other_is_ocr and not cls._ocr_text_can_be_absorbed_by_formula(formula_block, other):
            return False

        source = str(
            cls._metadata(formula_block).get("formula_candidate_source", "") or ""
        )
        if source in {"ocr_formula_canvas", "ocr_formula_segments", "global_formula_union", "ocr_local_formula_island"} and other_is_empty_layout:
            covered_other = m["inter"] / max(other_area, 1.0)
            if center_inside or covered_other >= 0.45:
                return True

        return bool((other_is_ocr or other_is_empty_layout) and (center_inside or other_inside_formula) and much_smaller)

    @classmethod
    def _shell_should_absorb(cls, shell: Block, other: Block) -> bool:
        """被挽救的 layout 公式整框应压制其内部 OCR 碎片，防止被 NMS 删除或重复输出。"""
        if not cls._is_layout_math_shell(shell):
            return False
        if not getattr(shell, "bbox", None) or not getattr(other, "bbox", None):
            return False
        m = get_overlap_metrics(shell.bbox, other.bbox)
        if m["inter"] <= 0:
            return False
        shell_area = box_area(shell.bbox)
        other_area = box_area(other.bbox)
        if shell_area <= 0 or other_area <= 0:
            return False

        other_inside_shell = (m["ioa2"] >= 0.62) if shell_area >= other_area else (m["ioa1"] >= 0.62)
        center_inside = cls._center_inside(other.bbox, shell.bbox, cls.LAYOUT_MATH_CHILD_CENTER_MARGIN)
        much_smaller = other_area / max(shell_area, 1.0) <= 0.55

        # OCR 子碎片、单位标注、空框等都可以被公式壳吸收；相邻正文大块不吸收。
        return bool((other_inside_shell or center_inside) and much_smaller)

    @classmethod
    def _compete(cls, current: Block, kept: Block) -> str:
        """
        返回：keep_both / suppress_current / replace_kept。
        """
        if not current.bbox or not kept.bbox:
            return "keep_both"

        whole_winner = cls._whole_formula_competition(current, kept)
        if whole_winner is current:
            return "replace_kept"
        if whole_winner is kept:
            return "suppress_current"

        rescue_winner = cls._rescue_formula_competition(current, kept)
        if rescue_winner is current:
            return "replace_kept"
        if rescue_winner is kept:
            return "suppress_current"

        # 真正由 FormulaRec 输出的公式块，可以吸收其内部 OCR 碎片和原始空 layout 壳。
        if cls._recognized_formula_should_absorb(current, kept):
            return "replace_kept"
        if cls._recognized_formula_should_absorb(kept, current):
            return "suppress_current"

        # 兼容旧结果中的 layout_math_shell 标记，但新流程不再在 merge 阶段创建它。
        if cls._shell_should_absorb(current, kept):
            return "replace_kept"
        if cls._shell_should_absorb(kept, current):
            return "suppress_current"

        # 空内容只在与有内容块明显重叠时被压制；layout 公式壳例外。
        if cls._is_empty(current) and not cls._is_layout_math_shell(current) and not cls._is_empty(kept):
            if get_overlap_metrics(current.bbox, kept.bbox)["io_min"] >= 0.70:
                return "suppress_current"
        if cls._is_empty(kept) and not cls._is_layout_math_shell(kept) and not cls._is_empty(current):
            if get_overlap_metrics(current.bbox, kept.bbox)["io_min"] >= 0.70:
                return "replace_kept"

        duplicate = False
        if current.content_type == kept.content_type:
            duplicate = cls._same_type_duplicate(current, kept)
        else:
            duplicate = cls._cross_type_duplicate(current, kept)

        if not duplicate:
            return "keep_both"

        winner = cls._prefer(current, kept)
        return "replace_kept" if winner is current else "suppress_current"
