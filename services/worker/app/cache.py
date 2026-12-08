"""Exact verdict cache (NEVER pHash; tenant + sha256 + spec_hash + model + title)."""

from __future__ import annotations

import hashlib
import json
from typing import Callable


def compute_context_hash(title: str | None, category: str | None) -> str:
    norm_title = (title or "").strip().lower()
    norm_cat = (category or "").strip().lower()
    raw = f"{norm_title}|{norm_cat}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def build_verdict_cache_key(
    tenant_id: str,
    sha256_hex: str,
    rule_profile_id: str,
    spec_hash: str,
    model_bundle_version: str,
    auto_fix: bool,
    title: str | None = None,
    category: str | None = None,
) -> str:
    context_hash = compute_context_hash(title, category)
    return (
        f"verdict:{tenant_id}:{sha256_hex}:{rule_profile_id}:"
        f"{spec_hash}:{model_bundle_version}:{int(auto_fix)}:{context_hash}"
    )


async def get_cached_verdict(
    redis_client,
    cache_key: str,
    object_exists_fn: Callable[[str], bool] | None = None,
) -> dict | None:
    """Fetch cached verdict if present and its output object (if any) still exists."""
    raw = await redis_client.get(cache_key)
    if raw is None:
        return None
    data = json.loads(raw)
    output_key = data.get("output_key")
    if output_key and object_exists_fn is not None and not object_exists_fn(output_key):
        return None
    return data


async def set_cached_verdict(
    redis_client,
    cache_key: str,
    verdict: dict,
    ttl_seconds: int = 86400,
) -> None:
    await redis_client.set(cache_key, json.dumps(verdict), ex=ttl_seconds)
