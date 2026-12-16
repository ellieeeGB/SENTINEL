from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sentinel.almacenamiento.almacen_imagenes import MediaStorage
from sentinel.configuracion.ajustes import Settings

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
from sentinel.almacenamiento.base_datos.adaptador_postgres import _PostgresCursor
from sentinel.almacenamiento.base_datos.constantes import _POSTGRES_RUNTIME_SQL


class ConexionMixin:
    def __init__(self, settings: Settings):
        if psycopg is None or rows is None:
            raise RuntimeError(
                "Sentinel requiere PostgreSQL: instala psycopg[binary]"
            ) from _PSYCOPG_IMPORT_ERROR
        self.settings = settings
        self.media_storage = MediaStorage(settings)
        self.path = Path(
            f"postgresql://{settings.postgres_host}:{settings.postgres_port}/{settings.postgres_db}"
        )
        self._verify_schema()

    def _connect(self):
        return psycopg.connect(
            host=self.settings.postgres_host,
            port=self.settings.postgres_port,
            dbname=self.settings.postgres_db,
            user=self.settings.postgres_user,
            password=self.settings.postgres_password,
            row_factory=rows.dict_row,
        )

    @contextmanager
    def _cursor(self):
        conn = self._connect()
        try:
            yield _PostgresCursor(conn.cursor())
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _verify_schema(self) -> None:
        with self._cursor() as cur:
            cur.execute("SELECT to_regclass('public.publicaciones') AS tabla")
            row = cur.fetchone()
            if not row or not row["tabla"]:
                raise RuntimeError(
                    "PostgreSQL no tiene esquema Sentinel. Levanta la base con "
                    "despliegue/base_de_datos o ejecuta el SQL de inicialización."
                )

    def init_schema(self) -> None:
        with self._cursor() as cur:
            cur.executescript(_POSTGRES_RUNTIME_SQL)

    def query(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(sql, params)
            return [dict(row) for row in cur.fetchall()]
