import json
from pathlib import Path
import tempfile
import unittest

import cv2
import numpy as np
from PIL import Image

from app.services.ai_ocr import parse_document
from common.common_utils import load_blocks_json, write_blocks_json
from common.schemas import Block
from handwriting.layout import _collect_page_items
from handwriting.layout_engine import LayoutEngine
from handwriting.reading_order import normalize_blocks_for_render
from handwriting.render.blocks import BlockFactory
from ocr.merge_json import process_directory
from ocr.tables import extract_grids, separate_tables


def cell(x, y, value):
    return Block(bbox=[x, y, x + 20, y + 14], content=value)


class TableTests(unittest.TestCase):
    def setUp(self):
        self.cells = [cell(30, 40, "A"), cell(130, 40, "B"),
                      cell(30, 100, "1"), cell(130, 100, "2")]
        self.region = Block(content_type="table", layout_type="table", bbox=[10, 20, 210, 140])

    def test_grid_and_merge(self):
        image = np.full((200, 240, 3), 255, np.uint8)
        for x in (10, 110, 210):
            cv2.line(image, (x, 20), (x, 140), (0, 0, 0), 2)
        for y in (20, 80, 140):
            cv2.line(image, (10, y), (210, y), (0, 0, 0), 2)
        after = cell(25, 168, "outside")
        remaining, grids = extract_grids(image, self.cells[:3] + [after])
        self.assertEqual(remaining, [after])
        self.assertEqual(grids[0].metadata["rows"], [["A", "B"], ["1", ""]])
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            write_blocks_json(base / "1_ocr.json", remaining + grids)
            write_blocks_json(base / "1_layout.json", [self.region, self.cells[0]])
            process_directory(tmp)
            blocks = load_blocks_json(base / "1_sum.json")
            self.assertEqual([b.content_type for b in blocks], ["table", "text"])
            self.assertEqual(blocks[0].metadata["rows"], grids[0].metadata["rows"])
            self.assertEqual(blocks[1].content, "outside")

    def test_borderless_requires_agreement(self):
        remaining, _, tables = separate_tables(self.cells, [self.region])
        self.assertFalse(remaining)
        self.assertEqual(tables[0].metadata["rows"], [["A", "B"], ["1", "2"]])
        remaining, _, tables = separate_tables(self.cells[:3], [self.region])
        self.assertFalse(tables)
        self.assertEqual(remaining, self.cells[:3])

    def test_ai_order_and_empty_cells(self):
        data = parse_document(json.dumps({"blocks": [
            {"content_type": "text", "content": "before"},
            {"content_type": "table", "rows": [["a", "b"], [0, None], ["$x^2$"]]},
            {"content_type": "text", "content": "after"},
        ]}))
        blocks = normalize_blocks_for_render(data["blocks"])
        self.assertEqual([b["layout_info"]["line_id"] for b in blocks], [0, 1, 2])
        table = BlockFactory.create(blocks[1])
        self.assertEqual(table.rows, [["a", "b"], ["0", ""], ["$x^2$", ""]])
        with self.assertRaises(ValueError):
            parse_document('{"blocks":[{"content_type":"table","rows":["bad"]}]}')

    def test_page_breaks(self):
        table = BlockFactory.create({"content_type": "table", "metadata": {"rows": [["a"]] * 5}})
        table.images = [Image.new("RGBA", (120, 36)) for _ in table.rows]
        table._width = 120
        table.stroke = 1
        engine = LayoutEngine(240, 180, default_line_spacing=10)
        engine.arrange([table])
        pages = _collect_page_items([table])
        self.assertEqual([len(rows) for rows in pages.values()], [2, 2, 1])
        for rows in pages.values():
            for image, x, y in rows:
                self.assertGreaterEqual(y, 50)
                self.assertLessEqual(y + image.height, 130)
                self.assertEqual(x, 60)
