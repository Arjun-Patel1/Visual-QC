"""Public audit endpoints (Stage 0 + Stage 1 only — NEVER Stage 2)."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel

from app.ssrf_guard import SSRFError, fetch_url_safe
from cv_preprocess.decode import InvalidMediaError
from rule_engine.schemas import RuleProfile
from services.worker.app.adapters.factory import get_inference_backend
from services.worker.app.pipeline import process_image_bytes

router = APIRouter(prefix="/v1/audit", tags=["public-audit"])

_PROFILES_DIR = Path(__file__).resolve().parents[4] / "packages" / "rule_engine" / "profiles"


class PublicUrlAuditRequest(BaseModel):
    url: str
    rule_profile_id: str = "amazon_in_main_v1"
    title: str | None = None
    category: str | None = None


def _load_profile(profile_id: str) -> RuleProfile:
    path = _PROFILES_DIR / f"{profile_id}.json"
    if not path.exists():
        path = _PROFILES_DIR / "amazon_in_main_v1.json"
    return RuleProfile.from_json_file(path)


@router.post("/url")
async def audit_url(payload: PublicUrlAuditRequest) -> dict:
    """Fetch public URL via SSRF guard and run Stage 0 + Stage 1 audit only (auto_fix=False)."""
    try:
        raw_bytes = await fetch_url_safe(payload.url)
    except SSRFError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": exc.code, "message": exc.message},
        ) from exc

    profile = _load_profile(payload.rule_profile_id)
    try:
        out = process_image_bytes(
            raw_bytes,
            profile=profile,
            backend=get_inference_backend(),
            title=payload.title,
            category=payload.category,
            auto_fix=False,  # Strictly Stage 0 + Stage 1 only
        )
    except InvalidMediaError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": exc.code, "message": exc.message},
        ) from exc

    return out.result.model_dump()


@router.post("/upload")
async def audit_upload(
    file: UploadFile = File(...),
    rule_profile_id: str = Form("amazon_in_main_v1"),
    title: str | None = Form(None),
    category: str | None = Form(None),
) -> dict:
    """Run Stage 0 + Stage 1 audit only on an uploaded image (auto_fix=False)."""
    raw_bytes = await file.read()
    profile = _load_profile(rule_profile_id)
    try:
        out = process_image_bytes(
            raw_bytes,
            profile=profile,
            backend=get_inference_backend(),
            title=title,
            category=category,
            auto_fix=False,
        )
    except InvalidMediaError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": exc.code, "message": exc.message},
        ) from exc

    return out.result.model_dump()
