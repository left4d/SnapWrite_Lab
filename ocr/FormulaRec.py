"""Backward-compatible facade for the decomposed formula recognition package."""
from __future__ import annotations
from .formula_rec.config import *
from .formula_rec.types import Candidate
from .formula_rec.candidate import CandidateBuilder
from .formula_rec.pipeline import LayoutFormulaPipeline, batch_layout

__all__ = ["Candidate", "CandidateBuilder", "LayoutFormulaPipeline", "batch_layout"]
