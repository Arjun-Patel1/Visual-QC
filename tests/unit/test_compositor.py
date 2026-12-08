"""Unit tests for services/worker/app/compositor.py."""

from __future__ import annotations

import numpy as np

from services.worker.app.compositor import (
    center_and_composite,
    compute_union_bbox,
    dehalo_foreground,
    logits_to_alpha,
    remove_small_specks,
)


def test_logits_to_alpha_sigmoid_preserves_soft_edges() -> None:
    logits = np.array([-10.0, 0.0, 10.0], dtype=np.float32)
    alpha = logits_to_alpha(logits)
    assert alpha[0] < 0.001
    assert np.isclose(alpha[1], 0.5, atol=1e-5)
    assert alpha[2] > 0.999


def test_remove_small_specks_cleans_tiny_noise() -> None:
    alpha = np.zeros((100, 100), dtype=np.float32)
    # Main object: 40x40 = 1600 pixels
    alpha[30:70, 30:70] = 1.0
    # Tiny speck: 2x2 = 4 pixels (< 2% of 1604)
    alpha[5:7, 5:7] = 1.0

    cleaned = remove_small_specks(alpha, min_area_ratio=0.02)
    assert np.sum(cleaned[5:7, 5:7]) == 0.0
    assert np.sum(cleaned[30:70, 30:70]) == 1600.0


def test_union_bbox_multi_item_bundle() -> None:
    alpha = np.zeros((100, 100), dtype=np.float32)
    alpha[10:30, 10:30] = 1.0
    alpha[60:80, 70:90] = 1.0
    x1, y1, x2, y2 = compute_union_bbox(alpha)
    assert (x1, y1, x2, y2) == (10, 10, 90, 80)


def test_dehalo_reduces_background_color_bleed() -> None:
    # Green background (0, 255, 0) bleeding into red foreground (255, 0, 0) at alpha=0.5
    alpha = np.zeros((20, 20), dtype=np.float32)
    alpha[5:15, 5:15] = 0.5
    alpha[7:13, 7:13] = 1.0

    rgb = np.zeros((20, 20, 3), dtype=np.uint8)
    rgb[:, :] = [0, 255, 0]  # green bg
    rgb[7:13, 7:13] = [255, 0, 0]  # pure red core
    # Blended edge: 0.5 * red + 0.5 * green = (127, 127, 0)
    rgb[5:7, 5:15] = [127, 127, 0]

    dehaloed = dehalo_foreground(rgb, alpha)
    # Green channel on edge should drop significantly after unmixing
    assert dehaloed[5, 5, 1] < rgb[5, 5, 1]

    composited = center_and_composite(rgb, alpha, target_size=100)
    assert composited.shape == (100, 100, 3)
