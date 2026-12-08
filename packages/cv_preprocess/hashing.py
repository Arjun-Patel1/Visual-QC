"""Cryptographic and perceptual hashing utilities."""

from __future__ import annotations

import hashlib

import numpy as np
from PIL import Image


def compute_sha256(raw_bytes: bytes) -> str:
    """Compute exact SHA-256 hex digest of raw bytes."""
    return hashlib.sha256(raw_bytes).hexdigest()


def compute_phash_hex(rgb: np.ndarray) -> str:
    """Compute a 64-bit perceptual hash (16-char hex) for offline dedup/analysis only.

    NEVER use pHash for compliance verdict caching.
    """
    if rgb.ndim != 3 or rgb.shape[2] != 3:
        raise ValueError(f"Expected HxWx3 RGB array, got shape {rgb.shape}")

    # Resize to 32x32 grayscale, compute 2D DCT via separable 1D cosine transform,
    # take top-left 8x8 low-frequency coefficients (excluding DC) and threshold by median.
    gray = Image.fromarray(rgb, mode="RGB").convert("L").resize((32, 32), Image.Resampling.BICUBIC)
    pixels = np.asarray(gray, dtype=np.float64)

    n = 32
    k = np.arange(n)[:, None]
    x = np.arange(n)[None, :]
    dct_mat = np.cos(np.pi * (2 * x + 1) * k / (2 * n))
    dct = dct_mat @ pixels @ dct_mat.T

    low_freq = dct[:8, :8].flatten()
    # Exclude DC component at index 0 for median calculation
    ac_components = low_freq[1:]
    median_val = float(np.median(ac_components))

    bits = (low_freq > median_val).astype(np.uint8)
    # Pack 64 bits into 16 hex chars
    value = 0
    for bit in bits:
        value = (value << 1) | int(bit)
    return f"{value:016x}"
