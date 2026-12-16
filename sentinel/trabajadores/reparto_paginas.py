from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sentinel.configuracion.ajustes import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PageAssignment:
    worker_id: str
    pagina_ids: list[int] | None
    source: str

    def filter_rows(self, paginas: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not self.pagina_ids:
            return paginas
        allowed = set(self.pagina_ids)
        filtered = [p for p in paginas if int(p["id"]) in allowed]
        if not filtered:
            logger.warning(
                "Worker %s: ninguna página activa coincide con IDs %s",
                self.worker_id,
                self.pagina_ids,
            )
        return filtered


def _parse_ids_csv(raw: str) -> list[int]:
    ids: list[int] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        ids.append(int(part))
    return ids


def _load_json_assignment(path: Path, worker_id: str) -> list[int] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        logger.error("trabajadores.json inválido: %s", exc)
        return None
    workers = data.get("workers") or {}
    entry = workers.get(worker_id)
    if not entry:
        return None
    ids = entry.get("pagina_ids")
    if ids is None:
        return None
    return [int(x) for x in ids]


def resolve_page_assignment(settings: Settings) -> PageAssignment:
    worker_id = settings.worker_id or "local"

    if settings.pagina_ids.strip():
        ids = _parse_ids_csv(settings.pagina_ids)
        return PageAssignment(worker_id=worker_id, pagina_ids=ids, source="env")

    config_path = Path(settings.workers_config_path)
    json_ids = _load_json_assignment(config_path, worker_id)
    if json_ids is not None:
        return PageAssignment(worker_id=worker_id, pagina_ids=json_ids, source="json")

    if settings.pagina_id_min > 0 and settings.pagina_id_max >= settings.pagina_id_min:
        ids = list(range(settings.pagina_id_min, settings.pagina_id_max + 1))
        return PageAssignment(worker_id=worker_id, pagina_ids=ids, source="range")

    return PageAssignment(worker_id=worker_id, pagina_ids=None, source="all")
