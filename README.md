# Visual QC SaaS — Marketplace Image Compliance & Auto-Fix Engine

Production-grade Computer Vision SaaS for e-commerce marketplace image compliance auditing, conditional remediation, and real-time batch processing.

## Architecture Overview

1. **Deterministic Preprocessing (`packages/cv_preprocess`)**: Magic-byte validation (`JPEG`/`PNG`/`WebP`), pixel-bomb guard (`MAX_IMAGE_PIXELS = 40M`), EXIF orientation transpose + PII stripping, CMYK-to-sRGB normalization, and `SHA-256` / `pHash` computation.
2. **Rule Engine & Planner (`packages/rule_engine`)**: Versioned JSON profiles (`amazon_in_main_v1`, `shopify_clean_v1`) with deterministic `spec_hash` and Violation-to-Action Planner.
3. **FastAPI Control Plane (`apps/api-gateway`)**: Atomic credit ledger (`HOLD` / `SETTLE` / `REFUND`), transactional outbox -> Redis Streams, DNS-pinned SSRF guard, Shopify HMAC + replay-deduped webhooks, public audit endpoints, and SSE batch streaming.
4. **Worker & Triton BLS (`services/worker`, `services/triton_model_repo`)**: Post-fix re-audit with "Do No Harm" revert gate, alpha de-haloing compositor, exact SHA-256 verdict cache, and non-decoupled Triton BLS orchestrator.
5. **ML Pipeline (`ml_pipeline`)**: SKU-grouped splitting with cross-split pHash dedup, synthetic defect corruptor, temperature scaling calibration (`ECE <= 0.03`), `BiRefNet` `grid_sample` ONNX export patcher, and TensorRT `.plan` cache manager.
6. **Next.js 15 Frontend (`apps/web`)**: Public compliance audit lead magnet (`/audit`), batch upload console (`/dashboard`), and live SSE inspector with interactive `MaskEditor`.

## Local Quickstart

```bash
# 1. Start Postgres, Redis, and MinIO
docker compose -f infra/docker-compose.yml up -d

# 2. Run backend & ML test suite (CPU)
pytest -v

# 3. Start Next.js frontend
cd apps/web && npm install && npm run dev
```

## API Usage Examples

- **Public Audit (Stage 0 + 1 only):** `POST /v1/audit/url` or `POST /v1/audit/upload`
- **Create Batch:** `POST /v1/batches` (requires `X-API-Key` and `Idempotency-Key`)
- **Commit Batch:** `POST /v1/batches/{id}/commit` (atomically holds credits and enqueues)
- **Live Stream:** `GET /v1/batches/{id}/stream` (SSE with `Last-Event-ID` replay)

## Evaluation & Benchmark Template

| Slice | mIoU | ΔE2000 (FG Core) | Fix Harm Rate | p95 Latency |
| :--- | :---: | :---: | :---: | :---: |
| `apparel` | — | — | — | — |
| `glass_and_reflective` | — | — | — | — |
| `white_on_white` | — | — | — | — |
| `multi_item_bundles` | — | — | — | — |
