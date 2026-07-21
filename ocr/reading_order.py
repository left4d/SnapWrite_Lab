from __future__ import annotations
# reading_order.py
import statistics
from typing import List
from common.schemas import Block


def sort_blocks_by_reading_order(blocks: List[Block]) -> List[Block]:
    """
    按阅读顺序排序，并注入 line_id、is_new_paragraph、is_display_formula 到 layout_info
    （此处保持原有逻辑不变，用于基础的一维物理流行构建）
    """
    if not blocks:
        return blocks

    heights = [b.bbox[3] - b.bbox[1] for b in blocks if b.bbox]
    avg_height = statistics.median(heights) if heights else 30.0

    enriched = []
    for b in blocks:
        x1, y1, x2, y2 = b.bbox
        yc = (y1 + y2) / 2.0
        xc = (x1 + x2) / 2.0
        width = x2 - x1
        enriched.append({"block": b, "yc": yc, "xc": xc, "w": width, "left": x1, "right": x2})

    enriched.sort(key=lambda item: (item["yc"], item["xc"]))

    rows = []
    current_row = []
    current_y_threshold = None
    for item in enriched:
        if current_y_threshold is None:
            current_y_threshold = item["yc"] + avg_height * 0.6
            current_row.append(item)
        elif item["yc"] <= current_y_threshold:
            current_row.append(item)
        else:
            rows.append(current_row)
            current_row = [item]
            current_y_threshold = item["yc"] + avg_height * 0.6
    if current_row:
        rows.append(current_row)

    if not rows:
        return blocks

    all_lefts = sorted([item["left"] for r in rows for item in r])
    all_rights = sorted([item["right"] for r in rows for item in r])
    k = max(1, len(all_lefts) // 10)
    page_left = sum(all_lefts[:k]) / k
    page_right = sum(all_rights[-k:]) / k
    page_content_width = page_right - page_left if page_right > page_left else 1600

    WEIGHT_GAP = 1.1
    WEIGHT_PREV_EMPTY = 1.8
    WEIGHT_INDENT = 1.5
    WEIGHT_PUNCT = 1.0
    PARAGRAPH_THRESHOLD = 1.5

    final_blocks = []
    last_row_y = None
    last_row_right = None
    last_row_end_char = ""

    for row_idx, row in enumerate(rows):
        row.sort(key=lambda item: item["xc"])
        is_new_paragraph = False
        row_y = sum(item["yc"] for item in row) / len(row)
        row_left = row[0]["left"]
        row_right = row[-1]["right"]

        if row_idx > 0:
            paragraph_score = 0.0
            if last_row_y is not None:
                line_gap = row_y - last_row_y
                if line_gap > avg_height * 1.3:
                    paragraph_score += ((line_gap / avg_height / 1.2) - 1) * WEIGHT_GAP
            if last_row_right is not None:
                prev_blank = page_right - last_row_right
                if prev_blank > page_content_width * 0.08:
                    paragraph_score += (prev_blank / page_content_width) * WEIGHT_PREV_EMPTY
            indent_width = row_left - page_left
            if indent_width > avg_height * 0.8:
                paragraph_score += (indent_width / avg_height) * WEIGHT_INDENT
            if last_row_end_char in ['。', '！', '？', '：', ':']:
                paragraph_score += WEIGHT_PUNCT

            if paragraph_score >= PARAGRAPH_THRESHOLD:
                is_new_paragraph = True

        last_block = row[-1]["block"]
        content_text = last_block.content or ""
        content_text = content_text.strip() if content_text else ""
        last_row_end_char = content_text[-1] if content_text else ""
        last_row_y = row_y
        last_row_right = row_right

        for i, item in enumerate(row):
            block = item["block"]
            block.layout_info.line_id = row_idx
            block.layout_info.is_new_paragraph = (i == 0 and is_new_paragraph)

            is_formula = block.is_formula
            is_wide = item["w"] > (page_content_width * 0.4)
            is_alone = len(row) == 1

            if is_formula and (is_wide or is_alone):
                block.layout_info.is_display_formula = True
                block.upgrade_to_display_formula()

            final_blocks.append(block)

    return final_blocks


def build_dual_track_flow(blocks: List[Block]) -> List[Block]:
    """
    双轨流融合重构版：
    1. 使用综合代价函数（时空距离加权）进行公式行挂载寻路
    2. 使用多维度特征评分模型判定 Display vs Inline
    """
    text_blocks = [b for b in blocks if not b.is_formula]
    formula_blocks = [b for b in blocks if b.is_formula]

    sorted_text_blocks = sort_blocks_by_reading_order(text_blocks)

    rows = {}
    for tb in sorted_text_blocks:
        line_id = tb.layout_info.line_id
        rows.setdefault(line_id, []).append(tb)

    all_x = [b.bbox[0] for b in blocks] + [b.bbox[2] for b in blocks]
    page_left = min(all_x) if all_x else 0
    page_right = max(all_x) if all_x else 1600
    page_width = page_right - page_left
    page_center = (page_left + page_right) / 2.0

    for formula in formula_blocks:
        fc = formula.bbox
        fy_center = (fc[1] + fc[3]) / 2.0
        fx_center = (fc[0] + fc[2]) / 2.0
        fw = fc[2] - fc[0]
        fh = fc[3] - fc[1]

        # ========================================================
        # 1. 综合代价函数寻路挂载 (Cost Function Routing)
        # ========================================================
        closest_line_id = -1
        min_cost = float('inf')

        # 权重超参：垂直距离惩罚远大于水平距离
        WEIGHT_Y = 1.0
        WEIGHT_X = 0.3

        for line_id, t_blocks in rows.items():
            # 计算目标行的几何中心特征
            line_y = sum((b.bbox[1] + b.bbox[3]) / 2.0 for b in t_blocks) / len(t_blocks)
            line_left = t_blocks[0].bbox[0]
            line_right = t_blocks[-1].bbox[2]

            # 垂直代价：直接计算 Y 轴绝对距离
            cost_y = abs(fy_center - line_y)

            # 水平代价：如果在行的 X 投影范围内，代价为 0；否则计算到边缘的距离
            cost_x = 0.0
            if fx_center < line_left:
                cost_x = line_left - fx_center
            elif fx_center > line_right:
                cost_x = fx_center - line_right

            # 综合代价得分（越低越好）
            total_cost = (cost_y * WEIGHT_Y) + (cost_x * WEIGHT_X)

            if total_cost < min_cost:
                min_cost = total_cost
                closest_line_id = line_id

        # 如果字典为空，兜底逻辑
        if closest_line_id == -1 and rows:
            closest_line_id = list(rows.keys())[0]

        # ========================================================
        # 2. 启发式评分模型判定 Display 公式 (Scoring Model)
        # ========================================================
        display_score = 0.0
        THRESHOLD_DISPLAY = 50.0  # Display 判定阈值

        # 特征提取 1：Y 轴方向空间独占性
        y_tolerance = fh * 0.2
        overlapping_texts = []
        for tb in text_blocks:
            if not (tb.bbox[3] < fc[1] + y_tolerance or tb.bbox[1] > fc[3] - y_tolerance):
                overlapping_texts.append(tb)

        if not overlapping_texts:
            display_score += 40.0  # 独占一行是强 Display 特征
        else:
            display_score -= len(overlapping_texts) * 10.0  # 重叠文本越多，越倾向于 Inline

        # 特征提取 2：宽度占比
        width_ratio = fw / page_width if page_width > 0 else 0
        display_score += min(width_ratio * 100, 60.0)  # 宽度越宽，得分越高，上限 60 分

        # 特征提取 3：左右留白计算与对齐状态
        dist_left, dist_right = float('inf'), float('inf')
        right_tb = None
        for tb in overlapping_texts:
            if tb.bbox[2] <= fc[0]:
                dist_left = min(dist_left, fc[0] - tb.bbox[2])
            elif tb.bbox[0] >= fc[2]:
                if tb.bbox[0] - fc[2] < dist_right:
                    dist_right = tb.bbox[0] - fc[2]
                    right_tb = tb

        # 留白得分：两侧空间大则加分
        if dist_left != float('inf') and dist_left > page_width * 0.15:
            display_score += 15.0
        if dist_right != float('inf') and dist_right > page_width * 0.15:
            display_score += 15.0

        # 特征提取 4：居中惩罚与奖励
        center_offset = abs(fx_center - page_center) / page_width
        if center_offset < 0.15:
            display_score += 20.0  # 居中对齐额外加分

        # 特征提取 5：豁免权排查 (极右侧公式编号 "(1)")
        inline_margin = 45.0
        if dist_left > inline_margin * 2 and dist_right < inline_margin and right_tb:
            txt = right_tb.content or ""
            if any(char in txt for char in ['(', '（', ')', '）']) and len(txt) < 10 and right_tb.bbox[
                2] > page_right - page_width * 0.15:
                # 命中末端公式编号特征，属于特赦条件，直接拉高得分
                display_score += 100.0

        # 最终判定
        is_display = display_score >= THRESHOLD_DISPLAY

        formula.metadata["is_display_formula"] = is_display
        formula.layout_info.is_display_formula = is_display
        if is_display:
            formula.upgrade_to_display_formula()

        # ========================================================
        # 3. 挂载策略执行
        # ========================================================
        if closest_line_id != -1:
            target_row = rows[closest_line_id]
            if is_display:
                if "attached_display_formulas" not in target_row[0].metadata:
                    target_row[0].metadata["attached_display_formulas"] = []
                target_row[0].metadata["attached_display_formulas"].append(formula)
            else:
                insert_idx = len(target_row)
                formula_left = fc[0]
                for i, tb in enumerate(target_row):
                    if tb.bbox[0] > formula_left:
                        insert_idx = i
                        break
                target_row.insert(insert_idx, formula)
        else:
            sorted_text_blocks.append(formula)

    # 4. 依照重组后的物理行序列展平输出
    final_merged = []
    for line_id in sorted(rows.keys()):
        row_blocks = rows[line_id]
        display_formulas = []
        for block in row_blocks:
            if "attached_display_formulas" in block.metadata:
                display_formulas.extend(block.metadata.pop("attached_display_formulas"))
            final_merged.append(block)
        final_merged.extend(display_formulas)

    for f in formula_blocks:
        if f not in final_merged:
            final_merged.append(f)

    return final_merged
