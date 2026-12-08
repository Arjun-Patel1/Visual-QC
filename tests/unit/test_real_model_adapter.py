"""Unit tests for RealModelAdapter, adapter factory, and StorageClient SigV4 endpoints."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from app.storage import StorageClient
from rule_engine.schemas import RuleProfile
from services.worker.app.adapters.factory import get_inference_backend
from services.worker.app.adapters.local_dev import LocalDevAdapter
from services.worker.app.adapters.real_model import RealModelAdapter


def test_factory_returns_expected_adapters() -> None:
    assert isinstance(get_inference_backend("local_dev"), LocalDevAdapter)
    assert isinstance(get_inference_backend("real_model"), RealModelAdapter)
    with pytest.raises(ValueError, match="Unsupported INFERENCE_BACKEND"):
        get_inference_backend("invalid_backend_xyz")


def test_real_model_adapter_is_lazy() -> None:
    adapter = RealModelAdapter()
    assert adapter._siglip_model is None
    assert adapter._siglip_processor is None
    assert adapter._iqa_session is None
    assert adapter._rtdetr_session is None
    assert adapter._birefnet_session is None
    assert adapter._birefnet_model is None


def test_real_model_adapter_missing_onnx_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    adapter = RealModelAdapter(model_weights_dir=str(tmp_path))
    monkeypatch.setattr(
        adapter, "_compute_siglip_similarity", lambda rgb, title, category: 0.92
    )

    rgb = np.full((256, 256, 3), fill_value=255, dtype=np.uint8)
    metrics = adapter.run_stage1_audit(rgb, title="White Sneaker", category="Footwear")
    assert metrics.title_similarity == 0.92
    assert 0.0 <= metrics.blur_prob <= 1.0
    assert metrics.defects == []


def test_real_model_adapter_stage2_calls_compositor(
    monkeypatch: pytest.MonkeyPatch,
    amazon_profile: RuleProfile,
) -> None:
    adapter = RealModelAdapter()

    def fake_birefnet(rgb: np.ndarray) -> np.ndarray:
        h, w = rgb.shape[:2]
        logits = np.full((h, w), -10.0, dtype=np.float32)
        logits[h // 4 : 3 * h // 4, w // 4 : 3 * w // 4] = 10.0
        return logits

    monkeypatch.setattr(adapter, "_predict_birefnet_logits", fake_birefnet)

    rgb = np.full((200, 200, 3), fill_value=40, dtype=np.uint8)
    rgb[50:150, 50:150] = [200, 30, 30]

    out = adapter.run_stage2_remediate(rgb, actions=["REMEDIATE_BG_AND_CENTER"], profile=amazon_profile)
    assert out.dtype == np.uint8
    assert out.ndim == 3 and out.shape[2] == 3
    # Corners must be pure white #FFFFFF
    assert tuple(out[0, 0]) == (255, 255, 255)


def test_storage_presigned_urls_use_public_endpoint() -> None:
    client = StorageClient(
        internal_endpoint="http://minio:9000",
        public_endpoint="http://localhost:9000",
        access_key="minioadmin",
        secret_key="minioadmin",
    )
    put_url = client.generate_presigned_put_url("vision-qc-inputs", "free/t/b/i.jpg", "image/jpeg")
    get_url = client.generate_presigned_get_url("vision-qc-outputs", "free/t/b/i/output.png")
    assert put_url.startswith("http://localhost:9000/vision-qc-inputs/")
    assert get_url.startswith("http://localhost:9000/vision-qc-outputs/")
