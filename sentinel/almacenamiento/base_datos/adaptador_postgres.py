from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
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


class _PostgresRow(dict):
    def __init__(self, data: dict[str, Any]):
        normalized = {key: _postgres_value(value) for key, value in data.items()}
        super().__init__(normalized)
        self._values = list(normalized.values())

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


class _PostgresCursor:
    def __init__(self, cursor):
        self.cursor = cursor

    @property
    def rowcount(self) -> int:
        return self.cursor.rowcount

    def execute(self, query: Any, params: tuple[Any, ...] = ()):
        params = _sanitize_db_value(params)
        if pg_sql is not None and isinstance(query, pg_sql.Composable):
            self.cursor.execute(query, params)
            return self
        text = _normalize_postgres_sql(str(query))
        self.cursor.execute(text, params)
        return self

    def executemany(self, query: Any, params_seq):
        params_seq = [_sanitize_db_value(params) for params in params_seq]
        if pg_sql is not None and isinstance(query, pg_sql.Composable):
            self.cursor.executemany(query, params_seq)
            return self
        text = _normalize_postgres_sql(str(query))
        self.cursor.executemany(text, params_seq)
        return self

    def executescript(self, script: str):
        for statement in _split_sql_script(script):
            self.execute(statement)
        return self

    def fetchone(self):
        row = self.cursor.fetchone()
        return _PostgresRow(row) if row is not None else None

    def fetchall(self):
        return [_PostgresRow(row) for row in self.cursor.fetchall()]


def _split_sql_script(script: str) -> list[str]:
    return [part.strip() for part in script.split(";") if part.strip()]


def _postgres_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _sanitize_db_value(value: Any) -> Any:
    if isinstance(value, str):
        return value.replace("\x00", " ")
    if isinstance(value, tuple):
        return tuple(_sanitize_db_value(item) for item in value)
    if isinstance(value, list):
        return [_sanitize_db_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _sanitize_db_value(item) for key, item in value.items()}
    return value


def _normalize_postgres_sql(query: str) -> str:
    text = query
    text = text.replace("?", "%s")
    text = re.sub(r"\bINSERT\s+OR\s+IGNORE\s+INTO\b", "INSERT INTO", text, flags=re.IGNORECASE)
    text = re.sub(r"\bINSERT\s+OR\s+REPLACE\s+INTO\b", "INSERT INTO", text, flags=re.IGNORECASE)
    if (
        re.search(r"\bINSERT\s+INTO\b", text, flags=re.IGNORECASE)
        and "ON CONFLICT" not in text.upper()
        and "RETURNING" not in text.upper()
    ):
        text = text.rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
    text = re.sub(r"MAX\(([^(),]+),\s*([^)]+)\)", r"GREATEST(\1, \2)", text)
    text = text.replace("GROUP_CONCAT(id)", "STRING_AGG(id, ',')")
    text = text.replace("date(fecha_registro)", "CAST(fecha_registro AS date)")
    text = text.replace("date(p.fecha_registro)", "CAST(p.fecha_registro AS date)")
    text = text.replace("date(pub.fecha_registro)", "CAST(pub.fecha_registro AS date)")
    text = text.replace("date('now', '-6 days')", "CURRENT_DATE - INTERVAL '6 days'")
    text = text.replace("date('now')", "CURRENT_DATE")
    text = re.sub(r"date\(%s,\s*%s\)", r"(CAST(%s AS date) + (%s)::interval)", text)
    text = text.replace("date(%s)", "CAST(%s AS date)")
    return text
