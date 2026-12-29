"""Page layout engine."""
from __future__ import annotations
import math
import random

from .layout_config import _clamp, _param_float
from .effects import (
    baseline_wave_offset,
    read_range,
    sample_positive_amplitude,
)

class LayoutEngine:
    def __init__(self, page_width, page_height, margins=None, default_font_size=35, default_line_spacing=None):
        self.page_width = page_width
        self.page_height = page_height

        margins = margins or {}
        self.margin_left = margins.get('left', 50)
        self.margin_right = margins.get('right', 50)
        self.margin_top = margins.get('top', 50)
        self.margin_bottom = margins.get('bottom', 50)

        self.max_content_width = page_width - self.margin_left - self.margin_right

        self.default_font_size = default_font_size
        # 🌟 修改点：如果外部传了行距配置，用配置值；没传才用 1.5 倍字号兜底
        if default_line_spacing is not None:
            self.default_line_spacing = int(default_line_spacing)
        else:
            self.default_line_spacing = int(default_font_size * 1.5)

    # def _get_char_width(self, char):
    #     if '\u4e00' <= char <= '\u9fff':
    #         return self.default_font_size
    #     return self.default_font_size // 2
    #
    # def _get_char_baseline(self):
    #     return int(self.default_font_size * 0.8)

    def arrange(self, block_objects):
        current_x = self.margin_left
        current_y = self.margin_top
        current_page = 0

        line_buffer = []

        for block in block_objects:
            # 从块对象读取排版标记（由 Latex.py 设置）
            is_new_paragraph = getattr(block, 'is_new_paragraph', False)
            is_display_formula = getattr(block, 'is_display_formula', False)

            if getattr(block, "content_type", None) == "table" and hasattr(block, "place"):
                current_y, current_page = self._flush_line(line_buffer, current_y, current_page)
                current_y, current_page = block.place(self, current_y, current_page)
                current_x = self.margin_left
                continue

            if is_new_paragraph:
                current_y, current_page = self._flush_line(line_buffer, current_y, current_page)
                current_y += self.default_line_spacing * 0.8
                current_x = self.margin_left + self.default_font_size * 2

            if is_display_formula:
                current_y, current_page = self._flush_line(line_buffer, current_y, current_page)

                block.layout_width = block.width
                block.layout_height = block.height
                if block.layout_width > self.max_content_width:
                    scale = self.max_content_width / block.layout_width
                    block.layout_width = int(block.layout_width * scale)
                    block.layout_height = int(block.layout_height * scale)
                else:
                    scale = 1.0

                needed_height = block.layout_height + self.default_line_spacing

                if current_y + needed_height > self.page_height - self.margin_bottom:
                    current_page += 1
                    current_y = self.margin_top

                current_y += self.default_line_spacing * 0.5
                centered_x = self.margin_left + (self.max_content_width - block.layout_width) // 2

                block.x = centered_x
                block.y = current_y
                block.page_index = current_page
                block.scale_factor = scale

                current_y += block.layout_height + self.default_line_spacing * 0.5
                current_x = self.margin_left
                continue

            # ---------- 普通行内元素（公式或文字） ----------
            # 使用 content_type 判断类型
            if block.is_formula:
                hw_params = block.hw_params or {}
                # rate 只允许用于最终整图 resize，不能参与这里的排版与换行。
                x_sigma = _param_float(hw_params, "default_perturb_x_sigma", 0.0)
                y_sigma = _param_float(hw_params, "default_perturb_y_sigma", 0.0)
                word_spacing = _param_float(hw_params, "default_word_spacing", 0.0)
                word_spacing_sigma = _param_float(hw_params, "default_word_spacing_sigma", 0.0)
                y_offset_limit_ratio = _param_float(hw_params, "default_y_offset_limit_ratio", 0.15)
                formula_x_offset_limit_ratio = _param_float(hw_params, "default_formula_x_offset_limit_ratio", 0.3)

                block.scale_factor = 1.0
                block.layout_width = block.width
                block.layout_height = block.height
                block.layout_baseline = block.baseline

                if block.layout_width > self.max_content_width:
                    block.scale_factor = self.max_content_width / block.layout_width
                    block.layout_width = int(block.layout_width * block.scale_factor)
                    block.layout_height = int(block.layout_height * block.scale_factor)
                    block.layout_baseline = int(block.layout_baseline * block.scale_factor)

                offset_x = random.gauss(0, x_sigma)
                offset_y = random.gauss(0, y_sigma)
                max_y_offset = self.default_line_spacing * y_offset_limit_ratio
                offset_y = _clamp(offset_y, -max_y_offset, max_y_offset)
                max_x_offset = self.default_font_size * formula_x_offset_limit_ratio
                offset_x = _clamp(offset_x, -max_x_offset, max_x_offset)

                cur_word_spacing = random.gauss(word_spacing, word_spacing_sigma)
                cur_word_spacing = max(word_spacing * 0.3, cur_word_spacing)

                if current_x + block.layout_width + cur_word_spacing > self.margin_left + self.max_content_width:
                    current_y, current_page = self._flush_line(line_buffer, current_y, current_page)
                    current_x = self.margin_left
                    line_buffer = []

                line_buffer.append({
                    "type": "formula",
                    "obj": block,
                    "width": block.layout_width,
                    "height": block.layout_height,
                    "baseline": block.layout_baseline,
                    "rel_x": current_x + offset_x,
                    "offset_y": offset_y
                })

                current_x += block.layout_width + cur_word_spacing

            elif block.is_text:
                block.chars_positions = []
                hw_params = block.hw_params or {}
                # rate 只允许用于最终整图 resize，不能参与这里的排版与换行。
                base_spacing = _param_float(hw_params, "default_word_spacing", 0.0)
                spacing_sigma = _param_float(hw_params, "default_word_spacing_sigma", 0.0)
                x_sigma = _param_float(hw_params, "default_perturb_x_sigma", 0.0)
                y_sigma = _param_float(hw_params, "default_perturb_y_sigma", 0.0)
                y_offset_limit_ratio = _param_float(hw_params, "default_y_offset_limit_ratio", 0.15)
                chinese_x_offset_limit_ratio = _param_float(hw_params, "default_chinese_x_offset_limit_ratio", 0.3)
                english_x_sigma_scale = _param_float(hw_params, "default_english_x_sigma_scale", 0.15)
                english_x_offset_limit_ratio = _param_float(hw_params, "default_english_x_offset_limit_ratio", 0.08)
                english_advance_extra_ratio = _param_float(hw_params, "default_english_advance_extra_ratio", 0.18)
                spacing_velocity_sigma_scale = _param_float(hw_params, "default_spacing_velocity_sigma_scale", 0.2)
                spacing_velocity_decay = _param_float(hw_params, "default_spacing_velocity_decay", 0.85)
                spacing_return_strength = _param_float(hw_params, "default_spacing_return_strength", 0.03)
                spacing_sigma_clamp = _param_float(hw_params, "default_spacing_sigma_clamp", 2.0)

                # 🌟 新增：从参数字典读取避头尾规则
                start_chars = hw_params.get("default_start_chars", "“（[<")
                end_chars = hw_params.get("default_end_chars", "，。; ；,")

                current_spacing = random.gauss(base_spacing, spacing_sigma * 0.5)
                velocity = 0.0


                for char_info in block.rendered_chars:
                    char = char_info["char"]

                    if char == '\n':
                        current_y, current_page = self._flush_line(line_buffer, current_y, current_page)
                        current_x = self.margin_left
                        line_buffer = []
                        velocity = 0.0
                        continue

                    #
                    char_w = char_info.get("width", self.default_font_size)
                    char_advance = char_info.get("advance", char_w)
                    ink_left = char_info.get("ink_left", 0)
                    ink_top = char_info.get("ink_top", 0)

                    # 依然让肌肉波动引擎在后台空转，保证中英混排时汉字不会出现突兀的断层
                    velocity += random.gauss(0, spacing_sigma * spacing_velocity_sigma_scale)
                    velocity *= spacing_velocity_decay
                    current_spacing += velocity
                    current_spacing += (base_spacing - current_spacing) * spacing_return_strength

                    max_allowed = base_spacing + spacing_sigma * spacing_sigma_clamp
                    min_allowed = max(base_spacing - spacing_sigma * spacing_sigma_clamp, -(self.default_font_size * 0.15))
                    current_spacing = _clamp(current_spacing, min_allowed, max_allowed)

                    # 🌟 核心：中英文排版策略彻底分离
                    is_english = len(char.encode('utf-8')) == 1

                    if is_english:
                        # 英文/数字：补偿排版推进宽度，并将字距【严格固定】为 core.py 的默认值
                        # 修复1：将默认补偿从 0.15 稍微加大到 0.18，设立更严的最小字距基准
                        char_advance += self.default_font_size * english_advance_extra_ratio
                        applied_spacing = base_spacing

                        # 修复2：大幅减小英文的左右随机抖动幅度与上限，防止物理位移导致的叠字
                        current_x_sigma = x_sigma * english_x_sigma_scale
                        current_max_x_offset = self.default_font_size * english_x_offset_limit_ratio
                    else:
                        # 汉字：应用带有自然波动感的手写字距
                        applied_spacing = current_spacing

                        # 汉字保持原有的自然抖动幅度
                        current_x_sigma = x_sigma
                        current_max_x_offset = self.default_font_size * chinese_x_offset_limit_ratio

                    logical_x = current_x
                    rel_x = logical_x

                    # 智能避头尾换行检测
                    is_overflow = logical_x + char_advance > self.margin_left + self.max_content_width

                    if is_overflow:
                        # 【避头规则】如果超出边界，但当前字符是结束标点，强行不换行，允许它挂在行尾（手写常态）
                        if char in end_chars:
                            is_overflow = False

                    # 【避尾规则】如果没超边界，但距离行尾不到 1.5 个字宽，且当前是起始标点，提前换行
                    distance_to_margin = (self.margin_left + self.max_content_width) - logical_x
                    if not is_overflow and 0 < distance_to_margin < self.default_font_size * 1.5:
                        if char in start_chars:
                            is_overflow = True

                    if is_overflow:
                        current_y, current_page = self._flush_line(line_buffer, current_y, current_page)
                        current_x = self.margin_left
                        line_buffer = []

                        logical_x = current_x
                        rel_x = logical_x
                        velocity = 0.0


                    # 🌟 最终叠加：使用我们刚刚判定好的 applied_spacing
                    advance_x = char_advance + applied_spacing

                    # 🌟 使用前面分配好的专属 x_sigma 和 max_x_offset 计算最终抖动
                    offset_x = random.gauss(0, current_x_sigma)
                    offset_y = random.gauss(0, y_sigma)
                    max_y_offset = self.default_line_spacing * y_offset_limit_ratio
                    offset_y = _clamp(offset_y, -max_y_offset, max_y_offset)

                    # 左右抖动限幅器
                    offset_x = _clamp(offset_x, -current_max_x_offset, current_max_x_offset)

                    line_buffer.append({
                        "type": "char",
                        "char": char,
                        "img": char_info["img"],
                        "obj": block,
                        "width": char_w,
                        "height": char_info["height"],
                        "baseline": char_info["baseline"],
                        "ink_left": ink_left,
                        "ink_top": ink_top,
                        "rel_x": rel_x + offset_x,
                        "offset_y": offset_y
                    })

                    current_x = logical_x + advance_x

        if line_buffer:
            self._flush_line(line_buffer, current_y, current_page)

    def _flush_line(self, line_buffer, current_y, current_page):
        if not line_buffer:
            return current_y, current_page

        max_ascent = max(item["baseline"] for item in line_buffer)
        max_descent = max((item["height"] - item["baseline"]) for item in line_buffer)
        line_height = max_ascent + max_descent
        line_height = max(line_height, self.default_line_spacing)

        if current_y + line_height > self.page_height - self.margin_bottom:
            current_page += 1
            current_y = self.margin_top

        absolute_baseline_y = current_y + max_ascent

        # Apply one coherent wave to the complete visual line.  Previously these
        # UI parameters were only consumed by formula rendering.
        first_obj = line_buffer[0].get("obj")
        hw_params = getattr(first_obj, "hw_params", None) or {}
        wave_strength = _param_float(hw_params, "default_baseline_wave_amp_sigma", 0.0)
        wave_amplitude = sample_positive_amplitude(wave_strength)
        wave_min, wave_max = read_range(
            hw_params, "default_baseline_wave_freq_range", (0.01, 0.03)
        )
        wave_frequency = random.uniform(wave_min, wave_max)
        wave_phase = random.uniform(0.0, 2.0 * math.pi)
        line_origin_x = min(float(item.get("rel_x", 0.0)) for item in line_buffer)

        for item in line_buffer:
            if item["type"] == "formula":
                final_x = item["rel_x"]
                wave_y = baseline_wave_offset(
                    item["rel_x"], origin_x=line_origin_x, amplitude=wave_amplitude,
                    frequency=wave_frequency, phase=wave_phase,
                )
                final_y = absolute_baseline_y - item["baseline"] + item.get("offset_y", 0) + wave_y
                item["obj"].x = final_x
                item["obj"].y = final_y
                item["obj"].page_index = current_page

            elif item["type"] == "char":
                logical_x = item["rel_x"]
                wave_y = baseline_wave_offset(
                    logical_x, origin_x=line_origin_x, amplitude=wave_amplitude,
                    frequency=wave_frequency, phase=wave_phase,
                )
                logical_y = absolute_baseline_y - item["baseline"] + item.get("offset_y", 0) + wave_y

                paste_x = logical_x + item["ink_left"]
                paste_y = logical_y + item["ink_top"]

                item["obj"].chars_positions.append((
                    current_page,
                    item["char"],
                    item["img"],
                    paste_x,
                    paste_y
                ))

        line_buffer.clear()
        return current_y + line_height, current_page
