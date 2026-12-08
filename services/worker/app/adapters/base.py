"""Protocol for Stage 1 audit and Stage 2 remediation inference backends."""

from __future__ import annotations

from typing import Protocol

import numpy as np

from rule_engine.schemas import ActionType, RuleProfile, Stage1Metrics


class InferenceBackend(Protocol):
    """Unified interface for LocalDevAdapter and future TritonAdapter."""

    model_versions: dict[str, str]

    def run_stage1_audit(
        self,
        rgb: np.ndarray,
        title: str | None = None,
        category: str | None = None,
    ) -> Stage1Metrics:
        """Run Stage 1 quality, semantic, and defect detection audit."""
        ...

    def run_stage2_remediate(
        self,
        rgb: np.ndarray,
        actions: list[ActionType],
        profile: RuleProfile,
    ) -> np.ndarray:
        """Run Stage 2 conditional remediation and return the modified sRGB array."""
        ...
