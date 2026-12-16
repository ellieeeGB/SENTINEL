from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from typing import Any

from sentinel.almacenamiento.identificadores import make_entity_id, make_hashtag_id
from sentinel.almacenamiento.reacciones import (
    REACTION_COLUMNS,
    breakdown_to_columns,
    engagement_total,
)
from sentinel.analisis.ubicacion import LocationCandidate, extract_structured_location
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

logger = logging.getLogger(__name__)


class PublicacionesMixin:
    def has_post(self, platform_post_id: str | None, permalink: str | None) -> bool:
        return self.get_post_id_by_platform(platform_post_id, permalink) is not None

    def upsert_post(
        self,
        post: ProcessedPost,
        *,
        worker_id: str | None = None,
        ciclo_id: int | None = None,
    ) -> None:
        now = datetime.utcnow().isoformat()
        pub_id = post.post_id
        rx = breakdown_to_columns(post.metrics_reaction_breakdown)
        eng = engagement_total(
            post.metrics_likes,
            post.metrics_comments,
            post.metrics_shares,
            post.metrics_reactions,
        )
        fecha_pub = post.published_at.isoformat() if post.published_at else None
        categoria = post.classification.category.value
        cols = ", ".join(REACTION_COLUMNS)
        ph = ", ".join("?" * len(REACTION_COLUMNS))
        rvals = tuple(rx[c] for c in REACTION_COLUMNS)
        estado = post.estado_validacion or post.status.value
        factores_json = json.dumps(
            post.factores_severidad or post.severity.factores, ensure_ascii=False
        )
        scores_json = json.dumps(post.classification.scores_top3, ensure_ascii=False)
        quality_score = self._compute_quality_score(post)
        analytic_score = self._compute_analytic_value_score(post, quality_score, eng)
        post.calidad_score = quality_score
        post.valor_analitico_score = analytic_score

        with self._cursor() as cur:
            cur.execute(
                f"""
                INSERT INTO publicaciones (
                    id, id_facebook, enlace, pagina_id, autor, contenido,
                    categoria, etiqueta, sentimiento, severidad,
                    me_gusta, comentarios, compartidos, reacciones,
                    {cols}, engagement_total, ubicacion, ubicacion_confianza,
                    ubicacion_metodo, municipio, colonia, vialidad, zona,
                    calidad_score, valor_analitico_score, actividad,
                    fecha_publicacion, fecha_registro, fecha_actualizacion, fecha_ultima_revision,
                    estado_validacion, factores_severidad, confianza_clasificacion,
                    metodo_clasificacion, scores_clasificacion, worker_id, ultimo_ciclo_id
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,{ph},?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET
                    autor = COALESCE(excluded.autor, publicaciones.autor),
                    contenido = excluded.contenido,
                    categoria = excluded.categoria,
                    etiqueta = excluded.etiqueta,
                    sentimiento = excluded.sentimiento,
                    severidad = excluded.severidad,
                    me_gusta = MAX(publicaciones.me_gusta, excluded.me_gusta),
                    comentarios = MAX(publicaciones.comentarios, excluded.comentarios),
                    compartidos = MAX(publicaciones.compartidos, excluded.compartidos),
                    reacciones = MAX(publicaciones.reacciones, excluded.reacciones),
                    reaccion_me_gusta = MAX(publicaciones.reaccion_me_gusta, excluded.reaccion_me_gusta),
                    reaccion_me_encanta = MAX(publicaciones.reaccion_me_encanta, excluded.reaccion_me_encanta),
                    reaccion_me_importa = MAX(publicaciones.reaccion_me_importa, excluded.reaccion_me_importa),
                    reaccion_me_divierte = MAX(publicaciones.reaccion_me_divierte, excluded.reaccion_me_divierte),
                    reaccion_me_enoja = MAX(publicaciones.reaccion_me_enoja, excluded.reaccion_me_enoja),
                    reaccion_me_entristece = MAX(publicaciones.reaccion_me_entristece, excluded.reaccion_me_entristece),
                    reaccion_me_asombra = MAX(publicaciones.reaccion_me_asombra, excluded.reaccion_me_asombra),
                    engagement_total = MAX(publicaciones.engagement_total, excluded.engagement_total),
                    ubicacion = COALESCE(excluded.ubicacion, publicaciones.ubicacion),
                    ubicacion_confianza = COALESCE(excluded.ubicacion_confianza, publicaciones.ubicacion_confianza),
                    ubicacion_metodo = COALESCE(excluded.ubicacion_metodo, publicaciones.ubicacion_metodo),
                    municipio = COALESCE(excluded.municipio, publicaciones.municipio),
                    colonia = COALESCE(excluded.colonia, publicaciones.colonia),
                    vialidad = COALESCE(excluded.vialidad, publicaciones.vialidad),
                    zona = COALESCE(excluded.zona, publicaciones.zona),
                    calidad_score = excluded.calidad_score,
                    valor_analitico_score = excluded.valor_analitico_score,
                    actividad = excluded.actividad,
                    fecha_publicacion = COALESCE(excluded.fecha_publicacion, publicaciones.fecha_publicacion),
                    fecha_actualizacion = excluded.fecha_actualizacion,
                    fecha_ultima_revision = excluded.fecha_ultima_revision,
                    estado_validacion = excluded.estado_validacion,
                    factores_severidad = excluded.factores_severidad,
                    confianza_clasificacion = excluded.confianza_clasificacion,
                    metodo_clasificacion = excluded.metodo_clasificacion,
                    scores_clasificacion = excluded.scores_clasificacion,
                    worker_id = COALESCE(excluded.worker_id, publicaciones.worker_id),
                    ultimo_ciclo_id = COALESCE(excluded.ultimo_ciclo_id, publicaciones.ultimo_ciclo_id)
                """,
                (
                    pub_id,
                    post.platform_post_id,
                    post.permalink,
                    post.pagina_id,
                    post.author_display,
                    post.content,
                    categoria,
                    post.classification.label_es,
                    post.sentiment.label,
                    post.severity.level,
                    post.metrics_likes,
                    post.metrics_comments,
                    post.metrics_shares,
                    post.metrics_reactions,
                    *rvals,
                    eng,
                    post.ubicacion,
                    post.ubicacion_confianza,
                    post.ubicacion_metodo,
                    post.municipio,
                    post.colonia,
                    post.vialidad,
                    post.zona,
                    quality_score,
                    analytic_score,
                    post.actividad,
                    fecha_pub,
                    now,
                    now,
                    now,
                    estado,
                    factores_json,
                    post.classification.confidence,
                    post.classification.method,
                    scores_json,
                    worker_id,
                    ciclo_id,
                ),
            )

        if post.image_urls:
            self._save_images(pub_id, post.image_urls, post.image_local_paths)
        self._refresh_daily_metrics(post.scraped_at.date(), categoria)
        if worker_id:
            self.record_engagement_snapshot(
                pub_id,
                worker_id=worker_id,
                ciclo_id=ciclo_id,
                likes=post.metrics_likes,
                comments=post.metrics_comments,
                shares=post.metrics_shares,
                reactions=post.metrics_reactions,
            )
        self.refresh_data_quality_checks(
            post,
            worker_id=worker_id,
            ciclo_id=ciclo_id,
        )
        self._save_entities(pub_id, post.entities)
        self._save_hashtags(pub_id, post.hashtags)
        self.upsert_event_for_post(post, ciclo_id=ciclo_id)

    def update_classification(
        self,
        post_id: str,
        *,
        categoria: str,
        etiqueta: str,
        severidad: int,
    ) -> None:
        now = datetime.utcnow().isoformat()
        with self._cursor() as cur:
            cur.execute(
                """
                UPDATE publicaciones
                SET categoria = ?, etiqueta = ?, severidad = ?,
                    fecha_actualizacion = ?, fecha_ultima_revision = ?
                WHERE id = ?
                """,
                (categoria, etiqueta, severidad, now, now, post_id),
            )

    def update_activity(self, post_id: str, actividad: str) -> None:
        now = datetime.utcnow().isoformat()
        with self._cursor() as cur:
            cur.execute(
                """
                UPDATE publicaciones SET actividad = ?, fecha_ultima_revision = ?, fecha_actualizacion = ?
                WHERE id = ?
                """,
                (actividad, now, now, post_id),
            )

    def get_post_id_by_platform(
        self, platform_post_id: str | None, permalink: str | None
    ) -> str | None:
        with self._cursor() as cur:
            if platform_post_id:
                cur.execute(
                    "SELECT id FROM publicaciones WHERE id_facebook = ? OR id = ? LIMIT 1",
                    (platform_post_id, platform_post_id),
                )
                row = cur.fetchone()
                if row:
                    return row["id"]
            if permalink:
                cur.execute("SELECT id FROM publicaciones WHERE enlace = ? LIMIT 1", (permalink,))
                row = cur.fetchone()
                if row:
                    return row["id"]
        return None

    def get_post_content(self, post_id: str) -> str | None:
        rows = self.query("SELECT contenido FROM publicaciones WHERE id = ?", (post_id,))
        return rows[0]["contenido"] if rows else None

    def load_dedup_keys(self, lookback_days: int = 14) -> set[str]:
        from sentinel.almacenamiento.identificadores import content_fingerprint

        keys: set[str] = set()
        threshold = (datetime.utcnow() - timedelta(days=lookback_days)).isoformat()
        with self._cursor() as cur:
            cur.execute(
                """
                SELECT id_facebook, enlace, contenido FROM publicaciones
                WHERE fecha_registro >= ?
                """,
                (threshold,),
            )
            for row in cur.fetchall():
                if row["id_facebook"]:
                    keys.add(row["id_facebook"])
                if row["enlace"]:
                    keys.add(row["enlace"])
                if row["contenido"]:
                    keys.add(content_fingerprint(row["contenido"]))
        return keys

    def update_post_location_if_better(
        self,
        post_id: str,
        candidate: LocationCandidate | None,
        *,
        content: str = "",
    ) -> bool:
        if not candidate or not candidate.value:
            return False

        rows = self.query(
            """
            SELECT ubicacion, ubicacion_confianza
            FROM publicaciones
            WHERE id = ?
            """,
            (post_id,),
        )
        if not rows:
            return False

        existing_confidence = rows[0]["ubicacion_confianza"]
        if existing_confidence is not None and float(existing_confidence) >= candidate.confidence:
            return False

        structured = extract_structured_location(content, candidate.value)
        now = datetime.utcnow().isoformat()
        with self._cursor() as cur:
            cur.execute(
                """
                UPDATE publicaciones SET
                    ubicacion = ?,
                    ubicacion_confianza = ?,
                    ubicacion_metodo = ?,
                    municipio = COALESCE(?, municipio),
                    colonia = COALESCE(?, colonia),
                    vialidad = COALESCE(?, vialidad),
                    zona = COALESCE(?, zona),
                    fecha_actualizacion = ?
                WHERE id = ?
                """,
                (
                    candidate.value,
                    candidate.confidence,
                    candidate.method,
                    structured.municipio,
                    structured.colonia,
                    structured.vialidad,
                    structured.zona,
                    now,
                    post_id,
                ),
            )
        return True

    def save_descarte(
        self,
        *,
        worker_id: str,
        run_id: str,
        ciclo_id: int | None,
        pagina_id: int | None,
        contenido: str,
        categoria: str,
        estado_validacion: str,
        motivos: list[str],
        severidad: int = 0,
        enlace: str | None = None,
        id_facebook: str | None = None,
    ) -> None:
        logger.debug(
            "Descarte omitido por esquema V6: pagina_id=%s categoria=%s motivos=%s",
            pagina_id,
            categoria,
            motivos,
        )

    def list_posts_needing_revision(
        self, limit: int = 50, hours_since_review: int = 6
    ) -> list[dict[str, Any]]:
        threshold = (datetime.utcnow() - timedelta(hours=hours_since_review)).isoformat()
        return self.query(
            """
            SELECT id, enlace, severidad, actividad, engagement_total, fecha_ultima_revision
            FROM publicaciones
            WHERE actividad != 'inactivo'
              AND enlace IS NOT NULL AND enlace != ''
              AND (
                fecha_ultima_revision IS NULL
                OR fecha_ultima_revision < ?
              )
            ORDER BY severidad DESC, engagement_total DESC
            LIMIT ?
            """,
            (threshold, limit),
        )

    def _save_entities(self, publicacion_id: str, entities: list[Any]) -> None:
        now = datetime.utcnow().isoformat()
        with self._cursor() as cur:
            cur.execute("DELETE FROM post_entities WHERE publicacion_id = ?", (publicacion_id,))
            for entity in entities:
                entity_id = make_entity_id(publicacion_id, entity.text, entity.label)
                cur.execute(
                    """
                    INSERT OR IGNORE INTO post_entities (
                        id, publicacion_id, text, label, start_pos, end_pos, creado_en
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        entity_id,
                        publicacion_id,
                        entity.text,
                        entity.label,
                        entity.start,
                        entity.end,
                        now,
                    ),
                )

    def _save_hashtags(self, publicacion_id: str, hashtags: list[Any]) -> None:
        now = datetime.utcnow().isoformat()
        with self._cursor() as cur:
            cur.execute("DELETE FROM post_hashtags WHERE publicacion_id = ?", (publicacion_id,))
            for hashtag in hashtags:
                hashtag_id = make_hashtag_id(publicacion_id, hashtag.tag_normalized)
                cur.execute(
                    """
                    INSERT OR IGNORE INTO post_hashtags (
                        id, publicacion_id, tag, tag_normalized, semantic_bucket,
                        confidence, creado_en
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        hashtag_id,
                        publicacion_id,
                        hashtag.tag,
                        hashtag.tag_normalized,
                        hashtag.semantic_bucket,
                        hashtag.confidence,
                        now,
                    ),
                )
