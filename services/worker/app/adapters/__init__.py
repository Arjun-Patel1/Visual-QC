"""Inference backend adapters."""

from services.worker.app.adapters.base import InferenceBackend
from services.worker.app.adapters.local_dev import LocalDevAdapter

__all__ = ["InferenceBackend", "LocalDevAdapter"]
