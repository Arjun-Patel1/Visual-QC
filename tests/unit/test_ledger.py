"""Unit tests for atomic credit ledger (HOLD, SETTLE, REFUND, GRANT)."""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db import Base, Tenant, UsageLedger
from app.ledger import (
    InsufficientCreditsError,
    grant_credits,
    hold_credits,
    refund_credit,
    settle_credit,
)


async def test_ledger_hold_settle_refund_and_idempotency() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with SessionLocal() as db:
        db.add(Tenant(id="t-1", name="Ledger Tenant", credit_balance=0, held_credits=0))
        await db.commit()

        # Grant 5 credits
        assert await grant_credits(db, "t-1", 5, "GRANT:init") is True
        # Duplicate grant is a safe no-op
        assert await grant_credits(db, "t-1", 5, "GRANT:init") is False

        # HOLD 6 credits -> InsufficientCreditsError
        with pytest.raises(InsufficientCreditsError):
            await hold_credits(db, "t-1", 6, batch_id="b-1")

        # HOLD 3 credits -> succeeds
        assert await hold_credits(db, "t-1", 3, batch_id="b-1") is True
        # Duplicate HOLD is a safe no-op
        assert await hold_credits(db, "t-1", 3, batch_id="b-1") is False

        tenant = await db.get(Tenant, "t-1")
        assert tenant.credit_balance == 2
        assert tenant.held_credits == 3

        # SETTLE 1 credit -> held_credits=2, credit_balance=2, credits_delta=0
        assert await settle_credit(db, "t-1", item_id="item-1", batch_id="b-1") is True
        assert await settle_credit(db, "t-1", item_id="item-1", batch_id="b-1") is False

        await db.refresh(tenant)
        assert tenant.credit_balance == 2
        assert tenant.held_credits == 2

        settle_row = (
            await db.execute(
                select(UsageLedger).where(UsageLedger.idempotency_key == "SETTLE:item:item-1")
            )
        ).scalar_one()
        assert settle_row.credits_delta == 0

        # REFUND 1 credit -> held_credits=1, credit_balance=3
        assert await refund_credit(db, "t-1", item_id="item-2", batch_id="b-1") is True
        await db.refresh(tenant)
        assert tenant.credit_balance == 3
        assert tenant.held_credits == 1

    await engine.dispose()
