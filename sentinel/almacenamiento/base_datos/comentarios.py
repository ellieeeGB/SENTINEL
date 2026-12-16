from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sentinel.validacion.esquemas import CommentRecord, CommentSummary


class ComentariosMixin:
    def list_posts_for_comment_scrape(
        self,
        limit: int = 50,
        *,
        min_severity: int = 0,
        min_comments: int = 1,
    ) -> list[dict[str, Any]]:
        return self.query(
            """
            SELECT pub.id, pub.enlace, pub.severidad, pub.comentarios, pub.actividad,
                   pub.ubicacion, pub.ubicacion_confianza, pag.nombre AS pagina_nombre
            FROM publicaciones pub
            LEFT JOIN paginas pag ON pag.id = pub.pagina_id
            WHERE pub.enlace IS NOT NULL AND pub.enlace != ''
              AND pub.actividad != 'inactivo'
              AND (pub.severidad >= ? OR pub.comentarios >= ?)
            ORDER BY pub.severidad DESC, pub.engagement_total DESC
            LIMIT ?
            """,
            (min_severity, min_comments, limit),
        )

    def save_comments(self, comments: list[CommentRecord]) -> None:
        if not comments:
            return
        now = datetime.utcnow().isoformat()
        with self._cursor() as cur:
            for c in comments:
                sent = {
                    "positive": "positivo",
                    "negative": "negativo",
                    "neutral": "neutral",
                }.get(c.sentiment, c.sentiment)
                cur.execute(
                    """
                    INSERT INTO comentarios
                    (id, publicacion_id, autor, contenido, sentimiento, fecha)
                    VALUES (?,?,?,?,?,?)
                    ON CONFLICT(id) DO UPDATE SET
                        publicacion_id = excluded.publicacion_id,
                        autor = excluded.autor,
                        contenido = excluded.contenido,
                        sentimiento = excluded.sentimiento,
                        fecha = excluded.fecha
                    """,
                    (
                        c.comment_id,
                        c.post_id,
                        c.author_display,
                        c.content,
                        sent,
                        c.scraped_at.isoformat() if c.scraped_at else now,
                    ),
                )

    def update_post_comment_summary(
        self, summary: CommentSummary, *, actividad: str | None = None
    ) -> None:
        now = datetime.utcnow().isoformat()
        with self._cursor() as cur:
            cur.execute(
                """
                UPDATE publicaciones SET
                    total_comentarios_analizados = ?,
                    comentarios_positivos = ?,
                    comentarios_negativos = ?,
                    comentarios_neutros = ?,
                    sentimiento_comentarios = ?,
                    actividad = COALESCE(?, actividad),
                    fecha_ultima_revision = ?,
                    fecha_actualizacion = ?
                WHERE id = ?
                """,
                (
                    summary.scraped_count,
                    summary.positive,
                    summary.negative,
                    summary.neutral,
                    summary.dominant_sentiment,
                    actividad,
                    now,
                    now,
                    summary.post_id,
                ),
            )
        row = self.query("SELECT categoria FROM publicaciones WHERE id = ?", (summary.post_id,))
        if row:
            self._refresh_daily_metrics(date.today(), row[0]["categoria"])

    def get_comments_for_post(self, post_id: str, limit: int = 50) -> list[dict[str, Any]]:
        return self.query(
            """
            SELECT id, autor, contenido, sentimiento, fecha
            FROM comentarios WHERE publicacion_id = ? ORDER BY fecha DESC LIMIT ?
            """,
            (post_id, limit),
        )
