"""Runtime configuration and lexical constants for OCR post-processing.

Environment variables override values loaded from handwriting.core.
"""
from __future__ import annotations
import os
import re
from typing import Dict
from common.common_utils import env_bool, env_int

from config.defaults import default_value


def _core_value(key: str, default):
    return default_value(key, default)

def _as_bool(value, default=False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "on"}
    return bool(default)


def _as_int(value, default=0) -> int:
    try:
        return int(value)
    except Exception:
        return int(default)


def _as_float(value, default=0.0) -> float:
    try:
        return float(value)
    except Exception:
        return float(default)


def _param_bool(env_name: str, core_key: str, default: bool) -> bool:
    if env_name in os.environ:
        return env_bool(env_name, default)
    return _as_bool(_core_value(core_key, default), default)


def _param_int(env_name: str, core_key: str, default: int) -> int:
    if env_name in os.environ:
        return env_int(env_name, default)
    return _as_int(_core_value(core_key, default), default)


def _param_float(env_name: str, core_key: str, default: float) -> float:
    if env_name in os.environ:
        return _as_float(os.environ.get(env_name), default)
    return _as_float(_core_value(core_key, default), default)


OCR_RECOVER_FORMULAS = _param_bool("OCR_RECOVER_FORMULAS", "ocr_recover_formulas", True)
OCR_MARK_CODE_CONTEXT = _param_bool("OCR_MARK_CODE_CONTEXT", "ocr_mark_code_context", True)
OCR_TEXT_MIN_SCORE = _param_float("OCR_TEXT_MIN_SCORE", "ocr_text_min_score", 0.0)
OCR_FORMULA_THRESHOLD = _param_int("OCR_FORMULA_THRESHOLD", "ocr_formula_threshold", 15)
OCR_FORMULA_STRONG_THRESHOLD = _param_int("OCR_FORMULA_STRONG_THRESHOLD", "ocr_formula_strong_threshold", 25)
OCR_FORMULA_MERGE_X = _param_float("OCR_FORMULA_MERGE_X", "ocr_formula_merge_x", 180.0)
OCR_FORMULA_MERGE_Y = _param_float("OCR_FORMULA_MERGE_Y", "ocr_formula_merge_y", 80.0)
OCR_FORMULA_SAME_LINE_OVERLAP_Y_RATIO = _param_float(
    "OCR_FORMULA_SAME_LINE_OVERLAP_Y_RATIO", "ocr_formula_same_line_overlap_y_ratio", 0.45
)
OCR_FORMULA_STACKED_OVERLAP_X_RATIO = _param_float(
    "OCR_FORMULA_STACKED_OVERLAP_X_RATIO", "ocr_formula_stacked_overlap_x_ratio", 0.25
)
OCR_FORMULA_COLLISION_IOA = _param_float("OCR_FORMULA_COLLISION_IOA", "ocr_formula_collision_ioa", 0.25)
OCR_FORMULA_LOW_MODEL_SCORE = _param_float("OCR_FORMULA_LOW_MODEL_SCORE", "ocr_formula_low_model_score", 0.72)
OCR_FORMULA_WEAK_MIN_SCORE = _param_int("OCR_FORMULA_WEAK_MIN_SCORE", "ocr_formula_weak_min_score", 26)
OCR_FORMULA_WEAK_THRESHOLD_MARGIN = _param_int(
    "OCR_FORMULA_WEAK_THRESHOLD_MARGIN", "ocr_formula_weak_threshold_margin", 8
)
OCR_JSON_INDENT = _param_int("OCR_JSON_INDENT", "ocr_json_indent", 2)

# 混合“正文 + 行内公式”拆分。先把一个大 OCR 文本框拆成正文块和数学块，
# 再把跨行公式的上行尾部、下行头部组合为一个候选。
OCR_SPLIT_MIXED_FORMULA_TEXT = _param_bool(
    "OCR_SPLIT_MIXED_FORMULA_TEXT", "ocr_split_mixed_formula_text", True
)
OCR_MIXED_FORMULA_MIN_SCORE = _param_int(
    "OCR_MIXED_FORMULA_MIN_SCORE", "ocr_mixed_formula_min_score", 12
)
OCR_FORMULA_WRAP_MAX_GAP_Y = _param_float(
    "OCR_FORMULA_WRAP_MAX_GAP_Y", "ocr_formula_wrap_max_gap_y", 95.0
)

OCR_CODE_STRONG_THRESHOLD = _param_int("OCR_CODE_STRONG_THRESHOLD", "ocr_code_strong_threshold", 34)
OCR_CODE_MULTILINE_THRESHOLD = _param_int("OCR_CODE_MULTILINE_THRESHOLD", "ocr_code_multiline_threshold", 28)
OCR_CODE_CONTEXT_THRESHOLD = _param_int("OCR_CODE_CONTEXT_THRESHOLD", "ocr_code_context_threshold", 20)
OCR_CODE_CONTEXT_LOOKAROUND = _param_int("OCR_CODE_CONTEXT_LOOKAROUND", "ocr_code_context_lookaround", 3)
OCR_CODE_CONTEXT_X_ALIGN = _param_float("OCR_CODE_CONTEXT_X_ALIGN", "ocr_code_context_x_align", 110.0)
OCR_CODE_CONTEXT_MIN_Y_GAP = _param_float("OCR_CODE_CONTEXT_MIN_Y_GAP", "ocr_code_context_min_y_gap", 42.0)
OCR_CODE_CONTEXT_HEIGHT_FACTOR = _param_float(
    "OCR_CODE_CONTEXT_HEIGHT_FACTOR", "ocr_code_context_height_factor", 2.2
)
OCR_TEXT_CHINESE_RATIO_THRESHOLD = _param_float(
    "OCR_TEXT_CHINESE_RATIO_THRESHOLD", "ocr_text_chinese_ratio_threshold", 0.45
)
OCR_TEXT_WORD_RATIO_THRESHOLD = _param_float("OCR_TEXT_WORD_RATIO_THRESHOLD", "ocr_text_word_ratio_threshold", 0.58)
OCR_TEXT_OPERATOR_MAX_FOR_PLAIN_TEXT = _param_int(
    "OCR_TEXT_OPERATOR_MAX_FOR_PLAIN_TEXT", "ocr_text_operator_max_for_plain_text", 1
)

FORMULA_SYMBOLS = set("∑∫∂√∞≈≠≤≥±∇∈∉∩∪∝⊂⊃∏⊕⊗×÷")
GREEK_LETTERS = set("αβγδεζηθικλμνξοπρστυφχψωΔΓΘΛΞΠΣΦΨΩ")
MATH_OPERATORS = set("+-*/=<>^_{}[]()|.,:;'−–—·⋅")
LATEX_COMMAND_RE = re.compile(r"\\[A-Za-z]+")

MATH_FUNCS = {
    "sin", "cos", "tan", "cot", "sec", "csc", "log", "ln", "lim", "max", "min",
    "det", "exp", "sup", "inf", "mod", "arg", "dim", "ker", "rank",
}

CODE_KEYWORDS = {
    "def", "return", "import", "from", "as", "class", "elif", "else", "try", "except",
    "finally", "with", "lambda", "yield", "pass", "none", "true", "false", "print", "range",
    "len", "open", "append", "split", "strip", "replace", "enumerate", "zip",
    "subplot", "imshow", "figure", "title", "hold", "plot", "axis", "grid", "legend",
    "fft", "fft2", "ifft", "ifft2", "abs", "angle", "real", "imag", "double", "uint8",
    "rgb2gray", "imread", "imwrite", "zeros", "ones", "size", "length", "meshgrid",
    "for", "end", "if", "elseif", "while", "switch", "case", "otherwise", "function",
    "include", "printf", "scanf", "void", "main", "int", "float", "double", "char",
    "public", "private", "static", "system", "println", "string", "vector", "cout", "cin",
}

STRONG_CODE_LINE_RE = re.compile(
    r"^\s*(?:#include\b|from\s+\w+\s+import\b|import\s+\w+\b|def\s+\w+\s*\(|class\s+\w+\b|"
    r"for\s+.+:|while\s+.+:|if\s+.+:|elif\s+.+:|else\s*:|try\s*:|except\b|return\b|function\b)",
    re.IGNORECASE,
)
COMMENT_RE = re.compile(r"^\s*(?://|/\*|\*\s+|#(?!\d)|%[^\d]?)")
FUNC_CALL_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\s*\(")
ASSIGN_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\s*(?:=|<-)(?!=)")
INDEX_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\s*(?:\[[^\]]+\]|\([^)]*[:,][^)]*\))")
