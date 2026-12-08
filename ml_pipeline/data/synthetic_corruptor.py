"""Deterministic synthetic defect generator with exact ground-truth bboxes and masks."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


@dataclass(frozen=True)
class CorruptionResult:
    rgb: np.ndarray
    bbox_xyxy: tuple[int, int, int, int]
    mask: np.ndarray  # HxW uint8 binary mask (0 or 1)
    label: str


def add_overlay_watermark(
    rgb: np.ndarray,
    text: str = "SAMPLE",
    seed: int = 42,
) -> CorruptionResult:
    """Add a semi-transparent watermark and return exact bbox and binary mask."""
    rng = np.random.default_rng(seed)
    h, w = rgb.shape[:2]
    base = Image.fromarray(rgb, mode="RGB").convert("RGBA")
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    x1 = int(rng.integers(max(1, w // 6), max(2, w // 2)))
    y1 = int(rng.integers(max(1, h // 6), max(2, h // 2)))
    bw = max(40, w // 4)
    bh = max(20, h // 10)
    x2 = min(w - 1, x1 + bw)
    y2 = min(h - 1, y1 + bh)

    draw.rectangle([x1, y1, x2, y2], fill=(200, 200, 200, 110))
    draw.text((x1 + 6, y1 + 4), text, fill=(60, 60, 60, 180))

    composited = Image.alpha_composite(base, overlay).convert("RGB")
    mask = np.zeros((h, w), dtype=np.uint8)
    mask[y1:y2, x1:x2] = 1
    return CorruptionResult(
        rgb=np.asarray(composited, dtype=np.uint8),
        bbox_xyxy=(x1, y1, x2, y2),
        mask=mask,
        label="overlay_watermark",
    )


def add_promo_badge(
    rgb: np.ndarray,
    text: str = "50% OFF",
    seed: int = 42,
) -> CorruptionResult:
    """Add a corner promo badge and return exact bbox and binary mask."""
    h, w = rgb.shape[:2]
    base = Image.fromarray(rgb, mode="RGB")
    draw = ImageDraw.Draw(base)

    bw = max(50, w // 5)
    bh = max(24, h // 10)
    x1, y1 = 8, 8
    x2, y2 = min(w - 1, x1 + bw), min(h - 1, y1 + bh)
    draw.rectangle([x1, y1, x2, y2], fill=(220, 30, 30))
    draw.text((x1 + 6, y1 + 6), text, fill=(255, 255, 255))

    mask = np.zeros((h, w), dtype=np.uint8)
    mask[y1:y2, x1:x2] = 1
    return CorruptionResult(
        rgb=np.asarray(base, dtype=np.uint8),
        bbox_xyxy=(x1, y1, x2, y2),
        mask=mask,
        label="promo_badge",
    )


def add_artificial_border(
    rgb: np.ndarray,
    color: tuple[int, int, int] = (40, 40, 40),
    thickness: int = 20,
) -> CorruptionResult:
    """Add a solid colored frame around the image."""
    h, w = rgb.shape[:2]
    out = rgb.copy()
    t = min(thickness, h // 4, w // 4)
    out[:t, :] = color
    out[h - t :, :] = color
    out[:, :t] = color
    out[:, w - t :] = color

    mask = np.zeros((h, w), dtype=np.uint8)
    mask[:t, :] = 1
    mask[h - t :, :] = 1
    mask[:, :t] = 1
    mask[:, w - t :] = 1
    return CorruptionResult(
        rgb=out,
        bbox_xyxy=(0, 0, w, h),
        mask=mask,
        label="border_non_compliant",
    )


def add_motion_blur(rgb: np.ndarray, level: int = 3) -> np.ndarray:
    """Apply controlled Gaussian blur degradation (level 1..5)."""
    radius = max(1, min(5, level)) * 2.0
    return np.asarray(Image.fromarray(rgb, mode="RGB").filter(ImageFilter.GaussianBlur(radius)), dtype=np.uint8)


def add_exposure_shift(rgb: np.ndarray, level: int = 3) -> np.ndarray:
    """Apply controlled exposure shift (level 1..5)."""
    factor = 1.0 + (max(1, min(5, level)) * 0.15)
    shifted = np.clip(rgb.astype(np.float32) * factor, 0, 255).astype(np.uint8)
    return shifted
