from __future__ import annotations

from datetime import datetime
from typing import Any

from sentinel.almacenamiento.reacciones import (
    REACTION_COLUMNS,
    breakdown_to_columns,
    engagement_total,
)


class InteraccionesMixin:
    def update_engagement(
        self,
        post_id: str,
        *,
        likes: int,
        comments: int,
        shares: int,
        reactions: int,
        reaction_breakdown: dict[str, int],
        author: str | None = None,
        worker_id: str | None = None,
        ciclo_id: int | None = None,
    ) -> None:
        now = datetime.utcnow().isoformat()
        rx = breakdown_to_columns(reaction_breakdown)
        eng = engagement_total(likes, comments, shares, reactions)
        sets = ", ".join(f"{c} = MAX({c}, ?)" for c in REACTION_COLUMNS)

        with self._cursor() as cur:
            cur.execute(
                f"""
                UPDATE publicaciones SET
                    autor = COALESCE(?, autor),
                    me_gusta = MAX(me_gusta, ?),
                    comentarios = MAX(comentarios, ?),
                    compartidos = MAX(compartidos, ?),
                    reacciones = MAX(reacciones, ?),
                    {sets},
                    engagement_total = MAX(engagement_total, ?),
                    fecha_actualizacion = ?,
                    fecha_ultima_revision = ?
                WHERE id = ?
                """,
                (
                    author,
                    likes,
                    comments,
                    shares,
                    reactions,
                    *[rx[c] for c in REACTION_COLUMNS],
                    eng,
                    now,
                    now,
                    post_id,
                ),
            )
        if worker_id:
            self.record_engagement_snapshot(
                post_id,
                worker_id=worker_id,
                ciclo_id=ciclo_id,
                likes=likes,
                comments=comments,
                shares=shares,
                reactions=reactions,
            )

    def record_engagement_snapshot(
        self,
        publicacion_id: str,
        *,
        worker_id: str,
        ciclo_id: int | None,
        likes: int,
        comments: int,
        shares: int,
        reactions: int,
    ) -> None:
        now = datetime.utcnow().isoformat()
        eng = engagement_total(likes, comments, shares, reactions)
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO engagement_snapshots (
                    publicacion_id, ciclo_id, worker_id,
                    me_gusta, comentarios, compartidos, reacciones,
                    engagement_total, capturado_en
                ) VALUES (?,?,?,?,?,?,?,?,?)
                """,
                (
                    publicacion_id,
                    ciclo_id,
                    worker_id,
                    likes,
                    comments,
                    shares,
                    reactions,
                    eng,
                    now,
                ),
            )

    def list_engagement_history(self, publicacion_id: str, limit: int = 20) -> list[dict[str, Any]]:
        return self.query(
            """
            SELECT worker_id, me_gusta, comentarios, compartidos, reacciones,
                   engagement_total, capturado_en, ciclo_id
            FROM engagement_snapshots
            WHERE publicacion_id = ?
            ORDER BY capturado_en DESC
            LIMIT ?
            """,
            (publicacion_id, limit),
        )
