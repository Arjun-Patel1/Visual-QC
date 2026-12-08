"""Batch upload, commit, and status endpoints."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import Batch, JobItem, OutboxEvent, Tenant, get_db
from app.ledger import InsufficientCreditsError, hold_credits
from app.security import get_current_tenant
from app.storage import build_input_key, get_storage_client

router = APIRouter(prefix="/v1/batches", tags=["batches"])


class BatchItemInput(BaseModel):
    filename: str | None = None
    content_type: str = "image/jpeg"
    product_title: str | None = None
    product_category: str | None = None
    sku_id: str | None = None
    title: str | None = None
    category: str | None = None
    auto_fix: bool = True


class CreateBatchRequest(BaseModel):
    rule_profile_id: str = "amazon_in_main_v1"
    items: list[BatchItemInput] = Field(min_length=1, max_length=1000)


class UploadTarget(BaseModel):
    item_id: str
    input_object_key: str
    upload_url: str
    content_type: str


class BatchItemResponse(BaseModel):
    item_id: str
    status: str
    input_key: str
    upload_url: str | None = None
    original_url: str | None = None
    fixed_url: str | None = None
    compliance_before: bool | None = None
    compliance_after: bool | None = None
    result_json: dict | None = None


class BatchResponse(BaseModel):
    batch_id: str
    status: str
    rule_profile_id: str
    total_items: int
    upload_targets: list[UploadTarget] = Field(default_factory=list)
    items: list[BatchItemResponse]


def _compute_request_hash(payload: CreateBatchRequest) -> str:
    canonical = json.dumps(payload.model_dump(), sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


@router.post("", response_model=BatchResponse, status_code=status.HTTP_201_CREATED)
async def create_batch(
    payload: CreateBatchRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
) -> BatchResponse:
    if not idempotency_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "MISSING_IDEMPOTENCY_KEY", "message": "Idempotency-Key header is required"},
        )

    req_hash = _compute_request_hash(payload)

    existing_res = await db.execute(
        select(Batch).where(Batch.tenant_id == tenant.id, Batch.idempotency_key == idempotency_key)
    )
    existing = existing_res.scalar_one_or_none()
    if existing is not None:
        if existing.request_hash != req_hash:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "IDEMPOTENCY_KEY_CONFLICT",
                    "message": "Idempotency-Key already used with a different request payload",
                },
            )
        items_res = await db.execute(select(JobItem).where(JobItem.batch_id == existing.id))
        items = list(items_res.scalars().all())
        storage = get_storage_client()
        return BatchResponse(
            batch_id=existing.id,
            status=existing.status,
            rule_profile_id=existing.rule_profile_id,
            total_items=existing.total_items,
            upload_targets=[
                UploadTarget(
                    item_id=it.id,
                    input_object_key=it.input_key,
                    upload_url=storage.generate_presigned_put_url(
                        settings.s3_bucket_inputs, it.input_key, "image/jpeg"
                    ),
                    content_type="image/jpeg",
                )
                for it in items
            ],
            items=[
                BatchItemResponse(
                    item_id=it.id,
                    status=it.status,
                    input_key=it.input_key,
                    upload_url=storage.generate_presigned_put_url(
                        settings.s3_bucket_inputs, it.input_key, "image/jpeg"
                    ),
                    original_url=storage.generate_presigned_get_url(
                        settings.s3_bucket_inputs, it.input_key
                    )
                    if it.input_key
                    else None,
                    fixed_url=storage.generate_presigned_get_url(
                        settings.s3_bucket_outputs, it.output_key
                    )
                    if it.output_key
                    else None,
                    compliance_before=it.compliance_before,
                    compliance_after=it.compliance_after,
                    result_json=it.result_json,
                )
                for it in items
            ],
        )

    batch_id = str(uuid.uuid4())
    batch = Batch(
        id=batch_id,
        tenant_id=tenant.id,
        idempotency_key=idempotency_key,
        request_hash=req_hash,
        rule_profile_id=payload.rule_profile_id,
        status="PENDING_UPLOAD",
        total_items=len(payload.items),
    )
    db.add(batch)

    storage = get_storage_client()
    upload_targets: list[UploadTarget] = []
    item_responses: list[BatchItemResponse] = []
    for item_in in payload.items:
        item_id = str(uuid.uuid4())
        input_key = build_input_key(
            tenant.tier, tenant.id, batch_id, item_id, content_type=item_in.content_type
        )
        job_item = JobItem(
            id=item_id,
            batch_id=batch_id,
            tenant_id=tenant.id,
            input_key=input_key,
            title=item_in.product_title or item_in.title,
            category=item_in.product_category or item_in.category,
            auto_fix=item_in.auto_fix,
            status="PENDING_UPLOAD",
        )
        db.add(job_item)
        put_url = storage.generate_presigned_put_url(
            settings.s3_bucket_inputs, input_key, item_in.content_type
        )
        upload_targets.append(
            UploadTarget(
                item_id=item_id,
                input_object_key=input_key,
                upload_url=put_url,
                content_type=item_in.content_type,
            )
        )
        item_responses.append(
            BatchItemResponse(
                item_id=item_id,
                status="PENDING_UPLOAD",
                input_key=input_key,
                upload_url=put_url,
            )
        )

    await db.commit()
    return BatchResponse(
        batch_id=batch_id,
        status="PENDING_UPLOAD",
        rule_profile_id=payload.rule_profile_id,
        total_items=len(payload.items),
        upload_targets=upload_targets,
        items=item_responses,
    )


@router.post("/{batch_id}/commit", response_model=BatchResponse)
async def commit_batch(
    batch_id: str,
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
) -> BatchResponse:
    res = await db.execute(select(Batch).where(Batch.id == batch_id, Batch.tenant_id == tenant.id))
    batch = res.scalar_one_or_none()
    if batch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BATCH_NOT_FOUND", "message": "Batch not found"},
        )

    items_res = await db.execute(
        select(JobItem).where(JobItem.batch_id == batch.id, JobItem.tenant_id == tenant.id)
    )
    items = list(items_res.scalars().all())

    if batch.status == "PENDING_UPLOAD":
        try:
            await hold_credits(db, tenant_id=tenant.id, amount=len(items), batch_id=batch.id)
        except InsufficientCreditsError as exc:
            await db.rollback()
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail={"code": "INSUFFICIENT_CREDITS", "message": str(exc)},
            ) from exc

        stream_name = "stream:jobs:realtime" if tenant.allow_realtime_queue else "stream:jobs:bulk"
        for it in items:
            it.status = "QUEUED"
            db.add(
                OutboxEvent(
                    tenant_id=tenant.id,
                    aggregate_type="job_item",
                    aggregate_id=it.id,
                    stream_name=stream_name,
                    payload_json={
                        "job_item_id": it.id,
                        "batch_id": batch.id,
                        "tenant_id": tenant.id,
                        "rule_profile_id": batch.rule_profile_id,
                        "input_key": it.input_key,
                        "title": it.title,
                        "category": it.category,
                        "auto_fix": it.auto_fix,
                    },
                )
            )

        batch.status = "QUEUED"
        batch.committed_at = datetime.now(timezone.utc)
        await db.commit()

    storage = get_storage_client()
    return BatchResponse(
        batch_id=batch.id,
        status=batch.status,
        rule_profile_id=batch.rule_profile_id,
        total_items=batch.total_items,
        items=[
            BatchItemResponse(
                item_id=it.id,
                status=it.status,
                input_key=it.input_key,
                original_url=storage.generate_presigned_get_url(
                    settings.s3_bucket_inputs, it.input_key
                )
                if it.input_key
                else None,
                fixed_url=storage.generate_presigned_get_url(
                    settings.s3_bucket_outputs, it.output_key
                )
                if it.output_key
                else None,
                compliance_before=it.compliance_before,
                compliance_after=it.compliance_after,
                result_json=it.result_json,
            )
            for it in items
        ],
    )


@router.get("/{batch_id}/stream")
async def stream_batch(
    batch_id: str,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """SSE stream of batch item statuses with Last-Event-ID replay support."""
    res = await db.execute(select(Batch).where(Batch.id == batch_id, Batch.tenant_id == tenant.id))
    batch = res.scalar_one_or_none()
    if batch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BATCH_NOT_FOUND", "message": "Batch not found"},
        )

    items_res = await db.execute(
        select(JobItem).where(JobItem.batch_id == batch.id, JobItem.tenant_id == tenant.id)
    )
    items = list(items_res.scalars().all())
    start_idx = int(last_event_id) + 1 if last_event_id and last_event_id.isdigit() else 0

    async def event_generator():
        for idx, it in enumerate(items):
            if idx < start_idx:
                continue
            data = json.dumps({"item_id": it.id, "status": it.status})
            yield f"id: {idx}\nevent: item_update\ndata: {data}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.get("/{batch_id}", response_model=BatchResponse)
async def get_batch(
    batch_id: str,
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
) -> BatchResponse:
    res = await db.execute(select(Batch).where(Batch.id == batch_id, Batch.tenant_id == tenant.id))
    batch = res.scalar_one_or_none()
    if batch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BATCH_NOT_FOUND", "message": "Batch not found"},
        )

    items_res = await db.execute(
        select(JobItem).where(JobItem.batch_id == batch.id, JobItem.tenant_id == tenant.id)
    )
    items = list(items_res.scalars().all())
    storage = get_storage_client()
    return BatchResponse(
        batch_id=batch.id,
        status=batch.status,
        rule_profile_id=batch.rule_profile_id,
        total_items=batch.total_items,
        items=[
            BatchItemResponse(
                item_id=it.id,
                status=it.status,
                input_key=it.input_key,
                original_url=storage.generate_presigned_get_url(
                    settings.s3_bucket_inputs, it.input_key
                )
                if it.input_key
                else None,
                fixed_url=storage.generate_presigned_get_url(
                    settings.s3_bucket_outputs, it.output_key
                )
                if it.output_key
                else None,
                compliance_before=it.compliance_before,
                compliance_after=it.compliance_after,
                result_json=it.result_json,
            )
            for it in items
        ],
    )


@router.get("/{batch_id}/stream")
async def stream_batch(
    batch_id: str,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """SSE stream of batch item statuses with Last-Event-ID replay support."""
    res = await db.execute(select(Batch).where(Batch.id == batch_id, Batch.tenant_id == tenant.id))
    batch = res.scalar_one_or_none()
    if batch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BATCH_NOT_FOUND", "message": "Batch not found"},
        )

    items_res = await db.execute(
        select(JobItem).where(JobItem.batch_id == batch.id, JobItem.tenant_id == tenant.id)
    )
    items = list(items_res.scalars().all())
    start_idx = int(last_event_id) + 1 if last_event_id and last_event_id.isdigit() else 0

    async def event_generator():
        for idx, it in enumerate(items):
            if idx < start_idx:
                continue
            data = json.dumps({"item_id": it.id, "status": it.status})
            yield f"id: {idx}\nevent: item_update\ndata: {data}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")
