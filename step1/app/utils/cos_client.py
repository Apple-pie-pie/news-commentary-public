from __future__ import annotations

from pathlib import Path

from qcloud_cos import CosConfig
from qcloud_cos import CosS3Client


class COSClient:
    """Tencent COS client with local fallback for dry-run."""

    def __init__(self, secrets: dict):
        self.secrets = secrets
        self._client = None

        tencent_cfg = secrets.get("tencent", {})
        secret_id = tencent_cfg.get("secret_id", "")
        secret_key = tencent_cfg.get("secret_key", "")
        region = tencent_cfg.get("region", "")
        if secret_id and secret_key and secret_id != "REPLACE_ME" and secret_key != "REPLACE_ME":
            config = CosConfig(Region=region, SecretId=secret_id, SecretKey=secret_key)
            self._client = CosS3Client(config)

    def upload_text(self, bucket: str, key: str, content: str) -> str:
        if self._client is not None and bucket:
            self._client.put_object(Bucket=bucket, Body=content.encode("utf-8"), Key=key)
            return key

        cache_dir = Path("data/runtime_cache/cos_mock") / bucket
        cache_dir.mkdir(parents=True, exist_ok=True)
        target = cache_dir / key.replace("/", "_")
        target.write_text(content, encoding="utf-8")
        return key

    def upload_bytes(self, bucket: str, key: str, content: bytes) -> str:
        if self._client is not None and bucket:
            self._client.put_object(Bucket=bucket, Body=content, Key=key)
            return key

        cache_dir = Path("data/runtime_cache/cos_mock") / bucket
        cache_dir.mkdir(parents=True, exist_ok=True)
        target = cache_dir / key.replace("/", "_")
        target.write_bytes(content)
        return key

    def get_object(self, bucket: str, key: str) -> str | None:
        """Retrieve text content from COS bucket. Returns None if not found."""
        if self._client is not None and bucket:
            try:
                response = self._client.get_object(Bucket=bucket, Key=key)
                return response["Body"].read().decode("utf-8")
            except Exception:
                return None

        cache_dir = Path("data/runtime_cache/cos_mock") / bucket
        target = cache_dir / key.replace("/", "_")
        if target.exists():
            return target.read_text(encoding="utf-8")
        return None
