"""HMAC-SHA256 API key hashing, tenant auth dependency, and Shopify webhook HMAC verification."""

from __future__ import annotations

import base64
import hashlib
import hmac
from datetime import datetime, timezone

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import ApiKey, Tenant, get_db


def hash_api_key(raw_key: str, pepper: str | None = None) -> str:
    """Compute HMAC-SHA256 hex digest of an API key using the configured pepper."""
    secret = (pepper or settings.api_key_pepper_v1).encode("utf-8")
    return hmac.new(secret, raw_key.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_shopify_hmac(raw_body: bytes, hmac_header: str | None, secret: str) -> bool:
    """Constant-time verification of X-Shopify-Hmac-Sha256 (base64-encoded)."""
    if not hmac_header:
        return False
    digest = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).digest()
    expected_b64 = base64.b64encode(digest).decode("ascii")
    return hmac.compare_digest(expected_b64, hmac_header.strip())


async def get_current_tenant(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_db),
) -> Tenant:
    """Authenticate tenant via X-API-Key header using HMAC-SHA256."""
    if not x_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "MISSING_API_KEY", "message": "X-API-Key header is required"},
        )

    key_hash = hash_api_key(x_api_key)
    stmt = select(ApiKey).where(ApiKey.key_hash == key_hash, ApiKey.is_active.is_(True))
    res = await db.execute(stmt)
    api_key = res.scalar_one_or_none()
    if api_key is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_API_KEY", "message": "Invalid or inactive API key"},
        )

    tenant_res = await db.execute(select(Tenant).where(Tenant.id == api_key.tenant_id))
    tenant = tenant_res.scalar_one_or_none()
    if tenant is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "TENANT_NOT_FOUND", "message": "Tenant not found"},
        )

    api_key.last_used_at = datetime.now(timezone.utc)
    return tenant
