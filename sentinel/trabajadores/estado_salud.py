from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from sentinel.configuracion.ajustes import Settings
from sentinel.trabajadores.contexto import WorkerContext


def health_dir(settings: Settings) -> Path:
    base = Path(settings.lake_dir) / "health"
    base.mkdir(parents=True, exist_ok=True)
    return base


def write_worker_health(
    settings: Settings,
    ctx: WorkerContext,
    *,
    status: str,
    run_id: str | None = None,
    ciclo_id: int | None = None,
    detail: str = "",
    metrics: dict[str, Any] | None = None,
) -> Path:
    payload = {
        "worker_id": ctx.worker_id,
        "worker_mode": ctx.mode.value,
        "paginas_asignadas": ctx.assignment.pagina_ids,
        "assignment_source": ctx.assignment.source,
        "status": status,
        "run_id": run_id,
        "ciclo_id": ciclo_id,
        "detail": detail,
        "metrics": metrics or {},
        "updated_at": datetime.utcnow().isoformat(),
    }
    path = health_dir(settings) / f"{ctx.worker_id}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    legacy = Path(settings.lake_dir) / "health.json"
    legacy.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
