from __future__ import annotations
from typing import Dict, List, Tuple

from common.schemas import Block
from common.text_classifier import text_similarity as _text_similarity


_EPS = 1e-6

def get_union_bbox(boxes: List[List[float]]) -> List[float]:
    """
    计算多个边界框的最小外接矩形 (Union BBox)
    相当于原 paddleEnter._union_box
    """
    valid_boxes = [b for b in [normalize_bbox(box) for box in boxes] if b]
    if not valid_boxes:
        return []
    return [
        min(b[0] for b in valid_boxes),
        min(b[1] for b in valid_boxes),
        max(b[2] for b in valid_boxes),
        max(b[3] for b in valid_boxes)
    ]

def get_line_gap(box1: List[float], box2: List[float]) -> Tuple[float, float, float, float]:
    """
    计算两个框在水平和垂直方向上的间距与重叠。
    相当于原 paddleEnter._line_gap
    返回: (gap_x, gap_y, overlap_x, overlap_y)
    """
    b1 = normalize_bbox(box1)
    b2 = normalize_bbox(box2)
    if not b1 or not b2:
        return 0.0, 0.0, 0.0, 0.0

    ax1, ay1, ax2, ay2 = b1
    bx1, by1, bx2, by2 = b2

    gap_x = max(0.0, max(ax1, bx1) - min(ax2, bx2))
    gap_y = max(0.0, max(ay1, by1) - min(ay2, by2))
    overlap_x = max(0.0, min(ax2, bx2) - max(ax1, bx1))
    overlap_y = max(0.0, min(ay2, by2) - max(ay1, by1))

    return gap_x, gap_y, overlap_x, overlap_y

def normalize_bbox(box: List[float]) -> List[float]:
    """
    将 bbox 规范化为 [xmin, ymin, xmax, ymax]，并容忍坐标顺序被写反。
    无效输入返回空列表，便于上层保守跳过竞争。
    """
    if not box or len(box) < 4:
        return []

    try:
        x1, y1, x2, y2 = [float(v) for v in box[:4]]
    except (TypeError, ValueError):
        return []

    xmin, xmax = sorted((x1, x2))
    ymin, ymax = sorted((y1, y2))
    if xmax - xmin <= _EPS or ymax - ymin <= _EPS:
        return []
    return [xmin, ymin, xmax, ymax]


def box_area(box: List[float]) -> float:
    b = normalize_bbox(box)
    if not b:
        return 0.0
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def intersection_area(box1: List[float], box2: List[float]) -> float:
    b1 = normalize_bbox(box1)
    b2 = normalize_bbox(box2)
    if not b1 or not b2:
        return 0.0

    x_left = max(b1[0], b2[0])
    y_top = max(b1[1], b2[1])
    x_right = min(b1[2], b2[2])
    y_bottom = min(b1[3], b2[3])

    if x_right <= x_left or y_bottom <= y_top:
        return 0.0
    return (x_right - x_left) * (y_bottom - y_top)


def get_iou(box1: List[float], box2: List[float]) -> float:
    """
    计算两个矩形框的交并比 Intersection over Union。
    适合判断两个框是否“整体形状相似”。
    """
    inter = intersection_area(box1, box2)
    if inter <= 0:
        return 0.0

    area1 = box_area(box1)
    area2 = box_area(box2)
    union = area1 + area2 - inter
    if union <= _EPS:
        return 0.0
    return inter / union


def get_ioa(box1: List[float], box2: List[float]) -> float:
    """
    兼容旧接口：交集面积 / 两者较小面积。
    注意：IoA 很容易把“小块在大块内部”误判为重复，最终竞争时不要单独依赖它。
    """
    metrics = get_overlap_metrics(box1, box2)
    return metrics["io_min"]


def get_overlap_metrics(box1: List[float], box2: List[float]) -> Dict[str, float]:
    """
    返回一组更适合版面块竞争的空间指标：
    - iou: 交并比，判断两个框整体是否相似；
    - ioa1/ioa2: 交集分别占 box1 / box2 的比例，用于区分谁包含谁；
    - io_min: 交集占较小框面积比例，兼容旧 IoA；
    - area_ratio: 小面积 / 大面积，值越低越像“大块包含小块”；
    - center_dist_norm: 中心点距离 / 两框平均对角线，越小越像同一目标；
    - x_overlap / y_overlap: 水平/垂直方向投影重叠比例。
    """
    b1 = normalize_bbox(box1)
    b2 = normalize_bbox(box2)
    if not b1 or not b2:
        return {
            "inter": 0.0,
            "area1": 0.0,
            "area2": 0.0,
            "iou": 0.0,
            "ioa1": 0.0,
            "ioa2": 0.0,
            "io_min": 0.0,
            "area_ratio": 0.0,
            "center_dist_norm": 1e9,
            "x_overlap": 0.0,
            "y_overlap": 0.0,
        }

    area1 = box_area(b1)
    area2 = box_area(b2)
    inter = intersection_area(b1, b2)
    union = area1 + area2 - inter

    w1, h1 = b1[2] - b1[0], b1[3] - b1[1]
    w2, h2 = b2[2] - b2[0], b2[3] - b2[1]
    x_overlap_len = max(0.0, min(b1[2], b2[2]) - max(b1[0], b2[0]))
    y_overlap_len = max(0.0, min(b1[3], b2[3]) - max(b1[1], b2[1]))

    c1x, c1y = (b1[0] + b1[2]) / 2.0, (b1[1] + b1[3]) / 2.0
    c2x, c2y = (b2[0] + b2[2]) / 2.0, (b2[1] + b2[3]) / 2.0
    center_dist = ((c1x - c2x) ** 2 + (c1y - c2y) ** 2) ** 0.5
    diag1 = (w1 ** 2 + h1 ** 2) ** 0.5
    diag2 = (w2 ** 2 + h2 ** 2) ** 0.5

    return {
        "inter": inter,
        "area1": area1,
        "area2": area2,
        "iou": inter / union if union > _EPS else 0.0,
        "ioa1": inter / area1 if area1 > _EPS else 0.0,
        "ioa2": inter / area2 if area2 > _EPS else 0.0,
        "io_min": inter / min(area1, area2) if min(area1, area2) > _EPS else 0.0,
        "area_ratio": min(area1, area2) / max(area1, area2) if max(area1, area2) > _EPS else 0.0,
        "center_dist_norm": center_dist / max((diag1 + diag2) / 2.0, _EPS),
        "x_overlap": x_overlap_len / max(min(w1, w2), _EPS),
        "y_overlap": y_overlap_len / max(min(h1, h2), _EPS),
    }


def _block_quality(block: Block) -> float:
    """只用于 OCR 连续重影去重：内容、置信度和长度综合评分。"""
    text = str(block.content or "").strip()
    has_content = 1.0 if text else 0.0
    score = float(block.score or 0.0)
    length_bonus = min(len(text), 80) / 80.0
    return has_content * 2.0 + score + length_bonus


def _same_kind(a: Block, b: Block) -> bool:
    return a.content_type == b.content_type and a.layout_type == b.layout_type


def _definite_duplicate(a: Block, b: Block, iou_threshold: float) -> bool:
    """
    保守判定重复：必须同时满足空间像同一目标，并且内容/类型也支持重复判断。
    这避免仅因小框落在大框里就删除行内公式、页眉、脚注等有效块。
    """
    m = get_overlap_metrics(a.bbox, b.bbox)
    if m["inter"] <= 0:
        return False

    text_sim = _text_similarity(a.content, b.content)
    same_kind = _same_kind(a, b)

    # 高 IoU：两个框整体很像。若类型一致或文本很像，基本可以判定为重影。
    if m["iou"] >= iou_threshold and (same_kind or text_sim >= 0.72):
        return True

    # IoA 高但面积也相近，才认为是重复；只靠 io_min 会误伤“小块在大块内”。
    if m["io_min"] >= 0.88 and m["area_ratio"] >= 0.65 and m["center_dist_norm"] <= 0.18:
        if same_kind or text_sim >= 0.65:
            return True

    # OCR 同一行轻微漂移：纵向高度几乎一致、水平也高度重叠、内容很像。
    if text_sim >= 0.86 and m["x_overlap"] >= 0.80 and m["y_overlap"] >= 0.80:
        return True

    return False


def deduplicate_consecutive_blocks(
    blocks: List[Block],
    iou_threshold: float = 0.90,
    lookback: int = 3,
) -> List[Block]:
    """
    清洗 OCR 连续重影：不再简单“相邻 IoU 大就删后一个”，而是在最近 lookback 个块中查找
    几何 + 内容都像重复的候选，并保留质量更高者。

    设计目标：宁可少删一点，也不要误删有效小块、行内公式和相邻文本。
    """
    if not blocks:
        return []

    deduped: List[Block] = []
    for current in blocks:
        duplicate_idx = None
        recent_start = max(0, len(deduped) - max(1, lookback))

        for idx in range(recent_start, len(deduped)):
            prev = deduped[idx]
            if current.bbox and prev.bbox and _definite_duplicate(prev, current, iou_threshold):
                duplicate_idx = idx
                break

        if duplicate_idx is None:
            deduped.append(current)
            continue

        prev = deduped[duplicate_idx]
        if _block_quality(current) > _block_quality(prev):
            content_preview = str(prev.content or "")[:10]
            print(f"🧹 触发保守去重: 替换低质量重影 -> {content_preview}...")
            deduped[duplicate_idx] = current
        else:
            content_preview = str(current.content or "")[:10]
            print(f"🧹 触发保守去重: 删除低质量重影 -> {content_preview}...")

    return deduped
