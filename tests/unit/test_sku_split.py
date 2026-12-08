"""Unit tests for SKU-grouped splitting and cross-split pHash deduplication."""

from __future__ import annotations

import pytest

from ml_pipeline.data.sku_split import SampleRecord, assert_zero_leakage, split_by_sku


def test_sku_split_zero_leakage_and_phash_dedup() -> None:
    records = [
        SampleRecord("img-1", "sku-1", "a.jpg", "apparel", "0000000000000000"),
        SampleRecord("img-2", "sku-1", "b.jpg", "apparel", "0000000000000001"),
        SampleRecord("img-3", "sku-2", "c.jpg", "apparel", "ffffffffffffffff"),
        SampleRecord("img-4", "sku-3", "d.jpg", "apparel", "0f0f0f0f0f0f0f0f"),
        SampleRecord("img-5", "sku-4", "e.jpg", "apparel", "f0f0f0f0f0f0f0f0"),
        # Near-duplicate of img-1 (hamming distance = 1) but different sku_id
        SampleRecord("img-6", "sku-5", "f.jpg", "apparel", "0000000000000002"),
    ]

    split = split_by_sku(records, seed=42, phash_threshold=4)
    assert_zero_leakage(split.train, split.val, split.test, phash_threshold=4)

    # Verify assert_zero_leakage catches SKU leakage if constructed manually
    with pytest.raises(AssertionError):
        assert_zero_leakage([records[0]], [records[1]], [])
