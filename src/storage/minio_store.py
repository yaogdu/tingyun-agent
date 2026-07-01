from __future__ import annotations

from io import BytesIO
from pathlib import Path

from minio import Minio
from minio.error import S3Error

from src.config import MinioConfig, get_settings


class MinioDocumentStore:
    def __init__(self, config: MinioConfig | None = None) -> None:
        self.settings = get_settings()
        self.config = config or self.settings.storage.minio
        access_key = self.settings.env_value(self.config.access_key_env)
        secret_key = self.settings.env_value(self.config.secret_key_env)
        self.client = Minio(
            self.config.endpoint,
            access_key=access_key,
            secret_key=secret_key,
            secure=self.config.secure,
        )

    @property
    def bucket(self) -> str:
        return self.config.bucket

    def ensure_bucket(self) -> None:
        if not self.client.bucket_exists(self.bucket):
            self.client.make_bucket(self.bucket)

    def put_text(self, object_key: str, text: str, content_type: str = "text/markdown") -> None:
        self.ensure_bucket()
        payload = text.encode("utf-8")
        self.client.put_object(
            self.bucket,
            object_key,
            BytesIO(payload),
            length=len(payload),
            content_type=content_type,
        )

    def put_file(self, object_key: str, path: Path, content_type: str = "text/plain") -> None:
        self.ensure_bucket()
        self.client.fput_object(self.bucket, object_key, str(path), content_type=content_type)

    def get_text(self, object_key: str) -> str:
        try:
            response = self.client.get_object(self.bucket, object_key)
            try:
                return response.read().decode("utf-8")
            finally:
                response.close()
                response.release_conn()
        except S3Error as exc:
            raise RuntimeError(f"failed to read MinIO object {object_key}: {exc}") from exc

    def status(self) -> dict[str, object]:
        try:
            ok = self.client.bucket_exists(self.bucket)
            return {"bucket": self.bucket, "available": True, "exists": ok, "endpoint": self.config.endpoint}
        except Exception as exc:
            return {"bucket": self.bucket, "available": False, "exists": False, "endpoint": self.config.endpoint, "error": str(exc)}
