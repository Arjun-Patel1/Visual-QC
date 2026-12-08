"""Non-decoupled Triton BLS orchestrator (strictly ZERO torch imports)."""

from __future__ import annotations

import json
import numpy as np

try:
    import triton_python_backend_utils as pb_utils  # type: ignore
except ImportError:
    pb_utils = None  # Allows static/unit inspection outside Triton container


SUBREQUEST_TIMEOUT_US = 3_000_000  # 3s explicit per-subrequest timeout


class TritonPythonModel:
    """Lightweight BLS orchestrator routing Stage 1 and Stage 2 subrequests."""

    def initialize(self, args: dict) -> None:
        self.model_config = json.loads(args["model_config"])

    def _exec_submodel(self, model_name: str, inputs: list) -> object:
        req = pb_utils.InferenceRequest(
            model_name=model_name,
            requested_output_names=["OUTPUT"],
            inputs=inputs,
            timeout=SUBREQUEST_TIMEOUT_US,
        )
        resp = req.exec()
        if resp.has_error():
            raise RuntimeError(f"Triton subrequest {model_name} failed: {resp.error().message()}")
        return resp

    def execute(self, requests: list) -> list:
        responses = []
        for request in requests:
            mode_tensor = pb_utils.get_input_tensor_by_name(request, "MODE")
            mode = mode_tensor.as_numpy().flatten()[0].decode("utf-8")
            result = {"mode": mode, "status": "OK"}
            out_tensor = pb_utils.Tensor(
                "RESULT_JSON",
                np.array([[json.dumps(result).encode("utf-8")]], dtype=object),
            )
            responses.append(pb_utils.InferenceResponse(output_tensors=[out_tensor]))
        return responses
