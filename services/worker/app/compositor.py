"""Production remediation compositor: sigmoid alpha, speck cleanup, de-halo, union-box centering."""

from __future__ import annotations

import numpy as np
from PIL import Image
from scipy import ndimage


def logits_to_alpha(logits: np.ndarray) -> np.ndarray:
    """Convert raw segmentation logits to [0, 1] alpha via sigmoid without clipping soft edges."""
    x = np.clip(np.asarray(logits, dtype=np.float32), -50.0, 50.0)
    return 1.0 / (1.0 + np.exp(-x))


def remove_small_specks(
    alpha: np.ndarray,
    fg_thresh: float = 0.5,
    min_area_ratio: float = 0.02,
) -> np.ndarray:
    """Remove isolated connected components smaller than min_area_ratio of total foreground area."""
    binary = alpha >= fg_thresh
    total_fg = int(np.sum(binary))
    if total_fg == 0:
        return alpha

    labeled, num_features = ndimage.label(binary)
    if num_features <= 1:
        return alpha

    min_pixels = total_fg * min_area_ratio
    cleaned = alpha.copy()
    for comp_id in range(1, num_features + 1):
        comp_mask = labeled == comp_id
        if int(np.sum(comp_mask)) < min_pixels:
            cleaned[comp_mask] = 0.0
    return cleaned


def dehalo_foreground(
    rgb: np.ndarray,
    alpha: np.ndarray,
    bg_color: tuple[float, float, float] | None = None,
) -> np.ndarray:
    """Reduce background color bleed on semi-transparent borders (0.02 < alpha < 0.98)."""
    out = rgb.astype(np.float32).copy()
    a = np.asarray(alpha, dtype=np.float32)

    if bg_color is None:
        bg_mask = a < 0.02
        if np.any(bg_mask):
            bg_est = np.mean(out[bg_mask], axis=0)
        else:
            bg_est = np.array([255.0, 255.0, 255.0], dtype=np.float32)
    else:
        bg_est = np.asarray(bg_color, dtype=np.float32)

    edge_mask = (a > 0.02) & (a < 0.98)
    if np.any(edge_mask):
        a_edge = a[edge_mask][:, None]
        # Unmix: fg = (observed - (1 - alpha) * bg) / alpha
        unmixed = (out[edge_mask] - (1.0 - a_edge) * bg_est[None, :]) / np.maximum(a_edge, 0.05)
        out[edge_mask] = np.clip(unmixed, 0.0, 255.0)

    return out.astype(np.uint8)


def compute_union_bbox(alpha: np.ndarray, thresh: float = 0.1) -> tuple[int, int, int, int]:
    """Compute combined union bounding box (x1, y1, x2, y2) of all foreground pixels."""
    ys, xs = np.where(alpha >= thresh)
    if ys.size == 0 or xs.size == 0:
        h, w = alpha.shape[:2]
        return (0, 0, w, h)
    return (int(np.min(xs)), int(np.min(ys)), int(np.max(xs)) + 1, int(np.max(ys)) + 1)


def center_and_composite(
    rgb: np.ndarray,
    alpha: np.ndarray,
    target_size: int = 1000,
    fill_ratio: float = 0.85,
    max_upscale: float = 2.0,
) -> np.ndarray:
    """De-halo, crop to union bbox, center at fill_ratio on #FFFFFF with Lanczos."""
    dehaloed = dehalo_foreground(rgb, alpha)
    x1, y1, x2, y2 = compute_union_bbox(alpha)

    crop_rgb = dehaloed[y1:y2, x1:x2]
    crop_alpha = alpha[y1:y2, x1:x2]
    ch, cw = crop_rgb.shape[:2]

    desired_max_dim = int(round(target_size * fill_ratio))
    scale = min(desired_max_dim / max(1, cw), desired_max_dim / max(1, ch), max_upscale)
    new_w = max(1, int(round(cw * scale)))
    new_h = max(1, int(round(ch * scale)))

    resized_rgb = np.asarray(
        Image.fromarray(crop_rgb, mode="RGB").resize((new_w, new_h), Image.Resampling.LANCZOS),
        dtype=np.float32,
    )
    resized_alpha = np.asarray(
        Image.fromarray((np.clip(crop_alpha, 0.0, 1.0) * 255.0).astype(np.uint8), mode="L").resize(
            (new_w, new_h), Image.Resampling.LANCZOS
        ),
        dtype=np.float32,
    ) / 255.0

    canvas = np.full((target_size, target_size, 3), fill_value=255.0, dtype=np.float32)
    off_x = (target_size - new_w) // 2
    off_y = (target_size - new_h) // 2

    a3 = resized_alpha[:, :, None]
    canvas[off_y : off_y + new_h, off_x : off_x + new_w] = (
        resized_rgb * a3 + 255.0 * (1.0 - a3)
    )
    return np.clip(canvas, 0.0, 255.0).astype(np.uint8)
