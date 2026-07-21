"""Geometry-aware reading-order normalization for OCR/sum JSON blocks.

The OCR merger may append a recovered formula after surrounding text even when
its visual anchor belongs between two text blocks. This module reconstructs
reading order from block geometry and, for recovered formulas, from the first
``formula_segments`` box rather than the formula union box.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from statistics import median
from typing import Any, Dict, List, Optional, Sequence, Tuple

BBox = Tuple[float, float, float, float]


def _bbox(value: Any) -> Optional[BBox]:
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return None
    try:
        x0, y0, x1, y1 = (float(v) for v in value)
    except (TypeError, ValueError):
        return None
    if x1 < x0:
        x0, x1 = x1, x0
    if y1 < y0:
        y0, y1 = y1, y0
    if x1 <= x0 or y1 <= y0:
        return None
    return (x0, y0, x1, y1)


def _height(box: BBox) -> float:
    return max(1.0, box[3] - box[1])


def _center_y(box: BBox) -> float:
    return (box[1] + box[3]) * 0.5


def _vertical_overlap_ratio(a: BBox, b: BBox) -> float:
    overlap = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    return overlap / max(1.0, min(_height(a), _height(b)))


def _same_visual_line(a: BBox, b: BBox, typical_height: float) -> bool:
    overlap_ratio = _vertical_overlap_ratio(a, b)
    center_distance = abs(_center_y(a) - _center_y(b))
    allowed_center_distance = max(typical_height * 0.48, min(_height(a), _height(b)) * 0.62)
    return overlap_ratio >= 0.26 or center_distance <= allowed_center_distance


def _formula_segments(block: Dict[str, Any]) -> List[BBox]:
    metadata = block.get("metadata") or {}
    raw_segments = metadata.get("formula_segments")
    if not isinstance(raw_segments, list):
        return []
    result: List[BBox] = []
    for raw in raw_segments:
        box = _bbox(raw)
        if box is not None:
            result.append(box)
    return result


def _segment_reading_order(segments: Sequence[BBox], typical_height: float) -> List[BBox]:
    rows: List[Dict[str, Any]] = []
    for box in sorted(segments, key=lambda b: (b[1], b[0])):
        best_row = None
        best_score = -1.0
        for row in rows:
            row_box = row["bbox"]
            if _same_visual_line(box, row_box, typical_height):
                score = _vertical_overlap_ratio(box, row_box) - abs(_center_y(box) - _center_y(row_box)) / max(1.0, typical_height * 4)
                if score > best_score:
                    best_score = score
                    best_row = row
        if best_row is None:
            rows.append({"boxes": [box], "bbox": box})
        else:
            best_row["boxes"].append(box)
            boxes = best_row["boxes"]
            best_row["bbox"] = (
                min(b[0] for b in boxes), min(b[1] for b in boxes),
                max(b[2] for b in boxes), max(b[3] for b in boxes),
            )
    rows.sort(key=lambda row: (row["bbox"][1], row["bbox"][0]))
    ordered: List[BBox] = []
    for row in rows:
        ordered.extend(sorted(row["boxes"], key=lambda b: (b[0], b[1])))
    return ordered


@dataclass
class _Record:
    source_index: int
    block: Dict[str, Any]
    box: BBox
    anchor: BBox
    segments: List[BBox]
    line_index: int = -1


def _build_records(blocks: Sequence[Dict[str, Any]]) -> Tuple[List[_Record], float]:
    valid_boxes = [_bbox(block.get("bbox")) for block in blocks if isinstance(block, dict)]
    heights = [_height(box) for box in valid_boxes if box is not None]
    typical_height = max(12.0, float(median(heights) if heights else 48.0))
    records: List[_Record] = []
    for index, block in enumerate(blocks):
        if not isinstance(block, dict):
            continue
        box = _bbox(block.get("bbox"))
        if box is None:
            box = (0.0, 1e12 + index, 1.0, 1e12 + index + 1.0)
        segments = _formula_segments(block)
        if segments:
            segments = _segment_reading_order(segments, typical_height)
            anchor = segments[0]
        else:
            anchor = box
        records.append(_Record(index, block, box, anchor, segments))
    return records, typical_height


def _cluster_lines(records: Sequence[_Record], typical_height: float) -> List[Dict[str, Any]]:
    lines: List[Dict[str, Any]] = []
    for record in sorted(records, key=lambda r: (r.anchor[1], r.anchor[0], r.source_index)):
        best_line = None
        best_score = -1e9
        for line in lines:
            line_box = line["bbox"]
            if not _same_visual_line(record.anchor, line_box, typical_height):
                continue
            score = _vertical_overlap_ratio(record.anchor, line_box) * 2.0 - abs(_center_y(record.anchor) - _center_y(line_box)) / max(1.0, typical_height)
            if score > best_score:
                best_score = score
                best_line = line
        if best_line is None:
            lines.append({"records": [record], "bbox": record.anchor})
        else:
            best_line["records"].append(record)
            boxes = [item.anchor for item in best_line["records"]]
            best_line["bbox"] = (
                min(b[0] for b in boxes), min(b[1] for b in boxes),
                max(b[2] for b in boxes), max(b[3] for b in boxes),
            )

    lines.sort(key=lambda line: (line["bbox"][1], line["bbox"][0]))
    for line_index, line in enumerate(lines):
        line["records"].sort(key=lambda r: (r.anchor[0], r.anchor[1], r.source_index))
        line["support_boxes"] = [record.anchor for record in line["records"]]
        for record in line["records"]:
            record.line_index = line_index

    for record in records:
        for segment in record.segments[1:]:
            candidates = [line for line in lines if _same_visual_line(segment, line["bbox"], typical_height)]
            if candidates:
                target = min(candidates, key=lambda line: abs(_center_y(segment) - _center_y(line["bbox"])))
                target["support_boxes"].append(segment)

    for line in lines:
        boxes = line["support_boxes"]
        line["visual_bbox"] = (
            min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes),
        )
    return lines


def _formula_shares_text_line(record: _Record, records: Sequence[_Record], typical_height: float) -> bool:
    if record.block.get("content_type") != "formula":
        return False
    for other in records:
        if other is record or other.block.get("content_type") != "text":
            continue
        if any(_same_visual_line(box, other.anchor, typical_height) for box in (record.segments or [record.anchor])):
            return True
    return False


def _line_is_new_paragraph(line_index: int, lines: Sequence[Dict[str, Any]], typical_height: float) -> bool:
    if line_index <= 0:
        return False
    current = lines[line_index].get("visual_bbox", lines[line_index]["bbox"])
    previous = lines[line_index - 1].get("visual_bbox", lines[line_index - 1]["bbox"])
    vertical_gap = current[1] - previous[3]
    indent_jump = current[0] - previous[0]
    return bool(
        vertical_gap > typical_height * 0.92
        or (indent_jump > typical_height * 1.65 and vertical_gap > typical_height * 0.18)
    )


def normalize_blocks_for_render(blocks: Sequence[Dict[str, Any]], *, copy_blocks: bool = True) -> List[Dict[str, Any]]:
    working: List[Dict[str, Any]] = deepcopy(list(blocks)) if copy_blocks else list(blocks)
    if len(working) <= 1:
        if working:
            layout_info = working[0].setdefault("layout_info", {})
            layout_info["reading_order"] = 0
            layout_info["line_id"] = 0
            layout_info["is_new_paragraph"] = False
        return working

    records, typical_height = _build_records(working)
    lines = _cluster_lines(records, typical_height)
    ordered_records = [record for line in lines for record in line["records"]]

    for reading_order, record in enumerate(ordered_records):
        block = record.block
        layout_info = block.setdefault("layout_info", {})
        metadata = block.setdefault("metadata", {})
        layout_info["reading_order"] = reading_order
        layout_info["line_id"] = record.line_index
        layout_info["is_new_paragraph"] = (
            record is lines[record.line_index]["records"][0]
            and _line_is_new_paragraph(record.line_index, lines, typical_height)
        )
        if block.get("content_type") == "formula" and _formula_shares_text_line(record, records, typical_height):
            block["layout_type"] = "inline_formula"
            layout_info["is_display_formula"] = False
            metadata["reading_order_formula_mode"] = "inline_shared_text_line"
        else:
            layout_info["is_display_formula"] = bool(
                layout_info.get("is_display_formula", False)
                or block.get("layout_type") == "display_formula"
            )
        metadata["reading_order_source_index"] = record.source_index
        metadata["reading_order_anchor_bbox"] = [round(v, 4) for v in record.anchor]
    return [record.block for record in ordered_records]


def normalize_json_document(data: Dict[str, Any], *, copy_document: bool = True) -> Dict[str, Any]:
    result = deepcopy(data) if copy_document else data
    blocks = result.get("blocks", [])
    if not isinstance(blocks, list):
        raise ValueError("JSON 中的 'blocks' 字段必须是一个列表")
    result["blocks"] = normalize_blocks_for_render(blocks, copy_blocks=False)
    return result
