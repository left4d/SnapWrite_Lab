"""Formula-recognition output normalization and Block conversion."""
from __future__ import annotations

import re
from common.schemas import Block
from ocr.adapter import FormulaAdapter
from .config import *
from .types import Candidate

class FormulaResultMixin:
    @staticmethod
    def _extract_formula_text_from_result(result) -> str:
        """从不同模型返回格式中尽量提取公式文本；只用于判断/补齐识别结果，不用于伪造。"""
        if result is None:
            return ""
        if isinstance(result, str):
            return result.strip()
        if isinstance(result, dict):
            for key in (
                "content", "latex", "formula", "text", "rec_text", "pred", "prediction",
                "result", "label", "output", "html", "markdown"
            ):
                val = result.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
                if isinstance(val, dict):
                    nested = FormulaResultMixin._extract_formula_text_from_result(val)
                    if nested:
                        return nested
                if isinstance(val, (list, tuple)):
                    for item in val:
                        nested = FormulaResultMixin._extract_formula_text_from_result(item)
                        if nested:
                            return nested
        if isinstance(result, (list, tuple)):
            for item in result:
                nested = FormulaResultMixin._extract_formula_text_from_result(item)
                if nested:
                    return nested
        return ""

    @staticmethod
    def _sanitize_formula_text(text: str, candidate: Candidate) -> str:
        """清理公式模型把中文题干一起识别进 LaTeX 的结果。

        对 OCR 分段/抢救候选，若字符串以数学表达式开头、随后出现中文，
        仅保留中文之前的数学前缀；同时移除模型偶发输出的 $ 分隔符。
        """
        value = str(text or "").replace("\u200b", "").strip()
        if not value:
            return ""

        if candidate.source.startswith("ocr"):
            first_cn = re.search(r"[\u4e00-\u9fff]", value)
            if first_cn and first_cn.start() > 0:
                prefix = value[:first_cn.start()].strip()
                has_math = bool(
                    re.search(r"\\(?:frac|sqrt|sum|int|pm|pi|omega|alpha|beta|gamma)\b", prefix)
                    or re.search(r"[=≈≤≥<>+\-*/^_]", prefix)
                )
                if has_math:
                    value = prefix

        # Block.content 存储裸 LaTeX，不应混入 Markdown/MathJax 的 $ 包围符。
        value = value.replace("$", "").strip()
        value = re.sub(r"^\\\[|\\\]$", "", value).strip()
        value = re.sub(r"^\\\(|\\\)$", "", value).strip()

        # 修正常见函数粘连：20cosqa -> 20\cos qa。
        value = re.sub(
            r"(?<!\\)(cos|sin|tan|log|ln|exp)(?=[A-Za-z(])",
            lambda m: "\\" + m.group(1) + " ",
            value,
        )
        return value.strip(" ;，。")

    @staticmethod
    def _formula_environment_is_balanced(latex: str) -> bool:
        begin_envs = re.findall(r"\\begin\s*\{([A-Za-z*]+)\}", latex or "")
        end_envs = re.findall(r"\\end\s*\{([A-Za-z*]+)\}", latex or "")
        return sorted(begin_envs) == sorted(end_envs)

    @classmethod
    def _formula_output_rejection_reason(cls, latex: str, candidate: Candidate) -> str:
        """
        拒绝公式模型的循环输出和明显损坏结果。

        一旦结果不可信就丢弃公式块，让正常 OCR 文本在 merge 阶段保留。
        """
        text = str(latex or "").strip()
        if not text:
            return "empty"

        # 普通公式保留较高硬上限；低优先级抢救框采用更严格上限。
        if len(text) > 5000:
            return "runaway_length"
        if (
            candidate.source in {"global_fallback", "ocr_math_rescue", "ocr_formula_canvas", "ocr_formula_segments", "ocr_local_formula_island"}
            and len(text) > FORMULA_REC_MAX_OUTPUT_LENGTH
        ):
            return "rescue_output_too_long"

        empty_text_count = len(re.findall(r"\\text\s*\{\s*\}", text))
        if empty_text_count > FORMULA_REC_MAX_EMPTY_TEXT_COMMANDS:
            return "repeated_empty_text"

        if re.search(r"(?:\\text\s*\{\s*\}){4,}", text):
            return "repeated_empty_text_sequence"
        if re.search(r"(?:\\(?:quad|cup|cap|mid)\s*){10,}", text):
            return "repeated_command_sequence"

        if text.count("{") != text.count("}"):
            return "unbalanced_braces"
        if not cls._formula_environment_is_balanced(text):
            return "unbalanced_environment"

        # global_fallback 本应是纯公式；大量裸中文说明表示整页误送。
        if candidate.source == "global_fallback":
            chinese_count = len(re.findall(r"[\u4e00-\u9fff]", text))
            if chinese_count >= 8:
                return "global_fallback_contains_prose"

        return ""

    @staticmethod
    def _candidate_result_is_empty(block: Block, result) -> bool:
        block_text = str(getattr(block, "content", "") or "").strip()
        raw_text = FormulaResultMixin._extract_formula_text_from_result(result)
        return not block_text and not raw_text

    def _to_blocks(self, results, candidates):
        """
        将公式识别结果转换为 Block。

        关键原则：只有 FormulaRec 真正给出了非空识别结果，才输出 formula block。
        layout_text_math 候选只是“送识别的候选框”，不能在这里或 merge 阶段伪造成公式。
        """
        original_bboxes = [c.bbox for c in candidates]
        parsed_blocks = FormulaAdapter.parse(results, original_bboxes)

        out_blocks = []
        for idx, (c, r) in enumerate(zip(candidates, results)):
            if idx >= len(parsed_blocks):
                continue
            b = parsed_blocks[idx]

            raw_text = self._extract_formula_text_from_result(r)
            parsed_text = str(getattr(b, "content", "") or "").strip()
            formula_text = self._sanitize_formula_text(parsed_text or raw_text, c)
            if formula_text:
                try:
                    b.content = formula_text
                except Exception:
                    pass

            # 识别结果为空时直接丢弃，避免产生 content="" 的空 formula。
            if FORMULA_REC_DROP_EMPTY_FORMULA_RESULTS and not formula_text:
                continue

            rejection_reason = self._formula_output_rejection_reason(formula_text, c)
            if rejection_reason:
                if FORMULA_REC_VERBOSE_TIMING:
                    print(
                        f"丢弃异常公式候选: source={c.source}, "
                        f"reason={rejection_reason}, bbox={c.bbox}"
                    )
                continue

            try:
                if c.source.startswith("ocr"):
                    b.provenance.detector = "ocr_recovered"
                elif c.source == "layout_text_math":
                    b.provenance.detector = "layout_text_math"
                else:
                    b.provenance.detector = "layout"
                b.provenance.recognizer = "formula_rec_hybrid"
                if isinstance(r, dict):
                    b.score = float(r.get("score", b.score))
                b.metadata.update({
                    "formula_candidate_source": c.source,
                    "formula_candidate_priority": float(c.priority),
                    "formula_rescue_mode": c.rescue_mode,
                    "formula_fragment_count": int(c.fragment_count),
                    "formula_math_score": float(c.math_score),
                    "formula_segments": c.segments,
                    "formula_stitch_mode": c.stitch_mode if c.segments else "",
                    "recognition_score": round(float(r.get("score", 0.0)), 4) if isinstance(r, dict) else 0.0,
                    "retry_pad_used": r.get("pad_factor", 1.0) if isinstance(r, dict) else 1.0,
                    "formula_recognized": True,
                    "empty_result_dropped": False,
                })
                if c.source == "layout_text_math":
                    b.metadata["layout_text_math_sent_to_formula_rec"] = True
                    try:
                        if "layout_text_math_formula_recognized" not in b.provenance.modifiers:
                            b.provenance.modifiers.append("layout_text_math_formula_recognized")
                    except Exception:
                        pass
            except Exception:
                pass
            out_blocks.append(b)
        return out_blocks
