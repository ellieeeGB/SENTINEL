from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from sentinel.configuracion.taxonomia import normalize_category
from sentinel.validacion.esquemas import ProcessedPost


class AnaliticaMixin:
    def top_entities(self, *, limit: int = 30) -> list[dict[str, Any]]:
        return self.query(
            """
            SELECT
                label,
                MIN(text) AS text,
                COUNT(*) AS publicaciones,
                MAX(creado_en) AS ultimo_registro
            FROM post_entities
            GROUP BY label, LOWER(text)
            ORDER BY publicaciones DESC, ultimo_registro DESC
            LIMIT ?
            """,
            (limit,),
        )

    def top_hashtags(self, *, limit: int = 30) -> list[dict[str, Any]]:
        return self.query(
            """
            SELECT
                tag_normalized,
                semantic_bucket,
                COUNT(*) AS publicaciones,
                COALESCE(AVG(confidence), 0) AS confianza_promedio,
                MAX(creado_en) AS ultimo_registro
            FROM post_hashtags
            GROUP BY tag_normalized, semantic_bucket
            ORDER BY publicaciones DESC, ultimo_registro DESC
            LIMIT ?
            """,
            (limit,),
        )

    def location_distribution(self, *, limit: int = 30) -> list[dict[str, Any]]:
        return self.query(
            """
            SELECT
                MIN(ubicacion) AS ubicacion,
                COUNT(*) AS publicaciones,
                COALESCE(AVG(ubicacion_confianza), 0) AS confianza_promedio,
                MAX(severidad) AS severidad_max,
                MAX(fecha_registro) AS ultimo_registro
            FROM publicaciones
            WHERE ubicacion IS NOT NULL AND ubicacion != ''
            GROUP BY LOWER(ubicacion)
            ORDER BY publicaciones DESC, severidad_max DESC, ultimo_registro DESC
            LIMIT ?
            """,
            (limit,),
        )

    def alert_summary(self) -> list[dict[str, Any]]:
        return []

    def list_alert_candidates(
        self,
        *,
        status: str = "pending",
        limit: int = 30,
    ) -> list[dict[str, Any]]:
        return []

    def refresh_analytic_rollups(self, *, days: int = 30) -> dict[str, int]:
        return {"vistas": 0}

    def _trend_baseline(
        self,
        cur: Any,
        dimension: str,
        key: str,
        current_date: str,
        lookback_days: int = 7,
    ) -> float:
        cur.execute(
            """
            SELECT AVG(publicaciones) AS baseline
            FROM (
                SELECT date(fecha_registro) AS fecha, COUNT(*) AS publicaciones
                FROM publicaciones
                WHERE date(fecha_registro) < date(?)
                  AND date(fecha_registro) >= date(?, ?)
                  AND (
                    (? = 'categoria' AND COALESCE(categoria, 'sin_dato') = ?)
                    OR (? = 'municipio' AND COALESCE(municipio, 'sin_dato') = ?)
                    OR (? = 'ubicacion' AND COALESCE(ubicacion, 'sin_dato') = ?)
                  )
                GROUP BY date(fecha_registro)
            )
            """,
            (
                current_date,
                current_date,
                f"-{lookback_days} days",
                dimension,
                key,
                dimension,
                key,
                dimension,
                key,
            ),
        )
        row = cur.fetchone()
        if dimension == "hashtag":
            cur.execute(
                """
                SELECT AVG(publicaciones) AS baseline
                FROM (
                    SELECT date(p.fecha_registro) AS fecha, COUNT(DISTINCT p.id) AS publicaciones
                    FROM publicaciones p
                    JOIN post_hashtags h ON h.publicacion_id = p.id
                    WHERE date(p.fecha_registro) < date(?)
                      AND date(p.fecha_registro) >= date(?, ?)
                      AND h.tag_normalized = ?
                    GROUP BY date(p.fecha_registro)
                )
                """,
                (current_date, current_date, f"-{lookback_days} days", key),
            )
            row = cur.fetchone()
        return float(row["baseline"] or 0) if row else 0.0

    def top_analytic_posts(self, *, limit: int = 30) -> list[dict[str, Any]]:
        return self.query(
            """
            SELECT
                id, pagina_id, categoria, severidad, ubicacion, municipio,
                calidad_score, valor_analitico_score, engagement_total,
                fecha_registro, enlace, SUBSTR(contenido, 1, 180) AS contenido_preview
            FROM publicaciones
            ORDER BY COALESCE(valor_analitico_score, 0) DESC,
                     severidad DESC,
                     engagement_total DESC
            LIMIT ?
            """,
            (limit,),
        )

    def trend_summary(self, *, limit: int = 30) -> list[dict[str, Any]]:
        return self.query(
            """
            SELECT
                CAST(fecha_registro AS date) AS fecha,
                categoria,
                COUNT(*) AS publicaciones,
                COALESCE(MAX(severidad), 0) AS severidad_maxima,
                ROUND(COALESCE(AVG(severidad), 0), 2) AS severidad_promedio,
                COALESCE(SUM(engagement_total), 0) AS interacciones,
                ROUND(COALESCE(AVG(valor_analitico_score), 0), 2) AS valor_promedio
            FROM publicaciones
            GROUP BY CAST(fecha_registro AS date), categoria
            ORDER BY fecha DESC, publicaciones DESC, interacciones DESC
            LIMIT ?
            """,
            (limit,),
        )

    def page_analytics_summary(self, *, limit: int = 30) -> list[dict[str, Any]]:
        return self.query(
            """
            SELECT
                pag.id AS pagina_id,
                pag.nombre AS pagina,
                pag.categoria AS tipo_pagina,
                pag.activa,
                COUNT(pub.id) AS publicaciones,
                SUM(
                    CASE
                        WHEN CAST(pub.fecha_registro AS date) >= CURRENT_DATE - INTERVAL '6 days'
                        THEN 1 ELSE 0
                    END
                ) AS publicaciones_7_dias,
                COALESCE(MAX(pub.severidad), 0) AS severidad_maxima,
                ROUND(COALESCE(AVG(pub.severidad), 0), 2) AS severidad_promedio,
                COALESCE(SUM(pub.engagement_total), 0) AS interacciones,
                ROUND(COALESCE(AVG(pub.calidad_score), 0), 2) AS calidad_promedio,
                ROUND(COALESCE(AVG(pub.valor_analitico_score), 0), 2) AS valor_promedio,
                SUM(CASE WHEN pub.severidad >= 3 THEN 1 ELSE 0 END) AS publicaciones_relevantes,
                SUM(
                    CASE
                        WHEN pub.severidad >= 3 AND (pub.ubicacion IS NULL OR pub.ubicacion = '')
                        THEN 1 ELSE 0
                    END
                ) AS relevantes_sin_ubicacion,
                MAX(pub.fecha_registro) AS ultima_publicacion
            FROM paginas pag
            LEFT JOIN publicaciones pub ON pub.pagina_id = pag.id
            GROUP BY pag.id, pag.nombre, pag.categoria, pag.activa
            ORDER BY valor_promedio DESC, publicaciones_7_dias DESC
            LIMIT ?
            """,
            (limit,),
        )

    def engagement_growth_posts(self, *, limit: int = 30) -> list[dict[str, Any]]:
        return self.query(
            """
            SELECT
                s.publicacion_id,
                p.categoria,
                p.severidad,
                p.ubicacion,
                MIN(s.engagement_total) AS engagement_inicial,
                MAX(s.engagement_total) AS engagement_actual,
                MAX(s.engagement_total) - MIN(s.engagement_total) AS engagement_delta,
                MIN(s.capturado_en) AS primer_snapshot,
                MAX(s.capturado_en) AS ultimo_snapshot,
                p.enlace,
                SUBSTR(p.contenido, 1, 180) AS contenido_preview
            FROM engagement_snapshots s
            JOIN publicaciones p ON p.id = s.publicacion_id
            GROUP BY s.publicacion_id, p.categoria, p.severidad, p.ubicacion, p.enlace, p.contenido
            HAVING COUNT(*) >= 2 AND MAX(s.engagement_total) - MIN(s.engagement_total) > 0
            ORDER BY MAX(s.engagement_total) - MIN(s.engagement_total) DESC, p.severidad DESC
            LIMIT ?
            """,
            (limit,),
        )

    def _upsert_alert_candidates(
        self,
        post: ProcessedPost,
        *,
        ciclo_id: int | None = None,
    ) -> None:
        return None

    def _refresh_daily_metrics(self, metric_date: date, category: str) -> None:
        d = metric_date.isoformat()
        cat = normalize_category(category).value
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO metricas_diarias (
                    fecha, categoria, total_publicaciones, total_me_gusta, total_reacciones,
                    total_comentarios, total_compartidos, severidad_promedio, severidad_maxima,
                    total_comentarios_analizados, comentarios_positivos,
                    comentarios_negativos, comentarios_neutros
                )
                SELECT ?, categoria,
                    COUNT(*), COALESCE(SUM(me_gusta),0), COALESCE(SUM(reacciones),0),
                    COALESCE(SUM(comentarios),0), COALESCE(SUM(compartidos),0),
                    COALESCE(AVG(severidad),0), COALESCE(MAX(severidad),0),
                    COALESCE(SUM(total_comentarios_analizados),0),
                    COALESCE(SUM(comentarios_positivos),0),
                    COALESCE(SUM(comentarios_negativos),0),
                    COALESCE(SUM(comentarios_neutros),0)
                FROM publicaciones WHERE date(fecha_registro) = ? AND categoria = ?
                GROUP BY categoria
                ON CONFLICT(fecha, categoria) DO UPDATE SET
                    total_publicaciones=excluded.total_publicaciones,
                    total_me_gusta=excluded.total_me_gusta,
                    total_reacciones=excluded.total_reacciones,
                    total_comentarios=excluded.total_comentarios,
                    total_compartidos=excluded.total_compartidos,
                    severidad_promedio=excluded.severidad_promedio,
                    severidad_maxima=excluded.severidad_maxima,
                    total_comentarios_analizados=excluded.total_comentarios_analizados,
                    comentarios_positivos=excluded.comentarios_positivos,
                    comentarios_negativos=excluded.comentarios_negativos,
                    comentarios_neutros=excluded.comentarios_neutros
                """,
                (d, d, cat),
            )

    def list_metricas_diarias(self, since: str) -> list[dict[str, Any]]:
        return self.query(
            "SELECT * FROM metricas_diarias WHERE fecha >= ? ORDER BY fecha, categoria",
            (since,),
        )

    def publication_distribution(
        self,
        *,
        since_hours: int = 24,
        limit: int = 30,
    ) -> list[dict[str, Any]]:
        threshold = (datetime.utcnow() - timedelta(hours=since_hours)).isoformat()
        return self.query(
            """
            SELECT
                categoria,
                severidad,
                estado_validacion,
                COUNT(*) AS publicaciones,
                COALESCE(SUM(engagement_total), 0) AS engagement_total,
                COALESCE(AVG(confianza_clasificacion), 0) AS confianza_promedio,
                MAX(fecha_registro) AS ultimo_registro
            FROM publicaciones
            WHERE fecha_registro >= ?
            GROUP BY categoria, severidad, estado_validacion
            ORDER BY publicaciones DESC, severidad DESC, engagement_total DESC
            LIMIT ?
            """,
            (threshold, limit),
        )

    def top_pages_without_recent_posts(
        self,
        *,
        since_hours: int = 24,
        limit: int = 30,
    ) -> list[dict[str, Any]]:
        threshold = (datetime.utcnow() - timedelta(hours=since_hours)).isoformat()
        return self.query(
            """
            SELECT
                p.id,
                p.nombre,
                p.url_facebook,
                MAX(pub.fecha_registro) AS ultimo_registro,
                COUNT(pub.id) AS publicaciones_totales
            FROM paginas p
            LEFT JOIN publicaciones pub ON pub.pagina_id = p.id
            WHERE p.activa = 1
            GROUP BY p.id, p.nombre, p.url_facebook
            HAVING MAX(pub.fecha_registro) IS NULL OR MAX(pub.fecha_registro) < ?
            ORDER BY MAX(pub.fecha_registro) IS NULL DESC, MAX(pub.fecha_registro) ASC
            LIMIT ?
            """,
            (threshold, limit),
        )
