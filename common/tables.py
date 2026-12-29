"""Shared table format for vision and local OCR."""
from __future__ import annotations


def normalize_rows(rows) -> list[list[str]]:
    if not isinstance(rows, list) or not rows or any(not isinstance(row, list) for row in rows):
        raise ValueError("表格需要二维数组 rows。")
    width = max(map(len, rows))
    if not width or width * len(rows) > 4096:
        raise ValueError("表格为空或超过 4096 个单元格。")
    result = []
    for row in rows:
        if any(not isinstance(cell, (str, int, float, type(None))) for cell in row):
            raise ValueError("表格单元格必须是文字或数字。")
        values = [str(cell).strip() if cell is not None else "" for cell in row]
        result.append(values + [""] * (width - len(values)))
    return result


def table_text(rows):
    return "\n".join("\t".join(row) for row in rows)
