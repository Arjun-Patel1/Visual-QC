"""Transactional outbox relay to Redis Streams and uncommitted hold sweeper."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import OutboxEvent


async def relay_unpublished_events(
    db: AsyncSession,
    redis_client,
    batch_size: int = 100,
) -> int:
    """Poll unpublished outbox_events, publish to Redis Streams, and mark published_at."""
    stmt = (
        select(OutboxEvent)
        .where(OutboxEvent.published_at.is_(None))
        .order_by(OutboxEvent.created_at.asc())
        .limit(batch_size)
    )
    res = await db.execute(stmt)
    events = list(res.scalars().all())
    published_count = 0

    for ev in events:
        try:
            await redis_client.xadd(
                ev.stream_name,
                {"event_id": ev.id, "payload": json.dumps(ev.payload_json)},
            )
            ev.published_at = datetime.now(timezone.utc)
            published_count += 1
        except Exception as exc:
            ev.attempts += 1
            ev.last_error = str(exc)

    await db.flush()
    return published_count
