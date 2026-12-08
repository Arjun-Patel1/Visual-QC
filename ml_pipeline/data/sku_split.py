"""SKU-grouped train/val/test splitter with cross-split perceptual deduplication."""

from __future__ import annotations

import logging
import random
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SampleRecord:
    image_id: str
    sku_id: str
    image_path: str
    category: str
    phash_hex: str


@dataclass(frozen=True)
class SplitResult:
    train: list[SampleRecord]
    val: list[SampleRecord]
    test: list[SampleRecord]
    dedup_dropped_count: int


def hamming_distance_hex(hex_a: str, hex_b: str) -> int:
    """Compute bit-level Hamming distance between two 16-char hex pHashes."""
    val_a = int(hex_a, 16)
    val_b = int(hex_b, 16)
    return (val_a ^ val_b).bit_count()


def split_by_sku(
    records: list[SampleRecord],
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
    seed: int = 42,
    phash_threshold: int = 4,
) -> SplitResult:
    """Split records strictly by sku_id and drop cross-split near-duplicates."""
    sku_groups: dict[str, list[SampleRecord]] = {}
    for rec in records:
        sku_groups.setdefault(rec.sku_id, []).append(rec)

    sku_ids = sorted(sku_groups.keys())
    rng = random.Random(seed)
    rng.shuffle(sku_ids)

    n = len(sku_ids)
    n_train = max(1, int(round(n * train_ratio))) if n >= 3 else n
    n_val = max(1, int(round(n * val_ratio))) if n >= 3 else 0

    train_skus = set(sku_ids[:n_train])
    val_skus = set(sku_ids[n_train : n_train + n_val])
    test_skus = set(sku_ids[n_train + n_val :])

    train = [r for s in train_skus for r in sku_groups[s]]
    val_raw = [r for s in val_skus for r in sku_groups[s]]
    test_raw = [r for s in test_skus for r in sku_groups[s]]

    train_phashes = [r.phash_hex for r in train]
    dedup_dropped = 0

    def _is_near_dup(phash: str, ref_phashes: list[str]) -> bool:
        return any(hamming_distance_hex(phash, ref) <= phash_threshold for ref in ref_phashes)

    val: list[SampleRecord] = []
    for r in val_raw:
        if _is_near_dup(r.phash_hex, train_phashes):
            dedup_dropped += 1
        else:
            val.append(r)

    val_and_train_phashes = train_phashes + [r.phash_hex for r in val]
    test: list[SampleRecord] = []
    for r in test_raw:
        if _is_near_dup(r.phash_hex, val_and_train_phashes):
            dedup_dropped += 1
        else:
            test.append(r)

    if dedup_dropped > 0:
        logger.info("Dropped %d cross-split near-duplicate samples", dedup_dropped)

    return SplitResult(train=train, val=val, test=test, dedup_dropped_count=dedup_dropped)


def assert_zero_leakage(
    train: list[SampleRecord],
    val: list[SampleRecord],
    test: list[SampleRecord],
    phash_threshold: int = 4,
) -> None:
    """Assert zero shared sku_id and zero cross-split near-duplicates."""
    train_skus = {r.sku_id for r in train}
    val_skus = {r.sku_id for r in val}
    test_skus = {r.sku_id for r in test}

    if train_skus & val_skus or train_skus & test_skus or val_skus & test_skus:
        raise AssertionError("SKU leakage detected across train/val/test splits")

    for split_name, split_recs in [("val", val), ("test", test)]:
        for r in split_recs:
            for tr in train:
                if hamming_distance_hex(r.phash_hex, tr.phash_hex) <= phash_threshold:
                    raise AssertionError(
                        f"Near-duplicate pHash leakage between train ({tr.image_id}) and {split_name} ({r.image_id})"
                    )
