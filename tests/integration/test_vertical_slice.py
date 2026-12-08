"""Integration tests for Milestone 0 vertical slice pipeline."""

from __future__ import annotations

from rule_engine.schemas import RuleProfile
from services.worker.app.adapters.local_dev import LocalDevAdapter
from services.worker.app.pipeline import process_image_bytes


def test_already_compliant_skips_stage2(
    clean_white_bg_bytes: bytes,
    amazon_profile: RuleProfile,
) -> None:
    backend = LocalDevAdapter()
    out = process_image_bytes(clean_white_bg_bytes, profile=amazon_profile, backend=backend)

    assert out.result.compliance_before is True
    assert out.result.compliance_after is True
    assert out.result.status == "COMPLETED"
    assert out.result.remediation.attempted is False
    assert out.result.remediation.actions_applied == []


def test_actionable_fix_reaudits_to_compliant(
    cluttered_bg_bytes: bytes,
    amazon_profile: RuleProfile,
) -> None:
    backend = LocalDevAdapter()
    out = process_image_bytes(cluttered_bg_bytes, profile=amazon_profile, backend=backend)

    assert out.result.compliance_before is False
    assert out.result.remediation.attempted is True
    assert out.result.remediation.reverted_to_original is False
    assert "REMEDIATE_BG_AND_CENTER" in out.result.remediation.actions_applied
    assert out.result.compliance_after is True
    assert out.result.status == "COMPLETED"


def test_blurry_returns_needs_reshoot(
    blurry_image_bytes: bytes,
    amazon_profile: RuleProfile,
) -> None:
    backend = LocalDevAdapter()
    out = process_image_bytes(blurry_image_bytes, profile=amazon_profile, backend=backend)

    assert out.result.compliance_before is False
    assert out.result.status == "NEEDS_RESHOOT"
    assert out.result.remediation.attempted is False


def test_simulate_harm_triggers_do_no_harm_revert(
    cluttered_bg_bytes: bytes,
    amazon_profile: RuleProfile,
) -> None:
    backend = LocalDevAdapter(simulate_harm=True)
    out = process_image_bytes(cluttered_bg_bytes, profile=amazon_profile, backend=backend)

    assert out.result.remediation.attempted is True
    assert out.result.remediation.reverted_to_original is True
    assert out.result.remediation.revert_reason is not None
    assert out.result.remediation.actions_applied == []
    assert out.result.compliance_after is False
