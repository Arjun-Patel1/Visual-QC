"""End-to-end local vertical slice pipeline with Post-Fix Re-Audit and Do-No-Harm Gate."""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np

from cv_preprocess.decode import decode_image
from cv_preprocess.transforms import PREPROCESS_VERSION
from rule_engine.evaluator import evaluate_and_plan
from rule_engine.schemas import JobItemResult, RemediationSummary, RuleProfile
from services.worker.app.adapters.base import InferenceBackend
from services.worker.app.stage0_filter import run_stage0_filter


@dataclass(frozen=True)
class PipelineOutput:
    """Pipeline execution output containing structured result and final RGB image."""

    result: JobItemResult
    final_rgb: np.ndarray


def process_image_bytes(
    raw_bytes: bytes,
    profile: RuleProfile,
    backend: InferenceBackend,
    title: str | None = None,
    category: str | None = None,
    auto_fix: bool = True,
) -> PipelineOutput:
    """Run the full Milestone 0 vertical slice on raw image bytes."""
    t0 = time.perf_counter()

    decoded = decode_image(raw_bytes)
    original_rgb = decoded.rgb_array

    # 1. Initial Stage 0 + Stage 1 + Evaluate
    stage0_before = run_stage0_filter(original_rgb, raw_bytes=raw_bytes)
    stage1_before = backend.run_stage1_audit(original_rgb, title=title, category=category)
    plan_before = evaluate_and_plan(stage0_before, stage1_before, profile)

    compliance_before = plan_before.compliant
    final_rgb = original_rgb

    model_versions = {
        "preprocess": PREPROCESS_VERSION,
        "rule_profile": f"{profile.profile_key}:{profile.version}",
        **backend.model_versions,
    }

    # 2. If already compliant, skip Stage 2
    if compliance_before:
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return PipelineOutput(
            result=JobItemResult(
                compliance_before=True,
                compliance_after=True,
                status="COMPLETED",
                violations=[],
                warnings=plan_before.warnings,
                remediation=RemediationSummary(attempted=False),
                model_versions=model_versions,
                latency_ms=latency_ms,
            ),
            final_rgb=final_rgb,
        )

    # 3. If terminal escalation (NEEDS_RESHOOT / NEEDS_REVIEW) or auto_fix=False or no actions
    if plan_before.terminal_status is not None or not auto_fix or not plan_before.planned_actions:
        status = plan_before.terminal_status or "COMPLETED"
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return PipelineOutput(
            result=JobItemResult(
                compliance_before=False,
                compliance_after=False,
                status=status,  # type: ignore[arg-type]
                violations=plan_before.violations,
                warnings=plan_before.warnings,
                remediation=RemediationSummary(attempted=False),
                model_versions=model_versions,
                latency_ms=latency_ms,
            ),
            final_rgb=final_rgb,
        )

    # 4. Stage 2 conditional remediation
    remediated_rgb = backend.run_stage2_remediate(
        original_rgb, actions=plan_before.planned_actions, profile=profile
    )

    # 5. Post-Fix Re-Audit (Stage 0 + Stage 1 + Evaluate)
    stage0_after = run_stage0_filter(remediated_rgb, raw_bytes=None)
    stage1_after = backend.run_stage1_audit(remediated_rgb, title=title, category=category)
    plan_after = evaluate_and_plan(stage0_after, stage1_after, profile)

    # 6. Do No Harm Gate: revert if remediation introduced regression
    reverted = False
    revert_reason: str | None = None

    before_blockers = sum(1 for v in plan_before.violations if v.severity == "blocker")
    after_blockers = sum(1 for v in plan_after.violations if v.severity == "blocker")

    if after_blockers > before_blockers:
        reverted = True
        revert_reason = (
            f"Remediation introduced blocker violations ({before_blockers} -> {after_blockers})"
        )
    elif len(plan_after.violations) > len(plan_before.violations):
        reverted = True
        revert_reason = (
            f"Remediation increased violation count "
            f"({len(plan_before.violations)} -> {len(plan_after.violations)})"
        )

    if reverted:
        final_rgb = original_rgb
        compliance_after = compliance_before
        final_violations = plan_before.violations
        final_warnings = plan_before.warnings
        final_status = plan_before.terminal_status or "COMPLETED"
    else:
        final_rgb = remediated_rgb
        compliance_after = plan_after.compliant
        final_violations = plan_after.violations
        final_warnings = plan_after.warnings
        final_status = plan_after.terminal_status or "COMPLETED"

    latency_ms = (time.perf_counter() - t0) * 1000.0
    return PipelineOutput(
        result=JobItemResult(
            compliance_before=compliance_before,
            compliance_after=compliance_after,
            status=final_status,  # type: ignore[arg-type]
            violations=final_violations,
            warnings=final_warnings,
            remediation=RemediationSummary(
                attempted=True,
                reverted_to_original=reverted,
                revert_reason=revert_reason,
                actions_applied=[] if reverted else plan_before.planned_actions,
            ),
            model_versions=model_versions,
            latency_ms=latency_ms,
        ),
        final_rgb=final_rgb,
    )
