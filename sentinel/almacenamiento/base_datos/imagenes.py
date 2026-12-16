from __future__ import annotations

import hashlib
import logging
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

try:
    import psycopg
    from psycopg import rows
    from psycopg import sql as pg_sql
except ImportError as exc:
    psycopg = None
    rows = None
    pg_sql = None
    _PSYCOPG_IMPORT_ERROR = exc
else:
    _PSYCOPG_IMPORT_ERROR = None
from sentinel.almacenamiento.base_datos.filtros_imagenes import _is_direct_image_url

logger = logging.getLogger(__name__)


class ImagenesMixin:
    def _save_images(
        self,
        publicacion_id: str,
        urls: list[str],
        local_paths: dict[str, str] | None = None,
    ) -> None:
        local_paths = local_paths or {}
        with self._cursor() as cur:
            for i, url in enumerate(urls):
                if (
                    i < self.settings.media_max_images_per_post
                    and url
                    and _is_direct_image_url(url)
                ):
                    local_path = local_paths.get(url) or self._cache_image(publicacion_id, i, url)
                    media_id = hashlib.sha1(f"{publicacion_id}|{url}".encode()).hexdigest()
                    now = datetime.utcnow().isoformat()
                    stored = self.media_storage.upload_file(
                        publicacion_id=publicacion_id,
                        source_url=url,
                        local_path=local_path,
                        order=i,
                    )
                    uploaded_at = now if stored else None
                    cur.execute(
                        """
                        INSERT INTO post_media (
                            id, publicacion_id, tipo, source_url, archivo_local,
                            storage_provider, bucket, object_key, object_url,
                            content_type, size_bytes, etag, uploaded_at,
                            orden, metodo, confidence, creado_en, actualizado_en
                        ) VALUES (?, ?, 'image', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'graphql_attachment', ?, ?, ?)
                        ON CONFLICT(publicacion_id, source_url) DO UPDATE SET
                            archivo_local = COALESCE(excluded.archivo_local, post_media.archivo_local),
                            storage_provider = COALESCE(excluded.storage_provider, post_media.storage_provider),
                            bucket = COALESCE(excluded.bucket, post_media.bucket),
                            object_key = COALESCE(excluded.object_key, post_media.object_key),
                            object_url = COALESCE(excluded.object_url, post_media.object_url),
                            content_type = COALESCE(excluded.content_type, post_media.content_type),
                            size_bytes = COALESCE(excluded.size_bytes, post_media.size_bytes),
                            etag = COALESCE(excluded.etag, post_media.etag),
                            uploaded_at = COALESCE(excluded.uploaded_at, post_media.uploaded_at),
                            orden = excluded.orden,
                            metodo = excluded.metodo,
                            confidence = excluded.confidence,
                            actualizado_en = excluded.actualizado_en
                        """,
                        (
                            media_id,
                            publicacion_id,
                            url,
                            local_path,
                            stored.storage_provider if stored else None,
                            stored.bucket if stored else None,
                            stored.object_key if stored else None,
                            stored.object_url if stored else None,
                            stored.content_type if stored else None,
                            stored.size_bytes if stored else None,
                            stored.etag if stored else None,
                            uploaded_at,
                            i,
                            0.95 if stored else (0.9 if local_path else 0.7),
                            now,
                            now,
                        ),
                    )

    def _cache_image(self, publicacion_id: str, order: int, url: str) -> str | None:
        if not self.settings.media_download_enabled:
            return None
        parsed = urlparse(url)
        ext = Path(parsed.path).suffix.lower()
        if ext not in {".avif", ".gif", ".jpg", ".jpeg", ".png", ".webp"}:
            ext = ".jpg"
        safe_post_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", publicacion_id)[:120]
        digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]
        media_dir = Path(self.settings.lake_dir) / "media" / "posts" / safe_post_id
        media_dir.mkdir(parents=True, exist_ok=True)
        target = media_dir / f"{order:02d}_{digest}{ext}"
        if target.exists() and target.stat().st_size > 0:
            return str(target)
        cache_dir = Path(self.settings.lake_dir) / "media" / "url_cache"
        source_filename = Path(parsed.path).name
        cached = cache_dir / f"{digest}_{source_filename or 'image' + ext}"
        if cached.exists() and cached.stat().st_size > 0:
            shutil.copyfile(cached, target)
            return str(target)
        if source_filename:
            for candidate in cache_dir.glob(f"*_{source_filename}"):
                if candidate.exists() and candidate.stat().st_size > 0:
                    shutil.copyfile(candidate, target)
                    return str(target)
        try:
            with httpx.stream(
                "GET",
                url,
                follow_redirects=True,
                timeout=self.settings.media_download_timeout_sec,
                headers={"User-Agent": "Mozilla/5.0"},
            ) as response:
                response.raise_for_status()
                content_type = response.headers.get("content-type", "")
                if not content_type.startswith("image/"):
                    return None
                with target.open("wb") as handle:
                    for chunk in response.iter_bytes():
                        handle.write(chunk)
            return str(target)
        except Exception as exc:
            logger.debug("No se pudo cachear imagen %s: %s", url, exc)
            target.unlink(missing_ok=True)
            return None

    def get_images_for_post(self, post_id: str) -> list[dict[str, Any]]:
        return self.query(
            """
            SELECT source_url AS url, archivo_local, orden
            FROM post_media
            WHERE publicacion_id = ? AND tipo = 'image'
            ORDER BY orden
            """,
            (post_id,),
        )

    def get_post_for_media(self, post_id: str) -> dict[str, Any] | None:
        rows = self.query(
            """
            SELECT id, id_facebook, enlace, contenido, categoria, severidad
            FROM publicaciones
            WHERE id = ?
            """,
            (post_id,),
        )
        return rows[0] if rows else None

    def save_post_media(self, publicacion_id: str, media: list[dict[str, Any]]) -> int:
        now = datetime.utcnow().isoformat()
        saved = 0
        with self._cursor() as cur:
            for idx, item in enumerate(media):
                source_url = item.get("source_url") or item.get("url")
                if not source_url:
                    continue
                media_id = (
                    item.get("id")
                    or hashlib.sha1(f"{publicacion_id}|{source_url}".encode()).hexdigest()
                )
                local_path = item.get("archivo_local")
                stored = self.media_storage.upload_file(
                    publicacion_id=publicacion_id,
                    source_url=source_url,
                    local_path=local_path,
                    order=item.get("orden", idx),
                )
                uploaded_at = now if stored else item.get("uploaded_at")
                cur.execute(
                    """
                    INSERT INTO post_media (
                        id, publicacion_id, tipo, source_url, archivo_local,
                        storage_provider, bucket, object_key, object_url,
                        content_type, size_bytes, etag, uploaded_at,
                        width, height, orden, metodo, confidence, creado_en, actualizado_en
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(publicacion_id, source_url) DO UPDATE SET
                        archivo_local = COALESCE(excluded.archivo_local, post_media.archivo_local),
                        storage_provider = COALESCE(excluded.storage_provider, post_media.storage_provider),
                        bucket = COALESCE(excluded.bucket, post_media.bucket),
                        object_key = COALESCE(excluded.object_key, post_media.object_key),
                        object_url = COALESCE(excluded.object_url, post_media.object_url),
                        content_type = COALESCE(excluded.content_type, post_media.content_type),
                        size_bytes = COALESCE(excluded.size_bytes, post_media.size_bytes),
                        etag = COALESCE(excluded.etag, post_media.etag),
                        uploaded_at = COALESCE(excluded.uploaded_at, post_media.uploaded_at),
                        width = COALESCE(excluded.width, post_media.width),
                        height = COALESCE(excluded.height, post_media.height),
                        orden = excluded.orden,
                        metodo = excluded.metodo,
                        confidence = excluded.confidence,
                        actualizado_en = excluded.actualizado_en
                    """,
                    (
                        media_id,
                        publicacion_id,
                        item.get("tipo", "image"),
                        source_url,
                        local_path,
                        item.get("storage_provider")
                        or (stored.storage_provider if stored else None),
                        item.get("bucket") or (stored.bucket if stored else None),
                        item.get("object_key") or (stored.object_key if stored else None),
                        item.get("object_url") or (stored.object_url if stored else None),
                        item.get("content_type") or (stored.content_type if stored else None),
                        item.get("size_bytes") or (stored.size_bytes if stored else None),
                        item.get("etag") or (stored.etag if stored else None),
                        uploaded_at,
                        item.get("width"),
                        item.get("height"),
                        item.get("orden", idx),
                        item.get("metodo", "dom_post"),
                        item.get("confidence", 0.9 if stored else 0.7),
                        now,
                        now,
                    ),
                )
                saved += 1
        return saved

    def get_media_for_post(self, post_id: str) -> list[dict[str, Any]]:
        return self.query(
            """
            SELECT tipo, source_url, archivo_local, storage_provider, bucket,
                   object_key, object_url, content_type, size_bytes, etag,
                   uploaded_at, width, height, orden, metodo, confidence
            FROM post_media
            WHERE publicacion_id = ?
            ORDER BY orden, id
            """,
            (post_id,),
        )

    def list_media_pending_upload(self, limit: int = 100) -> list[dict[str, Any]]:
        return self.query(
            """
            SELECT id, publicacion_id, source_url, archivo_local, orden
            FROM post_media
            WHERE archivo_local IS NOT NULL AND archivo_local != ''
              AND (object_key IS NULL OR object_key = '')
            ORDER BY actualizado_en DESC
            LIMIT ?
            """,
            (limit,),
        )

    def update_media_storage(self, media_id: str, stored: Any) -> None:
        now = datetime.utcnow().isoformat()
        with self._cursor() as cur:
            cur.execute(
                """
                UPDATE post_media
                SET storage_provider = ?, bucket = ?, object_key = ?, object_url = ?,
                    content_type = ?, size_bytes = ?, etag = ?, uploaded_at = ?,
                    actualizado_en = ?
                WHERE id = ?
                """,
                (
                    stored.storage_provider,
                    stored.bucket,
                    stored.object_key,
                    stored.object_url,
                    stored.content_type,
                    stored.size_bytes,
                    stored.etag,
                    now,
                    now,
                    media_id,
                ),
            )
