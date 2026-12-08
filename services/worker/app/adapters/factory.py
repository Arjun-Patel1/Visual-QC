"""Singleton factory for InferenceBackend selection via INFERENCE_BACKEND."""

from __future__ import annotations

import os

from services.worker.app.adapters.base import InferenceBackend
from services.worker.app.adapters.local_dev import LocalDevAdapter
from services.worker.app.adapters.real_model import RealModelAdapter
from services.worker.app.adapters.serverless_gpu import ServerlessGPUAdapter
from services.worker.app.adapters.triton_grpc import TritonGRPCAdapter


def get_inference_backend(backend_name: str | None = None) -> InferenceBackend:
    """Return the configured InferenceBackend instance."""
    name = (backend_name or os.getenv("INFERENCE_BACKEND", "local_dev")).strip().lower()
    if name == "local_dev":
        return LocalDevAdapter()
    if name == "real_model":
        return RealModelAdapter()
    if name == "triton_grpc":
        return TritonGRPCAdapter(url=os.getenv("TRITON_GRPC_URL", "localhost:8001"))
    if name == "serverless_gpu":
        return ServerlessGPUAdapter(
            endpoint_url=os.getenv("SERVERLESS_GPU_URL", "http://localhost:8080")
        )
    raise ValueError(f"Unsupported INFERENCE_BACKEND: {name}")
