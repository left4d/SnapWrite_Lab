"""MathJax SVG parsing into domain nodes."""
from __future__ import annotations

import requests
import re
import math
import unicodedata
import xml.etree.ElementTree as ET
from typing import List, Tuple
from .cache import _fetch_mathjax_svg
from .nodes import MathNode, Glyph, Line, MathGroup, Fraction, Root, Script
from .profile import Formula

def _svg_tag(node) -> str:
    """Return SVG tag name without XML namespace."""
    return str(getattr(node, "tag", "") or "").split("}")[-1]


def _first_float(value, default: float = 0.0) -> float:
    """Parse the first float from an SVG numeric attribute.

    MathJax sometimes emits attributes such as x="0 500 1000" on text/tspan.
    The previous direct float(...) conversion fails on such values.
    """
    if value is None:
        return float(default)
    try:
        return float(value)
    except Exception:
        m = re.search(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", str(value))
        return float(m.group(0)) if m else float(default)


def _float_list(value) -> List[float]:
    if value is None:
        return []
    return [float(x) for x in re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", str(value))]


def _normalize_svg_text_char(ch: str) -> str:
    """Normalize text emitted by MathJax <text>/<tspan> nodes."""
    if ch == "\u00a0":
        return " "
    normalized = unicodedata.normalize('NFKC', ch)
    char_map = {
        '\u2212': '-', '\u2217': '*', '\u2206': '\u0394',
        '\u2146': 'd', '\u2147': 'e', '\u2148': 'i',
        '\u2014': '-', '\u2013': '-',
    }
    return char_map.get(normalized, normalized)


def _estimate_text_advance_units(ch: str) -> float:
    """Estimate SVG text advance in MathJax em units.

    Glyph nodes in this renderer are positioned in MathJax's 1000-unit em space
    before scaling by base_size / 1000.  For <text> nodes MathJax may provide a
    whole string instead of per-character data-c positions, so we synthesize
    per-character Glyph nodes with conservative advances.
    """
    if not ch:
        return 0.0
    if ch.isspace():
        return 280.0
    code = ord(ch)
    # CJK unified ideographs and common CJK punctuation are close to one em.
    if (0x4E00 <= code <= 0x9FFF) or (0x3400 <= code <= 0x4DBF) or (0x3000 <= code <= 0x303F) or (0xFF00 <= code <= 0xFFEF):
        return 900.0
    if ch in "()[]{}":
        return 360.0
    if ch in ":;,.，。：；、":
        return 300.0
    if ch in "+-=*/<>≈≤≥":
        return 560.0
    if ch.isdigit():
        return 520.0
    if ch.isascii() and ch.isalpha():
        return 540.0
    return 650.0


def _direct_text(node) -> str:
    """Get only direct text content for text-like SVG nodes.

    Child <tspan> nodes are parsed recursively, so using itertext() here would
    duplicate their content.
    """
    text = node.text or ""
    return text


# ==========================================
# 2. SVG 解析引擎 (保持不变)
# ==========================================

def apply_transform(transform_str, curr_x, curr_y, curr_scale, curr_rot):
    if not transform_str:
        return curr_x, curr_y, curr_scale, curr_rot
    matches = re.finditer(r'([a-zA-Z]+)\s*\(([^)]+)\)', transform_str)
    for match in matches:
        op = match.group(1).strip()
        args = [float(v) for v in re.split(r'[,\s]+', match.group(2).strip()) if v]
        if op == 'translate':
            dx = args[0]
            dy = args[1] if len(args) > 1 else 0.0
            curr_x += dx * curr_scale
            curr_y += dy * curr_scale
        elif op == 'scale':
            sx = args[0]
            curr_scale *= abs(sx)
        elif op == 'rotate':
            curr_rot += args[0]
        elif op == 'matrix':
            if len(args) >= 6:
                curr_x += args[4] * curr_scale
                curr_y += args[5] * curr_scale
                curr_scale *= abs(args[0])
    return curr_x, curr_y, curr_scale, curr_rot


def parse_svg_to_formula(svg_string, base_size=60):
    svg_string = re.sub(r' xmlns="[^"]+"', '', svg_string, count=1)
    root = ET.fromstring(svg_string)
    master_root = MathGroup()
    scale_factor = base_size / 1000.0

    def parse_node(node, parent_group: MathGroup,
                   current_x=0.0, current_y=0.0, current_scale=1.0, current_rot=0.0):
        if node.get('data-mml-node') == 'merror':
            return
        transform = node.get('transform', '')
        current_x, current_y, current_scale, current_rot = apply_transform(
            transform, current_x, current_y, current_scale, current_rot
        )
        offset_x = _first_float(node.get('x', 0.0)) * current_scale
        offset_y = _first_float(node.get('y', 0.0)) * current_scale
        local_x = current_x + offset_x
        local_y = current_y + offset_y
        mml_type = node.get('data-mml-node')
        current_group = parent_group
        if mml_type:
            if mml_type == 'mfrac':
                new_group = Fraction(parent=parent_group)
            elif mml_type in ('mroot', 'msqrt'):
                new_group = Root(parent=parent_group, root_type=mml_type)
            elif mml_type in ('msubsup', 'munderover', 'msub', 'msup', 'mover', 'munder'):
                new_group = Script(parent=parent_group, script_type=mml_type)
            else:
                new_group = MathGroup(parent=parent_group)
            parent_group.add_child(new_group)
            current_group = new_group

        tag_name = _svg_tag(node)

        if tag_name == 'rect':
            rx = _first_float(node.get('x', 0.0))
            ry = _first_float(node.get('y', 0.0))
            rw = _first_float(node.get('width', 0.0))
            rh = _first_float(node.get('height', 0.0))
            line_x = (current_x + rx * current_scale) * scale_factor
            line_y = (current_y + ry * current_scale) * scale_factor
            line_w = (rw * current_scale) * scale_factor
            line_h = (rh * current_scale) * scale_factor
            line_node = Line(
                x=line_x, y=line_y,
                width=line_w, height=line_h,
                rotation=current_rot,
                parent=current_group
            )
            current_group.add_child(line_node)

        # MathJax may emit ordinary text (especially CJK or \text{...} content)
        # as <text>/<tspan> instead of glyph paths with data-c.  Older logic
        # skipped these nodes, so content such as "单位: W" disappeared.
        if tag_name in {'text', 'tspan'}:
            direct = _direct_text(node)
            if direct:
                # SVG x/y may be lists; use the first as the start position and
                # allow dx/dy to shift the text run.  Per-character dx is not
                # required for this renderer, because we synthesize advances.
                dx_values = _float_list(node.get('dx'))
                dy_values = _float_list(node.get('dy'))
                text_x = local_x + (dx_values[0] * current_scale if dx_values else 0.0)
                text_y = local_y + (dy_values[0] * current_scale if dy_values else 0.0)
                cursor_x = text_x

                for raw_ch in direct:
                    normal_ch = _normalize_svg_text_char(raw_ch)
                    advance = _estimate_text_advance_units(normal_ch) * current_scale
                    if normal_ch and not normal_ch.isspace():
                        glyph_node = Glyph(
                            char=normal_ch,
                            x=cursor_x * scale_factor,
                            y=text_y * scale_factor,
                            scale=current_scale,
                            rotation=current_rot,
                            parent=current_group,
                        )
                        current_group.add_child(glyph_node)
                    cursor_x += advance

        if 'data-c' in node.attrib:
            hex_str = node.attrib['data-c']
            raw_char = chr(int(hex_str, 16))
            preserve_chars = {'∬', '∭', '∯', '∰'}
            if raw_char in preserve_chars:
                normal_char = raw_char
            else:
                normal_char = unicodedata.normalize('NFKC', raw_char)
            char_map = {
                '\u2212': '-', '\u2217': '*', '\u2206': '\u0394',
                '\u2146': 'd', '\u2147': 'e', '\u2148': 'i',
                '\u2014': '-',
            }
            normal_char = char_map.get(normal_char, normal_char)
            ignore_chars = {'\u00af', '\u203e', '\u23b7', '\u23d0', '\u23a0', '\u23ae', '\u23af', '\u2013'}
            is_stretched_line = (normal_char == '-' and current_scale > 2.5)
            if normal_char not in ignore_chars and not is_stretched_line:
                render_x = local_x
                render_y = local_y
                render_scale = current_scale
                if normal_char == '√':
                    render_x -= current_scale * 240.0
                    render_scale *= 1.3
                    render_y -= current_scale * 500.0
                glyph_node = Glyph(
                    char=normal_char,
                    x=render_x * scale_factor,
                    y=render_y * scale_factor,
                    scale=render_scale,
                    rotation=current_rot,
                    parent=current_group
                )
                current_group.add_child(glyph_node)

        for child in node:
            parse_node(child, current_group, current_x, current_y, current_scale, current_rot)

    parse_node(root, master_root)
    master_root.resolve_layout()
    master_root.do_layout(base_size)
    return Formula(master_root)


def get_layout_from_mathjax(latex_str, base_size=60):
    """Get formula layout from the resident MathJax HTTP service.

    Optimizations:
    - reuse a requests.Session, avoiding connection setup overhead;
    - cache successful SVG strings by latex text, avoiding repeated MathJax
      conversion for identical formulas.
    """
    try:
        svg_string = _fetch_mathjax_svg(latex_str)
        return parse_svg_to_formula(svg_string, base_size=base_size)
    except requests.exceptions.ConnectionError:
        print("❌ 致命错误: 无法连接到 MathJax 服务。请先在终端执行 `node render_server.js` 启动服务！")
        return None
    except requests.exceptions.Timeout:
        print("❌ 渲染超时：Node 服务未响应。")
        return None
    except RuntimeError as e:
        print(f"❌ MathJax 服务端渲染报错: {e}")
        return None
    except Exception as e:
        print(f"❌ 请求本地渲染服务时发生未知错误: {e}")
        return None
