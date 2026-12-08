"""Pydantic v2 schemas for rule profiles, metrics, violations, and job results."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, computed_field

Severity = Literal["blocker", "major", "minor"]
ActionType = Literal[
    "REMEDIATE_BG_AND_CENTER",
    "REMEDIATE_INPAINT",
    "REMEDIATE_UPSCALE",
    "NEEDS_RESHOOT",
    "NEEDS_REVIEW",
    "REJECT_ITEM",
]
JobStatus = Literal["COMPLETED", "NEEDS_RESHOOT", "NEEDS_REVIEW", "FAILED"]


class RuleProfile(BaseModel):
    """Versioned marketplace/storefront visual compliance profile."""

    profile_key: str
    version: str
    min_short_side_px: int = 450
    upscale_min_px: int = 450
    upscale_target_min_px: int = 1000
    min_aspect_ratio: float = 0.85
    max_aspect_ratio: float = 1.15
    min_border_white_ratio: float = 0.88
    max_blur_prob: float = 0.45
    min_aesthetic_score: float = 0.35
    min_title_similarity: float = 0.25
    max_inpaint_area_ratio: float = 0.10
    require_white_background: bool = True
    class_thresholds: dict[str, float] = Field(
        default_factory=lambda: {
            "background_clutter": 0.50,
            "overlay_watermark": 0.50,
            "promo_badge": 0.50,
        }
    )

    @computed_field
    @property
    def spec_hash(self) -> str:
        """Deterministic SHA-256 of canonical sorted JSON (excluding computed fields)."""
        raw = self.model_dump(exclude={"spec_hash"})
        canonical = json.dumps(raw, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical).hexdigest()

    @classmethod
    def from_json_file(cls, path: str | Path) -> RuleProfile:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.model_validate(data)


class Stage0Metrics(BaseModel):
    """Deterministic CPU-computed image metrics."""

    width: int
    height: int
    aspect_ratio: float
    border_white_ratio: float
    sha256: str
    phash_hex: str


class DefectBox(BaseModel):
    """Detected visual defect bounding box and foreground overlap metadata."""

    label: str
    confidence: float
    bbox_xyxy: tuple[float, float, float, float]
    overlaps_foreground: bool = False
    foreground_overlap_ratio: float = 0.0


class Stage1Metrics(BaseModel):
    """Stage 1 audit model outputs."""

    aesthetic_score: float
    blur_prob: float
    title_similarity: float
    defects: list[DefectBox] = Field(default_factory=list)


class Violation(BaseModel):
    """Single compliance violation with mapped remediation or escalation action."""

    rule_id: str
    severity: Severity
    action: ActionType
    confidence: float
    message: str


class RemediationSummary(BaseModel):
    """Summary of Stage 2 remediation and Do-No-Harm gate outcome."""

    attempted: bool = False
    reverted_to_original: bool = False
    revert_reason: str | None = None
    actions_applied: list[ActionType] = Field(default_factory=list)


class JobItemResult(BaseModel):
    """Complete structured output for a single processed item."""

    compliance_before: bool
    compliance_after: bool
    status: JobStatus
    violations: list[Violation] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    remediation: RemediationSummary = Field(default_factory=RemediationSummary)
    model_versions: dict[str, str] = Field(default_factory=dict)
    latency_ms: float = 0.0
