"""Unit tests for Shopify webhook HMAC verification and replay deduplication."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db import Base, OutboxEvent, Tenant, TenantStore, get_db
from app.main import app


def _sign_shopify(body: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).digest()
    return base64.b64encode(digest).decode("ascii")


async def test_shopify_webhook_auth_and_dedup() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with SessionLocal() as session:
        tenant = Tenant(id="t-1", name="Shop Tenant", tier="paid", credit_balance=100)
        store = TenantStore(
            id="s-1",
            tenant_id="t-1",
            shop_domain="cool-shop.myshopify.com",
            webhook_secret="super-secret-123",
            is_active=True,
        )
        session.add_all([tenant, store])
        await session.commit()

    async def override_get_db():
        async with SessionLocal() as s:
            yield s

    app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(app)
        payload = json.dumps({"id": 42, "title": "Sneaker"}).encode("utf-8")
        valid_sig = _sign_shopify(payload, "super-secret-123")

        # 1. Invalid HMAC -> 401
        r_bad = client.post(
            "/v1/webhooks/shopify",
            content=payload,
            headers={
                "X-Shopify-Shop-Domain": "cool-shop.myshopify.com",
                "X-Shopify-Webhook-Id": "wh-1",
                "X-Shopify-Hmac-Sha256": "invalid-sig",
            },
        )
        assert r_bad.status_code == 401

        # 2. Unknown shop -> 404
        r_unknown = client.post(
            "/v1/webhooks/shopify",
            content=payload,
            headers={
                "X-Shopify-Shop-Domain": "unknown.myshopify.com",
                "X-Shopify-Webhook-Id": "wh-1",
                "X-Shopify-Hmac-Sha256": valid_sig,
            },
        )
        assert r_unknown.status_code == 404

        # 3. Valid webhook -> 200 accepted
        r_ok = client.post(
            "/v1/webhooks/shopify",
            content=payload,
            headers={
                "X-Shopify-Shop-Domain": "cool-shop.myshopify.com",
                "X-Shopify-Webhook-Id": "wh-1",
                "X-Shopify-Hmac-Sha256": valid_sig,
            },
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["status"] == "accepted"

        # 4. Duplicate X-Shopify-Webhook-Id -> 200 duplicate_ignored, no second outbox event
        r_dup = client.post(
            "/v1/webhooks/shopify",
            content=payload,
            headers={
                "X-Shopify-Shop-Domain": "cool-shop.myshopify.com",
                "X-Shopify-Webhook-Id": "wh-1",
                "X-Shopify-Hmac-Sha256": valid_sig,
            },
        )
        assert r_dup.status_code == 200
        assert r_dup.json()["status"] == "duplicate_ignored"

        async with SessionLocal() as session:
            count = await session.scalar(select(func.count()).select_from(OutboxEvent))
            assert count == 1
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()
