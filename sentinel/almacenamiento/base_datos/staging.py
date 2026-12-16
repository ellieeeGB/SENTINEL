from __future__ import annotations

import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class StagingMixin:
    def list_unprocessed_staging_files(self, staging_dir: Path) -> list[Path]:
        if not staging_dir.is_dir():
            logger.info("Directorio staging no existe: %s", staging_dir)
            return []
        with self._cursor() as cur:
            cur.execute(
                "SELECT archivo FROM staging_files WHERE estado IN ('completed', 'processing')"
            )
            done = {row[0] for row in cur.fetchall()}
        candidates = [
            p
            for p in staging_dir.glob("*.jsonl")
            if p.is_file() and not p.name.endswith(".tmp.jsonl") and p.name not in done
        ]

        def by_freshness(p):
            return p.stat().st_mtime

        ready = [p for p in candidates if p.name.endswith(".ready.jsonl")]
        legacy = [p for p in candidates if not p.name.endswith(".ready.jsonl")]
        return sorted(ready, key=by_freshness, reverse=True) + sorted(
            legacy, key=by_freshness, reverse=True
        )

    def register_staging_file(
        self,
        archivo: str,
        *,
        status: str,
        worker_id: str | None = None,
        run_id: str | None = None,
        ciclo_id: int | None = None,
        bytes_size: int = 0,
        detail: str = "",
    ) -> None:
        now = datetime.utcnow().isoformat()
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO staging_files (
                    archivo, estado, worker_id, run_id, ciclo_id, bytes,
                    creado_en, actualizado_en, detalle
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(archivo) DO UPDATE SET
                    estado = excluded.estado,
                    worker_id = COALESCE(excluded.worker_id, staging_files.worker_id),
                    run_id = COALESCE(excluded.run_id, staging_files.run_id),
                    ciclo_id = COALESCE(excluded.ciclo_id, staging_files.ciclo_id),
                    bytes = CASE WHEN excluded.bytes > 0 THEN excluded.bytes ELSE staging_files.bytes END,
                    actualizado_en = excluded.actualizado_en,
                    detalle = COALESCE(excluded.detalle, staging_files.detalle)
                """,
                (archivo, status, worker_id, run_id, ciclo_id, bytes_size, now, now, detail),
            )

    def claim_staging_file(
        self,
        archivo: str,
        *,
        worker_id: str,
        run_id: str,
        ciclo_id: int,
        bytes_size: int = 0,
        processing_ttl_minutes: int = 60,
        max_retries: int = 3,
    ) -> bool:
        now = datetime.utcnow().isoformat()
        stale_threshold = (
            datetime.utcnow() - timedelta(minutes=processing_ttl_minutes)
        ).isoformat()
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT OR IGNORE INTO staging_files (
                    archivo, estado, worker_id, run_id, ciclo_id, bytes,
                    attempt_count, creado_en, actualizado_en
                ) VALUES (?, 'processing', ?, ?, ?, ?, 1, ?, ?)
                """,
                (archivo, worker_id, run_id, ciclo_id, bytes_size, now, now),
            )
            if cur.rowcount:
                return True
            cur.execute(
                """
                UPDATE staging_files
                SET estado = 'processing',
                    worker_id = ?,
                    run_id = ?,
                    ciclo_id = ?,
                    bytes = CASE WHEN ? > 0 THEN ? ELSE bytes END,
                    attempt_count = COALESCE(attempt_count, 0) + 1,
                    actualizado_en = ?,
                    last_error = NULL
                WHERE archivo = ?
                  AND estado != 'completed'
                  AND (
                    estado = 'ready'
                    OR (estado = 'failed' AND COALESCE(attempt_count, 0) < ?)
                    OR (
                        estado = 'processing'
                        AND actualizado_en < ?
                        AND COALESCE(attempt_count, 0) < ?
                    )
                  )
                """,
                (
                    worker_id,
                    run_id,
                    ciclo_id,
                    bytes_size,
                    bytes_size,
                    now,
                    archivo,
                    max_retries,
                    stale_threshold,
                    max_retries,
                ),
            )
            return bool(cur.rowcount)

    def staging_status_summary(self) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                """
                SELECT
                    estado,
                    COUNT(*) AS archivos,
                    COALESCE(SUM(bytes), 0) AS bytes_total,
                    COALESCE(SUM(lineas), 0) AS lineas_total,
                    COALESCE(SUM(posts_extraidos), 0) AS posts_total,
                    COALESCE(SUM(errores_json), 0) AS errores_json,
                    COALESCE(SUM(errores_registro), 0) AS errores_registro,
                    COALESCE(SUM(errores_extraccion), 0) AS errores_extraccion,
                    MAX(actualizado_en) AS ultimo_cambio
                FROM staging_files
                GROUP BY estado
                ORDER BY estado
                """
            )
            return [dict(row) for row in cur.fetchall()]

    def list_staging_files(
        self,
        *,
        status: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        where = "WHERE estado = ?" if status else ""
        params: list[Any] = []
        if status:
            params.append(status)
        params.append(limit)
        with self._cursor() as cur:
            cur.execute(
                f"""
                SELECT
                    archivo, estado, worker_id, run_id, ciclo_id, bytes,
                    lineas, posts_extraidos, errores_json, errores_registro,
                    errores_extraccion, attempt_count, last_error, detalle,
                    creado_en, actualizado_en
                FROM staging_files
                {where}
                ORDER BY actualizado_en DESC, creado_en DESC
                LIMIT ?
                """,
                tuple(params),
            )
            return [dict(row) for row in cur.fetchall()]

    def list_pipeline_errors(
        self,
        *,
        archivo: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        where = "WHERE archivo = ?" if archivo else ""
        params: list[Any] = []
        if archivo:
            params.append(archivo)
        params.append(limit)
        with self._cursor() as cur:
            cur.execute(
                f"""
                SELECT
                    id, run_id, worker_id, ciclo_id, archivo, linea, etapa,
                    error_tipo, mensaje, payload_preview, creado_en
                FROM pipeline_errors
                {where}
                ORDER BY creado_en DESC, id DESC
                LIMIT ?
                """,
                tuple(params),
            )
            return [dict(row) for row in cur.fetchall()]

    def pipeline_error_summary(self, *, limit: int = 50) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                """
                SELECT
                    etapa,
                    error_tipo,
                    COUNT(*) AS ocurrencias,
                    MAX(creado_en) AS ultimo_error
                FROM pipeline_errors
                GROUP BY etapa, error_tipo
                ORDER BY ocurrencias DESC, ultimo_error DESC
                LIMIT ?
                """,
                (limit,),
            )
            return [dict(row) for row in cur.fetchall()]

    def retry_failed_staging_files(
        self,
        *,
        archivo: str | None = None,
        include_maxed: bool = False,
        max_retries: int = 3,
    ) -> int:
        now = datetime.utcnow().isoformat()
        where = ["estado = 'failed'"]
        params: list[Any] = [now]
        if archivo:
            where.append("archivo = ?")
            params.append(archivo)
        if not include_maxed:
            where.append("COALESCE(attempt_count, 0) < ?")
            params.append(max_retries)
        with self._cursor() as cur:
            cur.execute(
                f"""
                UPDATE staging_files
                SET estado = 'ready',
                    actualizado_en = ?,
                    last_error = NULL,
                    detalle = 'retry_requested'
                WHERE {" AND ".join(where)}
                """,
                tuple(params),
            )
            return int(cur.rowcount or 0)

    def release_stale_staging_files(
        self,
        *,
        older_than_minutes: int = 60,
    ) -> int:
        now = datetime.utcnow().isoformat()
        threshold = (datetime.utcnow() - timedelta(minutes=older_than_minutes)).isoformat()
        with self._cursor() as cur:
            cur.execute(
                """
                UPDATE staging_files
                SET estado = 'ready',
                    actualizado_en = ?,
                    last_error = NULL,
                    detalle = 'released_stale_processing'
                WHERE estado = 'processing'
                  AND actualizado_en < ?
                """,
                (now, threshold),
            )
            return int(cur.rowcount or 0)

    def complete_staging_file(
        self,
        archivo: str,
        *,
        worker_id: str,
        run_id: str,
        ciclo_id: int | None,
        lineas: int,
        posts_extraidos: int,
        errores_json: int = 0,
        errores_registro: int = 0,
        errores_extraccion: int = 0,
        status: str = "completed",
        detail: str = "",
    ) -> None:
        now = datetime.utcnow().isoformat()
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO staging_files (
                    archivo, estado, worker_id, run_id, ciclo_id, lineas,
                    posts_extraidos, errores_json, errores_registro,
                    errores_extraccion, creado_en, actualizado_en, last_error, detalle
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(archivo) DO UPDATE SET
                    estado = excluded.estado,
                    worker_id = excluded.worker_id,
                    run_id = excluded.run_id,
                    ciclo_id = excluded.ciclo_id,
                    lineas = excluded.lineas,
                    posts_extraidos = excluded.posts_extraidos,
                    errores_json = excluded.errores_json,
                    errores_registro = excluded.errores_registro,
                    errores_extraccion = excluded.errores_extraccion,
                    actualizado_en = excluded.actualizado_en,
                    last_error = excluded.last_error,
                    detalle = excluded.detalle
                """,
                (
                    archivo,
                    status,
                    worker_id,
                    run_id,
                    ciclo_id,
                    lineas,
                    posts_extraidos,
                    errores_json,
                    errores_registro,
                    errores_extraccion,
                    now,
                    now,
                    detail if status == "failed" else None,
                    detail,
                ),
            )

    def record_pipeline_error(
        self,
        *,
        run_id: str,
        worker_id: str,
        ciclo_id: int | None,
        archivo: str | None,
        linea: int | None,
        etapa: str,
        error_tipo: str,
        mensaje: str,
        payload_preview: str = "",
    ) -> None:
        now = datetime.utcnow().isoformat()
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO pipeline_errors (
                    run_id, worker_id, ciclo_id, archivo, linea, etapa,
                    error_tipo, mensaje, payload_preview, creado_en
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    worker_id,
                    ciclo_id,
                    archivo,
                    linea,
                    etapa,
                    error_tipo,
                    mensaje[:500],
                    payload_preview[:1000],
                    now,
                ),
            )

    def mark_staging_processed(
        self,
        archivo: str,
        *,
        worker_id: str,
        run_id: str,
        ciclo_id: int | None,
        lineas: int = 0,
    ) -> None:
        now = datetime.utcnow().isoformat()
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO staging_files (
                    archivo, estado, worker_id, run_id, ciclo_id,
                    lineas, creado_en, actualizado_en
                ) VALUES (?, 'completed', ?, ?, ?, ?, ?, ?)
                ON CONFLICT(archivo) DO UPDATE SET
                    estado = 'completed',
                    worker_id = COALESCE(excluded.worker_id, staging_files.worker_id),
                    run_id = COALESCE(excluded.run_id, staging_files.run_id),
                    ciclo_id = COALESCE(excluded.ciclo_id, staging_files.ciclo_id),
                    lineas = CASE WHEN excluded.lineas > 0 THEN excluded.lineas ELSE staging_files.lineas END,
                    actualizado_en = excluded.actualizado_en
                """,
                (archivo, worker_id, run_id, ciclo_id, lineas, now, now),
            )
