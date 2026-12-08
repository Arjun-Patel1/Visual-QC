"""Merchant feedback override endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import JobItem, Tenant, get_db
from app.security import get_current_tenant

router = APIRouter(prefix="/v1/items", tags=["feedback"])


class OverrideRequest(BaseModel):
    override_status: str
    reason: str | None = None


@router.post("/{item_id}/override")
async def override_item(
    item_id: str,
    payload: OverrideRequest,
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    res = await db.execute(
        select(JobItem).where(JobItem.id == item_id, JobItem.tenant_id == tenant.id)
    )
    item = res.scalar_one_or_none()
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ITEM_NOT_FOUND", "message": "Job item not found"},
        )
    return {
        "item_id": item.id,
        "override_status": payload.override_status,
        "status": "recorded",
    }
