"""Hardware-keyed TensorRT .plan engine builder and cache manager."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path


def compute_engine_cache_key(
    onnx_sha256: str,
    gpu_sm_arch: str,
    trt_version: str,
    build_flags: str,
    precision_profile: str = "fp16_mixed",
) -> str:
    """Compute deterministic cache key for a TensorRT .plan engine."""
    raw = f"{onnx_sha256}:{gpu_sm_arch}:{trt_version}:{build_flags}:{precision_profile}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def build_trtexec_command(
    onnx_path: str | Path,
    plan_path: str | Path,
    precision_profile: str = "fp16_mixed",
    extra_flags: list[str] | None = None,
) -> list[str]:
    """Construct trtexec CLI command with explicit precision flags."""
    cmd = [
        "trtexec",
        f"--onnx={onnx_path}",
        f"--saveEngine={plan_path}",
    ]
    if precision_profile in ("fp16", "fp16_mixed"):
        cmd.append("--fp16")
    if extra_flags:
        cmd.extend(extra_flags)
    return cmd


def ensure_trt_engine(
    onnx_path: str | Path,
    cache_dir: str | Path,
    gpu_sm_arch: str,
    trt_version: str,
    build_flags: str = "--fp16",
    precision_profile: str = "fp16_mixed",
) -> Path:
    """Return cached .plan path or build via trtexec if missing."""
    onnx_bytes = Path(onnx_path).read_bytes()
    onnx_sha256 = hashlib.sha256(onnx_bytes).hexdigest()
    key = compute_engine_cache_key(
        onnx_sha256=onnx_sha256,
        gpu_sm_arch=gpu_sm_arch,
        trt_version=trt_version,
        build_flags=build_flags,
        precision_profile=precision_profile,
    )
    plan_path = Path(cache_dir) / f"{key}.plan"
    if plan_path.exists():
        return plan_path

    plan_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = build_trtexec_command(onnx_path, plan_path, precision_profile=precision_profile)
    subprocess.run(cmd, check=True)
    return plan_path
