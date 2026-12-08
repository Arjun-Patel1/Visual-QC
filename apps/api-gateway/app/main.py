"""FastAPI application entrypoint."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import audit_public, batches, feedback, health, local_storage, webhooks

app = FastAPI(title="Visual QC SaaS Control Plane", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(batches.router)
app.include_router(webhooks.router)
app.include_router(audit_public.router)
app.include_router(feedback.router)
app.include_router(local_storage.router)
