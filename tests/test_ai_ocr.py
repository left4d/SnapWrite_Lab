import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from PIL import Image
import requests

from app.params import FrontendParamMapper
from app.paths import AppPaths
from app.services.ai_ocr import VisionClient, parse_document
from app.services.ocr_service import BatchOcrService
from handwriting.reading_order import normalize_blocks_for_render


SETTINGS = dict(protocol="openai", url="https://example.com/v1/", model="vision", api_key="test-key")
PAGE = json.dumps({"blocks": [
    {"content_type": "text", "content": "令"},
    {"content_type": "formula", "content": "x=2"},
    {"content_type": "text", "content": "，则"},
    {"content_type": "formula", "layout_type": "display_formula", "content": r"\frac{x}{2}=1"},
    {"content_type": "text", "new_paragraph": True, "content": "下一题"},
]})


class VisionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.paths = AppPaths.discover(Path(tmp.name))
        self.source = self.paths.root / "source"
        self.source.mkdir()
        self.image = self.source / "a.png"
        Image.new("RGB", (8, 8)).save(self.image)
        self.generator = Mock()
        self.service = BatchOcrService(self.paths, self.generator)
        self.params = FrontendParamMapper().map({"image_folder": str(self.source), "ai_ocr": SETTINGS})

    @patch("app.services.ai_ocr.requests.post")
    def test_openai_batch_to_renderer(self, post):
        Image.new("RGB", (8, 8)).save(self.source / "b.jpg")
        post.return_value.status_code = 200
        fenced = "```json\n" + PAGE + "\n```"
        post.return_value.json.return_value = {"choices": [{"message": {"content": fenced}}]}
        log = Mock()
        self.service.run(self.params, log)
        self.assertEqual(post.call_count, 2)
        args, kwargs = post.call_args
        self.assertEqual(args[0], "https://example.com/v1/chat/completions")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-key")
        self.assertFalse(kwargs["allow_redirects"])
        part = kwargs["json"]["messages"][0]["content"][1]
        self.assertTrue(part["image_url"]["url"].startswith("data:image/png;base64,"))
        self.generator.generate_from_folder.assert_called_once()
        render_args, _ = self.generator.generate_from_folder.call_args
        self.assertEqual(render_args[0], str(self.paths.ocr_dir))
        self.assertNotIn("ai_ocr", render_args[1])
        self.assertNotIn(SETTINGS["api_key"], str(log.mock_calls))
        for name in ("1_sum.json", "2_sum.json"):
            data = json.loads((self.paths.ocr_dir / name).read_text(encoding="utf-8"))
            blocks = normalize_blocks_for_render(data["blocks"])
            self.assertEqual([b["content"] for b in blocks], ["令", "x=2", "，则", r"\frac{x}{2}=1", "下一题"])
            self.assertEqual(blocks[1]["layout_type"], "inline_formula")
            self.assertTrue(blocks[3]["layout_info"]["is_display_formula"])
            self.assertTrue(blocks[4]["layout_info"]["is_new_paragraph"])

    @patch("app.services.ai_ocr.requests.post")
    def test_anthropic(self, post):
        post.return_value.status_code = 200
        post.return_value.json.return_value = {"content": [{"type": "text", "text": PAGE}]}
        endpoint = "https://example.com/v1/messages"
        client = VisionClient(dict(SETTINGS, protocol="anthropic", url=endpoint))
        client.recognize(self.image, self.paths.root / "page.json")
        args, kwargs = post.call_args
        self.assertEqual(args[0], endpoint)
        self.assertEqual(kwargs["headers"]["x-api-key"], "test-key")
        part = kwargs["json"]["messages"][0]["content"][1]
        self.assertEqual(base64.b64decode(part["source"]["data"]), self.image.read_bytes())

    @patch("app.services.ai_ocr.requests.post")
    def test_errors_stop_before_render(self, post):
        post.return_value.status_code = 401
        with self.assertRaisesRegex(ValueError, "1.png.*401"):
            self.service.run(self.params, Mock())
        post.side_effect = requests.Timeout("test-key")
        with self.assertRaisesRegex(ValueError, "超时") as error:
            self.service.run(self.params, Mock())
        self.assertNotIn("test-key", str(error.exception))
        self.generator.generate_from_folder.assert_not_called()
        self.assertFalse(list(self.paths.ocr_dir.glob("*_sum.json")))

    def test_invalid_responses(self):
        for response in ("no", "[]", '{"blocks":[]}', '{"blocks":[1]}',
                         '{"blocks":[{"content_type":"text","content":1}]}'):
            with self.subTest(response=response), self.assertRaises(ValueError):
                parse_document(response)

    def test_endpoints(self):
        for url in ("http://example.com", "file:///tmp", "https://example.com?key=x"):
            with self.assertRaises(ValueError):
                VisionClient(dict(SETTINGS, url=url))
        local = VisionClient(dict(SETTINGS, url="http://localhost:8080", api_key=""))
        self.assertEqual(local.endpoint, "http://localhost:8080/v1/chat/completions")

    @patch("app.services.ai_ocr.requests.post")
    def test_default_local(self, post):
        del self.params["ai_ocr"]
        with patch.object(self.service, "_run_local") as local:
            self.service.run(self.params, Mock())
        local.assert_called_once()
        post.assert_not_called()
