"""Chaos & failure-injection integration tests (Milestone 3)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db import Base, JobItem, OutboxEvent, Tenant, get_db
from app.main import app
from app.outbox import relay_unpublished_events
from services.worker.app.consumer import reclaim_expired_leases


class FailingRedis:
    async def xadd(self, stream_name: str, fields: dict) -> str:
        raise ConnectionError("Redis unavailable")


class RecordingRedis:
    def __init__(self) -> None:
        self.streams: dict[str, list[dict]] = {}

    async def xadd(self, stream_name: str, fields: dict) -> str:
        self.streams.setdefault(stream_name, []).append(fields)
        return "1-0"


def test_bls_orchestrator_has_zero_torch_imports() -> None:
    bls_path = (
        Path(__file__).resolve().parents[2]
        / "services"
        / "triton_model_repo"
        / "bls_orchestrator"
        / "1"
        / "model.py"
    )
    src = bls_path.read_text(encoding="utf-8")
    assert "import torch" not in src
    assert "from torch" not in src


async def test_failure_injection_triton_timeout_and_outbox_recovery() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with SessionLocal() as db:
        db.add(Tenant(id="t-chaos", name="Chaos Tenant", credit_balance=5, held_credits=1))
        # 1. Item that hit max_attempts due to Triton timeout -> DLQ + REFUND
        db.add(
            JobItem(
                id="item-timeout",
                batch_id="b-1",
                tenant_id="t-chaos",
                input_key="free/t-chaos/b-1/item-timeout/input",
                status="PROCESSING",
                attempt=3,
                max_attempts=3,
                lease_owner="worker-dead",
                lease_expires_at=datetime.now(timezone.utc) - timedelta(seconds=10),
            )
        )
        # 2. Outbox event during transient Redis outage
        db.add(
            OutboxEvent(
                id="ev-1",
                tenant_id="t-chaos",
                aggregate_type="job_item",
                aggregate_id="item-1",
                stream_name="stream:jobs:bulk",
                payload_json={"job_item_id": "item-1"},
            )
        )
        await db.commit()

        # Outage: relay fails, published_at stays None, attempts increments
        published_fail = await relay_unpublished_events(db, FailingRedis())
        await db.commit()
        assert published_fail == 0

        # Recovery: relay succeeds
        rec_redis = RecordingRedis()
        published_ok = await relay_unpublished_events(db, rec_redis)
        await db.commit()
        assert published_ok == 1

        # Reclaim expired timeout item -> DLQ + credit refunded
        stats = await reclaim_expired_leases(db, rec_redis)
        await db.commit()
        assert stats["dlq_routed"] == 1
        tenant = await db.get(Tenant, "t-chaos")
        assert tenant.credit_balance == 6
        assert tenant.held_credits == 0

    await engine.dispose()


def test_public_audit_never_runs_stage2(clean_white_bg_bytes: bytes) -> None:
    client = TestClient(app)
    resp = client.post(
        "/v1/audit/upload",
        files={"file": ("test.png", clean_white_bg_bytes, "image/png")},
        data={"rule_profile_id": "amazon_in_main_v1"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["remediation"]["attempted"] is False
