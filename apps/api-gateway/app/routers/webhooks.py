"""Shopify webhook ingestion with HMAC verification, store lookup, and replay dedup."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import OutboxEvent, TenantStore, WebhookEvent, get_db
from app.security import verify_shopify_hmac

router = APIRouter(prefix="/v1/webhooks", tags=["webhooks"])


@router.post("/shopify")
async def shopify_webhook(
    request: Request,
    x_shopify_hmac_sha256: str | None = Header(default=None, alias="X-Shopify-Hmac-Sha256"),
    x_shopify_shop_domain: str | None = Header(default=None, alias="X-Shopify-Shop-Domain"),
    x_shopify_webhook_id: str | None = Header(default=None, alias="X-Shopify-Webhook-Id"),
    x_shopify_topic: str = Header(default="products/update", alias="X-Shopify-Topic"),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    if not x_shopify_shop_domain or not x_shopify_webhook_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "MISSING_WEBHOOK_HEADERS",
                "message": "X-Shopify-Shop-Domain and X-Shopify-Webhook-Id are required",
            },
        )

    store_res = await db.execute(
        select(TenantStore).where(
            TenantStore.shop_domain == x_shopify_shop_domain,
            TenantStore.is_active.is_(True),
        )
    )
    store = store_res.scalar_one_or_none()
    if store is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "UNKNOWN_SHOP_DOMAIN", "message": "Shop domain not registered or inactive"},
        )

    raw_body = await request.body()
    if not verify_shopify_hmac(raw_body, x_shopify_hmac_sha256, store.webhook_secret):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_WEBHOOK_HMAC", "message": "Invalid Shopify HMAC signature"},
        )

    payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}

    # Replay protection: unique insert into webhook_events in same transaction as outbox_events
    webhook_ev = WebhookEvent(
        tenant_id=store.tenant_id,
        provider="shopify",
        event_id=x_shopify_webhook_id,
        topic=x_shopify_topic,
        payload_json=payload,
    )
    db.add(webhook_ev)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        return {"status": "duplicate_ignored", "event_id": x_shopify_webhook_id}

    db.add(
        OutboxEvent(
            tenant_id=store.tenant_id,
            aggregate_type="shopify_webhook",
            aggregate_id=webhook_ev.id,
            stream_name="stream:jobs:bulk",
            payload_json={
                "tenant_id": store.tenant_id,
                "shop_domain": store.shop_domain,
                "topic": x_shopify_topic,
                "event_id": x_shopify_webhook_id,
                "payload": payload,
            },
        )
    )
    await db.commit()
    return {"status": "accepted", "event_id": x_shopify_webhook_id}
