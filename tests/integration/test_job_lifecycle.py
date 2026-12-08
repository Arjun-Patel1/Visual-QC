"""Integration test for Milestone 1: Create -> Commit -> Outbox -> Worker -> Settle + 409/404/DLQ."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db import ApiKey, Base, JobItem, Tenant, get_db
from app.main import app
from app.outbox import relay_unpublished_events
from app.security import hash_api_key
from rule_engine.schemas import RuleProfile
from services.worker.app.adapters.local_dev import LocalDevAdapter
from services.worker.app.consumer import acquire_lease, complete_item, reclaim_expired_leases
from services.worker.app.pipeline import process_image_bytes


class FakeRedis:
    """In-memory Redis Streams stub for integration testing."""

    def __init__(self) -> None:
        self.streams: dict[str, list[dict]] = {}
        self.kv: dict[str, str] = {}

    async def xadd(self, stream_name: str, fields: dict) -> str:
        self.streams.setdefault(stream_name, []).append(fields)
        return f"{len(self.streams[stream_name])}-0"

    async def get(self, key: str) -> str | None:
        return self.kv.get(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> None:
        self.kv[key] = value


async def test_full_job_lifecycle_and_isolation(
    clean_white_bg_bytes: bytes,
    amazon_profile: RuleProfile,
) -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with SessionLocal() as db:
        db.add_all(
            [
                Tenant(id="t-a", name="Tenant A", tier="paid", credit_balance=10, held_credits=0),
                Tenant(id="t-b", name="Tenant B", tier="free", credit_balance=10, held_credits=0),
                ApiKey(
                    id="k-a",
                    tenant_id="t-a",
                    key_prefix="vqc_a",
                    key_hash=hash_api_key("secret-key-a"),
                ),
                ApiKey(
                    id="k-b",
                    tenant_id="t-b",
                    key_prefix="vqc_b",
                    key_hash=hash_api_key("secret-key-b"),
                ),
            ]
        )
        await db.commit()

    async def override_get_db():
        async with SessionLocal() as s:
            yield s

    app.dependency_overrides[get_db] = override_get_db
    fake_redis = FakeRedis()

    try:
        client = TestClient(app)
        headers_a = {"X-API-Key": "secret-key-a", "Idempotency-Key": "batch-idem-1"}
        headers_b = {"X-API-Key": "secret-key-b"}

        # 1. Create batch
        r_create = client.post(
            "/v1/batches",
            json={"rule_profile_id": "amazon_in_main_v1", "items": [{"title": "Clean Shoe"}]},
            headers=headers_a,
        )
        assert r_create.status_code == 201
        batch_id = r_create.json()["batch_id"]
        item_id = r_create.json()["items"][0]["item_id"]

        # 2. Conflicting Idempotency-Key -> 409
        r_conflict = client.post(
            "/v1/batches",
            json={"rule_profile_id": "amazon_in_main_v1", "items": [{"title": "Different"}]},
            headers=headers_a,
        )
        assert r_conflict.status_code == 409

        # 3. Tenant B cannot read Tenant A's batch -> 404
        r_iso = client.get(f"/v1/batches/{batch_id}", headers=headers_b)
        assert r_iso.status_code == 404

        # 4. Commit batch -> HOLD 1 credit + OutboxEvent
        r_commit = client.post(f"/v1/batches/{batch_id}/commit", headers={"X-API-Key": "secret-key-a"})
        assert r_commit.status_code == 200
        assert r_commit.json()["status"] == "QUEUED"

        # 5. Outbox relay -> Redis Stream
        async with SessionLocal() as db:
            published = await relay_unpublished_events(db, fake_redis)
            await db.commit()
            assert published == 1
            assert len(fake_redis.streams["stream:jobs:bulk"]) == 1

        # 6. Worker consume + LocalDevAdapter + SETTLE
        async with SessionLocal() as db:
            item = await acquire_lease(db, item_id=item_id, worker_id="worker-1")
            assert item is not None
            out = process_image_bytes(clean_white_bg_bytes, profile=amazon_profile, backend=LocalDevAdapter())
            await complete_item(
                db,
                item=item,
                result_dict=out.result.model_dump(),
                compliance_before=out.result.compliance_before,
                compliance_after=out.result.compliance_after,
                status=out.result.status,
            )
            await db.commit()

            tenant_a = await db.get(Tenant, "t-a")
            assert tenant_a.credit_balance == 9
            assert tenant_a.held_credits == 0

        # 7. Expired lease reclaim -> DLQ + REFUND when max_attempts reached
        async with SessionLocal() as db:
            expired_item = JobItem(
                id="item-dlq",
                batch_id=batch_id,
                tenant_id="t-a",
                input_key="paid/t-a/b/item-dlq/input",
                status="PROCESSING",
                attempt=3,
                max_attempts=3,
                lease_owner="dead-worker",
                lease_expires_at=datetime.now(timezone.utc) - timedelta(seconds=30),
            )
            tenant_a = await db.get(Tenant, "t-a")
            tenant_a.held_credits += 1
            db.add(expired_item)
            await db.commit()

            stats = await reclaim_expired_leases(db, fake_redis)
            await db.commit()
            assert stats["dlq_routed"] == 1
            assert len(fake_redis.streams["stream:jobs:dlq"]) == 1
            await db.refresh(tenant_a)
            assert tenant_a.credit_balance == 10
            assert tenant_a.held_credits == 0
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()
