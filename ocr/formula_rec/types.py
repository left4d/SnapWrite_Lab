"""Formula-candidate value objects.

This module intentionally has no OCR/model imports so candidate records can be
used by tests, adapters, and geometry code without initializing the pipeline.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List


@dataclass(slots=True)
class Candidate:
    bbox: List[float]
    source: str
    score: float
    area: float
    priority: float
    rescue_mode: str = ""
    fragment_count: int = 0
    math_score: float = 0.0
    segments: List[List[float]] = field(default_factory=list)
    stitch_mode: str = "horizontal"
