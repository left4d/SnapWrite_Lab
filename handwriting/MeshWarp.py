"""Fast local mesh-warp utilities for handwritten glyph rendering.

Key optimization:
- base coordinate grids are cached by image size, avoiding np.meshgrid allocation
  for every glyph variant.
"""
from __future__ import annotations

from functools import lru_cache

import cv2
import numpy as np


class GlyphVariantField:
    def __init__(self, writer):
        self.writer = writer

    def get_field(self, char, scale=1.0, context=None):
        """Generate a configurable low-resolution displacement field."""
        if not bool(getattr(self.writer, "mesh_warp_enabled", True)):
            return None

        strength = max(0.0, float(getattr(self.writer, "mesh_warp_strength", 1.0) or 0.0))
        jitter = max(0.0, float(getattr(self.writer, "mesh_warp_jitter", 1.0) or 0.0))
        if strength <= 0.0 or jitter <= 0.0:
            return None

        base_sigma = self.writer.group_rot_bound * 60 * strength * jitter

        if char in "∫∑∏∂":
            sigma_scale = 1.8
        elif char.isalpha():
            sigma_scale = 1.0
        else:
            sigma_scale = 0.6

        rows = max(2, min(12, int(getattr(self.writer, "mesh_warp_grid_rows", 4) or 4)))
        cols = max(2, min(12, int(getattr(self.writer, "mesh_warp_grid_cols", 4) or 4)))
        if scale >= 1.5:
            rows = min(12, rows + 1)
            cols = min(12, cols + 1)

        sigma = base_sigma * sigma_scale
        dx = np.random.normal(0, sigma, (rows, cols)).astype(np.float32)
        dy = np.random.normal(0, sigma, (rows, cols)).astype(np.float32)

        smoothness = max(0.0, float(getattr(self.writer, "mesh_warp_smoothness", 1.0) or 0.0))
        if smoothness > 0:
            blur_sigma = max(0.1, smoothness)
            dx = cv2.GaussianBlur(dx, (3, 3), blur_sigma)
            dy = cv2.GaussianBlur(dy, (3, 3), blur_sigma)

        return {"dx": dx, "dy": dy}



@lru_cache(maxsize=128)
def _base_grid(width: int, height: int):
    """Cache float32 coordinate grids shared by all glyphs of the same size."""
    x = np.arange(width, dtype=np.float32)
    y = np.arange(height, dtype=np.float32)
    return np.meshgrid(x, y)


class MeshWarpEngine:
    def warp(self, img_arr, field):
        """Apply the low-resolution field to an RGBA numpy image."""
        if field is None:
            return img_arr
        h, w = img_arr.shape[:2]

        dx_dense = cv2.resize(field["dx"], (w, h), interpolation=cv2.INTER_CUBIC)
        dy_dense = cv2.resize(field["dy"], (w, h), interpolation=cv2.INTER_CUBIC)

        grid_x, grid_y = _base_grid(w, h)
        map_x = grid_x + dx_dense
        map_y = grid_y + dy_dense

        return cv2.remap(
            img_arr,
            map_x,
            map_y,
            interpolation=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(0, 0, 0, 0),
        )
