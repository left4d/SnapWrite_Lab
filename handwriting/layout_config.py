"""Conversion from UI parameters to layout-space parameters."""
from __future__ import annotations

def _param_float(params, key, default):
    try:
        return float(params.get(key, default))
    except Exception:
        return float(default)


def _clamp(value, lo, hi):
    return max(lo, min(hi, value))


def _as_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return float(default)


def _as_int_px(value, default=0):
    return max(1, int(round(_as_float(value, default))))


def _build_layout_params(hw_params):
    """把界面输入换算为“排版期参数”。

    规则：
    1. rate 只用于最终整图放大，不参与字符渲染、字距、换行判断。
    2. 宽高输入值就是排版期画布宽高；最终图片宽高 = 输入宽高 * rate。
    3. 字号、行距、留白、字距等界面输入值 * 10 是最终图片上的像素；
       因为最终还要整图放大 rate 倍，所以排版期要除以 rate。
    """
    params = dict(hw_params or {})
    rate = max(_as_float(params.get("rate", 1.0), 1.0), 0.0001)
    params["_output_rate"] = rate

    # 关键：传给 Latex.py / FormulaRender.py / LayoutEngine 的 rate 固定为 1，
    # 避免 rate 参与字形渲染、扰动、字距和换行计算。
    params["rate"] = 1.0

    # 用户输入的宽高就是排版期画布宽高，最终由 handwriting.layout 的页面保存阶段统一 resize。
    params["default_paper_x"] = _as_int_px(params.get("default_paper_x", 1600), 1600)
    params["default_paper_y"] = _as_int_px(params.get("default_paper_y", 2400), 2400)

    # 这些值的用户语义：输入值 * 10 = 最终图片像素。
    # 排版期像素 = 最终像素 / rate。
    final_px_keys = [
        "default_font_size",
        "default_line_spacing",
        "default_top_margin",
        "default_bottom_margin",
        "default_left_margin",
        "default_right_margin",
        "default_word_spacing",
        "default_line_spacing_sigma",
        "default_font_size_sigma",
        "default_word_spacing_sigma",
        "default_perturb_x_sigma",
        "default_perturb_y_sigma",
        "default_baseline_wave_amp_sigma",
    ]
    for key in final_px_keys:
        if key in params:
            params[key] = _as_float(params[key], 0.0) * 10.0 / rate

    # 最低保护，避免字号/行距被四舍五入到 0。
    params["default_font_size"] = max(1.0, _as_float(params.get("default_font_size", 35), 35))
    params["default_line_spacing"] = max(1.0, _as_float(params.get("default_line_spacing", params["default_font_size"] * 1.5), params["default_font_size"] * 1.5))

    return params
