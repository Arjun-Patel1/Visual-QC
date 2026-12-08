"""Deterministic rule evaluator and Violation-to-Action Planner."""

from __future__ import annotations

from dataclasses import dataclass

from rule_engine.schemas import (
    ActionType,
    RuleProfile,
    Stage0Metrics,
    Stage1Metrics,
    Violation,
)

TERMINAL_ESCALATION_ACTIONS: frozenset[ActionType] = frozenset({"NEEDS_RESHOOT", "REJECT_ITEM"})
REMEDIATION_ACTIONS: frozenset[ActionType] = frozenset(
    {"REMEDIATE_BG_AND_CENTER", "REMEDIATE_INPAINT", "REMEDIATE_UPSCALE"}
)


@dataclass(frozen=True)
class EvaluationPlan:
    """Result of evaluating Stage 0 + Stage 1 metrics against a RuleProfile."""

    compliant: bool
    violations: list[Violation]
    warnings: list[str]
    planned_actions: list[ActionType]
    terminal_status: str | None  # "NEEDS_RESHOOT" | "NEEDS_REVIEW" | None


def evaluate_and_plan(
    stage0: Stage0Metrics,
    stage1: Stage1Metrics,
    profile: RuleProfile,
) -> EvaluationPlan:
    """Evaluate metrics against profile and produce a deterministic action plan."""
    violations: list[Violation] = []
    warnings: list[str] = []

    short_side = min(stage0.width, stage0.height)

    # 1. Minimum resolution check -> NEEDS_RESHOOT
    if short_side < profile.min_short_side_px:
        violations.append(
            Violation(
                rule_id="BELOW_MIN_RESOLUTION",
                severity="blocker",
                action="NEEDS_RESHOOT",
                confidence=1.0,
                message=(
                    f"Short side {short_side}px is below minimum {profile.min_short_side_px}px"
                ),
            )
        )
    elif profile.upscale_min_px <= short_side < profile.upscale_target_min_px:
        violations.append(
            Violation(
                rule_id="LOW_RESOLUTION_UPSCALABLE",
                severity="major",
                action="REMEDIATE_UPSCALE",
                confidence=1.0,
                message=(
                    f"Short side {short_side}px is below target {profile.upscale_target_min_px}px"
                ),
            )
        )

    # 2. Blur and aesthetic quality -> NEEDS_RESHOOT
    if stage1.blur_prob > profile.max_blur_prob:
        violations.append(
            Violation(
                rule_id="POOR_CAPTURE_QUALITY",
                severity="blocker",
                action="NEEDS_RESHOOT",
                confidence=stage1.blur_prob,
                message=f"Blur probability {stage1.blur_prob:.2f} exceeds {profile.max_blur_prob:.2f}",
            )
        )
    elif stage1.aesthetic_score < profile.min_aesthetic_score:
        violations.append(
            Violation(
                rule_id="POOR_CAPTURE_QUALITY",
                severity="blocker",
                action="NEEDS_RESHOOT",
                confidence=1.0 - stage1.aesthetic_score,
                message=(
                    f"Aesthetic score {stage1.aesthetic_score:.2f} below {profile.min_aesthetic_score:.2f}"
                ),
            )
        )

    # 3. Title-image semantic mismatch -> NEEDS_REVIEW
    if stage1.title_similarity < profile.min_title_similarity:
        violations.append(
            Violation(
                rule_id="TITLE_IMAGE_MISMATCH",
                severity="major",
                action="NEEDS_REVIEW",
                confidence=1.0 - stage1.title_similarity,
                message=(
                    f"Title similarity {stage1.title_similarity:.2f} below "
                    f"{profile.min_title_similarity:.2f}"
                ),
            )
        )

    # 4. Aspect ratio / border whiteness -> REMEDIATE_BG_AND_CENTER
    if not (profile.min_aspect_ratio <= stage0.aspect_ratio <= profile.max_aspect_ratio):
        violations.append(
            Violation(
                rule_id="ASPECT_RATIO_MISMATCH",
                severity="major",
                action="REMEDIATE_BG_AND_CENTER",
                confidence=1.0,
                message=(
                    f"Aspect ratio {stage0.aspect_ratio:.2f} outside "
                    f"[{profile.min_aspect_ratio:.2f}, {profile.max_aspect_ratio:.2f}]"
                ),
            )
        )

    if profile.require_white_background and stage0.border_white_ratio < profile.min_border_white_ratio:
        violations.append(
            Violation(
                rule_id="BORDER_NON_COMPLIANT",
                severity="major",
                action="REMEDIATE_BG_AND_CENTER",
                confidence=1.0 - stage0.border_white_ratio,
                message=(
                    f"Border whiteness {stage0.border_white_ratio:.2f} below "
                    f"{profile.min_border_white_ratio:.2f}"
                ),
            )
        )

    # 5. Stage 1 defect boxes using per-class thresholds
    for defect in stage1.defects:
        threshold = profile.class_thresholds.get(defect.label, 0.50)
        if defect.confidence < threshold:
            continue

        if defect.label == "background_clutter":
            violations.append(
                Violation(
                    rule_id="BACKGROUND_CLUTTER",
                    severity="major",
                    action="REMEDIATE_BG_AND_CENTER",
                    confidence=defect.confidence,
                    message=f"Detected background clutter (conf={defect.confidence:.2f})",
                )
            )
        elif defect.label in ("overlay_watermark", "promo_badge"):
            if defect.foreground_overlap_ratio < profile.max_inpaint_area_ratio:
                violations.append(
                    Violation(
                        rule_id=f"{defect.label.upper()}_INPAINTABLE",
                        severity="major",
                        action="REMEDIATE_INPAINT",
                        confidence=defect.confidence,
                        message=(
                            f"Detected {defect.label} with overlap "
                            f"{defect.foreground_overlap_ratio:.2f} < {profile.max_inpaint_area_ratio:.2f}"
                        ),
                    )
                )
            else:
                violations.append(
                    Violation(
                        rule_id=f"{defect.label.upper()}_SEVERE",
                        severity="blocker",
                        action="NEEDS_RESHOOT",
                        confidence=defect.confidence,
                        message=(
                            f"Detected {defect.label} overlapping foreground "
                            f"({defect.foreground_overlap_ratio:.2f} >= {profile.max_inpaint_area_ratio:.2f})"
                        ),
                    )
                )
        else:
            warnings.append(f"Unhandled defect label {defect.label!r} (conf={defect.confidence:.2f})")

    # Planner Rule: if any violation requires NEEDS_RESHOOT or REJECT_ITEM, do NOT schedule Stage 2.
    has_terminal_escalation = any(v.action in TERMINAL_ESCALATION_ACTIONS for v in violations)
    has_review = any(v.action == "NEEDS_REVIEW" for v in violations)

    planned_actions: list[ActionType] = []
    if not has_terminal_escalation:
        seen: set[ActionType] = set()
        for v in violations:
            if v.action in REMEDIATION_ACTIONS and v.action not in seen:
                seen.add(v.action)
                planned_actions.append(v.action)

    terminal_status: str | None = None
    if has_terminal_escalation:
        terminal_status = "NEEDS_RESHOOT"
    elif has_review and not planned_actions:
        terminal_status = "NEEDS_REVIEW"

    return EvaluationPlan(
        compliant=len(violations) == 0,
        violations=violations,
        warnings=warnings,
        planned_actions=planned_actions,
        terminal_status=terminal_status,
    )
