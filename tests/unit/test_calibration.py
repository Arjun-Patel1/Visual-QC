"""Unit tests for temperature scaling calibration and ECE."""

from __future__ import annotations

import numpy as np

from ml_pipeline.training.calibrate import _sigmoid, compute_ece, fit_temperature


def test_temperature_scaling_reduces_ece_on_overconfident_logits() -> None:
    rng = np.random.default_rng(123)
    # Generate synthetic logits that are systematically overconfident (scaled by 4x)
    true_logits = rng.normal(0.0, 1.5, size=1000)
    true_probs = _sigmoid(true_logits)
    labels = rng.binomial(1, true_probs).astype(np.float64)

    overconfident_logits = true_logits * 4.0
    ece_before = compute_ece(_sigmoid(overconfident_logits), labels)
    assert ece_before > 0.10

    temp = fit_temperature(overconfident_logits, labels)
    assert temp > 1.0

    ece_after = compute_ece(_sigmoid(overconfident_logits / temp), labels)
    assert ece_after <= 0.03
    assert ece_after < ece_before
