from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from sentinel.almacenamiento.base_datos import AnalyticsDB
from sentinel.configuracion.ajustes import Settings
from sentinel.trabajadores.estado_salud import health_dir

logger = logging.getLogger(__name__)


class AgentCoordinator:
    def __init__(self, settings: Settings, db: AnalyticsDB):
        self.settings = settings
        self.db = db

    def list_worker_health(self) -> list[dict[str, Any]]:
        directory = health_dir(self.settings)
        results: list[dict[str, Any]] = []
        for path in sorted(directory.glob("*.json")):
            try:
                results.append(json.loads(path.read_text(encoding="utf-8")))
            except json.JSONDecodeError:
                logger.warning("Health corrupto: %s", path)
        return results

    def build_revision_queue(self, limit: int = 30) -> list[dict[str, Any]]:
        hours = getattr(self.settings, "revision_interval_hours", 6)
        return self.db.list_posts_needing_revision(limit=limit, hours_since_review=hours)

    def summarize_cluster(self) -> dict[str, Any]:
        health = self.list_worker_health()
        running = sum(1 for h in health if h.get("status") == "running")
        failed = sum(1 for h in health if h.get("status") == "failed")
        completed = sum(1 for h in health if h.get("status") == "completed")
        staging_by_status = {
            row["estado"]: row["archivos"] for row in self.db.staging_status_summary()
        }
        pending_staging = int(staging_by_status.get("ready", 0))
        if not staging_by_status:
            pending_staging = len(
                self.db.list_unprocessed_staging_files(Path(self.settings.staging_dir))
            )
        return {
            "workers_total": len(health),
            "workers_running": running,
            "workers_failed": failed,
            "workers_completed": completed,
            "staging_pendiente": pending_staging,
            "staging_processing": int(staging_by_status.get("processing", 0)),
            "staging_failed": int(staging_by_status.get("failed", 0)),
            "cola_revision": len(self.build_revision_queue(limit=100)),
        }

    def build_ops_report(
        self,
        *,
        recent_cycles_limit: int = 10,
        recent_hours: int = 24,
        list_limit: int = 20,
    ) -> dict[str, Any]:
        staging_summary = self.db.staging_status_summary()
        errors_summary = self.db.pipeline_error_summary(limit=list_limit)
        recent_errors = self.db.list_pipeline_errors(limit=list_limit)
        distribution = self.db.publication_distribution(
            since_hours=recent_hours,
            limit=list_limit,
        )
        pages_without_posts = self.db.top_pages_without_recent_posts(
            since_hours=recent_hours,
            limit=list_limit,
        )
        quality_summary = self.db.data_quality_summary(limit=list_limit)
        quality_checks = self.db.list_data_quality_checks(limit=list_limit)
        duplicate_suspects = self.db.duplicate_content_suspects(limit=list_limit)
        semantic_duplicates = self.db.semantic_duplicate_suspects(limit=list_limit)
        alert_summary = self.db.alert_summary()
        pending_alerts = self.db.list_alert_candidates(status="pending", limit=list_limit)
        return {
            "cluster": self.summarize_cluster(),
            "workers": self.list_worker_health(),
            "ciclos_recientes": self.db.list_recent_cycles(limit=recent_cycles_limit),
            "staging": {
                "summary": staging_summary,
                "failed": self.db.list_staging_files(status="failed", limit=list_limit),
                "processing": self.db.list_staging_files(status="processing", limit=list_limit),
            },
            "errores": {
                "summary": errors_summary,
                "recientes": recent_errors,
            },
            "datos": {
                "ventana_horas": recent_hours,
                "distribucion": distribution,
                "paginas_sin_posts_recientes": pages_without_posts,
                "calidad": {
                    "summary": quality_summary,
                    "checks_recientes": quality_checks,
                    "duplicados_contenido_sospechosos": duplicate_suspects,
                    "duplicados_semanticos_sospechosos": semantic_duplicates,
                },
                "semantica": {
                    "ubicaciones": self.db.location_distribution(limit=list_limit),
                    "entidades": self.db.top_entities(limit=list_limit),
                    "hashtags": self.db.top_hashtags(limit=list_limit),
                },
                "valor_analitico": {
                    "top_posts": self.db.top_analytic_posts(limit=list_limit),
                    "tendencias": self.db.trend_summary(limit=list_limit),
                    "fuentes": self.db.page_analytics_summary(limit=list_limit),
                    "engagement_en_crecimiento": self.db.engagement_growth_posts(limit=list_limit),
                },
            },
            "alertas": {
                "summary": alert_summary,
                "pendientes": pending_alerts,
            },
            "cola_revision": self.build_revision_queue(limit=list_limit),
        }
