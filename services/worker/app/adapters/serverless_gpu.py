"""HTTP/Modal/RunPod serverless GPU adapter implementing InferenceBackend."""

from __future__ import annotations

import numpy as np

from rule_engine.schemas import ActionType, RuleProfile, Stage1Metrics


class ServerlessGPUAdapter:
    """Serverless GPU HTTP adapter for burst/overflow inference."""

    def __init__(self, endpoint_url: str, timeout_seconds: float = 10.0) -> None:
        self.endpoint_url = endpoint_url
        self.timeout_seconds = timeout_seconds
        self.model_versions = {
            "stage1_audit": "serverless-gpu-1.0.0",
            "stage2_remediate": "serverless-gpu-1.0.0",
        }

    def run_stage1_audit(
        self,
        rgb: np.ndarray,
        title: str | None = None,
        category: str | None = None,
    ) -> Stage1Metrics:
        raise NotImplementedError("Requires live serverless GPU endpoint")

    def run_stage2_remediate(
        self,
        rgb: np.ndarray,
        actions: list[ActionType],
        profile: RuleProfile,
    ) -> np.ndarray:
        raise NotImplementedError("Requires live serverless GPU endpoint")
