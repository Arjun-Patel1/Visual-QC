"""Atomic credit ledger service (HOLD, SETTLE, REFUND, GRANT) with per-tenant idempotency."""

from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import Tenant, UsageLedger


class InsufficientCreditsError(Exception):
    """Raised when a tenant has insufficient credit_balance for a HOLD."""


async def _ledger_exists(db: AsyncSession, tenant_id: str, idempotency_key: str) -> bool:
    stmt = select(UsageLedger.id).where(
        UsageLedger.tenant_id == tenant_id,
        UsageLedger.idempotency_key == idempotency_key,
    )
    res = await db.execute(stmt)
    return res.scalar_one_or_none() is not None


async def grant_credits(
    db: AsyncSession,
    tenant_id: str,
    amount: int,
    idempotency_key: str,
) -> bool:
    """Grant credits to a tenant idempotently. Returns True if applied, False if duplicate."""
    if amount <= 0:
        raise ValueError("Grant amount must be positive")
    if await _ledger_exists(db, tenant_id, idempotency_key):
        return False

    stmt = (
        update(Tenant)
        .where(Tenant.id == tenant_id)
        .values(credit_balance=Tenant.credit_balance + amount)
    )
    await db.execute(stmt)
    db.add(
        UsageLedger(
            tenant_id=tenant_id,
            entry_type="GRANT",
            credits_delta=amount,
            idempotency_key=idempotency_key,
        )
    )
    await db.flush()
    return True


async def hold_credits(
    db: AsyncSession,
    tenant_id: str,
    amount: int,
    batch_id: str,
    idempotency_key: str | None = None,
) -> bool:
    """Atomically reserve `amount` credits from credit_balance into held_credits."""
    if amount <= 0:
        return False
    idem_key = idempotency_key or f"HOLD:batch:{batch_id}"
    if await _ledger_exists(db, tenant_id, idem_key):
        return False

    stmt = (
        update(Tenant)
        .where(Tenant.id == tenant_id, Tenant.credit_balance >= amount)
        .values(
            credit_balance=Tenant.credit_balance - amount,
            held_credits=Tenant.held_credits + amount,
        )
    )
    res = await db.execute(stmt)
    if res.rowcount == 0:
        raise InsufficientCreditsError(
            f"Tenant {tenant_id} has insufficient credits to hold {amount}"
        )

    db.add(
        UsageLedger(
            tenant_id=tenant_id,
            batch_id=batch_id,
            entry_type="HOLD",
            credits_delta=-amount,
            idempotency_key=idem_key,
        )
    )
    await db.flush()
    return True


async def settle_credit(
    db: AsyncSession,
    tenant_id: str,
    item_id: str,
    batch_id: str | None = None,
) -> bool:
    """Settle 1 held credit on terminal item completion (credits_delta = 0)."""
    idem_key = f"SETTLE:item:{item_id}"
    if await _ledger_exists(db, tenant_id, idem_key):
        return False

    stmt = (
        update(Tenant)
        .where(Tenant.id == tenant_id, Tenant.held_credits >= 1)
        .values(held_credits=Tenant.held_credits - 1)
    )
    res = await db.execute(stmt)
    if res.rowcount == 0:
        raise InsufficientCreditsError(f"Tenant {tenant_id} has no held_credits to settle")

    db.add(
        UsageLedger(
            tenant_id=tenant_id,
            batch_id=batch_id,
            job_item_id=item_id,
            entry_type="SETTLE",
            credits_delta=0,
            idempotency_key=idem_key,
        )
    )
    await db.flush()
    return True


async def refund_credit(
    db: AsyncSession,
    tenant_id: str,
    item_id: str | None = None,
    batch_id: str | None = None,
    amount: int = 1,
    idempotency_key: str | None = None,
) -> bool:
    """Refund held credit(s) back to credit_balance (e.g. FAILED, cache hit, expired hold)."""
    if amount <= 0:
        return False
    idem_key = idempotency_key or f"REFUND:item:{item_id}"
    if await _ledger_exists(db, tenant_id, idem_key):
        return False

    stmt = (
        update(Tenant)
        .where(Tenant.id == tenant_id, Tenant.held_credits >= amount)
        .values(
            held_credits=Tenant.held_credits - amount,
            credit_balance=Tenant.credit_balance + amount,
        )
    )
    res = await db.execute(stmt)
    if res.rowcount == 0:
        raise InsufficientCreditsError(
            f"Tenant {tenant_id} has insufficient held_credits to refund {amount}"
        )

    db.add(
        UsageLedger(
            tenant_id=tenant_id,
            batch_id=batch_id,
            job_item_id=item_id,
            entry_type="REFUND",
            credits_delta=amount,
            idempotency_key=idem_key,
        )
    )
    await db.flush()
    return True
