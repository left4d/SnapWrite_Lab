"""Compatibility composition for formula-candidate rescue behavior."""
from __future__ import annotations

from .rescue_signals import RescueSignalMixin
from .local_islands import LocalFormulaIslandMixin
from .ocr_math_rescue import OcrMathRescueMixin


class CandidateRescueMixin(
    LocalFormulaIslandMixin,
    OcrMathRescueMixin,
    RescueSignalMixin,
):
    pass
