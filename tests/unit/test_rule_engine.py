"""Unit tests for packages/rule_engine."""

from __future__ import annotations

from rule_engine.evaluator import evaluate_and_plan
from rule_engine.schemas import DefectBox, RuleProfile, Stage0Metrics, Stage1Metrics


def _base_stage0(width: int = 1000, height: int = 1000, border_white: float = 0.98) -> Stage0Metrics:
    return Stage0Metrics(
        width=width,
        height=height,
        aspect_ratio=width / height,
        border_white_ratio=border_white,
        sha256="a" * 64,
        phash_hex="0" * 16,
    )


def _base_stage1(
    blur_prob: float = 0.1,
    aesthetic_score: float = 0.85,
    title_similarity: float = 0.85,
    defects: list[DefectBox] | None = None,
) -> Stage1Metrics:
    return Stage1Metrics(
        aesthetic_score=aesthetic_score,
        blur_prob=blur_prob,
        title_similarity=title_similarity,
        defects=defects or [],
    )


def test_clean_1000x1000_passes(amazon_profile: RuleProfile) -> None:
    plan = evaluate_and_plan(_base_stage0(), _base_stage1(), amazon_profile)
    assert plan.compliant is True
    assert plan.violations == []
    assert plan.planned_actions == []
    assert plan.terminal_status is None


def test_blurry_and_low_res_route_to_needs_reshoot_with_zero_stage2_actions(
    amazon_profile: RuleProfile,
) -> None:
    # < 450px
    plan_low = evaluate_and_plan(_base_stage0(width=400, height=400), _base_stage1(), amazon_profile)
    assert plan_low.compliant is False
    assert plan_low.terminal_status == "NEEDS_RESHOOT"
    assert plan_low.planned_actions == []

    # Blurry
    plan_blur = evaluate_and_plan(_base_stage0(), _base_stage1(blur_prob=0.80), amazon_profile)
    assert plan_blur.compliant is False
    assert plan_blur.terminal_status == "NEEDS_RESHOOT"
    assert plan_blur.planned_actions == []


def test_background_clutter_routes_to_remediate_bg_and_center(amazon_profile: RuleProfile) -> None:
    defect = DefectBox(
        label="background_clutter",
        confidence=0.80,
        bbox_xyxy=(0.0, 0.0, 1000.0, 1000.0),
    )
    plan = evaluate_and_plan(_base_stage0(), _base_stage1(defects=[defect]), amazon_profile)
    assert plan.compliant is False
    assert plan.terminal_status is None
    assert "REMEDIATE_BG_AND_CENTER" in plan.planned_actions


def test_watermark_overlap_routing(amazon_profile: RuleProfile) -> None:
    small_wm = DefectBox(
        label="overlay_watermark",
        confidence=0.90,
        bbox_xyxy=(10.0, 10.0, 50.0, 50.0),
        overlaps_foreground=True,
        foreground_overlap_ratio=0.04,
    )
    plan_small = evaluate_and_plan(_base_stage0(), _base_stage1(defects=[small_wm]), amazon_profile)
    assert plan_small.planned_actions == ["REMEDIATE_INPAINT"]
    assert plan_small.terminal_status is None

    large_wm = DefectBox(
        label="overlay_watermark",
        confidence=0.90,
        bbox_xyxy=(100.0, 100.0, 600.0, 600.0),
        overlaps_foreground=True,
        foreground_overlap_ratio=0.25,
    )
    plan_large = evaluate_and_plan(_base_stage0(), _base_stage1(defects=[large_wm]), amazon_profile)
    assert plan_large.terminal_status == "NEEDS_RESHOOT"
    assert plan_large.planned_actions == []


def test_title_mismatch_routes_to_needs_review(amazon_profile: RuleProfile) -> None:
    plan = evaluate_and_plan(_base_stage0(), _base_stage1(title_similarity=0.10), amazon_profile)
    assert plan.compliant is False
    assert plan.terminal_status == "NEEDS_REVIEW"
    assert plan.planned_actions == []
