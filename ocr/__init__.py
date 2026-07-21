"""OCR package with lazy model loading and legacy import compatibility."""
from __future__ import annotations

import sys

from .model_manager import ModelManager, model_manager
from . import adapter as adapter

# There is intentionally only one physical module: ``ocr/adapter.py``.
# Register the historical mixed-case import name in sys.modules so code using
# ``from ocr.Adapter import OcrAdapter`` continues to work on both Windows and
# case-sensitive platforms without shipping two case-colliding files.
sys.modules.setdefault(__name__ + ".Adapter", adapter)

__all__ = ["ModelManager", "model_manager", "adapter"]
