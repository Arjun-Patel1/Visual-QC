"""S3/R2 pre-signed URL helpers with dual internal/public boto3 clients."""

from __future__ import annotations

import boto3
from botocore.config import Config

from app.config import settings

_EXT_MAP = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


def extension_for_content_type(content_type: str) -> str:
    """Derive safe file extension strictly from content_type."""
    return _EXT_MAP.get(content_type.lower().strip(), ".jpg")


def build_input_key(
    tier: str,
    tenant_id: str,
    batch_id: str,
    item_id: str,
    content_type: str = "image/jpeg",
) -> str:
    """Build tier-prefixed S3/R2 object key for input images."""
    prefix = "paid" if tier != "free" else "free"
    ext = extension_for_content_type(content_type)
    return f"{prefix}/{tenant_id}/{batch_id}/{item_id}{ext}"


def build_output_key(tier: str, tenant_id: str, batch_id: str, item_id: str) -> str:
    """Build tier-prefixed S3/R2 object key for remediated output images."""
    prefix = "paid" if tier != "free" else "free"
    return f"{prefix}/{tenant_id}/{batch_id}/{item_id}/output.png"


class StorageClient:
    """Dual-client S3/MinIO wrapper preserving SigV4 Host signatures."""

    def __init__(
        self,
        internal_endpoint: str | None = None,
        public_endpoint: str | None = None,
        access_key: str | None = None,
        secret_key: str | None = None,
    ) -> None:
        ak = access_key or settings.s3_access_key_id
        sk = secret_key or settings.s3_secret_access_key
        cfg = Config(signature_version="s3v4", s3={"addressing_style": "path"})

        self.internal_client = boto3.client(
            "s3",
            endpoint_url=internal_endpoint or settings.s3_endpoint_url,
            aws_access_key_id=ak,
            aws_secret_access_key=sk,
            config=cfg,
            region_name="us-east-1",
        )
        self.public_client = boto3.client(
            "s3",
            endpoint_url=public_endpoint or settings.s3_public_endpoint_url,
            aws_access_key_id=ak,
            aws_secret_access_key=sk,
            config=cfg,
            region_name="us-east-1",
        )

    def generate_presigned_put_url(
        self,
        bucket: str,
        key: str,
        content_type: str,
        expires_in: int = 900,
    ) -> str:
        import os

        if os.getenv("USE_LOCAL_STORAGE") == "1":
            return f"http://127.0.0.1:8000/v1/local-storage/{bucket}/{key}"
        return self.public_client.generate_presigned_url(
            ClientMethod="put_object",
            Params={"Bucket": bucket, "Key": key, "ContentType": content_type},
            ExpiresIn=expires_in,
        )

    def generate_presigned_get_url(
        self,
        bucket: str,
        key: str,
        expires_in: int = 900,
    ) -> str:
        import os

        if os.getenv("USE_LOCAL_STORAGE") == "1":
            return f"http://127.0.0.1:8000/v1/local-storage/{bucket}/{key}"
        return self.public_client.generate_presigned_url(
            ClientMethod="get_object",
            Params={"Bucket": bucket, "Key": key},
            ExpiresIn=expires_in,
        )

    def upload_bytes(self, bucket: str, key: str, data: bytes, content_type: str) -> None:
        self.internal_client.put_object(
            Bucket=bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )

    def download_bytes(self, bucket: str, key: str) -> bytes:
        resp = self.internal_client.get_object(Bucket=bucket, Key=key)
        return resp["Body"].read()


_default_storage: StorageClient | None = None


def get_storage_client() -> StorageClient:
    global _default_storage
    if _default_storage is None:
        _default_storage = StorageClient()
    return _default_storage


def generate_presigned_upload_url(object_key: str, content_type: str = "image/jpeg") -> str:
    return get_storage_client().generate_presigned_put_url(
        bucket=settings.s3_bucket_inputs,
        key=object_key,
        content_type=content_type,
    )
