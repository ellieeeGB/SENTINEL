from __future__ import annotations

import argparse
import asyncio
import json
import logging
import signal
from datetime import UTC, datetime
from pathlib import Path


from sentinel.almacenamiento.base_datos import get_analytics_db
from sentinel.configuracion.ajustes import get_settings
from sentinel.orquestacion.orquestador import SentinelOrchestrator
from sentinel.orquestacion.reporte_estado import AgentCoordinator

logger = logging.getLogger("sentinel.worker")


def _print_status(
    *,
    recent_hours: int = 24,
    limit: int = 20,
    save_report: bool = False,
) -> None:
    settings = get_settings()
    db = get_analytics_db(settings)
    coord = AgentCoordinator(settings, db)
    report = coord.build_ops_report(
        recent_cycles_limit=10,
        recent_hours=recent_hours,
        list_limit=limit,
    )
    if save_report:
        reports_dir = Path(settings.lake_dir) / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        path = reports_dir / f"ops_status_{stamp}.json"
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        report["report_path"] = str(path)
    print(json.dumps(report, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Sentinel distributed worker")
    parser.add_argument("--once", action="store_true", help="Un ciclo y salir")
    parser.add_argument("--headed", action="store_true", help="Navegador visible")
    parser.add_argument(
        "--status",
        action="store_true",
        help="Mostrar salud de workers y colas (sin scrape)",
    )
    parser.add_argument(
        "--status-hours",
        type=int,
        default=24,
        help="Ventana de horas para datos recientes en --status",
    )
    parser.add_argument(
        "--status-limit",
        type=int,
        default=20,
        help="Máximo de filas por sección en --status",
    )
    parser.add_argument(
        "--status-save",
        action="store_true",
        help="Guardar el reporte --status en data/lake/reports/",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    if args.status:
        _print_status(
            recent_hours=args.status_hours,
            limit=args.status_limit,
            save_report=args.status_save,
        )
        return

    orchestrator = SentinelOrchestrator()
    if args.headed:
        orchestrator.settings.scrape_headless = False

    ctx = orchestrator.worker_ctx
    logger.info(
        "Arrancando worker id=%s modo=%s páginas=%s",
        ctx.worker_id,
        ctx.mode.value,
        ctx.pagina_ids_label(),
    )

    stop = asyncio.Event()

    def _handle_sig(*_):
        logger.info("Apagado solicitado...")
        stop.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handle_sig)
        except ValueError:
            pass

    async def _run() -> None:
        if args.once:
            await orchestrator.run_cycle()
            return
        while not stop.is_set():
            await orchestrator.run_cycle()
            if stop.is_set():
                break
            try:
                await asyncio.wait_for(
                    stop.wait(),
                    timeout=orchestrator.settings.min_delay_between_cycles_sec,
                )
            except TimeoutError:
                pass

    asyncio.run(_run())


if __name__ == "__main__":
    main()
