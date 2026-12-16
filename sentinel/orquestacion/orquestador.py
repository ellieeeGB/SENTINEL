import asyncio
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from sentinel.almacenamiento.base_datos import get_analytics_db
from sentinel.almacenamiento.identificadores import content_fingerprint, new_run_id
from sentinel.almacenamiento.lago_datos import DataLakeStore
from sentinel.configuracion.ajustes import Settings, get_settings
from sentinel.extraccion.modelos import RawPost
from sentinel.limpieza.duplicados import DedupRegistry
from sentinel.limpieza.normalizador import TextNormalizer
from sentinel.orquestacion.metricas import PipelineMetrics
from sentinel.orquestacion.procesador_staging import StagingProcessor
from sentinel.orquestacion.reporte_estado import AgentCoordinator
from sentinel.trabajadores.contexto import WorkerContext
from sentinel.trabajadores.estado_salud import write_worker_health
from sentinel.trabajadores.modos import WorkerMode
from sentinel.validacion.esquemas import ProcessedPost
from sentinel.validacion.reglas_validacion import ValidationGate

if TYPE_CHECKING:
    from sentinel.analisis.analisis_publicacion import NLPPipeline

logger = logging.getLogger("sentinel")


class SentinelOrchestrator:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.worker_ctx = WorkerContext.from_settings(self.settings)
        self.metrics = PipelineMetrics()
        self.normalizer = TextNormalizer()
        self.dedup = DedupRegistry()
        self.gate = ValidationGate(self.settings)
        self.lake = DataLakeStore(self.settings)
        self.analytics = get_analytics_db(self.settings)
        self.staging = StagingProcessor(self)
        self.agent = AgentCoordinator(self.settings, self.analytics)
        self._ciclo_id: int | None = None
        self._nlp: NLPPipeline | None = None

    @property
    def nlp(self) -> "NLPPipeline":
        if self._nlp is None:
            from sentinel.analisis.analisis_publicacion import NLPPipeline

            self._nlp = NLPPipeline(self.settings)
        return self._nlp

    async def run_cycle(self) -> PipelineMetrics:
        mode = self.worker_ctx.mode
        if mode == WorkerMode.PROCESSOR:
            return await self._run_processor_cycle()
        if mode == WorkerMode.SCRAPER:
            return await self._run_scraper_cycle()
        return await self._run_full_cycle()

    async def _run_full_cycle(self) -> PipelineMetrics:
        run_id, ciclo_id = self._begin_cycle()
        paginas = self._load_assigned_paginas()
        if not paginas:
            self._end_cycle(ciclo_id, "failed", "sin_paginas_activas")
            return self.metrics

        self.dedup = DedupRegistry()
        self.dedup.seed(self.analytics.load_dedup_keys(self.settings.dedup_lookback_days))

        try:
            from sentinel.captura.navegador import BrowserSession

            async with BrowserSession(self._settings_for_cycle()) as session:
                await self._scrape_paginas(session, paginas, run_id, ciclo_id)
                if self.settings.comment_scrape_enabled:
                    await self._scrape_comments_batch(session, ciclo_id)

            await self._finalize_cycle(ciclo_id, run_id)
        except Exception as exc:
            logger.error("Ciclo full falló: %s", exc, exc_info=True)
            self._end_cycle(ciclo_id, "failed", str(exc))
            raise
        finally:
            self.lake.flush_run(run_id)

        return self.metrics

    def _settings_for_cycle(self) -> Settings:
        from sentinel.captura.rotacion_sesiones import resolve_active_session

        active_path = resolve_active_session(self.settings)
        if str(active_path) == self.settings.fb_state_path:
            return self.settings
        return self.settings.model_copy(update={"fb_state_path": str(active_path)})

    async def _run_scraper_cycle(self) -> PipelineMetrics:
        run_id, ciclo_id = self._begin_cycle()
        paginas = self._load_assigned_paginas()
        if not paginas:
            self._end_cycle(ciclo_id, "failed", "sin_paginas_activas")
            return self.metrics

        try:
            from sentinel.captura.navegador import BrowserSession

            async with BrowserSession(self._settings_for_cycle()) as session:
                await self._scrape_paginas(session, paginas, run_id, ciclo_id, scraper_only=True)
                if self.settings.comment_scrape_enabled:
                    await self._scrape_comments_to_staging(session, ciclo_id, run_id)

            self._end_cycle(ciclo_id, "completed", self.metrics.summary())
            write_worker_health(
                self.settings,
                self.worker_ctx,
                status="completed",
                run_id=run_id,
                ciclo_id=ciclo_id,
                metrics=self.metrics.summary(),
            )
        except Exception as exc:
            self._end_cycle(ciclo_id, "failed", str(exc))
            raise
        finally:
            self.lake.flush_run(run_id)

        logger.info(
            "Ciclo SCRAPER %s — staging listo para procesador. %s",
            run_id,
            self.metrics.summary(),
        )
        return self.metrics

    async def _run_processor_cycle(self) -> PipelineMetrics:
        run_id, ciclo_id = self._begin_cycle()
        paginas = self._load_assigned_paginas()
        if not paginas and self.worker_ctx.assignment.pagina_ids:
            self._end_cycle(ciclo_id, "failed", "sin_paginas_para_asignacion")
            return self.metrics

        self.dedup = DedupRegistry()
        self.dedup.seed(self.analytics.load_dedup_keys(self.settings.dedup_lookback_days))

        try:
            count = await self.staging.process_pending_files(run_id=run_id, ciclo_id=ciclo_id)
            self.metrics.posts_unique = count
            await self._finalize_cycle(ciclo_id, run_id, skip_browser=True)
        except Exception as exc:
            self._end_cycle(ciclo_id, "failed", str(exc))
            raise

        return self.metrics

    def _recover_orphaned_staging(self) -> None:
        staging_dir = Path(self.settings.staging_dir)
        if not staging_dir.is_dir():
            return
        for tmp_path in staging_dir.glob("*.tmp.jsonl"):
            ready_path = tmp_path.with_name(tmp_path.name.replace(".tmp.jsonl", ".ready.jsonl"))
            try:
                if ready_path.exists() or tmp_path.stat().st_size == 0:
                    tmp_path.unlink(missing_ok=True)
                    continue
                tmp_path.replace(ready_path)
                logger.warning(
                    "Staging huérfano recuperado (ciclo previo interrumpido): %s -> %s",
                    tmp_path.name,
                    ready_path.name,
                )
            except OSError as exc:
                logger.warning("No se pudo recuperar staging huérfano %s: %s", tmp_path.name, exc)

    def _begin_cycle(self) -> tuple[str, int]:
        self.metrics = PipelineMetrics()
        self._recover_orphaned_staging()
        closed = self.analytics.close_stale_running_cycles(
            worker_id=self.worker_ctx.worker_id,
            older_than_minutes=self.settings.stale_cycle_after_minutes,
        )
        if closed:
            logger.warning("Ciclos stale cerrados para %s: %d", self.worker_ctx.worker_id, closed)
        run_id = new_run_id()
        ciclo_id = self.analytics.start_ciclo(
            run_id=run_id,
            worker_id=self.worker_ctx.worker_id,
            modo=self.worker_ctx.mode.value,
            paginas_asignadas=self.worker_ctx.pagina_ids_label(),
        )
        self._ciclo_id = ciclo_id
        write_worker_health(
            self.settings,
            self.worker_ctx,
            status="running",
            run_id=run_id,
            ciclo_id=ciclo_id,
            detail=f"modo={self.worker_ctx.mode.value}",
        )
        logger.info(
            "=== Ciclo %s | worker=%s | modo=%s | páginas=%s ===",
            run_id,
            self.worker_ctx.worker_id,
            self.worker_ctx.mode.value,
            self.worker_ctx.pagina_ids_label(),
        )
        return run_id, ciclo_id

    def _end_cycle(self, ciclo_id: int, estado: str, detalle: str) -> None:
        self.analytics.finish_ciclo(
            ciclo_id,
            estado=estado,
            metricas=self.metrics.to_dict(),
            detalle=detalle,
        )
        write_worker_health(
            self.settings,
            self.worker_ctx,
            status=estado,
            ciclo_id=ciclo_id,
            detail=detalle,
            metrics=self.metrics.to_dict(),
        )

    async def _finalize_cycle(
        self, ciclo_id: int, run_id: str, *, skip_browser: bool = False
    ) -> None:
        try:
            rollups = self.analytics.refresh_analytic_rollups(days=30)
            logger.info("Rollups analíticos actualizados: %s", rollups)
        except Exception as exc:
            logger.warning("No se pudieron actualizar rollups analíticos: %s", exc)
        self._end_cycle(ciclo_id, "completed", self.metrics.summary())
        logger.info("Ciclo completo — %s", self.metrics.summary())

    def _load_assigned_paginas(self) -> list[dict]:
        paginas = self.analytics.list_paginas_activas()
        paginas = self.worker_ctx.assignment.filter_rows(paginas)
        if not paginas:
            logger.error(
                "Sin páginas para worker %s (asignación: %s). "
                "Ejecuta importar-paginas-excel o revisa PAGINA_IDS / trabajadores.json",
                self.worker_ctx.worker_id,
                self.worker_ctx.pagina_ids_label(),
            )
        return paginas

    async def _scrape_paginas(
        self,
        session,
        paginas: list[dict],
        run_id: str,
        ciclo_id: int,
        *,
        scraper_only: bool = False,
    ) -> None:
        from sentinel.captura.interceptor_graphql import GraphQLInterceptor
        from sentinel.captura.recorrido_perfil import ProfileRunner

        runner = ProfileRunner(session, self.settings, self.metrics)
        worker_id = self.worker_ctx.worker_id

        for pagina in paginas:
            try:
                raw_posts = await runner.run_profile(
                    pagina_id=pagina["id"],
                    nombre=pagina["nombre"],
                    url_facebook=pagina["url_facebook"],
                    run_id=run_id,
                )
                if scraper_only:
                    await self._touch_existing_posts(raw_posts, pagina, ciclo_id, worker_id)
                else:
                    await self._process_posts(
                        raw_posts,
                        pagina_id=pagina["id"],
                        pagina_nombre=pagina["nombre"],
                        ciclo_id=ciclo_id,
                        run_id=run_id,
                    )
            except Exception as exc:
                logger.error("Error en '%s': %s", pagina["nombre"], exc, exc_info=True)
                if "sesión" in str(exc).lower() or "session" in str(exc).lower():
                    logger.warning(
                        "Sesión inválida/checkpoint detectado; backoff %.1fs",
                        self.settings.session_invalid_backoff_sec,
                    )
                    from sentinel.captura.rotacion_sesiones import mark_current_blocked

                    mark_current_blocked(self.settings, self.settings.fb_session_block_cooldown_sec)
                    await asyncio.sleep(self.settings.session_invalid_backoff_sec)
                    break

            await asyncio.sleep(self.settings.min_delay_between_profiles_sec)

        ready_path = GraphQLInterceptor.finalize_run(Path(self.settings.staging_dir), run_id)
        if ready_path:
            self.analytics.register_staging_file(
                ready_path.name,
                status="ready",
                worker_id=worker_id,
                run_id=run_id,
                ciclo_id=ciclo_id,
                bytes_size=ready_path.stat().st_size,
            )
            logger.info("Staging publicado: %s", ready_path.name)

    async def _touch_existing_posts(
        self,
        raw_posts: list[RawPost],
        pagina: dict,
        ciclo_id: int,
        worker_id: str,
    ) -> None:
        for raw in raw_posts:
            self.metrics.posts_unique += 1
            enriched = self.normalizer.enrich_raw(raw)
            existing_id = self.analytics.get_post_id_by_platform(
                enriched.platform_post_id, enriched.permalink
            )
            if not existing_id:
                continue
            self.analytics.update_engagement(
                existing_id,
                likes=enriched.metrics.likes,
                comments=enriched.metrics.comments,
                shares=enriched.metrics.shares,
                reactions=enriched.metrics.reactions,
                reaction_breakdown=enriched.metrics.reaction_breakdown,
                author=enriched.author_name or pagina["nombre"],
                worker_id=worker_id,
                ciclo_id=ciclo_id,
            )
            self.analytics.update_activity(existing_id, "activo")
            self.metrics.posts_deduplicated += 1

    async def run_forever(self) -> None:
        while True:
            try:
                await self.run_cycle()
            except Exception as exc:
                logger.error("Error en ciclo: %s", exc, exc_info=True)
            await asyncio.sleep(self.settings.min_delay_between_cycles_sec)

    async def _scrape_comments_batch(self, session, ciclo_id: int) -> None:
        rows = self.analytics.list_posts_for_comment_scrape(
            self.settings.comment_max_posts_per_cycle,
            min_severity=self.settings.comment_min_post_severity,
            min_comments=self.settings.comment_min_reported_count,
        )
        if not rows:
            return

        from sentinel.captura.lector_comentarios import CommentScraper

        scraper = CommentScraper(self.settings, self.metrics)
        page = await session.new_page()
        try:
            for row in rows:
                stub = self._comment_stub_from_row(row)

                if not scraper.should_scrape(stub):
                    continue

                raw_comments = await scraper.scrape_post(page, stub)
                if not raw_comments:
                    await asyncio.sleep(self.settings.comment_delay_sec / 2)
                    continue

                self.process_raw_comments(
                    post_id=stub.post_id,
                    comments=raw_comments,
                    page_name=row.get("pagina_nombre"),
                )

                await asyncio.sleep(self.settings.comment_delay_sec)
        finally:
            await page.close()

    async def _scrape_comments_to_staging(
        self,
        session,
        ciclo_id: int,
        run_id: str,
    ) -> None:
        rows = self.analytics.list_posts_for_comment_scrape(
            self.settings.comment_max_posts_per_cycle,
            min_severity=self.settings.comment_min_post_severity,
            min_comments=self.settings.comment_min_reported_count,
        )
        if not rows:
            return

        from sentinel.captura.lector_comentarios import CommentScraper

        scraper = CommentScraper(self.settings, self.metrics)
        staging_dir = Path(self.settings.staging_dir)
        staging_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = staging_dir / f"{run_id}.comments.tmp.jsonl"
        ready_path = staging_dir / f"{run_id}.comments.ready.jsonl"
        page = await session.new_page()
        records_written = 0
        try:
            with tmp_path.open("w", encoding="utf-8") as handle:
                for row in rows:
                    stub = self._comment_stub_from_row(row)
                    if not scraper.should_scrape(stub):
                        continue
                    raw_comments = await scraper.scrape_post(page, stub)
                    if not raw_comments:
                        await asyncio.sleep(self.settings.comment_delay_sec / 2)
                        continue
                    handle.write(
                        json.dumps(
                            {
                                "record_type": "comments",
                                "run_id": run_id,
                                "ciclo_id": ciclo_id,
                                "captured_at": datetime.utcnow().isoformat(),
                                "post_id": stub.post_id,
                                "permalink": stub.permalink,
                                "pagina_nombre": row.get("pagina_nombre"),
                                "comments": raw_comments,
                            },
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
                    records_written += 1
                    await asyncio.sleep(self.settings.comment_delay_sec)
        finally:
            await page.close()

        if records_written:
            tmp_path.replace(ready_path)
            self.analytics.register_staging_file(
                ready_path.name,
                status="ready",
                worker_id=self.worker_ctx.worker_id,
                run_id=run_id,
                ciclo_id=ciclo_id,
                bytes_size=ready_path.stat().st_size,
                detail="comments_raw",
            )
            logger.info(
                "Staging de comentarios publicado: %s (%d posts)",
                ready_path.name,
                records_written,
            )
        elif tmp_path.exists():
            tmp_path.unlink()

    def _comment_stub_from_row(self, row: dict) -> ProcessedPost:
        from sentinel.configuracion.taxonomia import PostCategory
        from sentinel.validacion.esquemas import (
            ClassificationResult,
            SentimentResult,
            SeverityResult,
        )

        post_id = row["id"]
        return ProcessedPost(
            post_id=post_id,
            permalink=row.get("enlace"),
            content=self.analytics.get_post_content(post_id) or ".",
            classification=ClassificationResult(
                category=PostCategory.SIN_CLASIFICAR,
                label_es="Sin clasificar",
                confidence=1.0,
            ),
            sentiment=SentimentResult(label="neutral"),
            severity=SeverityResult(level=int(row.get("severidad") or 0)),
            metrics_comments=int(row.get("comentarios") or 0),
        )

    def process_raw_comments(
        self,
        *,
        post_id: str,
        comments: list[dict],
        page_name: str | None = None,
    ) -> int:
        if not comments:
            return 0

        from sentinel.almacenamiento.identificadores import make_comment_id
        from sentinel.analisis.actividad import infer_activity
        from sentinel.analisis.resumen_comentarios import build_comment_summary
        from sentinel.analisis.ubicacion import infer_probable_location
        from sentinel.validacion.esquemas import CommentRecord

        records: list[CommentRecord] = []
        for item in comments:
            content = self.normalizer.clean(item.get("content") or "")
            if not content:
                continue
            label, _score, _model = self.nlp.sentiment.analyze(
                content,
                category_is_incident=True,
            )
            records.append(
                CommentRecord(
                    comment_id=item.get("comment_id")
                    or make_comment_id(post_id, content, item.get("author_display")),
                    post_id=item.get("post_id") or post_id,
                    author_display=item.get("author_display"),
                    content=content,
                    sentiment=label,
                )
            )

        if not records:
            return 0

        self.analytics.save_comments(records)
        summary = build_comment_summary(post_id, records)
        contenido = self.analytics.get_post_content(post_id) or ""
        actividad = infer_activity(contenido, records)
        self.analytics.update_post_comment_summary(summary, actividad=actividad)
        self.analytics.update_activity(post_id, actividad)
        location_candidate = infer_probable_location(
            contenido,
            comments=[c.content for c in records],
            page_name=page_name,
        )
        if self.analytics.update_post_location_if_better(
            post_id,
            location_candidate,
            content=contenido,
        ):
            logger.info(
                "Ubicación actualizada por comentarios/página: post=%s ubicacion=%s metodo=%s",
                post_id[:12],
                location_candidate.value if location_candidate else None,
                location_candidate.method if location_candidate else None,
            )
        self.metrics.posts_comment_scraped += 1
        return len(records)

    async def _process_posts(
        self,
        raw_posts: list[RawPost],
        *,
        pagina_id: int,
        pagina_nombre: str,
        ciclo_id: int | None = None,
        run_id: str | None = None,
    ) -> None:
        from sentinel.analisis.actividad import infer_activity

        worker_id = self.worker_ctx.worker_id

        for raw in raw_posts:
            self.metrics.posts_unique += 1
            enriched = self.normalizer.enrich_raw(raw)

            existing_id = self.analytics.get_post_id_by_platform(
                enriched.platform_post_id, enriched.permalink
            )
            if existing_id:
                self.analytics.update_engagement(
                    existing_id,
                    likes=enriched.metrics.likes,
                    comments=enriched.metrics.comments,
                    shares=enriched.metrics.shares,
                    reactions=enriched.metrics.reactions,
                    reaction_breakdown=enriched.metrics.reaction_breakdown,
                    author=enriched.author_name or pagina_nombre,
                    worker_id=worker_id,
                    ciclo_id=ciclo_id,
                )
                self.metrics.posts_deduplicated += 1
                continue

            if len(enriched.text) < self.settings.nlp_min_content_length:
                continue

            language = self.normalizer.detect_language(enriched.text)
            if language not in {"es", "unknown"}:
                continue

            dedup_key = (
                enriched.platform_post_id
                or enriched.permalink
                or content_fingerprint(enriched.text)
            )
            dedup_keys = [
                enriched.platform_post_id,
                enriched.permalink,
                content_fingerprint(enriched.text),
            ]
            if self.dedup.seen_any(dedup_keys):
                self.metrics.posts_deduplicated += 1
                logger.debug(
                    "Post duplicado omitido pagina_id=%s key=%s",
                    pagina_id,
                    dedup_key,
                )
                continue

            processed = self.nlp.process(
                raw=enriched,
                content=enriched.text,
                language=language if language != "unknown" else "es",
                pagina_id=pagina_id,
                author_fallback=pagina_nombre,
            )
            processed.actividad = infer_activity(processed.content, [])

            validation = self.gate.validate(processed)
            processed.status = validation.status
            processed.estado_validacion = validation.status.value
            processed.quality_signals = validation.errors

            if not validation.passed:
                self.metrics.posts_flagged_validation += 1
                logger.debug(
                    "Post guardado con estado_validacion=%s motivos=%s",
                    validation.status.value,
                    validation.errors,
                )

            self.lake.append_post(processed)
            self.analytics.upsert_post(processed, worker_id=worker_id, ciclo_id=ciclo_id)
            self.metrics.posts_saved += 1
