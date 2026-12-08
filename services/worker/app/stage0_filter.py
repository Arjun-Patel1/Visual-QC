"""Stage 0 deterministic CPU filter: resolution, aspect ratio, border whiteness, hashes."""

from __future__ import annotations

import numpy as np

from cv_preprocess.hashing import compute_phash_hex, compute_sha256
from rule_engine.schemas import Stage0Metrics


def compute_border_white_ratio(rgb: np.ndarray, border_frac: float = 0.05, white_thresh: int = 240) -> float:
    """Compute fraction of border pixels that are near-white (R,G,B >= white_thresh)."""
    h, w = rgb.shape[:2]
    bw = max(1, int(round(min(h, w) * border_frac)))

    top = rgb[:bw, :, :]
    bottom = rgb[h - bw :, :, :]
    left = rgb[bw : h - bw, :bw, :]
    right = rgb[bw : h - bw, w - bw :, :]

    border_pixels = np.concatenate(
        [
            top.reshape(-1, 3),
            bottom.reshape(-1, 3),
            left.reshape(-1, 3),
            right.reshape(-1, 3),
        ],
        axis=0,
    )
    if border_pixels.size == 0:
        return 1.0

    is_white = np.all(border_pixels >= white_thresh, axis=1)
    return float(np.mean(is_white))


def run_stage0_filter(rgb: np.ndarray, raw_bytes: bytes | None = None) -> Stage0Metrics:
    """Compute deterministic Stage 0 metrics for an sRGB image."""
    h, w = rgb.shape[:2]
    aspect_ratio = float(w) / float(h)
    border_white_ratio = compute_border_white_ratio(rgb)
    sha256_hex = compute_sha256(raw_bytes) if raw_bytes is not None else compute_sha256(rgb.tobytes())
    phash_hex = compute_phash_hex(rgb)

    return Stage0Metrics(
        width=w,
        height=h,
        aspect_ratio=aspect_ratio,
        border_white_ratio=border_white_ratio,
        sha256=sha256_hex,
        phash_hex=phash_hex,
    )
