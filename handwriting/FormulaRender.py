"""Backward-compatible facade for formula rendering."""
from __future__ import annotations
from .formula_render.cache import load_font_cached, scan_variant_font_paths, load_variant_font_entry
from .formula_render.nodes import MathNode, Glyph, Line, MathGroup, Fraction, Root, Script
from .formula_render.mathjax import apply_transform, get_layout_from_mathjax, parse_svg_to_formula
from .formula_render.renderer import (
    Formula, WriterProfile, GlyphRenderer, StrokeRenderer, InkSimulator,
    GlyphCache, LineCache, compose_formula, render_latex_to_image,
)

__all__ = [
    "load_font_cached", "scan_variant_font_paths", "load_variant_font_entry",
    "MathNode", "Glyph", "Line", "MathGroup", "Fraction", "Root", "Script",
    "apply_transform", "get_layout_from_mathjax", "parse_svg_to_formula", "Formula", "WriterProfile",
    "GlyphRenderer", "StrokeRenderer", "InkSimulator", "GlyphCache", "LineCache",
    "compose_formula", "render_latex_to_image",
]
