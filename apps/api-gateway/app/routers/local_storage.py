"""Local-disk S3/MinIO fallback router for development without Docker/MinIO."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response, status

router = APIRouter(prefix="/v1/local-storage", tags=["local-storage"])

LOCAL_STORAGE_ROOT = Path("./local_storage").resolve()


def _safe_path(bucket: str, key: str) -> Path:
    target = (LOCAL_STORAGE_ROOT / bucket / key).resolve()
    if not str(target).startswith(str(LOCAL_STORAGE_ROOT)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid storage path")
    return target


@router.put("/{bucket}/{key:path}")
async def put_local_object(bucket: str, key: str, request: Request) -> dict[str, str]:
    target = _safe_path(bucket, key)
    target.parent.mkdir(parents=True, exist_ok=True)
    body = await request.body()
    target.write_bytes(body)
    return {"status": "ok", "key": key}


@router.get("/{bucket}/{key:path}")
async def get_local_object(bucket: str, key: str) -> Response:
    target = _safe_path(bucket, key)
    if not target.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Object not found")
    suffix = target.suffix.lower()
    media_type = (
        "image/png"
        if suffix == ".png"
        else "image/webp"
        if suffix == ".webp"
        else "image/jpeg"
    )
    return Response(content=target.read_bytes(), media_type=media_type)
