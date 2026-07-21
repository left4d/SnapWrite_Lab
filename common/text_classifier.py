# text_classifier.py
"""Reusable lightweight text signals for OCR post-processing."""
from __future__ import annotations
import re
from difflib import SequenceMatcher
from typing import Optional


def norm_text(text: Optional[str]) -> str:
    if not text:
        return ""
    return "".join(str(text).split()).lower()


def text_similarity(a: Optional[str], b: Optional[str]) -> float:
    ta, tb = norm_text(a), norm_text(b)
    if not ta or not tb:
        return 0.0
    if ta == tb:
        return 1.0
    if len(ta) >= 4 and len(tb) >= 4 and (ta in tb or tb in ta):
        return min(len(ta), len(tb)) / max(len(ta), len(tb))
    return SequenceMatcher(None, ta, tb).ratio()


def is_math_heavy(text: str) -> bool:
    if not text:
        return False
    s = str(text).strip()
    if not s:
        return False
    if len(s) <= 2:
        return bool(re.search(r"[=+\-*/^_\\{}∑∫√≤≥≈∞]", s))

    math_symbols = set("∑∫∂√≈≤≥∞±×÷°+=*/<>^{}_\\|[]()")
    sym_count = sum(1 for char in s if char in math_symbols)
    superscript_pattern = bool(re.search(r"[a-zA-Z][²³¹⁰⁴⁵⁶⁷⁸⁹]", s))
    latex_command = bool(re.search(r"\\[a-zA-Z]+", s))
    equation_like = bool(re.search(r"[a-zA-Z0-9]\s*[=<>≤≥≈]\s*[a-zA-Z0-9\\]", s))
    density = sym_count / max(len(s), 1)

    return density > 0.14 or superscript_pattern or latex_command or equation_like


def has_natural_language(text: str) -> bool:
    s = str(text or "").strip()
    if not s:
        return False
    cjk = len(re.findall(r"[\u4e00-\u9fff]", s))
    alpha_words = len(re.findall(r"[A-Za-z]{3,}", s))
    return cjk >= 4 or alpha_words >= 3
