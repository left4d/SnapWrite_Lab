"""Coherent document/line handwriting effects.

These helpers turn UI strengths into visible, bounded effects.  They are kept
independent from layout and formula modules so text and math use the same
semantics.
"""
from __future__ import annotations

import math
import random
from typing import Any, Mapping, Sequence, Tuple

from PIL import Image


def sample_signed_strength(
    strength: float,
    *,
    minimum_ratio: float = 0.75,
    maximum_ratio: float = 1.15,
) -> float:
    """Return a visible signed strength without collapsing close to zero.

    A zero-centred Gaussian made a non-zero UI setting frequently look disabled.
    The sign remains random, while the magnitude stays near the selected value.
    """
    value = abs(float(strength or 0.0))
    if value <= 0.0:
        return 0.0
    magnitude = value * random.uniform(minimum_ratio, maximum_ratio)
    return magnitude if random.random() >= 0.5 else -magnitude


def sample_positive_amplitude(
    strength: float,
    *,
    minimum_ratio: float = 0.65,
    maximum_ratio: float = 1.20,
) -> float:
    """Sample a positive amplitude close to the selected UI value."""
    value = abs(float(strength or 0.0))
    if value <= 0.0:
        return 0.0
    return value * random.uniform(minimum_ratio, maximum_ratio)


def read_range(
    params: Mapping[str, Any],
    key: str,
    default: Tuple[float, float],
) -> Tuple[float, float]:
    value = params.get(key, default)
    try:
        if isinstance(value, Sequence) and not isinstance(value, (str, bytes)) and len(value) == 2:
            lo, hi = float(value[0]), float(value[1])
            return (lo, hi) if lo <= hi else (hi, lo)
    except (TypeError, ValueError):
        pass
    return default


def baseline_wave_offset(
    x: float,
    *,
    origin_x: float,
    amplitude: float,
    frequency: float,
    phase: float,
) -> float:
    if amplitude == 0.0 or frequency == 0.0:
        return 0.0
    return math.sin((x - origin_x) * frequency + phase) * amplitude


def shear_rgba(image: Image.Image, shear: float) -> Image.Image:
    """Apply a transparent horizontal italic shear without clipping glyph ink."""
    if image is None or abs(float(shear or 0.0)) < 1e-6:
        return image

    source = image.convert("RGBA")
    width, height = source.size
    shift = float(shear) * height
    left_padding = max(0.0, -shift)
    extra_width = int(math.ceil(abs(shift)))
    output_width = max(1, width + extra_width)

    # Pillow affine coefficients map output coordinates back to input.
    coefficients = (
        1.0,
        float(shear),
        -float(shear) * height - left_padding,
        0.0,
        1.0,
        0.0,
    )
    return source.transform(
        (output_width, height),
        Image.Transform.AFFINE,
        coefficients,
        resample=Image.Resampling.BICUBIC,
        fillcolor=(0, 0, 0, 0),
    )
