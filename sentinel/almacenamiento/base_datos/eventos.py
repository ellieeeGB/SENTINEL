from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta
from typing import Any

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


class EventosMixin:
    def upsert_event_for_post(
        self,
        post: ProcessedPost,
        *,
        ciclo_id: int | None = None,
        window_hours: int = 24,
    ) -> str | None:
        category = post.classification.category
        if category in NOISE_CATEGORIES or category == PostCategory.SIN_CLASIFICAR:
            return None

        observed_at = post.published_at or post.scraped_at or datetime.utcnow()
        observed_iso = observed_at.isoformat()
        threshold_iso = (observed_at - timedelta(hours=window_hours)).isoformat()
        categoria = category.value
        ubicacion = self._normalize_event_location(post.ubicacion)
        ubicacion_key = ubicacion or ""
        now = datetime.utcnow().isoformat()

        with self._cursor() as cur:
            cur.execute(
                """
                SELECT id FROM eventos
                WHERE categoria = ?
                  AND COALESCE(ubicacion, '') = ?
                  AND estado = 'activo'
                  AND last_seen_at >= ?
                ORDER BY last_seen_at DESC
                LIMIT 1
                """,
                (categoria, ubicacion_key, threshold_iso),
            )
            row = cur.fetchone()
            if row:
                event_id = row["id"]
            else:
                event_id = self._make_event_id(post.post_id, categoria, ubicacion_key)
                cur.execute(
                    """
                    INSERT OR IGNORE INTO eventos (
                        id, categoria, titulo, ubicacion, estado, severidad_max,
                        first_seen_at, last_seen_at, post_count, fuentes_count,
                        paginas_ids, enlaces, creado_en, actualizado_en, ultimo_ciclo_id
                    ) VALUES (?, ?, ?, ?, 'activo', ?, ?, ?, 0, 0, '[]', '[]', ?, ?, ?)
                    """,
                    (
                        event_id,
                        categoria,
                        self._event_title(post),
                        ubicacion,
                        post.severity.level,
                        observed_iso,
                        observed_iso,
                        now,
                        now,
                        ciclo_id,
                    ),
                )

            cur.execute(
                """
                INSERT OR IGNORE INTO evento_publicaciones (
                    evento_id, publicacion_id, match_method, linked_at
                ) VALUES (?, ?, 'category_location_time_v1', ?)
                """,
                (event_id, post.post_id, now),
            )
            self._refresh_event_rollup(cur, event_id, ciclo_id=ciclo_id)

        return event_id

    def _refresh_event_rollup(
        self,
        cur: Any,
        event_id: str,
        *,
        ciclo_id: int | None,
    ) -> None:
        cur.execute(
            """
            SELECT p.id, p.pagina_id, p.enlace, p.severidad,
                   COALESCE(p.fecha_publicacion, p.fecha_registro) AS seen_at
            FROM publicaciones p
            JOIN evento_publicaciones ep ON ep.publicacion_id = p.id
            WHERE ep.evento_id = ?
            """,
            (event_id,),
        )
        rows = cur.fetchall()
        if not rows:
            return

        paginas = sorted({int(row["pagina_id"]) for row in rows if row["pagina_id"] is not None})
        enlaces = list(dict.fromkeys(row["enlace"] for row in rows if row["enlace"]))[:20]
        seen_values = [row["seen_at"] for row in rows if row["seen_at"]]
        first_seen = min(seen_values) if seen_values else datetime.utcnow().isoformat()
        last_seen = max(seen_values) if seen_values else first_seen
        severidad_max = max(int(row["severidad"] or 0) for row in rows)

        cur.execute(
            """
            UPDATE eventos SET
                severidad_max = ?,
                first_seen_at = ?,
                last_seen_at = ?,
                post_count = ?,
                fuentes_count = ?,
                paginas_ids = ?,
                enlaces = ?,
                actualizado_en = ?,
                ultimo_ciclo_id = COALESCE(?, ultimo_ciclo_id)
            WHERE id = ?
            """,
            (
                severidad_max,
                first_seen,
                last_seen,
                len(rows),
                len(paginas),
                json.dumps(paginas, ensure_ascii=False),
                json.dumps(enlaces, ensure_ascii=False),
                datetime.utcnow().isoformat(),
                ciclo_id,
                event_id,
            ),
        )

    def _event_title(self, post: ProcessedPost) -> str:
        label = post.classification.label_es or post.classification.category.value
        ubicacion = self._normalize_event_location(post.ubicacion)
        return f"{label} en {ubicacion}" if ubicacion else label

    def _normalize_event_location(self, value: str | None) -> str | None:
        if not value:
            return None
        normalized = " ".join(value.strip().split())
        return normalized[:120] if normalized else None

    def _make_event_id(self, post_id: str, categoria: str, ubicacion: str) -> str:
        raw = f"{categoria}|{ubicacion}|{post_id}"
        return "evt_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
