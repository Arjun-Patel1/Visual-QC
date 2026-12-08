"""Application settings loaded from environment variables."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "local"
    log_level: str = "INFO"
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/visual_qc"
    redis_url: str = "redis://localhost:6379/0"
    s3_endpoint_url: str = "http://localhost:9000"
    s3_public_endpoint_url: str = "http://localhost:9000"
    s3_access_key_id: str = "minioadmin"
    s3_secret_access_key: str = "minioadmin"
    s3_bucket_name: str = "visual-qc"
    s3_bucket_inputs: str = "vision-qc-inputs"
    s3_bucket_outputs: str = "vision-qc-outputs"
    inference_backend: str = "local_dev"
    model_weights_dir: str = "./models/onnx"
    birefnet_model_id: str = "ZhengPeng7/BiRefNet_lite"
    siglip_model_id: str = "google/siglip-base-patch16-224"
    api_key_pepper_v1: str = "dev-pepper-v1-change-in-production"
    shopify_webhook_secret: str = "dev-shopify-secret"


settings = Settings()
