"""Dual offline evaluation runner (Synthetic Stress + Real-World Golden slices)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class EvalSampleResult:
    category: str
    compliance_before: bool
    compliance_after: bool
    remediation_attempted: bool
    miou: float = 1.0
    delta_e2000: float = 0.0


@dataclass(frozen=True)
class SliceReport:
    category: str
    count: int
    mean_miou: float
    mean_delta_e2000: float
    fix_harm_rate: float


def compute_foreground_delta_e(
    orig_rgb: np.ndarray,
    remediated_rgb: np.ndarray,
    alpha: np.ndarray,
    alpha_thresh: float = 0.95,
) -> float:
    """Compute approximate perceptual color shift (ΔE) inside eroded foreground core."""
    mask = alpha > alpha_thresh
    if not np.any(mask):
        return 0.0
    diff = orig_rgb[mask].astype(np.float32) - remediated_rgb[mask].astype(np.float32)
    # Euclidean distance in sRGB scaled to [0, 100] as a fast CPU proxy for ΔE2000
    dist = np.sqrt(np.sum(diff**2, axis=-1)) * (100.0 / (255.0 * np.sqrt(3.0)))
    return float(np.mean(dist))


def compute_fix_harm_rate(results: list[EvalSampleResult]) -> float:
    """Compute fraction of attempted remediations that caused compliance regression."""
    attempted = [r for r in results if r.remediation_attempted]
    if not attempted:
        return 0.0
    harmed = sum(1 for r in attempted if r.compliance_before and not r.compliance_after)
    return float(harmed) / float(len(attempted))


def evaluate_slices(results: list[EvalSampleResult]) -> dict[str, SliceReport]:
    """Aggregate evaluation metrics by category slice."""
    by_cat: dict[str, list[EvalSampleResult]] = {}
    for r in results:
        by_cat.setdefault(r.category, []).append(r)

    reports: dict[str, SliceReport] = {}
    for cat, items in sorted(by_cat.items()):
        reports[cat] = SliceReport(
            category=cat,
            count=len(items),
            mean_miou=float(np.mean([i.miou for i in items])),
            mean_delta_e2000=float(np.mean([i.delta_e2000 for i in items])),
            fix_harm_rate=compute_fix_harm_rate(items),
        )
    return reports
