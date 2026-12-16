import hashlib
import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from playwright.async_api import Page, Response

from sentinel.extraccion.filtros_graphql import (
    is_search_related_request,
    payload_likely_has_posts,
    should_extract_from_operation,
)
from sentinel.extraccion.lectura_graphql import parse_fb_graphql_response
from sentinel.extraccion.mapeo_publicaciones import (
    extract_posts_from_payload,
    friendly_name_from_request,
)
from sentinel.extraccion.modelos import RawPost
from sentinel.orquestacion.metricas import PipelineMetrics

logger = logging.getLogger(__name__)


@dataclass
class InterceptBuffer:
    posts: list[RawPost] = field(default_factory=list)
    payloads: list[dict[str, Any]] = field(default_factory=list)
    operations_seen: list[str] = field(default_factory=list)


class GraphQLInterceptor:
    def __init__(
        self,
        *,
        metrics: PipelineMetrics,
        staging_dir: Path,
        search_query: str,
        run_id: str,
        capture_all_graphql: bool = False,
        max_staging_payload_bytes: int = 2_000_000,
        media_cache_dir: Path | None = None,
        max_media_cache_per_post: int = 3,
        media_download_timeout_sec: float = 12.0,
    ):
        self.metrics = metrics
        self.staging_dir = staging_dir
        self.search_query = search_query
        self.run_id = run_id
        self.capture_all_graphql = capture_all_graphql
        self.max_staging_payload_bytes = max_staging_payload_bytes
        self.media_cache_dir = media_cache_dir
        self.max_media_cache_per_post = max_media_cache_per_post
        self.media_download_timeout_ms = int(media_download_timeout_sec * 1000)
        self.buffer = InterceptBuffer()
        self._capture_idx = 0
        self._page: Page | None = None

    def attach(self, page: Page) -> None:
        self._page = page
        page.on("response", self._on_response)

    def clear(self) -> None:
        self.buffer.posts.clear()
        self.buffer.payloads.clear()
        self.buffer.operations_seen.clear()

    async def _on_response(self, response: Response) -> None:
        if self.media_cache_dir is not None:
            await self._maybe_cache_image_response(response)

        if response.request.method != "POST":
            return
        if "/api/graphql" not in response.url:
            return

        self.metrics.graphql_requests_seen += 1
        post_data = response.request.post_data
        friendly = friendly_name_from_request(post_data)

        if friendly:
            self.buffer.operations_seen.append(friendly)

        if not self.capture_all_graphql and not is_search_related_request(post_data, friendly):
            self.metrics.graphql_requests_skipped += 1
            return

        try:
            raw_text = await response.text()
            if not raw_text.strip():
                self.metrics.graphql_empty_bodies += 1
                return

            payloads = parse_fb_graphql_response(raw_text)
            if not payloads:
                self.metrics.graphql_parse_errors += 1
                logger.warning("GraphQL empty parse (%s)", friendly)
                return

            batch_posts: list[RawPost] = []

            for payload in payloads:
                self._capture_idx += 1
                capture_id = f"{self.run_id}-{self._capture_idx:04d}"

                self.buffer.payloads.append(
                    {
                        "capture_id": capture_id,
                        "friendly_name": friendly,
                        "search_query": self.search_query,
                        "captured_at": datetime.utcnow().isoformat(),
                        "payload": payload,
                    }
                )
                self._append_staging(capture_id, friendly, payload)

                if not should_extract_from_operation(friendly):
                    continue
                if not payload_likely_has_posts(payload):
                    continue

                extracted = extract_posts_from_payload(
                    payload,
                    search_query=self.search_query,
                    source="graphql",
                    capture_id=capture_id,
                )
                batch_posts.extend(extracted)

            if batch_posts:
                if self.media_cache_dir is not None and self._page is not None:
                    await self._cache_post_image_urls(batch_posts)
                self.metrics.posts_extracted_graphql += len(batch_posts)
                self.buffer.posts.extend(batch_posts)
                logger.info(
                    "GraphQL (%s): +%d posts from %d object(s)",
                    friendly or "unknown",
                    len(batch_posts),
                    len(payloads),
                )
            elif friendly and should_extract_from_operation(friendly):
                self.metrics.graphql_payloads_without_posts += 1

        except Exception as exc:
            self.metrics.graphql_parse_errors += 1
            logger.warning("GraphQL handler error (%s): %s", friendly, exc, exc_info=True)

    async def _cache_post_image_urls(self, posts: list[RawPost]) -> None:
        if self.media_cache_dir is None or self._page is None:
            return
        seen: set[str] = set()
        attempted = 0
        cached = 0
        for post in posts:
            for url in post.image_urls[: self.max_media_cache_per_post]:
                if not url or url in seen or not self._looks_like_cacheable_image_url(url):
                    continue
                seen.add(url)
                attempted += 1
                if await self._cache_image_url_with_browser_context(url):
                    cached += 1
        if attempted:
            logger.info("Media de posts cacheada: %d/%d urls", cached, attempted)

    async def _maybe_cache_image_response(self, response: Response) -> None:
        if response.request.resource_type != "image":
            return
        if not self._looks_like_cacheable_image_url(response.url):
            return
        try:
            headers = {key.lower(): value for key, value in response.headers.items()}
            content_type = headers.get("content-type", "")
            if content_type and not content_type.startswith("image/"):
                return
            body = await response.body()
            self._write_cached_image(response.url, body)
        except Exception as exc:
            logger.debug("No se pudo cachear respuesta de imagen: %s", exc)

    async def _cache_image_url_with_browser_context(self, url: str) -> bool:
        if self.media_cache_dir is None or self._page is None:
            return False
        try:
            response = await self._page.context.request.get(
                url,
                headers={"Referer": "https://www.facebook.com/"},
                timeout=self.media_download_timeout_ms,
            )
            if not response.ok:
                logger.debug(
                    "No se pudo descargar media de post: status=%s url=%s", response.status, url
                )
                return False
            headers = {key.lower(): value for key, value in response.headers.items()}
            content_type = headers.get("content-type", "")
            if content_type and not content_type.startswith("image/"):
                return False
            return self._write_cached_image(url, await response.body()) is not None
        except Exception as exc:
            logger.debug("No se pudo cachear media de post: %s", exc)
            return False

    def _write_cached_image(self, url: str, body: bytes) -> Path | None:
        if self.media_cache_dir is None or len(body) < 20_000:
            return None
        parsed = urlparse(url)
        ext = Path(parsed.path).suffix.lower() or ".jpg"
        filename = Path(parsed.path).name or f"image{ext}"
        digest = hashlib.sha1(url.encode("utf-8")).hexdigest()
        self.media_cache_dir.mkdir(parents=True, exist_ok=True)
        target = self.media_cache_dir / f"{digest}_{filename}"
        if not target.exists():
            target.write_bytes(body)
        return target

    @staticmethod
    def _looks_like_cacheable_image_url(url: str) -> bool:
        parsed = urlparse(url)
        host = parsed.netloc.lower()
        path = parsed.path.lower()
        if "static." in host or "/rsrc.php" in path:
            return False
        if "fbcdn" not in host and "scontent" not in host:
            return False
        if "/v/t39.30808-1/" in path or "/v/t1.30497-1/" in path:
            return False
        return any(path.endswith(ext) for ext in (".jpg", ".jpeg", ".png", ".webp", ".avif"))

    def _append_staging(self, capture_id: str, friendly: str | None, payload: dict) -> None:
        self.staging_dir.mkdir(parents=True, exist_ok=True)
        path = self.staging_dir / f"{self.run_id}.tmp.jsonl"
        line = json.dumps(
            {
                "capture_id": capture_id,
                "friendly_name": friendly,
                "search_query": self.search_query,
                "captured_at": datetime.utcnow().isoformat(),
                "payload": payload,
            },
            ensure_ascii=False,
        )
        line_bytes = len(line.encode("utf-8"))
        if self.max_staging_payload_bytes > 0 and line_bytes > self.max_staging_payload_bytes:
            self.metrics.staging_payloads_skipped_size += 1
            logger.warning(
                "Payload GraphQL omitido por tamaño capture_id=%s bytes=%d max=%d",
                capture_id,
                line_bytes,
                self.max_staging_payload_bytes,
            )
            return
        with path.open("a", encoding="utf-8") as handle:
            try:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            except (ImportError, OSError):
                pass
            try:
                handle.write(line + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            finally:
                try:
                    import fcntl

                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
                except (ImportError, OSError):
                    pass

    @staticmethod
    def finalize_run(staging_dir: Path, run_id: str) -> Path | None:
        tmp_path = staging_dir / f"{run_id}.tmp.jsonl"
        ready_path = staging_dir / f"{run_id}.ready.jsonl"
        legacy_path = staging_dir / f"{run_id}.jsonl"
        if ready_path.exists():
            return ready_path
        if tmp_path.exists():
            tmp_path.replace(ready_path)
            return ready_path
        if legacy_path.exists():
            return legacy_path
        return None
