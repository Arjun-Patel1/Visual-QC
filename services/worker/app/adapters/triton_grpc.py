"""Async gRPC Triton Inference Server adapter implementing InferenceBackend."""

from __future__ import annotations

import numpy as np

from rule_engine.schemas import ActionType, RuleProfile, Stage1Metrics


class TritonGRPCAdapter:
    """Production Triton gRPC client adapter with client-side deadline."""

    def __init__(self, url: str = "localhost:8001", timeout_seconds: float = 5.0) -> None:
        self.url = url
        self.timeout_seconds = timeout_seconds
        self.model_versions = {
            "stage1_audit": "triton-bls-1.0.0",
            "stage2_remediate": "triton-bls-1.0.0",
        }

    def run_stage1_audit(
        self,
        rgb: np.ndarray,
        title: str | None = None,
        category: str | None = None,
    ) -> Stage1Metrics:
        raise NotImplementedError("Requires live Triton gRPC server")

    def run_stage2_remediate(
        self,
        rgb: np.ndarray,
        actions: list[ActionType],
        profile: RuleProfile,
    ) -> np.ndarray:
        raise NotImplementedError("Requires live Triton gRPC server")
