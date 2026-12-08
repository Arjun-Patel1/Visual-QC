"""Active-learning hard-example exporter with consent and golden-set isolation."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class AuditCandidate:
    item_id: str
    tenant_id: str
    allow_training_mining: bool
    confidence: float
    has_override: bool
    image_key: str


def select_hard_examples(
    candidates: list[AuditCandidate],
    golden_set_ids: set[str],
    confidence_threshold: float = 0.65,
) -> list[AuditCandidate]:
    """Select consented, non-golden items with low confidence or merchant overrides."""
    selected: list[AuditCandidate] = []
    for c in candidates:
        if not c.allow_training_mining:
            continue
        if c.item_id in golden_set_ids:
            continue
        if c.has_override or c.confidence < confidence_threshold:
            selected.append(c)
    return selected


def export_audit_manifest(
    candidates: list[AuditCandidate],
    golden_set_ids: set[str],
    output_jsonl: str | Path,
) -> int:
    """Export selected hard examples to a structured JSONL manifest."""
    selected = select_hard_examples(candidates, golden_set_ids)
    out = Path(output_jsonl)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for item in selected:
            f.write(json.dumps(asdict(item)) + "\n")
    return len(selected)
