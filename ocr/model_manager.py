"""Lazy, thread-safe lifecycle management for PaddleOCR models.

Importing this module does not import PaddleOCR or handwriting renderers.  Models
are created only on first use and are invalidated when device/model settings
change.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import gc
import logging
import os
from pathlib import Path
import sys
from threading import RLock
from typing import Any, Dict, Optional, Tuple

from common.common_utils import env_bool
from config.defaults import default_value

os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
os.environ.setdefault("DISABLE_LOGGING", "1")
logging.getLogger("ppocr").setLevel(logging.ERROR)


def _project_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def _model_name_from_dir(directory: str, fallback: str) -> str:
    value = str(directory or "").strip()
    return value[:-6] if value.endswith("_infer") else (value or fallback)


def _as_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "on"}
    return default


@dataclass(frozen=True, slots=True)
class ModelRuntimeConfig:
    device: str = "gpu"
    use_doc_orientation: bool = True
    use_doc_unwarping: bool = True
    layout_model_dir: str = "PP-DocLayout-L_infer"
    layout_model_name: str = "PP-DocLayout-L"
    formula_model_dir: str = "PP-FormulaNet_plus-M_infer"
    formula_model_name: str = "PP-FormulaNet_plus-M"

    @classmethod
    def from_defaults(cls) -> "ModelRuntimeConfig":
        device = os.getenv("OCR_DEVICE", str(default_value("ocr_device", "gpu")))
        layout_dir = str(default_value("layout_model_dir", "PP-DocLayout-L_infer"))
        formula_dir = str(default_value("formula_model_dir", "PP-FormulaNet_plus-M_infer"))
        return cls(
            device=device,
            use_doc_orientation=env_bool(
                "PIPELINE_USE_DOC_ORIENTATION",
                bool(default_value("pipeline_use_doc_orientation", True)),
            ),
            use_doc_unwarping=env_bool(
                "PIPELINE_USE_DOC_UNWARPING",
                bool(default_value("pipeline_use_doc_unwarping", True)),
            ),
            layout_model_dir=layout_dir,
            layout_model_name=str(
                default_value("layout_model_name", _model_name_from_dir(layout_dir, "PP-DocLayout-L"))
            ),
            formula_model_dir=formula_dir,
            formula_model_name=str(
                default_value(
                    "formula_model_name",
                    _model_name_from_dir(formula_dir, "PP-FormulaNet_plus-M"),
                )
            ),
        )

    def with_frontend_params(self, params: Dict[str, Any]) -> "ModelRuntimeConfig":
        layout_dir = str(params.get("layout_model_dir") or self.layout_model_dir)
        formula_dir = str(params.get("formula_model_dir") or self.formula_model_dir)
        return replace(
            self,
            device=str(params.get("ocr_device") or self.device),
            use_doc_orientation=_as_bool(
                params.get("pipeline_use_doc_orientation", self.use_doc_orientation),
                self.use_doc_orientation,
            ),
            use_doc_unwarping=_as_bool(
                params.get("pipeline_use_doc_unwarping", self.use_doc_unwarping),
                self.use_doc_unwarping,
            ),
            layout_model_dir=layout_dir,
            layout_model_name=str(
                params.get("layout_model_name")
                or _model_name_from_dir(layout_dir, self.layout_model_name)
            ),
            formula_model_dir=formula_dir,
            formula_model_name=str(
                params.get("formula_model_name")
                or _model_name_from_dir(formula_dir, self.formula_model_name)
            ),
        )


def _load_paddle_component(name: str):
    try:
        import paddleocr
    except ImportError as exc:
        raise RuntimeError(
            "PaddleOCR 未安装或不可导入；请安装与模型版本匹配的 paddleocr。"
        ) from exc
    try:
        return getattr(paddleocr, name)
    except AttributeError as exc:
        raise RuntimeError(f"当前 paddleocr 版本缺少组件: {name}") from exc


class ModelManager:
    """Singleton model registry with configuration-aware caches."""

    _instance: Optional["ModelManager"] = None
    _instance_lock = RLock()

    def __new__(cls, *args, **kwargs):
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialize()
            return cls._instance

    def _initialize(self) -> None:
        self.base_dir = _project_root()
        self._lock = RLock()
        self.config = ModelRuntimeConfig.from_defaults()
        self._ocr_instance = None
        self._ocr_key: Optional[Tuple[Any, ...]] = None
        self._pipeline_instance = None
        self._pipeline_key: Optional[Tuple[Any, ...]] = None
        self._pure_formula_instance = None
        self._pure_formula_key: Optional[Tuple[Any, ...]] = None
        self._layout_instance = None
        self._layout_key: Optional[Tuple[Any, ...]] = None

    @property
    def device(self) -> str:
        return self.config.device

    @device.setter
    def device(self, value: str) -> None:
        self.configure(replace(self.config, device=str(value)))

    def _model_dir(self, name: str) -> str:
        path = Path(name)
        if path.is_absolute():
            return str(path)
        return str(self.base_dir / "models" / name)

    def configure(self, config: ModelRuntimeConfig) -> bool:
        """Apply configuration and invalidate caches only when it changed."""
        with self._lock:
            if config == self.config:
                return False
            self.config = config
            os.environ["OCR_DEVICE"] = config.device
            self.release_all_models()
            _sync_legacy_globals(config)
            return True

    def configure_from_params(self, params: Dict[str, Any]) -> bool:
        return self.configure(self.config.with_frontend_params(params or {}))

    def get_ocr_model(
        self,
        model_type: str = "mobile",
        custom_det_path: Optional[str] = None,
        custom_rec_path: Optional[str] = None,
    ):
        key = (self.config.device, model_type, custom_det_path, custom_rec_path)
        with self._lock:
            if self._ocr_instance is not None and self._ocr_key == key:
                return self._ocr_instance

            if model_type == "mobile":
                det_dir = self._model_dir("PP-OCRv5_mobile_det")
                rec_dir = self._model_dir("PP-OCRv5_mobile_rec")
            elif model_type == "server":
                det_dir = self._model_dir("PP-OCRv5_server_det")
                rec_dir = self._model_dir("PP-OCRv5_server_rec")
            elif model_type == "custom":
                if not custom_det_path or not custom_rec_path:
                    raise ValueError("custom 模式必须同时提供 det 与 rec 模型路径")
                det_dir, rec_dir = custom_det_path, custom_rec_path
            else:
                raise ValueError(f"不支持的 model_type: {model_type}")

            PaddleOCR = _load_paddle_component("PaddleOCR")
            self._ocr_instance = PaddleOCR(
                text_detection_model_dir=det_dir,
                text_recognition_model_dir=rec_dir,
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
                device=self.config.device,
            )
            self._ocr_key = key
            return self._ocr_instance

    def get_pipeline_model(self):
        cfg = self.config
        key = (
            cfg.device,
            cfg.use_doc_orientation,
            cfg.use_doc_unwarping,
            cfg.layout_model_dir,
            cfg.layout_model_name,
            cfg.formula_model_dir,
            cfg.formula_model_name,
        )
        with self._lock:
            if self._pipeline_instance is not None and self._pipeline_key == key:
                return self._pipeline_instance
            FormulaRecognitionPipeline = _load_paddle_component("FormulaRecognitionPipeline")
            self._pipeline_instance = FormulaRecognitionPipeline(
                use_doc_orientation_classify=cfg.use_doc_orientation,
                doc_orientation_classify_model_dir=self._model_dir("PP-LCNet_x1_0_doc_ori"),
                use_doc_unwarping=cfg.use_doc_unwarping,
                doc_unwarping_model_dir=self._model_dir("UVDoc"),
                use_layout_detection=True,
                layout_detection_model_name=cfg.layout_model_name,
                layout_detection_model_dir=self._model_dir(cfg.layout_model_dir),
                formula_recognition_model_name=cfg.formula_model_name,
                formula_recognition_model_dir=self._model_dir(cfg.formula_model_dir),
                device=cfg.device,
            )
            self._pipeline_key = key
            return self._pipeline_instance

    def get_pure_formula_model(self):
        cfg = self.config
        key = (cfg.device, cfg.formula_model_dir, cfg.formula_model_name)
        with self._lock:
            if self._pure_formula_instance is not None and self._pure_formula_key == key:
                return self._pure_formula_instance
            FormulaRecognition = _load_paddle_component("FormulaRecognition")
            self._pure_formula_instance = FormulaRecognition(
                model_name=cfg.formula_model_name,
                model_dir=self._model_dir(cfg.formula_model_dir),
                device=cfg.device,
            )
            self._pure_formula_key = key
            return self._pure_formula_instance

    def get_layout_model(self):
        cfg = self.config
        key = (cfg.device, cfg.layout_model_dir, cfg.layout_model_name)
        with self._lock:
            if self._layout_instance is not None and self._layout_key == key:
                return self._layout_instance
            LayoutDetection = _load_paddle_component("LayoutDetection")
            self._layout_instance = LayoutDetection(
                model_name=cfg.layout_model_name,
                model_dir=self._model_dir(cfg.layout_model_dir),
                device=cfg.device,
            )
            self._layout_key = key
            return self._layout_instance

    def release_all_models(self) -> None:
        with self._lock:
            self._ocr_instance = None
            self._ocr_key = None
            self._pipeline_instance = None
            self._pipeline_key = None
            self._pure_formula_instance = None
            self._pure_formula_key = None
            self._layout_instance = None
            self._layout_key = None
        gc.collect()


model_manager = ModelManager()


def _sync_legacy_globals(cfg: ModelRuntimeConfig) -> None:
    global MODEL_DEVICE, PIPELINE_USE_DOC_ORIENTATION, PIPELINE_USE_DOC_UNWARPING
    global LAYOUT_MODEL_DIR, LAYOUT_MODEL_NAME, FORMULA_MODEL_DIR, FORMULA_MODEL_NAME
    MODEL_DEVICE = cfg.device
    PIPELINE_USE_DOC_ORIENTATION = cfg.use_doc_orientation
    PIPELINE_USE_DOC_UNWARPING = cfg.use_doc_unwarping
    LAYOUT_MODEL_DIR = cfg.layout_model_dir
    LAYOUT_MODEL_NAME = cfg.layout_model_name
    FORMULA_MODEL_DIR = cfg.formula_model_dir
    FORMULA_MODEL_NAME = cfg.formula_model_name


_sync_legacy_globals(model_manager.config)


def sync_ocr_runtime_params(params: Dict[str, Any]) -> None:
    """Synchronize GUI settings with post-processing and model caches."""
    from ocr import ocr_config
    from ocr.formula_rec import config as formula_config

    params = params or {}
    updates = {
        "OCR_RECOVER_FORMULAS": _as_bool(
            params.get("ocr_recover_formulas", ocr_config.OCR_RECOVER_FORMULAS),
            bool(ocr_config.OCR_RECOVER_FORMULAS),
        ),
        "OCR_MARK_CODE_CONTEXT": _as_bool(
            params.get("ocr_mark_code_context", ocr_config.OCR_MARK_CODE_CONTEXT),
            bool(ocr_config.OCR_MARK_CODE_CONTEXT),
        ),
        "OCR_TEXT_MIN_SCORE": max(
            0.0,
            min(1.0, float(params.get("ocr_text_min_score", ocr_config.OCR_TEXT_MIN_SCORE))),
        ),
        "OCR_FORMULA_THRESHOLD": max(
            1,
            int(float(params.get("ocr_formula_threshold", ocr_config.OCR_FORMULA_THRESHOLD))),
        ),
    }
    for name, value in updates.items():
        setattr(ocr_config, name, value)

    # Several compatibility modules historically used ``from ocr_config import *``.
    # Updating their globals keeps already-imported functions in sync with the GUI.
    for module_name in (
        "ocr.paddleEnter",
        "ocr.ocr_signals",
        "ocr.mixed_formula",
        "ocr.code_detection",
        "ocr.formula_recovery",
        "ocr.sparse_formula",
        "ocr.postprocess",
    ):
        module = sys.modules.get(module_name)
        if module is not None:
            for name, value in updates.items():
                if hasattr(module, name):
                    setattr(module, name, value)

    formula_config.apply_runtime_params(params)
    model_manager.configure_from_params(params)
