from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlparse

from sentinel.extraccion.filtros_graphql import should_extract_from_operation
from sentinel.extraccion.mapeo_publicaciones import extract_posts_from_payload
from sentinel.extraccion.modelos import RawPost

if TYPE_CHECKING:
    from sentinel.orquestacion.orquestador import SentinelOrchestrator

logger = logging.getLogger(__name__)


@dataclass
class StagingFileStats:
    lineas: int = 0
    posts: int = 0
    errores_json: int = 0
    errores_registro: int = 0
    errores_extraccion: int = 0


class StagingProcessor:
    def __init__(self, orchestrator: SentinelOrchestrator):
        self.orch = orchestrator
        self._file_stats: dict[str, StagingFileStats] = {}

    def collect_posts_from_files(
        self,
        files: list[Path],
        *,
        run_id: str = "",
        ciclo_id: int | None = None,
    ) -> tuple[list[RawPost], dict[str, int]]:
        paginas = self.orch.analytics.list_paginas_activas()
        paginas = self.orch.worker_ctx.assignment.filter_rows(paginas)
        pagina_by_name = {p["nombre"].lower(): p for p in paginas}
        default_pagina = paginas[0] if paginas else None

        all_posts: list[RawPost] = []
        line_counts: dict[str, int] = {}
        self._file_stats = {}
        worker_id = self.orch.worker_ctx.worker_id
        media_cache_dir = Path(self.orch.settings.lake_dir) / "media" / "url_cache"

        for path in files:
            stats = StagingFileStats()
            try:
                handle = path.open(encoding="utf-8")
            except OSError as exc:
                logger.warning("No se pudo abrir staging %s: %s", path, exc)
                if run_id:
                    self.orch.analytics.record_pipeline_error(
                        run_id=run_id,
                        worker_id=worker_id,
                        ciclo_id=ciclo_id,
                        archivo=path.name,
                        linea=None,
                        etapa="staging_open",
                        error_tipo=type(exc).__name__,
                        mensaje=str(exc),
                    )
                continue

            with handle:
                for line_no, line in enumerate(handle, start=1):
                    raw = line.strip()
                    if not raw:
                        continue
                    stats.lineas += 1
                    try:
                        rec = json.loads(raw)
                    except json.JSONDecodeError as exc:
                        stats.errores_json += 1
                        logger.warning(
                            "JSON inválido en %s:%d (%s) — línea omitida",
                            path.name,
                            line_no,
                            exc,
                        )
                        if run_id:
                            self.orch.analytics.record_pipeline_error(
                                run_id=run_id,
                                worker_id=worker_id,
                                ciclo_id=ciclo_id,
                                archivo=path.name,
                                linea=line_no,
                                etapa="json_decode",
                                error_tipo=type(exc).__name__,
                                mensaje=str(exc),
                                payload_preview=raw[:1000],
                            )
                        continue
                    if not isinstance(rec, dict):
                        stats.errores_registro += 1
                        logger.warning(
                            "Registro JSONL no-dict en %s:%d — línea omitida",
                            path.name,
                            line_no,
                        )
                        if run_id:
                            self.orch.analytics.record_pipeline_error(
                                run_id=run_id,
                                worker_id=worker_id,
                                ciclo_id=ciclo_id,
                                archivo=path.name,
                                linea=line_no,
                                etapa="record_validate",
                                error_tipo="non_dict_record",
                                mensaje="Registro JSONL no es objeto",
                                payload_preview=raw[:1000],
                            )
                        continue
                    if not should_extract_from_operation(rec.get("friendly_name")):
                        continue
                    payload = rec.get("payload")
                    if not isinstance(payload, dict):
                        stats.errores_registro += 1
                        continue
                    label = rec.get("search_query", "")
                    try:
                        posts = extract_posts_from_payload(
                            payload, capture_id=rec.get("capture_id", "")
                        )
                    except Exception as exc:
                        stats.errores_extraccion += 1
                        logger.warning(
                            "Error extrayendo posts de %s:%d (%s) — línea omitida",
                            path.name,
                            line_no,
                            exc,
                            exc_info=True,
                        )
                        if run_id:
                            self.orch.analytics.record_pipeline_error(
                                run_id=run_id,
                                worker_id=worker_id,
                                ciclo_id=ciclo_id,
                                archivo=path.name,
                                linea=line_no,
                                etapa="extract_posts",
                                error_tipo=type(exc).__name__,
                                mensaje=str(exc),
                                payload_preview=raw[:1000],
                            )
                        continue
                    for p in posts:
                        pag = pagina_by_name.get(label.lower()) if label else None
                        if pag:
                            p.pagina_id = pag["id"]
                            p.source_page = pag["nombre"]
                        elif default_pagina:
                            p.pagina_id = default_pagina["id"]
                            p.source_page = default_pagina["nombre"]
                        self._attach_cached_media_paths(p, media_cache_dir)
                    all_posts.extend(posts)
                    stats.posts += len(posts)
            line_counts[path.name] = stats.lineas
            self._file_stats[path.name] = stats
            if stats.errores_json or stats.errores_registro or stats.errores_extraccion:
                logger.warning(
                    "Staging %s leído con incidencias: lineas=%d posts=%d "
                    "json_invalidos=%d registros_invalidos=%d errores_extraccion=%d",
                    path.name,
                    stats.lineas,
                    stats.posts,
                    stats.errores_json,
                    stats.errores_registro,
                    stats.errores_extraccion,
                )
            else:
                logger.info(
                    "Staging %s leído: lineas=%d posts=%d",
                    path.name,
                    stats.lineas,
                    stats.posts,
                )

        return all_posts, line_counts

    def _attach_cached_media_paths(self, post: RawPost, cache_dir: Path) -> None:
        if not post.image_urls or not cache_dir.exists():
            return
        local_paths: dict[str, str] = {}
        for url in post.image_urls:
            filename = Path(urlparse(url).path).name
            if not filename:
                continue
            matches = sorted(
                cache_dir.glob(f"*_{filename}"), key=lambda p: p.stat().st_mtime, reverse=True
            )
            for match in matches:
                try:
                    if match.stat().st_size > 0:
                        local_paths[url] = str(match)
                        break
                except OSError:
                    continue
        if local_paths:
            post.metadata["image_local_paths"] = local_paths

    async def process_pending_files(
        self,
        *,
        run_id: str,
        ciclo_id: int,
        only_run_id_prefix: str | None = None,
    ) -> int:
        staging = Path(self.orch.settings.staging_dir)
        released = self.orch.analytics.release_stale_staging_files(
            older_than_minutes=self.orch.settings.staging_processing_ttl_minutes
        )
        if released:
            logger.warning("Staging processing vencido liberado: %d archivos", released)
        files = self.orch.analytics.list_unprocessed_staging_files(staging)
        if only_run_id_prefix:
            files = [f for f in files if f.stem.startswith(only_run_id_prefix)]

        if not files:
            logger.info("Sin archivos staging pendientes")
            return 0

        total_posts = 0
        paginas = self.orch.analytics.list_paginas_activas()
        paginas = self.orch.worker_ctx.assignment.filter_rows(paginas)
        default_pagina = paginas[0] if paginas else None
        worker_id = self.orch.worker_ctx.worker_id

        for path in files:
            claimed = self.orch.analytics.claim_staging_file(
                path.name,
                worker_id=worker_id,
                run_id=run_id,
                ciclo_id=ciclo_id,
                bytes_size=path.stat().st_size if path.exists() else 0,
                processing_ttl_minutes=self.orch.settings.staging_processing_ttl_minutes,
                max_retries=self.orch.settings.staging_max_retries,
            )
            if not claimed:
                logger.info("Staging %s ya está tomado/procesado; omitido", path.name)
                continue

            try:
                if path.name.endswith(".comments.ready.jsonl"):
                    lineas, comments_processed = self.process_comment_file(path)
                    self.orch.analytics.complete_staging_file(
                        path.name,
                        worker_id=worker_id,
                        run_id=run_id,
                        ciclo_id=ciclo_id,
                        lineas=lineas,
                        posts_extraidos=comments_processed,
                        status="completed",
                        detail="comments_processed",
                    )
                    self.orch.analytics.mark_staging_processed(
                        path.name,
                        worker_id=worker_id,
                        run_id=run_id,
                        ciclo_id=ciclo_id,
                        lineas=lineas,
                    )
                    if self.orch.settings.archive_completed_staging:
                        self._archive_processed_file(path)
                    total_posts += comments_processed
                    continue

                posts, line_counts = self.collect_posts_from_files(
                    [path], run_id=run_id, ciclo_id=ciclo_id
                )
                by_pagina: dict[int, list[RawPost]] = {}
                for p in posts:
                    pid = p.pagina_id or (default_pagina["id"] if default_pagina else 0)
                    if pid:
                        by_pagina.setdefault(pid, []).append(p)

                for pid, batch in by_pagina.items():
                    pag = next((x for x in paginas if x["id"] == pid), default_pagina)
                    nombre = pag["nombre"] if pag else "Desconocido"
                    await self.orch._process_posts(
                        batch,
                        pagina_id=pid,
                        pagina_nombre=nombre,
                        ciclo_id=ciclo_id,
                        run_id=run_id,
                    )

                stats = self._file_stats.get(path.name, StagingFileStats())
                self.orch.analytics.complete_staging_file(
                    path.name,
                    worker_id=worker_id,
                    run_id=run_id,
                    ciclo_id=ciclo_id,
                    lineas=line_counts.get(path.name, 0),
                    posts_extraidos=stats.posts,
                    errores_json=stats.errores_json,
                    errores_registro=stats.errores_registro,
                    errores_extraccion=stats.errores_extraccion,
                    status="completed",
                )
                self.orch.analytics.mark_staging_processed(
                    path.name,
                    worker_id=worker_id,
                    run_id=run_id,
                    ciclo_id=ciclo_id,
                    lineas=line_counts.get(path.name, 0),
                )
                if self.orch.settings.archive_completed_staging:
                    self._archive_processed_file(path)
                total_posts += len(posts)
            except Exception as exc:
                logger.error("Error procesando staging %s: %s", path.name, exc, exc_info=True)
                self.orch.analytics.complete_staging_file(
                    path.name,
                    worker_id=worker_id,
                    run_id=run_id,
                    ciclo_id=ciclo_id,
                    lineas=0,
                    posts_extraidos=0,
                    status="failed",
                    detail=str(exc),
                )
                self.orch.analytics.record_pipeline_error(
                    run_id=run_id,
                    worker_id=worker_id,
                    ciclo_id=ciclo_id,
                    archivo=path.name,
                    linea=None,
                    etapa="process_file",
                    error_tipo=type(exc).__name__,
                    mensaje=str(exc),
                )

        logger.info(
            "Staging: %d archivos revisados, %d publicaciones extraídas", len(files), total_posts
        )
        return total_posts

    def process_comment_file(self, path: Path) -> tuple[int, int]:
        lineas = 0
        processed = 0
        worker_id = self.orch.worker_ctx.worker_id
        try:
            handle = path.open(encoding="utf-8")
        except OSError as exc:
            logger.warning("No se pudo abrir staging de comentarios %s: %s", path, exc)
            return 0, 0

        with handle:
            for line_no, line in enumerate(handle, start=1):
                raw = line.strip()
                if not raw:
                    continue
                lineas += 1
                try:
                    rec = json.loads(raw)
                except json.JSONDecodeError as exc:
                    self.orch.analytics.record_pipeline_error(
                        run_id="",
                        worker_id=worker_id,
                        ciclo_id=None,
                        archivo=path.name,
                        linea=line_no,
                        etapa="comments_json_decode",
                        error_tipo=type(exc).__name__,
                        mensaje=str(exc),
                        payload_preview=raw[:1000],
                    )
                    continue
                if rec.get("record_type") != "comments":
                    continue
                post_id = rec.get("post_id")
                comments = rec.get("comments")
                if not post_id or not isinstance(comments, list):
                    continue
                processed += self.orch.process_raw_comments(
                    post_id=post_id,
                    comments=comments,
                    page_name=rec.get("pagina_nombre"),
                )

        logger.info(
            "Staging de comentarios %s procesado: lineas=%d comentarios=%d",
            path.name,
            lineas,
            processed,
        )
        return lineas, processed

    def _archive_processed_file(self, path: Path) -> None:
        if not path.exists():
            return
        from datetime import datetime

        archive_dir = path.parent / "archive" / datetime.utcnow().strftime("%Y%m%d")
        archive_dir.mkdir(parents=True, exist_ok=True)
        target = archive_dir / path.name
        if target.exists():
            target = (
                archive_dir / f"{path.stem}-{datetime.utcnow().strftime('%H%M%S')}{path.suffix}"
            )
        try:
            path.replace(target)
            logger.info("Staging archivado: %s", target)
        except OSError as exc:
            logger.warning("No se pudo archivar staging %s: %s", path.name, exc)
