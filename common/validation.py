"""Dependency-light validation result types shared across pipelines."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass(slots=True)
class ValidationResult:
    """Normalized validation outcome for recognition/retry workflows."""

    valid: bool
    score: float
    text: str
    retry: bool
    reason: str
    quality: float = 0.0
    normalized_text: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def final_text(self) -> str:
        return self.normalized_text if self.normalized_text is not None else self.text
