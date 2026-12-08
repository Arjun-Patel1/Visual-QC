"""Deterministic CPU/mock inference adapter for local development and testing."""

from __future__ import annotations

import numpy as np
from PIL import Image

from cv_preprocess.transforms import resize_pad_square
from rule_engine.schemas import ActionType, DefectBox, RuleProfile, Stage1Metrics


def _laplacian_variance(rgb: np.ndarray) -> float:
    """Compute a simple 2D discrete Laplacian variance as a sharpness proxy."""
    gray = np.mean(rgb.astype(np.float32), axis=2)
    if gray.shape[0] < 3 or gray.shape[1] < 3:
        return 0.0
    lap = (
        gray[:-2, 1:-1]
        + gray[2:, 1:-1]
        + gray[1:-1, :-2]
        + gray[1:-1, 2:]
        - 4.0 * gray[1:-1, 1:-1]
    )
    return float(np.var(lap))


class LocalDevAdapter:
    """Deterministic CPU-only InferenceBackend for Milestone 0/1."""

    def __init__(self, simulate_harm: bool = False) -> None:
        self.simulate_harm = simulate_harm
        self.model_versions = {
            "stage1_audit": "local-dev-0.1.0",
            "stage2_remediate": "local-dev-0.1.0",
        }

    def run_stage1_audit(
        self,
        rgb: np.ndarray,
        title: str | None = None,
        category: str | None = None,
    ) -> Stage1Metrics:
        """Deterministic CPU audit using Laplacian variance and border heuristics."""
        lap_var = _laplacian_variance(rgb)
        # Map Laplacian variance to blur_prob in [0, 1]
        # Sharp images with edges have higher variance; uniform/blurry images have low variance.
        # Note: a solid white/clean image with a centered product has edges; very blurry has < 15.0.
        blur_prob = float(np.clip(1.0 - (lap_var / 100.0), 0.0, 1.0)) if lap_var < 25.0 else 0.10
        aesthetic_score = 0.80 if blur_prob < 0.45 else 0.30

        # Deterministic title similarity: 0.85 unless title explicitly signals mismatch
        title_similarity = 0.85
        if title and "mismatch" in title.lower():
            title_similarity = 0.10

        defects: list[DefectBox] = []
        # Check border non-white ratio as a proxy for background clutter
        h, w = rgb.shape[:2]
        bw = max(1, int(round(min(h, w) * 0.05)))
        top = rgb[:bw, :, :]
        if float(np.mean(np.all(top >= 240, axis=2))) < 0.70:
            defects.append(
                DefectBox(
                    label="background_clutter",
                    confidence=0.85,
                    bbox_xyxy=(0.0, 0.0, float(w), float(h)),
                    overlaps_foreground=False,
                    foreground_overlap_ratio=0.0,
                )
            )

        return Stage1Metrics(
            aesthetic_score=aesthetic_score,
            blur_prob=blur_prob,
            title_similarity=title_similarity,
            defects=defects,
        )

    def run_stage2_remediate(
        self,
        rgb: np.ndarray,
        actions: list[ActionType],
        profile: RuleProfile,
    ) -> np.ndarray:
        """Deterministic CPU remediation."""
        if self.simulate_harm:
            # Intentionally degrade image (heavy blur / dark) to trigger Do-No-Harm Gate
            return np.full_like(rgb, fill_value=128, dtype=np.uint8)

        out = rgb.copy()

        if "REMEDIATE_BG_AND_CENTER" in actions:
            # Crop inner 80% (removing cluttered border) and pad onto clean white square
            h, w = out.shape[:2]
            margin_h = max(1, int(round(h * 0.10)))
            margin_w = max(1, int(round(w * 0.10)))
            cropped = out[margin_h : h - margin_h, margin_w : w - margin_w]
            target_size = max(profile.upscale_target_min_px, max(h, w))
            # Resize cropped to 80% of target_size, then pad to target_size with white
            inner_size = int(round(target_size * 0.80))
            inner_sq, _ = resize_pad_square(cropped, size=inner_size, pad_value=255)
            out = np.full((target_size, target_size, 3), fill_value=255, dtype=np.uint8)
            offset = (target_size - inner_size) // 2
            out[offset : offset + inner_size, offset : offset + inner_size] = inner_sq

        if "REMEDIATE_UPSCALE" in actions:
            h, w = out.shape[:2]
            short_side = min(h, w)
            if short_side < profile.upscale_target_min_px:
                scale = profile.upscale_target_min_px / float(short_side)
                new_w = int(round(w * scale))
                new_h = int(round(h * scale))
                pil_img = Image.fromarray(out, mode="RGB").resize(
                    (new_w, new_h), resample=Image.Resampling.BICUBIC
                )
                out = np.asarray(pil_img, dtype=np.uint8)

        return out
