"""Pure text/code/formula scoring helpers.

This module has no model invocation and is suitable for unit tests.
"""
from __future__ import annotations
import re
from typing import List, Optional, Sequence
from common.common_utils import write_blocks_json
from .ocr_config import *

def save_as_json(output_path, blocks, merged_text=None):
    write_blocks_json(output_path, blocks, merged_text=merged_text, indent=OCR_JSON_INDENT)

def merge_blocks_to_text(blocks, merge_breaks=True):
    """普通文本智能折行；代码保留原始换行；公式占位块不参与正文拼接。"""
    if not merge_breaks:
        return "\n".join(str(b.content) for b in blocks if getattr(b, "content", None))

    merged_parts: List[str] = []
    text_buffer: List[str] = []

    def flush_text():
        if not text_buffer:
            return
        raw_text = "\n".join(text_buffer).replace("\r\n", "\n")
        raw_text = re.sub(r"\n{3,}", "\n\n", raw_text)
        paragraphs = re.split(r"\n{2,}", raw_text)
        paragraphs = [re.sub(r"(?<![。！？.!?;；])\n", " ", p) for p in paragraphs]
        merged_parts.append("\n\n".join(p.strip() for p in paragraphs if p.strip()))
        text_buffer.clear()

    for block in blocks:
        content = str(getattr(block, "content", "") or "").strip()
        if not content:
            continue

        if getattr(block, "is_code", False):
            flush_text()
            merged_parts.append(content)
        elif getattr(block, "is_formula", False) or getattr(block, "is_formula_recovered", False):
            flush_text()
        else:
            text_buffer.append(content)

    flush_text()
    return "\n".join(part for part in merged_parts if part)

def _text(s) -> str:
    return str(s or "").strip()

def _words(text: str) -> List[str]:
    return re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text)

def _symbol_count(text: str, chars: Sequence[str]) -> int:
    return sum(1 for ch in text if ch in chars)

def evaluate_code_score(text) -> int:
    """轻量代码评分。强代码直接高分；短数学表达式不会因为 x=1 被当代码。"""
    t = _text(text)
    if not t:
        return 0

    score = 0
    lower = t.lower()
    words = _words(t)

    if COMMENT_RE.search(t):
        return 100
    if STRONG_CODE_LINE_RE.search(t):
        score += 45

    keyword_hits = 0
    for w in words:
        wl = w.lower()
        if wl in CODE_KEYWORDS:
            keyword_hits += 1
            score += 24 if wl not in {"for", "if", "end", "int", "float", "double"} else 14
    if keyword_hits >= 2:
        score += 12

    func_calls = [m.group(0).replace("(", "").strip().lower() for m in FUNC_CALL_RE.finditer(t)]
    non_math_calls = [name for name in func_calls if len(name) >= 2 and name not in MATH_FUNCS]
    if non_math_calls:
        score += min(42, 18 * len(non_math_calls))
        if any(name in CODE_KEYWORDS for name in non_math_calls):
            score += 18

    assigns = ASSIGN_RE.findall(t)
    for a in assigns:
        var = re.split(r"=|<-", a)[0].strip()
        score += 18 if len(var) >= 2 else 5

    if INDEX_RE.search(t):
        score += 22
    if re.search(r"\b(?:true|false|null|none)\b", lower):
        score += 14
    if re.search(r"(?:==|!=|&&|\|\||\+=|-=|\*=|/=|::|->)", t):
        score += 12

    semicolon_count = t.count(";")
    comma_count = t.count(",")
    bracket_count = t.count("(") + t.count(")") + t.count("[") + t.count("]") + t.count("{") + t.count("}")
    score += min(24, semicolon_count * 8)
    if semicolon_count and (non_math_calls or assigns or keyword_hits):
        score += 10
    if comma_count >= 2 and bracket_count >= 2:
        score += 14

    if "\n" in t:
        lines = [ln.strip() for ln in t.splitlines() if ln.strip()]
        if sum(1 for ln in lines if evaluate_code_score(ln) >= OCR_CODE_MULTILINE_THRESHOLD) >= 2:
            score += 25

    return score

def looks_like_code(text_strip) -> bool:
    return evaluate_code_score(text_strip) >= OCR_CODE_STRONG_THRESHOLD

def looks_like_text(text_strip, total_chars: Optional[int] = None) -> bool:
    """普通正文过滤。只有在数学信号很弱时才判正文，避免吞掉行内公式。"""
    t = _text(text_strip)
    if not t:
        return True
    if total_chars is None:
        total_chars = len(t)
    if total_chars <= 0:
        return True

    math_signal = (
        _symbol_count(t, FORMULA_SYMBOLS)
        + _symbol_count(t, GREEK_LETTERS)
        + len(LATEX_COMMAND_RE.findall(t)) * 2
        + (1 if re.search(r"[A-Za-z0-9]\s*(?:=|≈|≤|≥|<|>)\s*[A-Za-z0-9]", t) else 0)
    )

    chinese_count = len(re.findall(r"[\u4e00-\u9fff]", t))
    if chinese_count / max(total_chars, 1) > OCR_TEXT_CHINESE_RATIO_THRESHOLD and math_signal == 0:
        return True

    words = re.findall(r"[A-Za-z]{3,}", t)
    normal_words = [w for w in words if w.lower() not in MATH_FUNCS and w.lower() not in CODE_KEYWORDS]
    word_chars = sum(len(w) for w in normal_words)
    operator_count = _symbol_count(t, MATH_OPERATORS) + _symbol_count(t, FORMULA_SYMBOLS)

    if total_chars >= 18 and word_chars / total_chars > OCR_TEXT_WORD_RATIO_THRESHOLD and operator_count <= OCR_TEXT_OPERATOR_MAX_FOR_PLAIN_TEXT and math_signal == 0:
        return True

    return False

def evaluate_formula_score(text_strip, threshold: Optional[int] = None) -> int:
    """疑似公式评分，返回分数；旧调用可继续把结果当 truthy 使用。"""
    t = _text(text_strip)
    if not t:
        return 0

    score = 0
    words = _words(t)
    lower_words = [w.lower() for w in words]

    strong_symbol_count = _symbol_count(t, FORMULA_SYMBOLS)
    greek_count = _symbol_count(t, GREEK_LETTERS)
    latex_cmd_count = len(LATEX_COMMAND_RE.findall(t))
    operator_count = _symbol_count(t, MATH_OPERATORS)
    digit_count = sum(ch.isdigit() for ch in t)
    single_letters = re.findall(r"\b[A-Za-z]\b", t)

    score += strong_symbol_count * 42
    score += greek_count * 18
    score += latex_cmd_count * 32
    score += min(36, operator_count * 7)

    if re.search(r"[A-Za-z0-9)}\]]\s*(?:=|≈|≤|≥|<|>)\s*[A-Za-z0-9({\[]", t):
        score += 24
    if re.search(r"[A-Za-z0-9)}\]]\s*[+\-*/]\s*[A-Za-z0-9({\[]", t):
        score += 16
    if re.search(r"[A-Za-z0-9)}\]]\s*(?:\^|_)\s*[A-Za-z0-9{]", t):
        score += 20
    if re.search(r"\b(?:sin|cos|tan|log|ln|lim|max|min|det|exp)\s*\(", t, re.IGNORECASE):
        score += 24
    if re.search(r"\\(?:frac|sqrt|sum|int|left|right|begin|end)\b", t):
        score += 30
    if re.search(r"\d+\s*/\s*\d+", t):
        score += 10

    score += min(20, len(single_letters) * 5)
    if digit_count and len(words) <= 2:
        score += 8

    long_words = [w for w in words if len(w) >= 4 and w.lower() not in MATH_FUNCS]
    if long_words and not strong_symbol_count and not latex_cmd_count and greek_count == 0:
        score -= min(30, 8 * len(long_words))
    if len(t) > 90 and strong_symbol_count == 0 and latex_cmd_count == 0:
        score -= 20

    return max(0, score)

def is_suspected_formula(text, score=1.0, threshold: Optional[int] = None) -> bool:
    t = _text(text)
    if not t:
        return False
    if threshold is None:
        threshold = OCR_FORMULA_THRESHOLD

    if looks_like_code(t):
        return False
    if looks_like_text(t, len(t)):
        return False

    formula_score = evaluate_formula_score(t)
    if formula_score >= threshold:
        return True

    try:
        model_score = float(score)
    except Exception:
        model_score = 1.0
    if model_score < OCR_FORMULA_LOW_MODEL_SCORE and formula_score >= max(OCR_FORMULA_WEAK_MIN_SCORE, threshold - OCR_FORMULA_WEAK_THRESHOLD_MARGIN):
        return bool(re.search(r"[=≈≤≥<>^_]|\\[A-Za-z]+|[∑∫√∞]", t))

    return False

def is_formula_related(block):
    if getattr(block, "is_code", False):
        return False
    if getattr(block, "is_formula_recovered", False) or getattr(block, "is_formula", False):
        return True
    if getattr(block, "is_text", False):
        return is_suspected_formula(getattr(block, "content", ""), getattr(block, "score", 1.0))
    return False
