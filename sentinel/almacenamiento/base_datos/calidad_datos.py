from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from sentinel.almacenamiento.reacciones import engagement_total
from sentinel.analisis.ubicacion import extract_structured_location
from sentinel.configuracion.taxonomia import NOISE_CATEGORIES, PostCategory
from sentinel.validacion.esquemas import ProcessedPost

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


class CalidadDatosMixin:
    def _compute_quality_score(self, post: ProcessedPost) -> float:
        return self._quality_score_from_signals(
            getattr(post, "quality_signals", []) or [],
            has_published_at=bool(post.published_at),
            has_permalink=bool(post.permalink),
            has_platform_id=bool(post.platform_post_id),
            has_page=bool(post.pagina_id),
            content_identity=post.post_id.startswith("content_"),
            has_location=bool(post.ubicacion),
            location_confidence=post.ubicacion_confianza,
            severity=post.severity.level,
        )

    def _quality_score_from_signals(
        self,
        signals_input,
        *,
        has_published_at: bool,
        has_permalink: bool,
        has_platform_id: bool,
        has_page: bool,
        content_identity: bool,
        has_location: bool,
        location_confidence: float | None,
        severity: int = 0,
    ) -> float:
        score = 100.0
        signals = set(signals_input)
        penalties = {
            "missing_post_identity": 30,
            "missing_pagina_id": 35,
            "content_too_short": 25,
            "low_classification_confidence": 15,
            "sin_clasificar": 20,
            "high_severity_low_confidence": 20,
            "noise_category": 10,
        }
        for signal, penalty in penalties.items():
            if signal in signals:
                score -= penalty
        if not has_published_at:
            score -= 10
        if not has_permalink:
            score -= 12
        if not has_platform_id:
            score -= 8
        if not has_page:
            score -= 20
        if content_identity:
            score -= 12
        if severity >= 3 and not has_location:
            score -= 12
        if has_location and location_confidence:
            score += min(5.0, location_confidence * 5.0)
        return round(max(0.0, min(100.0, score)), 2)

    def _compute_analytic_value_score(
        self,
        post: ProcessedPost,
        quality_score: float,
        engagement: int,
    ) -> float:
        return self._analytic_score_from_parts(
            severity=post.severity.level,
            confidence=post.classification.confidence,
            quality_score=quality_score,
            engagement=engagement,
            has_location=bool(post.ubicacion),
            category=post.classification.category.value,
        )

    def _analytic_score_from_parts(
        self,
        *,
        severity: int,
        confidence: float,
        quality_score: float,
        engagement: int,
        has_location: bool,
        category: str,
    ) -> float:
        severity_component = severity * 15.0
        confidence_component = max(0.0, min(1.0, confidence)) * 15.0
        quality_component = quality_score * 0.15
        location_component = 8.0 if has_location else 0.0
        engagement_component = min(18.0, engagement / 10.0)
        category_component = 0.0
        noise_values = {c.value for c in NOISE_CATEGORIES}
        if category not in noise_values:
            category_component += 8.0
        if category in {
            PostCategory.BALACERA.value,
            PostCategory.HOMICIDIO.value,
            PostCategory.FEMINICIDIO.value,
            PostCategory.DESAPARECIDO.value,
            PostCategory.INCENDIO.value,
            PostCategory.ACCIDENTE.value,
            PostCategory.BLOQUEO.value,
            PostCategory.EMERGENCIA.value,
        }:
            category_component += 8.0
        score = (
            severity_component
            + confidence_component
            + quality_component
            + location_component
            + engagement_component
            + category_component
        )
        return round(max(0.0, min(100.0, score)), 2)

    def refresh_data_quality_checks(
        self,
        post: ProcessedPost,
        *,
        worker_id: str | None = None,
        ciclo_id: int | None = None,
    ) -> None:
        now = datetime.utcnow().isoformat()
        signals: dict[str, tuple[str, str, str]] = {}

        for signal in getattr(post, "quality_signals", []) or []:
            signals[signal] = (
                self._quality_severity(signal),
                "validation",
                "",
            )

        if not post.published_at:
            signals.setdefault(
                "missing_published_at",
                ("warning", "quality", "Facebook no entregó fecha de publicación"),
            )
        if not post.permalink:
            signals.setdefault(
                "missing_permalink",
                ("warning", "quality", "No hay enlace canónico del post"),
            )
        if not post.platform_post_id:
            signals.setdefault(
                "missing_platform_post_id",
                ("info", "quality", "No hay ID Facebook explícito"),
            )
        if not post.pagina_id:
            signals.setdefault(
                "missing_pagina_id",
                ("error", "quality", "No se pudo asociar a una página"),
            )
        if post.post_id.startswith("content_"):
            signals.setdefault(
                "content_fingerprint_identity",
                ("warning", "quality", "ID interno generado por contenido"),
            )
        if post.severity.level >= 3 and not post.ubicacion:
            signals.setdefault(
                "missing_location_high_severity",
                ("warning", "quality", "Post relevante sin ubicación aproximada"),
            )

        with self._cursor() as cur:
            cur.execute(
                "DELETE FROM data_quality_checks WHERE publicacion_id = ?",
                (post.post_id,),
            )
            for signal, (severity, source, detail) in sorted(signals.items()):
                cur.execute(
                    """
                    INSERT INTO data_quality_checks (
                        publicacion_id, signal, severity, source, detail,
                        worker_id, ciclo_id, creado_en, actualizado_en
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        post.post_id,
                        signal,
                        severity,
                        source,
                        detail,
                        worker_id,
                        ciclo_id,
                        now,
                        now,
                    ),
                )

    def _quality_severity(self, signal: str) -> str:
        if signal in {"missing_post_identity", "missing_pagina_id"}:
            return "error"
        if signal in {
            "content_too_short",
            "low_classification_confidence",
            "sin_clasificar",
            "high_severity_low_confidence",
            "missing_published_at",
            "missing_permalink",
            "content_fingerprint_identity",
            "missing_location_high_severity",
        }:
            return "warning"
        return "info"

    def data_quality_summary(self, *, limit: int = 50) -> list[dict[str, Any]]:
        return self.query(
            """
            SELECT
                severity,
                signal,
                COUNT(*) AS publicaciones,
                MAX(actualizado_en) AS ultimo_registro
            FROM data_quality_checks
            GROUP BY severity, signal
            ORDER BY
                CASE severity
                    WHEN 'error' THEN 1
                    WHEN 'warning' THEN 2
                    ELSE 3
                END,
                publicaciones DESC,
                signal
            LIMIT ?
            """,
            (limit,),
        )

    def list_data_quality_checks(
        self,
        *,
        signal: str | None = None,
        severity: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        where: list[str] = []
        params: list[Any] = []
        if signal:
            where.append("q.signal = ?")
            params.append(signal)
        if severity:
            where.append("q.severity = ?")
            params.append(severity)
        where_sql = f"WHERE {' AND '.join(where)}" if where else ""
        params.append(limit)
        return self.query(
            f"""
            SELECT
                q.publicacion_id,
                q.signal,
                q.severity,
                q.source,
                q.detail,
                q.worker_id,
                q.ciclo_id,
                q.actualizado_en,
                p.pagina_id,
                p.categoria,
                p.severidad AS severidad_post,
                p.estado_validacion,
                p.enlace,
                SUBSTR(p.contenido, 1, 180) AS contenido_preview
            FROM data_quality_checks q
            LEFT JOIN publicaciones p ON p.id = q.publicacion_id
            {where_sql}
            ORDER BY
                CASE q.severity
                    WHEN 'error' THEN 1
                    WHEN 'warning' THEN 2
                    ELSE 3
                END,
                q.actualizado_en DESC
            LIMIT ?
            """,
            tuple(params),
        )

    def duplicate_content_suspects(self, *, limit: int = 30) -> list[dict[str, Any]]:
        return self.query(
            """
            SELECT
                LOWER(TRIM(contenido)) AS contenido_normalizado,
                COUNT(*) AS publicaciones,
                COUNT(DISTINCT pagina_id) AS paginas,
                MIN(fecha_registro) AS primero,
                MAX(fecha_registro) AS ultimo,
                GROUP_CONCAT(id) AS publicaciones_ids
            FROM publicaciones
            WHERE contenido IS NOT NULL AND LENGTH(TRIM(contenido)) > 0
            GROUP BY LOWER(TRIM(contenido))
            HAVING COUNT(*) > 1
            ORDER BY publicaciones DESC, ultimo DESC
            LIMIT ?
            """,
            (limit,),
        )

    def semantic_duplicate_suspects(self, *, limit: int = 30) -> list[dict[str, Any]]:
        rows = self.query(
            """
            SELECT
                id, pagina_id, categoria, ubicacion, municipio, fecha_registro,
                contenido, enlace
            FROM publicaciones
            WHERE contenido IS NOT NULL AND LENGTH(TRIM(contenido)) >= 20
            ORDER BY fecha_registro DESC
            LIMIT 2000
            """
        )
        groups: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            signature = self._semantic_signature(row["contenido"])
            if not signature:
                continue
            date_key = (row.get("fecha_registro") or "")[:10]
            location_key = (row.get("municipio") or row.get("ubicacion") or "sin_ubicacion").lower()
            key = "|".join([row.get("categoria") or "", location_key, date_key, signature])
            groups.setdefault(key, []).append(row)

        suspects: list[dict[str, Any]] = []
        for key, items in groups.items():
            if len(items) < 2:
                continue
            suspects.append(
                {
                    "signature": key,
                    "publicaciones": len(items),
                    "paginas": len(
                        {item.get("pagina_id") for item in items if item.get("pagina_id")}
                    ),
                    "publicaciones_ids": [item["id"] for item in items],
                    "enlaces": [item.get("enlace") for item in items if item.get("enlace")],
                    "contenido_preview": (items[0].get("contenido") or "")[:180],
                }
            )
        suspects.sort(key=lambda x: (x["publicaciones"], x["paginas"]), reverse=True)
        return suspects[:limit]

    def _semantic_signature(self, content: str) -> str:
        stopwords = {
            "para",
            "por",
            "con",
            "sin",
            "del",
            "las",
            "los",
            "una",
            "uno",
            "que",
            "como",
            "este",
            "esta",
            "estos",
            "estas",
            "desde",
            "sobre",
            "facebook",
            "hoy",
            "ayer",
            "reporte",
            "reportan",
            "informan",
        }
        tokens = [
            token
            for token in re.findall(r"[a-záéíóúñ0-9]{4,}", content.lower())
            if token not in stopwords
        ]
        if len(tokens) < 5:
            return ""
        return "-".join(sorted(set(tokens))[:10])

    def recalcular_calidad_datos_checks(
        self,
        *,
        limit: int = 0,
        min_confidence: float = 0.55,
        min_content_length: int = 20,
    ) -> int:
        sql = """
            SELECT
                id, id_facebook, enlace, pagina_id, contenido, categoria,
                severidad, ubicacion, fecha_publicacion, confianza_clasificacion,
                me_gusta, comentarios, compartidos, reacciones, engagement_total,
                estado_validacion, worker_id, ultimo_ciclo_id
            FROM publicaciones
            ORDER BY fecha_registro DESC
        """
        params: tuple[Any, ...] = ()
        if limit:
            sql += " LIMIT ?"
            params = (limit,)
        rows = self.query(sql, params)
        now = datetime.utcnow().isoformat()
        processed = 0

        with self._cursor() as cur:
            for row in rows:
                post_id = row["id"]
                signals: dict[str, tuple[str, str, str]] = {}
                content = row.get("contenido") or ""
                confidence = row.get("confianza_clasificacion")
                severity = int(row.get("severidad") or 0)

                if len(content) < min_content_length:
                    signals["content_too_short"] = (
                        "warning",
                        "quality_backfill",
                        "",
                    )
                if confidence is not None and float(confidence) < min_confidence:
                    signals["low_classification_confidence"] = (
                        "warning",
                        "quality_backfill",
                        "",
                    )
                if row.get("categoria") == PostCategory.SIN_CLASIFICAR.value:
                    signals["sin_clasificar"] = ("warning", "quality_backfill", "")
                if severity >= 4 and confidence is not None and float(confidence) < 0.7:
                    signals["high_severity_low_confidence"] = (
                        "warning",
                        "quality_backfill",
                        "",
                    )
                if not row.get("fecha_publicacion"):
                    signals["missing_published_at"] = (
                        "warning",
                        "quality_backfill",
                        "Facebook no entregó fecha de publicación",
                    )
                if not row.get("enlace"):
                    signals["missing_permalink"] = (
                        "warning",
                        "quality_backfill",
                        "No hay enlace canónico del post",
                    )
                if not row.get("id_facebook"):
                    signals["missing_platform_post_id"] = (
                        "info",
                        "quality_backfill",
                        "No hay ID Facebook explícito",
                    )
                if not row.get("pagina_id"):
                    signals["missing_pagina_id"] = (
                        "error",
                        "quality_backfill",
                        "No se pudo asociar a una página",
                    )
                if str(post_id).startswith("content_"):
                    signals["content_fingerprint_identity"] = (
                        "warning",
                        "quality_backfill",
                        "ID interno generado por contenido",
                    )
                if severity >= 3 and not row.get("ubicacion"):
                    signals["missing_location_high_severity"] = (
                        "warning",
                        "quality_backfill",
                        "Post relevante sin ubicación aproximada",
                    )
                quality_score = self._quality_score_from_signals(
                    signals.keys(),
                    has_published_at=bool(row.get("fecha_publicacion")),
                    has_permalink=bool(row.get("enlace")),
                    has_platform_id=bool(row.get("id_facebook")),
                    has_page=bool(row.get("pagina_id")),
                    content_identity=str(post_id).startswith("content_"),
                    has_location=bool(row.get("ubicacion")),
                    location_confidence=None,
                    severity=severity,
                )
                engagement = int(row.get("engagement_total") or 0)
                if not engagement:
                    engagement = engagement_total(
                        int(row.get("me_gusta") or 0),
                        int(row.get("comentarios") or 0),
                        int(row.get("compartidos") or 0),
                        int(row.get("reacciones") or 0),
                    )
                analytic_score = self._analytic_score_from_parts(
                    severity=severity,
                    confidence=float(confidence or 0),
                    quality_score=quality_score,
                    engagement=engagement,
                    has_location=bool(row.get("ubicacion")),
                    category=row.get("categoria") or "",
                )
                structured = extract_structured_location(content, row.get("ubicacion"))

                cur.execute(
                    "DELETE FROM data_quality_checks WHERE publicacion_id = ?",
                    (post_id,),
                )
                for signal, (signal_severity, source, detail) in sorted(signals.items()):
                    cur.execute(
                        """
                        INSERT INTO data_quality_checks (
                            publicacion_id, signal, severity, source, detail,
                            worker_id, ciclo_id, creado_en, actualizado_en
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            post_id,
                            signal,
                            signal_severity,
                            source,
                            detail,
                            row.get("worker_id"),
                            row.get("ultimo_ciclo_id"),
                            now,
                            now,
                        ),
                    )
                cur.execute(
                    """
                    UPDATE publicaciones
                    SET calidad_score = ?,
                        valor_analitico_score = ?,
                        municipio = COALESCE(municipio, ?),
                        colonia = COALESCE(colonia, ?),
                        vialidad = COALESCE(vialidad, ?),
                        zona = COALESCE(zona, ?),
                        fecha_actualizacion = COALESCE(fecha_actualizacion, ?)
                    WHERE id = ?
                    """,
                    (
                        quality_score,
                        analytic_score,
                        structured.municipio,
                        structured.colonia,
                        structured.vialidad,
                        structured.zona,
                        now,
                        post_id,
                    ),
                )
                processed += 1
        return processed
