from __future__ import annotations

from dataclasses import dataclass

from sentinel.configuracion.ajustes import Settings
from sentinel.trabajadores.modos import WorkerMode
from sentinel.trabajadores.reparto_paginas import (
    PageAssignment,
    resolve_page_assignment,
)


@dataclass
class WorkerContext:
    worker_id: str
    mode: WorkerMode
    assignment: PageAssignment

    @classmethod
    def from_settings(cls, settings: Settings) -> WorkerContext:
        return cls(
            worker_id=settings.worker_id or "local",
            mode=WorkerMode.from_str(settings.worker_mode),
            assignment=resolve_page_assignment(settings),
        )

    def pagina_ids_label(self) -> str:
        if self.assignment.pagina_ids is None:
            return "todas_activas"
        return ",".join(str(i) for i in self.assignment.pagina_ids)
