# formula_utils.py
"""Shared formula recognition parsing and validation helpers."""
from typing import Any, Tuple

from common.common_utils import safe_float
from common.validation import ValidationResult
from common.text_fixer import clean_formula_string, math_text_parser_check


def extract_formula_result(res: Any) -> Tuple[str, float]:
    """Normalize Paddle formula-recognizer outputs to (text, score)."""
    text, score = "", 0.0
    if not res:
        return text, score

    if isinstance(res, dict):
        if res.get("formula_res_list"):
            first = res["formula_res_list"][0]
            text = first.get("rec_formula", first.get("text", ""))
            score = first.get("score", res.get("score", 1.0))
        elif "rec_formula" in res:
            text = res.get("rec_formula", "")
            score = res.get("score", 1.0)
        elif "text" in res:
            text = res.get("text", "")
            score = res.get("score", 1.0)
    elif isinstance(res, (tuple, list)):
        if len(res) > 0 and isinstance(res[0], dict):
            text = res[0].get("rec_formula", res[0].get("text", ""))
            score = res[0].get("score", 1.0)
        elif len(res) >= 2 and isinstance(res[1], (float, int)):
            text = str(res[0])
            score = res[1]
        elif len(res) > 0:
            text = str(res[0])
            score = 1.0
    else:
        text = getattr(res, "text", None)
        score = getattr(res, "score", None)
        if text is None:
            text = str(res)
        if score is None:
            score = 1.0

    return str(text or ""), safe_float(score, 0.0, min_value=0.0, max_value=1.0)


def validate_formula_result(res: Any) -> ValidationResult:
    """Validate raw formula result, clean OCR artifacts, and decide retry."""
    raw_text, score = extract_formula_result(res)
    raw_strip = raw_text.strip()

    is_hallucination = (
        "???" in raw_text
        or raw_strip in {"\\frac", "\\sqrt", "\\sum", "\\int"}
        or len(raw_strip) > 240
    )
    is_valid = math_text_parser_check(raw_text) if not is_hallucination else False
    cleaned_text = clean_formula_string(raw_text)

    # Some outputs become valid only after light regex repair; keep them and avoid
    # unnecessary re-crops when the repaired expression is structurally sound.
    repaired_valid = math_text_parser_check(cleaned_text)
    final_valid = bool(is_valid or repaired_valid)

    return ValidationResult(
        valid=final_valid,
        score=score,
        text=cleaned_text,
        retry=not final_valid,
        reason="ok" if final_valid else "syntax_error",
        quality=score if final_valid else 0.0,
        normalized_text=cleaned_text,
        metadata={"raw_valid": bool(is_valid), "repaired_valid": bool(repaired_valid)},
    )
