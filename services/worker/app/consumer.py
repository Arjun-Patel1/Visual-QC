"""Redis Streams consumer group, lease reclaim, and DLQ routing."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import JobItem
from app.ledger import refund_credit, settle_credit

DLQ_STREAM = "stream:jobs:dlq"


async def reclaim_expired_leases(
    db: AsyncSession,
    redis_client,
    stream_name: str = "stream:jobs:bulk",
    now: datetime | None = None,
) -> dict[str, int]:
    """Reclaim expired PROCESSING leases: retry up to max_attempts or route to DLQ + REFUND."""
    current_time = now or datetime.now(timezone.utc)
    stmt = select(JobItem).where(
        JobItem.status == "PROCESSING",
        JobItem.lease_expires_at.is_not(None),
        JobItem.lease_expires_at < current_time,
    )
    res = await db.execute(stmt)
    expired_items = list(res.scalars().all())

    requeued = 0
    dlq_routed = 0

    for item in expired_items:
        item.lease_owner = None
        item.lease_expires_at = None
        if item.attempt < item.max_attempts:
            item.status = "QUEUED"
            await redis_client.xadd(
                stream_name,
                {
                    "payload": json.dumps(
                        {
                            "job_item_id": item.id,
                            "batch_id": item.batch_id,
                            "tenant_id": item.tenant_id,
                            "input_key": item.input_key,
                            "title": item.title,
                            "category": item.category,
                            "auto_fix": item.auto_fix,
                        }
                    )
                },
            )
            requeued += 1
        else:
            item.status = "FAILED"
            item.error_code = "MAX_ATTEMPTS_EXCEEDED"
            item.error_message = "Lease expired after max_attempts"
            await refund_credit(db, tenant_id=item.tenant_id, item_id=item.id, batch_id=item.batch_id)
            await redis_client.xadd(
                DLQ_STREAM,
                {
                    "job_item_id": item.id,
                    "tenant_id": item.tenant_id,
                    "reason": "MAX_ATTEMPTS_EXCEEDED",
                },
            )
            dlq_routed += 1

    await db.flush()
    return {"requeued": requeued, "dlq_routed": dlq_routed}


async def acquire_lease(
    db: AsyncSession,
    item_id: str,
    worker_id: str,
    lease_seconds: int = 60,
) -> JobItem | None:
    """Acquire a processing lease on a QUEUED job item."""
    res = await db.execute(select(JobItem).where(JobItem.id == item_id))
    item = res.scalar_one_or_none()
    if item is None or item.status != "QUEUED":
        return None
    item.status = "PROCESSING"
    item.attempt += 1
    item.lease_owner = worker_id
    item.lease_expires_at = datetime.now(timezone.utc) + timedelta(seconds=lease_seconds)
    await db.flush()
    return item


async def complete_item(
    db: AsyncSession,
    item: JobItem,
    result_dict: dict,
    compliance_before: bool,
    compliance_after: bool,
    status: str = "COMPLETED",
) -> None:
    """Mark item terminal and SETTLE 1 held credit."""
    item.status = status
    item.compliance_before = compliance_before
    item.compliance_after = compliance_after
    item.result_json = result_dict
    item.lease_owner = None
    item.lease_expires_at = None
    await settle_credit(db, tenant_id=item.tenant_id, item_id=item.id, batch_id=item.batch_id)
    await db.flush()
