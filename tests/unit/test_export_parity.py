"""Unit tests for ONNX/TRT parity gate and engine cache key determinism."""

from __future__ import annotations

import numpy as np

from ml_pipeline.export.ensure_trt_engines import compute_engine_cache_key
from ml_pipeline.export.verify_parity import check_parity


def test_verify_parity_passes_and_fails_appropriately() -> None:
    rng = np.random.default_rng(0)
    ref = rng.normal(0.0, 2.0, size=(1, 1, 64, 64)).astype(np.float32)

    # Clean match within tolerance
    good = ref + rng.normal(0.0, 0.001, size=ref.shape).astype(np.float32)
    rep_good = check_parity(ref, good)
    assert rep_good.passed is True
    assert rep_good.has_nan_or_inf is False
    assert rep_good.miou >= 0.98

    # NaN fails immediately
    bad_nan = ref.copy()
    bad_nan[0, 0, 0, 0] = np.nan
    rep_nan = check_parity(ref, bad_nan)
    assert rep_nan.passed is False
    assert rep_nan.has_nan_or_inf is True

    # Large drift fails
    bad_drift = ref + 0.5
    rep_drift = check_parity(ref, bad_drift)
    assert rep_drift.passed is False


def test_engine_cache_key_changes_on_any_input_change() -> None:
    base = compute_engine_cache_key("abc", "sm89", "8.6.1", "--fp16", "fp16_mixed")
    assert base != compute_engine_cache_key("def", "sm89", "8.6.1", "--fp16", "fp16_mixed")
    assert base != compute_engine_cache_key("abc", "sm86", "8.6.1", "--fp16", "fp16_mixed")
    assert base != compute_engine_cache_key("abc", "sm89", "10.0.0", "--fp16", "fp16_mixed")
    assert base != compute_engine_cache_key("abc", "sm89", "8.6.1", "--fp16 --int8", "fp16_mixed")
