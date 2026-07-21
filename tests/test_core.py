from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from dataclasses import is_dataclass

from PIL import Image
import numpy as np

from app.params import FrontendParamMapper, hex_to_rgba
from app.services.image_workspace import organize_source_folder, prepare_image_workspace
from app.progress import ComfortTicker
from app.services.output_service import OutputService
from common.formula_utils import validate_formula_result
from common.schemas import Block, Provenance
from common.validation import ValidationResult
from ocr.model_manager import model_manager, sync_ocr_runtime_params
from ocr.retry_engine import AttemptResult
from ocr.formula_rec.candidate import CandidateBuilder
from ocr.formula_rec.types import Candidate
from ocr.formula_rec.crops import FormulaCropMixin
from ocr.merge.context import DocumentContext
from ocr.merge_json import process_directory
from ocr.postprocess import postprocess_ocr_blocks
from handwriting.formula_render.nodes import MathNode
from handwriting.formula_render.mathjax import parse_svg_to_formula
from handwriting.formula_render.profile import WriterProfile
from handwriting.layout_engine import LayoutEngine
from handwriting.layout_config import _build_layout_params
from handwriting.effects import shear_rgba
from handwriting.render.blocks import TextBlock
from handwriting.render.context import RenderContext


class ParamMapperTests(unittest.TestCase):
    def test_mapping_and_ranges(self):
        mapped = FrontendParamMapper().map(
            {
                "rate": "4",
                "paper_width": "1200",
                "ink_color": "#123abc",
                "ink_bleed_min": "0.8",
                "ink_bleed_max": "0.2",
                "mesh_warp_enabled": "false",
            }
        )
        self.assertEqual(mapped["rate"], 4.0)
        self.assertEqual(mapped["default_paper_x"], 1200)
        self.assertEqual(mapped["default_fill"], (18, 58, 188, 255))
        self.assertEqual(mapped["default_ink_bleed_range"], (0.2, 0.8))
        self.assertFalse(mapped["default_mesh_warp_enabled"])
        self.assertFalse(mapped["cleanup_source_images"])

    def test_hex_fallback(self):
        self.assertEqual(hex_to_rgba("transparent"), (0, 0, 0, 0))
        self.assertEqual(hex_to_rgba("bad"), (187, 170, 221, 255))
        self.assertEqual(hex_to_rgba("not-a-color"), (0, 0, 0, 255))


class VisualEffectTests(unittest.TestCase):
    def test_baseline_amplitude_uses_final_pixel_semantics(self):
        params = _build_layout_params({
            "rate": 4,
            "default_font_size": 14,
            "default_line_spacing": 20,
            "default_baseline_wave_amp_sigma": 0.55,
        })
        self.assertAlmostEqual(params["default_baseline_wave_amp_sigma"], 1.375)
        self.assertAlmostEqual(
            params["default_baseline_wave_amp_sigma"] * params["_output_rate"],
            5.5,
        )

    def test_document_slant_is_visible_and_shared(self):
        import random

        random.seed(7)
        params = {
            "rate": 1,
            "default_font": "",
            "default_font_size": 20,
            "default_font_size_sigma": 0,
            "default_fill": (0, 0, 0, 255),
            "default_perturb_theta_sigma": 0,
            "default_global_slant_sigma": 0.1,
            "default_glyph_variants": 1,
            "default_line_supersample_factor": 1,
        }
        context = RenderContext(params)
        self.assertGreaterEqual(abs(context.document_global_slant), 0.075)
        self.assertEqual(context.new_writer().global_slant, context.document_global_slant)

        image = Image.new("RGBA", (20, 20), (0, 0, 0, 0))
        for x in range(7, 13):
            for y in range(2, 18):
                image.putpixel((x, y), (0, 0, 0, 255))
        sheared = shear_rgba(image, context.document_global_slant)
        self.assertGreater(sheared.width, image.width)

    def test_text_line_receives_baseline_wave(self):
        import random

        random.seed(11)
        params = {
            "default_word_spacing": 0,
            "default_word_spacing_sigma": 0,
            "default_perturb_x_sigma": 0,
            "default_perturb_y_sigma": 0,
            "default_baseline_wave_amp_sigma": 6,
            "default_baseline_wave_freq_range": (0.08, 0.08),
        }
        block = TextBlock(1, "abc", hw_params=params)
        glyph = Image.new("RGBA", (10, 10), (0, 0, 0, 255))
        block.rendered_chars = [
            {
                "char": char, "img": glyph, "width": 30, "height": 20,
                "baseline": 15, "ink_left": 0, "ink_top": 0,
            }
            for char in "abc"
        ]
        engine = LayoutEngine(400, 300, default_font_size=20, default_line_spacing=30)
        engine.arrange([block])
        y_values = [position[4] for position in block.chars_positions]
        self.assertGreater(max(y_values) - min(y_values), 1.0)


class WorkspaceTests(unittest.TestCase):
    def test_non_destructive_numeric_png_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            target = root / "runtime"
            source.mkdir()
            Image.new("RGB", (4, 4), "white").save(source / "later.jpg")
            Image.new("RGB", (4, 4), "black").save(source / "first.png")
            before = sorted(path.name for path in source.iterdir())
            outputs = prepare_image_workspace(source, target)
            self.assertEqual([path.name for path in outputs], ["1.png", "2.png"])
            self.assertEqual(sorted(path.name for path in source.iterdir()), before)
            for path in outputs:
                with Image.open(path) as image:
                    self.assertEqual(image.format, "PNG")


    def test_optional_source_organization_archives_and_numbers_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            source.mkdir()
            Image.new("RGB", (4, 4), "red").save(source / "old-name.jpg")
            Image.new("RGB", (4, 4), "blue").save(source / "2.png")
            result = organize_source_folder(source)
            self.assertTrue(result.performed)
            self.assertEqual(result.normalized_count, 1)
            self.assertTrue((source / "1.png").exists())
            self.assertFalse((source / "old-name.jpg").exists())
            self.assertTrue(result.backup_dir and (result.backup_dir / "old-name.jpg").exists())
            self.assertTrue(result.backup_dir and (result.backup_dir / "2.png").exists())

    def test_source_organization_skips_numeric_only_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)
            Image.new("RGB", (4, 4), "white").save(source / "1.png")
            result = organize_source_folder(source)
            self.assertFalse(result.performed)
            self.assertTrue((source / "1.png").exists())


class ProgressTickerTests(unittest.TestCase):
    def test_comfort_ticker_emits_delayed_message(self):
        import time

        messages = []
        with ComfortTicker(
            lambda message, level: messages.append((message, level)),
            ["仍在处理，请放心等待。"],
            initial_delay=0.01,
            interval=0.02,
        ):
            time.sleep(0.045)
        self.assertTrue(messages)
        self.assertIn("仍在处理", messages[0][0])
        self.assertEqual(messages[0][1], "warning")


class OutputServiceTests(unittest.TestCase):
    def test_open_image_uses_system_default_application(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "preview"
            folder.mkdir()
            image_path = folder / "1.png"
            Image.new("RGB", (2, 2), "white").save(image_path)
            service = OutputService(root)
            with patch("app.services.output_service._open_with_default_app") as opener:
                result = service.open_image("preview", "1")
            self.assertEqual(result["status"], "success")
            opener.assert_called_once_with(image_path.resolve())

    def test_folder_sort_and_path_protection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "10").mkdir()
            (root / "2").mkdir()
            (root / "alpha").mkdir()
            (root / "del").mkdir()
            Image.new("RGB", (2, 2), "white").save(root / "2" / "1.png")
            service = OutputService(root)
            self.assertEqual(service.folders()["folders"], ["2", "10", "alpha"])
            self.assertEqual(service.pages("2")["pages"], ["1"])
            with self.assertRaises(ValueError):
                service.pages("../escape")


class DomainTests(unittest.TestCase):
    def test_legacy_formula_recovered_schema(self):
        block = Block.from_dict(
            {
                "content_type": "formula",
                "layout_type": "formula_recovered",
                "bbox": [0, 0, 10, 10],
            }
        )
        self.assertEqual(block.layout_type, "inline_formula")
        self.assertTrue(block.is_formula_recovered)

    def test_attempt_ranking(self):
        weak = AttemptResult(0, ValidationResult(False, 0.9, "x", True, "bad"), {})
        valid = AttemptResult(0, ValidationResult(True, 0.2, "x+y", False, "ok", quality=0.1), {})
        self.assertGreater(valid.rank_tuple(), weak.rank_tuple())

    def test_formula_repair_can_validate(self):
        result = validate_formula_result({"rec_formula": r"x=\\frac{1}{2}", "score": 0.8})
        self.assertIsInstance(result.valid, bool)
        self.assertEqual(result.score, 0.8)

    def test_runtime_flags_update_shared_config(self):
        from ocr import ocr_config

        previous = (ocr_config.OCR_RECOVER_FORMULAS, ocr_config.OCR_MARK_CODE_CONTEXT)
        try:
            sync_ocr_runtime_params(
                {
                    "ocr_recover_formulas": False,
                    "ocr_mark_code_context": False,
                    "ocr_device": model_manager.device,
                }
            )
            self.assertFalse(ocr_config.OCR_RECOVER_FORMULAS)
            self.assertFalse(ocr_config.OCR_MARK_CODE_CONTEXT)
        finally:
            sync_ocr_runtime_params(
                {
                    "ocr_recover_formulas": previous[0],
                    "ocr_mark_code_context": previous[1],
                    "ocr_device": model_manager.device,
                }
            )


class AdapterCompatibilityTests(unittest.TestCase):
    def test_canonical_adapter_exports_ocr_adapter(self):
        from ocr.adapter import OcrAdapter, LayoutAdapter, FormulaAdapter
        self.assertTrue(callable(OcrAdapter.parse))
        self.assertTrue(callable(LayoutAdapter.parse))
        self.assertTrue(callable(FormulaAdapter.parse))

    def test_legacy_mixed_case_adapter_import(self):
        from ocr.Adapter import OcrAdapter as LegacyOcrAdapter
        from ocr.adapter import OcrAdapter
        self.assertIs(LegacyOcrAdapter, OcrAdapter)


class IntegrationSmokeTests(unittest.TestCase):
    def test_refactored_value_objects_keep_dataclass_contracts(self):
        self.assertTrue(is_dataclass(Candidate))
        self.assertTrue(is_dataclass(DocumentContext))
        self.assertTrue(is_dataclass(MathNode))
        self.assertTrue(is_dataclass(WriterProfile))
        candidate = Candidate([0, 0, 10, 10], "layout", 0.9, 100.0, 4.0)
        self.assertEqual(candidate.stitch_mode, "horizontal")

    def test_candidate_builder_layout_source(self):
        block = Block(
            content_type="formula",
            layout_type="display_formula",
            bbox=[10, 10, 110, 50],
            content="x+y",
            score=0.95,
            provenance=Provenance(detector="layout", recognizer="formula"),
        )
        candidates = CandidateBuilder(use_ocr=False).build(
            [block], [], [], (200, 300, 3)
        )
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].source, "layout")

    def test_formula_crop_retry_path_uses_shared_batch_helper(self):
        class FakeModel:
            @staticmethod
            def predict(items):
                return [{"rec_formula": "x=1", "score": 0.9} for _ in items]

        class Harness(FormulaCropMixin):
            formula_model = FakeModel()
            _candidates = []
            _img = np.zeros((20, 20, 3), dtype=np.uint8)

        result = Harness()._run_formula_with_retry(
            [np.zeros((8, 12, 3), dtype=np.uint8)],
            [{"orig": [0, 0, 12, 8], "padded": [0, 0, 12, 8]}],
        )
        self.assertEqual(result[0]["text"], "x=1")
        self.assertTrue(result[0]["valid"])

    def test_mathjax_svg_parser_returns_formula_domain_object(self):
        svg = '<svg xmlns="http://www.w3.org/2000/svg"><text x="10" y="20">x</text></svg>'
        formula = parse_svg_to_formula(svg, base_size=20)
        self.assertEqual(len(formula.glyphs), 1)
        self.assertEqual(formula.glyphs[0].char, "x")

    def test_layout_and_text_render_smoke(self):
        params = {
            "rate": 1,
            "default_font": "",
            "default_font_size": 20,
            "default_font_size_sigma": 0,
            "default_fill": (0, 0, 0, 255),
            "default_perturb_theta_sigma": 0,
            "default_perturb_y_sigma": 0,
            "default_glyph_variants": 1,
            "default_line_supersample_factor": 1,
            "default_mesh_warp_enabled": False,
            "default_word_spacing": 1,
            "default_word_spacing_sigma": 0,
            "default_line_spacing_sigma": 0,
        }
        block = TextBlock(1, "ab", hw_params=params)
        block.render(RenderContext(params))
        self.assertEqual(len(block.rendered_chars), 2)
        engine = LayoutEngine(400, 300, default_font_size=20, default_line_spacing=30)
        engine.arrange([block])
        self.assertEqual(len(block.chars_positions), 2)
        self.assertTrue(all(position[0] == 0 for position in block.chars_positions))

    def test_ocr_postprocess_executes_private_helper_paths(self):
        blocks = [
            Block(
                content_type="text", layout_type="paragraph", bbox=[0, 0, 80, 20],
                content="for i in range(3):", score=0.95,
                provenance=Provenance(detector="ocr", recognizer="ocr"),
            ),
            Block(
                content_type="text", layout_type="paragraph", bbox=[0, 30, 160, 50],
                content="结果为 x=1+2", score=0.9,
                provenance=Provenance(detector="ocr", recognizer="ocr"),
            ),
        ]
        result = postprocess_ocr_blocks(blocks)
        self.assertTrue(any(block.is_code for block in result))
        self.assertTrue(any(block.metadata.get("ocr_text") == "x=1+2" for block in result))

    def test_merge_pipeline_writes_sum_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            layout = Block(
                content_type="text", layout_type="paragraph", bbox=[0, 0, 100, 20],
                content="hello", score=0.9, provenance=Provenance(detector="layout")
            )
            ocr = Block(
                content_type="text", layout_type="paragraph", bbox=[0, 0, 100, 20],
                content="hello", score=0.95, provenance=Provenance(detector="ocr", recognizer="ocr")
            )
            for suffix, blocks in (("layout", [layout]), ("ocr", [ocr])):
                (root / f"1_{suffix}.json").write_text(
                    json.dumps({"blocks": [b.to_dict() for b in blocks]}, ensure_ascii=False),
                    encoding="utf-8",
                )
            process_directory(str(root))
            result_path = root / "1_sum.json"
            self.assertTrue(result_path.exists())
            result = json.loads(result_path.read_text(encoding="utf-8"))
            self.assertEqual(len(result["blocks"]), 1)
            self.assertEqual(result["blocks"][0]["content"], "hello")


class AdvancedQualityParamTests(unittest.TestCase):
    def test_advanced_quality_params_are_mapped_and_clamped(self):
        mapped = FrontendParamMapper().map(
            {
                "mesh_warp_strength": "9",
                "glyph_rotation_range": "12",
                "glyph_variants": "99",
                "formula_supersample_factor": "6",
                "ocr_enhance_mode": "contrast",
                "ocr_text_min_score": "1.4",
                "ocr_formula_threshold": "12",
                "formula_rec_use_ocr_candidates": "false",
                "formula_rec_retry_on_invalid": "true",
                "formula_rec_crop_pad": "9",
            }
        )
        self.assertEqual(mapped["default_mesh_warp_strength"], 2.5)
        self.assertEqual(mapped["default_glyph_rot_range"], 8.0)
        self.assertEqual(mapped["default_glyph_variants"], 8)
        self.assertEqual(mapped["default_line_supersample_factor"], 6)
        self.assertEqual(mapped["ocr_enhance_mode"], "contrast")
        self.assertEqual(mapped["ocr_text_min_score"], 1.0)
        self.assertEqual(mapped["ocr_formula_threshold"], 12)
        self.assertFalse(mapped["formula_rec_use_ocr_candidates"])
        self.assertTrue(mapped["formula_rec_retry_on_invalid"])
        self.assertEqual(mapped["formula_rec_crop_pad"], 3.0)

    def test_runtime_recognition_settings_reach_shared_modules(self):
        from ocr import ocr_config
        from ocr.formula_rec import config as formula_config

        previous = (
            ocr_config.OCR_TEXT_MIN_SCORE,
            ocr_config.OCR_FORMULA_THRESHOLD,
            formula_config.FORMULA_REC_USE_OCR_CANDIDATES,
            formula_config.FORMULA_REC_RETRY_ON_INVALID,
            formula_config.FORMULA_REC_CROP_PAD,
        )
        try:
            sync_ocr_runtime_params(
                {
                    "ocr_text_min_score": 0.45,
                    "ocr_formula_threshold": 14,
                    "formula_rec_use_ocr_candidates": False,
                    "formula_rec_retry_on_invalid": True,
                    "formula_rec_crop_pad": 1.35,
                    "ocr_device": model_manager.device,
                }
            )
            self.assertAlmostEqual(ocr_config.OCR_TEXT_MIN_SCORE, 0.45)
            self.assertEqual(ocr_config.OCR_FORMULA_THRESHOLD, 14)
            self.assertFalse(formula_config.FORMULA_REC_USE_OCR_CANDIDATES)
            self.assertTrue(formula_config.FORMULA_REC_RETRY_ON_INVALID)
            self.assertAlmostEqual(formula_config.FORMULA_REC_CROP_PAD, 1.35)
        finally:
            sync_ocr_runtime_params(
                {
                    "ocr_text_min_score": previous[0],
                    "ocr_formula_threshold": previous[1],
                    "formula_rec_use_ocr_candidates": previous[2],
                    "formula_rec_retry_on_invalid": previous[3],
                    "formula_rec_crop_pad": previous[4],
                    "ocr_device": model_manager.device,
                }
            )

    def test_ocr_confidence_filter_removes_only_low_score_blocks(self):
        from ocr import ocr_config
        from ocr.adapter import OcrAdapter

        previous = ocr_config.OCR_TEXT_MIN_SCORE
        try:
            ocr_config.OCR_TEXT_MIN_SCORE = 0.5
            raw = [{
                "rec_texts": ["low", "high"],
                "dt_polys": [
                    [[0, 0], [10, 0], [10, 10], [0, 10]],
                    [[20, 0], [30, 0], [30, 10], [20, 10]],
                ],
                "rec_scores": [0.2, 0.9],
            }]
            blocks = OcrAdapter.parse(raw)
            self.assertEqual([block.content for block in blocks], ["high"])
        finally:
            ocr_config.OCR_TEXT_MIN_SCORE = previous

    def test_mesh_warp_switch_and_strength_are_effective(self):
        from handwriting.MeshWarp import GlyphVariantField

        disabled = WriterProfile(mesh_warp_enabled=False, mesh_warp_strength=2.0)
        self.assertIsNone(GlyphVariantField(disabled).get_field("A"))

        low = WriterProfile(group_rot_bound=0.02, mesh_warp_enabled=True, mesh_warp_strength=0.5)
        high = WriterProfile(group_rot_bound=0.02, mesh_warp_enabled=True, mesh_warp_strength=2.0)
        np.random.seed(123)
        low_field = GlyphVariantField(low).get_field("A")
        np.random.seed(123)
        high_field = GlyphVariantField(high).get_field("A")
        self.assertGreater(np.std(high_field["dx"]), np.std(low_field["dx"]) * 2.5)

    def test_launcher_defers_heavy_api_import_until_after_splash(self):
        import ast

        launcher_path = Path(__file__).resolve().parents[1] / "app" / "launcher.py"
        tree = ast.parse(launcher_path.read_text(encoding="utf-8"))
        top_level_modules = {
            node.module
            for node in tree.body
            if isinstance(node, ast.ImportFrom)
        }
        self.assertNotIn("api", top_level_modules)
        launcher_source = launcher_path.read_text(encoding="utf-8")
        self.assertNotIn("patch_paddlex_dependency_guards()", launcher_source)
        ocr_service_source = (Path(__file__).resolve().parents[1] / "app" / "services" / "ocr_service.py").read_text(encoding="utf-8")
        self.assertIn("patch_paddlex_dependency_guards()", ocr_service_source)
        self.assertTrue((Path(__file__).resolve().parents[1] / "web" / "splash.html").is_file())


if __name__ == "__main__":
    unittest.main()
