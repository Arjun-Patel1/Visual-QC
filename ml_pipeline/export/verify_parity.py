"""Numerical parity gate between PyTorch FP32 reference and ONNX/TensorRT outputs."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class ParityReport:
    passed: bool
    has_nan_or_inf: bool
    max_abs_diff: float
    mean_abs_diff: float
    miou: float
    reason: str | None = None


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -50.0, 50.0)))


def check_parity(
    ref_logits: np.ndarray,
    test_logits: np.ndarray,
    max_abs_tol: float = 0.02,
    mean_abs_tol: float = 0.005,
    min_miou: float = 0.98,
) -> ParityReport:
    """Verify numerical parity, NaN/Inf absence, and sigmoid mask mIoU."""
    ref = np.asarray(ref_logits, dtype=np.float32)
    test = np.asarray(test_logits, dtype=np.float32)

    if not (np.all(np.isfinite(ref)) and np.all(np.isfinite(test))):
        return ParityReport(
            passed=False,
            has_nan_or_inf=True,
            max_abs_diff=float("inf"),
            mean_abs_diff=float("inf"),
            miou=0.0,
            reason="NaN or Inf detected in logits",
        )

    diff = np.abs(ref - test)
    max_diff = float(np.max(diff))
    mean_diff = float(np.mean(diff))

    ref_mask = _sigmoid(ref) >= 0.5
    test_mask = _sigmoid(test) >= 0.5
    intersection = float(np.sum(ref_mask & test_mask))
    union = float(np.sum(ref_mask | test_mask))
    miou = intersection / union if union > 0 else 1.0

    if max_diff > max_abs_tol:
        return ParityReport(
            passed=False,
            has_nan_or_inf=False,
            max_abs_diff=max_diff,
            mean_abs_diff=mean_diff,
            miou=miou,
            reason=f"max_abs_diff {max_diff:.5f} exceeds tolerance {max_abs_tol}",
        )
    if mean_diff > mean_abs_tol:
        return ParityReport(
            passed=False,
            has_nan_or_inf=False,
            max_abs_diff=max_diff,
            mean_abs_diff=mean_diff,
            miou=miou,
            reason=f"mean_abs_diff {mean_diff:.5f} exceeds tolerance {mean_abs_tol}",
        )
    if miou < min_miou:
        return ParityReport(
            passed=False,
            has_nan_or_inf=False,
            max_abs_diff=max_diff,
            mean_abs_diff=mean_diff,
            miou=miou,
            reason=f"mIoU {miou:.4f} below minimum {min_miou}",
        )

    return ParityReport(
        passed=True,
        has_nan_or_inf=False,
        max_abs_diff=max_diff,
        mean_abs_diff=mean_diff,
        miou=miou,
        reason=None,
    )
