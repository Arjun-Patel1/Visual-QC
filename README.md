# Visual QC SaaS — Marketplace Image Compliance & Auto-Fix Engine

Production-grade Computer Vision & ML Systems platform for e-commerce marketplace image compliance auditing (Amazon India, Shopify), conditional Stage 2 remediation, and real-time batch processing.

> **Engineering Highlights:** Built end-to-end with deterministic preprocessing, post-fix re-audit ("Do No Harm" gate), calibrated uncertainty, `BiRefNet` `grid_sample` ONNX export, Triton BLS orchestration, atomic PostgreSQL credit ledger, and a Next.js 15 TypeScript UI.

---

## System Architecture

```text
Next.js 15 (App Router) ──▶ FastAPI Control Plane ──▶ PostgreSQL (Atomic Ledger + Outbox)
        │                           │                           │
        │ Pre-signed PUT/GET        │ SSRF-Guarded URL Fetch    ▼
        ▼                           ▼                     Redis Streams
  MinIO / S3 (Inputs/Outputs) ◀── Worker (Stage 0/1/2) ◀────────┘
                                    │
                                    ▼
                         Triton BLS / RealModelAdapter
                 (SigLIP · ConvNeXt IQA · RT-DETR · BiRefNet)
```

### Core Engineering Decisions
1. **Zero Training-Serving Skew (`packages/cv_preprocess`):** Single deterministic decoder (`JPEG`/`PNG`/`WebP` magic-byte check, `40 MP` pixel-bomb guard, EXIF orientation transpose + PII stripping, CMYK-to-sRGB) shared across training, evaluation, and serving.
2. **Deterministic Rule Engine & Planner (`packages/rule_engine`):** Versioned JSON profiles (`amazon_in_main_v1`, `shopify_clean_v1`) with canonical `spec_hash` and a Violation-to-Action Planner that blocks Stage 2 remediation on terminal defects (`NEEDS_RESHOOT`).
3. **Post-Fix Re-Audit & "Do No Harm" Gate (`services/worker/app/pipeline.py`):** Every remediated image is re-audited through Stage 0 + Stage 1; if any regression occurs, the pipeline automatically reverts to the original image.
4. **Alpha De-Haloing Compositor (`services/worker/app/compositor.py`):** Sigmoid alpha extraction, connected-component speck removal (`< 2%` area), foreground edge unmixing (`0.02 < alpha < 0.98`), and union-box centering onto `#FFFFFF`.
5. **ONNX / TensorRT & Triton BLS (`ml_pipeline/`, `services/triton_model_repo/`):** `GridSampleDeformConv2d` replacement for `BiRefNet` ONNX export (`opset=17`), hardware-keyed `.plan` engine caching, numerical parity gate, and a zero-`torch` Triton BLS orchestrator.
6. **Production Control Plane & Security (`apps/api-gateway/`):**
   - Atomic `HOLD` / `SETTLE` (`delta=0`) / `REFUND` credit ledger with per-tenant idempotency keys.
   - Transactional outbox -> Redis Streams + lease reaper + DLQ routing.
   - DNS-pinned SSRF guard blocking private/loopback/metadata/IPv4-mapped IPv6 ranges.
   - Constant-time Shopify HMAC-SHA256 webhook verification + `X-Shopify-Webhook-Id` replay protection.

---

## Quickstart (Local)

```bash
# 1. Start Postgres, Redis, and MinIO (optional for full S3 mode)
docker compose -f infra/docker-compose.yml up -d

# 2. Run the full CPU test suite (46 unit & integration tests)
pytest -v

# 3. Start the Next.js 15 frontend
cd apps/web && npm install && npm run dev
```

## Test Coverage

- **46/46 tests passing** (`pytest -v`): preprocessing/pixel-bomb guards, rule engine & planner, vertical-slice Do-No-Harm gate, atomic credit ledger, SSRF guard, Shopify webhook auth/dedup, SKU-grouped splitting + pHash dedup, temperature scaling calibration (`ECE <= 0.03`), ONNX/TRT parity gate, compositor de-haloing, and `RealModelAdapter` lazy-loading.
- **Next.js 15 production build passing** (`cd apps/web && npm run build`).
