from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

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


class CiclosMixin:
    def start_ciclo(
        self,
        *,
        run_id: str,
        worker_id: str,
        modo: str,
        paginas_asignadas: str,
    ) -> int:
        now = datetime.utcnow().isoformat()
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO ciclos (run_id, worker_id, modo, estado, paginas_asignadas, inicio)
                VALUES (?, ?, ?, 'running', ?, ?)
                RETURNING id
                """,
                (run_id, worker_id, modo, paginas_asignadas, now),
            )
            return int(cur.fetchone()[0])

    def finish_ciclo(
        self,
        ciclo_id: int,
        *,
        estado: str,
        metricas: dict[str, Any] | str | None = None,
        detalle: str = "",
    ) -> None:
        now = datetime.utcnow().isoformat()
        if isinstance(metricas, str):
            metricas_payload: dict[str, Any] | str = metricas
        else:
            metricas_payload = metricas or {}
        with self._cursor() as cur:
            cur.execute(
                """
                UPDATE ciclos SET estado = ?, fin = ?, metricas = ?, detalle = ?
                WHERE id = ?
                """,
                (
                    estado,
                    now,
                    json.dumps(metricas_payload, ensure_ascii=False),
                    detalle,
                    ciclo_id,
                ),
            )

    def close_stale_running_cycles(
        self,
        *,
        worker_id: str | None = None,
        older_than_minutes: int = 120,
    ) -> int:
        detail = f"stale_cycle_auto_closed older_than_minutes={older_than_minutes}"
        where_worker = "AND worker_id = ?" if worker_id else ""
        now = datetime.utcnow().isoformat()
        threshold = (datetime.utcnow() - timedelta(minutes=older_than_minutes)).isoformat()
        params: tuple[Any, ...] = (
            (
                now,
                detail,
                detail,
                threshold,
                worker_id,
            )
            if worker_id
            else (
                now,
                detail,
                detail,
                threshold,
            )
        )
        with self._cursor() as cur:
            cur.execute(
                f"""
                UPDATE ciclos
                SET estado = 'failed',
                    fin = COALESCE(fin, ?),
                    detalle = CASE
                        WHEN detalle IS NULL OR detalle = '' THEN ?
                        ELSE detalle || ' | ' || ?
                    END
                WHERE estado = 'running'
                  AND inicio < ?
                  {where_worker}
                """,
                params,
            )
            return int(cur.rowcount or 0)

    def list_recent_cycles(self, *, limit: int = 20) -> list[dict[str, Any]]:
        rows = self.query(
            """
            SELECT id, run_id, worker_id, modo, estado, paginas_asignadas,
                   inicio, fin, metricas, detalle
            FROM ciclos
            ORDER BY inicio DESC, id DESC
            LIMIT ?
            """,
            (limit,),
        )
        for row in rows:
            raw = row.get("metricas")
            if isinstance(raw, str) and raw.strip():
                try:
                    row["metricas"] = json.loads(raw)
                except json.JSONDecodeError:
                    row["metricas"] = {"raw": raw}
            elif raw is None:
                row["metricas"] = {}
        return rows
