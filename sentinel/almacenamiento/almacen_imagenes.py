from __future__ import annotations

import hashlib
import logging
import mimetypes
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from sentinel.configuracion.ajustes import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class StoredMedia:
    storage_provider: str
    bucket: str
    object_key: str
    object_url: str
    content_type: str
    size_bytes: int
    etag: str | None = None


class MediaStorage:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.backend = (settings.media_storage_backend or "local").strip().lower()

    @property
    def enabled(self) -> bool:
        return self.backend == "minio"

    def upload_file(
        self,
        *,
        publicacion_id: str,
        source_url: str,
        local_path: str | Path | None,
        order: int = 0,
    ) -> StoredMedia | None:
        if not self.enabled or not local_path:
            return None
        path = Path(local_path)
        if not path.is_file() or path.stat().st_size <= 0:
            return None
        object_key = self._object_key(publicacion_id, source_url, path, order)
        content_type = self._content_type(path)
        return self._upload_minio(path, object_key, content_type)

    def _upload_minio(self, path: Path, object_key: str, content_type: str) -> StoredMedia | None:
        try:
            from minio import Minio
        except ImportError:
            logger.warning("MEDIA_STORAGE_BACKEND=minio pero el paquete minio no está instalado")
            return None

        endpoint = self.settings.minio_endpoint.replace("http://", "").replace("https://", "")
        client = Minio(
            endpoint,
            access_key=self.settings.minio_access_key,
            secret_key=self.settings.minio_secret_key,
            secure=self.settings.minio_secure,
        )
        bucket = self.settings.minio_bucket
        try:
            if not client.bucket_exists(bucket):
                client.make_bucket(bucket)
            result = client.fput_object(
                bucket,
                object_key,
                str(path),
                content_type=content_type,
            )
        except Exception as exc:
            logger.warning("No se pudo subir media a MinIO %s: %s", path, exc)
            return None

        public_base = self.settings.minio_public_endpoint.rstrip("/")
        logger.info(
            "Media subida a MinIO bucket=%s object_key=%s bytes=%d",
            bucket,
            object_key,
            path.stat().st_size,
        )
        return StoredMedia(
            storage_provider="minio",
            bucket=bucket,
            object_key=object_key,
            object_url=f"{public_base}/{bucket}/{object_key}",
            content_type=content_type,
            size_bytes=path.stat().st_size,
            etag=getattr(result, "etag", None),
        )

    @staticmethod
    def _content_type(path: Path) -> str:
        guessed, _ = mimetypes.guess_type(path.name)
        return guessed or "application/octet-stream"

    @staticmethod
    def _object_key(publicacion_id: str, source_url: str, path: Path, order: int) -> str:
        parsed = urlparse(source_url)
        source_name = Path(parsed.path).name or path.name
        ext = Path(source_name).suffix.lower() or path.suffix.lower() or ".jpg"
        digest = hashlib.sha1(source_url.encode("utf-8")).hexdigest()[:12]
        safe_post = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in publicacion_id)[
            :120
        ]
        safe_name = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in source_name)
        if not safe_name.lower().endswith(ext):
            safe_name = f"{safe_name}{ext}"
        return f"facebook/posts/{safe_post}/{order:02d}_{digest}_{safe_name}"
