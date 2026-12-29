"""Recover regular grids from ruled lines or Paddle layout and OCR boxes."""
from __future__ import annotations

from bisect import bisect_right
from statistics import median

from common.schemas import Block, Provenance
from common.tables import table_text


def center(block):
    left, top, right, bottom = block.bbox
    return (left + right) / 2, (top + bottom) / 2


def inside(block, bounds):
    if len(block.bbox) != 4:
        return False
    x, y = center(block)
    return bounds[0] <= x <= bounds[2] and bounds[1] <= y <= bounds[3]


def _table(bounds, rows, detector):
    return Block(content_type="table", layout_type="table", bbox=bounds,
                 content=table_text(rows), metadata={"rows": rows},
                 provenance=Provenance(detector=detector, recognizer="ocr"))


def _lines(mask):
    """Collapse thick horizontal rules into single coordinates."""
    import numpy as np

    indices = np.flatnonzero(np.count_nonzero(mask, axis=1) >= mask.shape[1] * .75)
    groups = np.split(indices, np.flatnonzero(np.diff(indices) > 2) + 1)
    return [int(group.mean()) for group in groups if group.size]


def extract_grids(image, blocks):
    """Use the original Paddle text boxes before math recovery joins nearby numbers."""
    import cv2

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    ink = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 10)
    length = max(18, min(gray.shape) // 40)
    horizontal, vertical = [
        cv2.morphologyEx(ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, size))
        for size in ((length, 1), (1, length))
    ]
    contours, _ = cv2.findContours(horizontal | vertical, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    tables = []
    for x, y, w, h in map(cv2.boundingRect, contours):
        if min(w, h) < length or max(w, h) < 40:
            continue
        ys = _lines(horizontal[y:y+h, x:x+w])
        xs = _lines(vertical[y:y+h, x:x+w].T)
        if min(len(xs), len(ys)) < 3 or (len(xs)-1) * (len(ys)-1) > 4096:
            continue
        bounds = [x + xs[0], y + ys[0], x + xs[-1], y + ys[-1]]
        cells = [b for b in blocks if inside(b, bounds)]
        rows = [[""] * (len(xs)-1) for _ in ys[1:]]
        for b in sorted(cells, key=lambda item: (item.bbox[1], item.bbox[0])):
            cx, cy = center(b)
            r = min(len(rows)-1, bisect_right(ys, cy-y)-1)
            c = min(len(rows[r])-1, bisect_right(xs, cx-x)-1)
            rows[r][c] = (rows[r][c] + " " + b.content).strip()
        if sum(bool(cell) for row in rows for cell in row) < 2:
            continue
        tables.append(_table(bounds, rows, "grid"))
        blocks = [b for b in blocks if not inside(b, bounds)]
    return blocks, tables


def _aligned_table(bounds, cells):
    """Only infer a borderless table when multiple complete rows agree."""
    if len(cells) < 4 or len(cells) > 4096:
        return None
    height = median(b.bbox[3] - b.bbox[1] for b in cells)
    lines = []
    for b in sorted(cells, key=lambda item: center(item)[1]):
        if not lines or center(b)[1] - center(lines[-1][0])[1] > height * .65:
            lines.append([])
        lines[-1].append(b)
    columns = len(lines[0])
    if len(lines) < 2 or columns < 2 or any(len(row) != columns for row in lines):
        return None
    for row in lines:
        row.sort(key=lambda b: b.bbox[0])
    for i in range(columns - 1):
        if max(row[i].bbox[2] for row in lines) >= min(row[i+1].bbox[0] for row in lines):
            return None
    return _table(bounds, [[b.content for b in row] for row in lines], "layout")


def separate_tables(ocr, layout):
    """Protect tables from text/formula competition, dropping duplicate layout boxes."""
    tables = [b for b in ocr if b.content_type == "table" and b.metadata.get("rows")]
    remaining = [b for b in ocr if b.content_type != "table"]
    for region in layout:
        if region.content_type != "table" or any(inside(t, region.bbox) for t in tables):
            continue
        cells = [b for b in remaining if b.content and inside(b, region.bbox)]
        table = _aligned_table(region.bbox, cells)
        if table:
            tables.append(table)
            remaining = [b for b in remaining if not inside(b, region.bbox)]
    layout = [b for b in layout if b.content_type != "table"
              and not any(inside(b, t.bbox) for t in tables)]
    return remaining, layout, tables
