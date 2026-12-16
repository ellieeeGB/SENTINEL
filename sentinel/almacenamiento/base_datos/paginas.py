from __future__ import annotations

from typing import Any


class PaginasMixin:
    def upsert_pagina(
        self,
        *,
        nombre: str,
        url_facebook: str,
        url_web: str | None = None,
        categoria: str | None = None,
        activa: bool = True,
    ) -> int:
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO paginas (nombre, url_facebook, url_web, categoria, activa)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(url_facebook) DO UPDATE SET
                    nombre = excluded.nombre,
                    url_web = COALESCE(excluded.url_web, paginas.url_web),
                    categoria = COALESCE(excluded.categoria, paginas.categoria),
                    activa = excluded.activa
                """,
                (nombre, url_facebook, url_web, categoria, 1 if activa else 0),
            )
            cur.execute("SELECT id FROM paginas WHERE url_facebook = ?", (url_facebook,))
            return int(cur.fetchone()[0])

    def list_paginas_activas(self) -> list[dict[str, Any]]:
        return self.query(
            "SELECT id, nombre, url_facebook, url_web, categoria FROM paginas WHERE activa = 1 ORDER BY nombre"
        )

    def list_paginas_all(self) -> list[dict[str, Any]]:
        return self.query("SELECT * FROM paginas ORDER BY nombre")
