"""Deterministic image transforms and normalization."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image

PREPROCESS_VERSION = "0.1.0"


@dataclass(frozen=True)
class PadMetadata:
    """Metadata describing how an image was resized and padded."""

    orig_width: int
    orig_height: int
    resized_width: int
    resized_height: int
    pad_left: int
    pad_top: int
    pad_right: int
    pad_bottom: int
    target_size: int
    scale: float


def resize_pad_square(
    rgb: np.ndarray,
    size: int,
    pad_value: int = 255,
) -> tuple[np.ndarray, PadMetadata]:
    """Deterministically resize an RGB image to fit within size x size and pad to square."""
    if rgb.ndim != 3 or rgb.shape[2] != 3:
        raise ValueError(f"Expected HxWx3 RGB array, got shape {rgb.shape}")
    if size <= 0:
        raise ValueError(f"Target size must be positive, got {size}")

    orig_h, orig_w = rgb.shape[:2]
    scale = min(size / orig_w, size / orig_h)
    new_w = max(1, int(round(orig_w * scale)))
    new_h = max(1, int(round(orig_h * scale)))

    pil_img = Image.fromarray(rgb, mode="RGB")
    resized = pil_img.resize((new_w, new_h), resample=Image.Resampling.BICUBIC)
    resized_arr = np.asarray(resized, dtype=np.uint8)

    canvas = np.full((size, size, 3), fill_value=pad_value, dtype=np.uint8)
    pad_left = (size - new_w) // 2
    pad_top = (size - new_h) // 2
    pad_right = size - new_w - pad_left
    pad_bottom = size - new_h - pad_top

    canvas[pad_top : pad_top + new_h, pad_left : pad_left + new_w] = resized_arr

    meta = PadMetadata(
        orig_width=orig_w,
        orig_height=orig_h,
        resized_width=new_w,
        resized_height=new_h,
        pad_left=pad_left,
        pad_top=pad_top,
        pad_right=pad_right,
        pad_bottom=pad_bottom,
        target_size=size,
        scale=scale,
    )
    return canvas, meta


def normalize_chw(
    rgb: np.ndarray,
    mean: tuple[float, float, float] = (0.485, 0.456, 0.406),
    std: tuple[float, float, float] = (0.229, 0.224, 0.225),
) -> np.ndarray:
    """Convert HWC uint8 RGB [0..255] to normalized CHW float32 array."""
    if rgb.ndim != 3 or rgb.shape[2] != 3:
        raise ValueError(f"Expected HxWx3 RGB array, got shape {rgb.shape}")

    arr = rgb.astype(np.float32) / 255.0
    mean_arr = np.asarray(mean, dtype=np.float32).reshape(1, 1, 3)
    std_arr = np.asarray(std, dtype=np.float32).reshape(1, 1, 3)
    normalized = (arr - mean_arr) / std_arr
    return np.transpose(normalized, (2, 0, 1)).copy()
