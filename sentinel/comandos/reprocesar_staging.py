import argparse
import asyncio
import logging
from pathlib import Path


from sentinel.configuracion.ajustes import get_settings
from sentinel.orquestacion.orquestador import SentinelOrchestrator
from sentinel.trabajadores.modos import WorkerMode

logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("staging_dir", nargs="?", default="data/staging")
    parser.add_argument("--limit-files", type=int, default=0)
    args = parser.parse_args()

    settings = get_settings()
    settings.worker_mode = WorkerMode.PROCESSOR.value
    orch = SentinelOrchestrator(settings)
    run_id, ciclo_id = orch._begin_cycle()

    staging = Path(args.staging_dir)
    files = orch.analytics.list_unprocessed_staging_files(staging)
    if args.limit_files:
        files = files[: args.limit_files]

    if not files:
        print("No hay archivos staging pendientes")
        return

    posts, _ = orch.staging.collect_posts_from_files(files)
    print(f"Extraídas {len(posts)} publicaciones de {len(files)} archivos")

    by_pagina: dict[int, list] = {}
    paginas = orch.analytics.list_paginas_activas()
    default_pagina = paginas[0] if paginas else None
    for p in posts:
        pid = p.pagina_id or (default_pagina["id"] if default_pagina else 0)
        by_pagina.setdefault(pid, []).append(p)

    for pid, batch in by_pagina.items():
        pag = next((x for x in paginas if x["id"] == pid), default_pagina)
        nombre = pag["nombre"] if pag else "Desconocido"
        await orch._process_posts(
            batch, pagina_id=pid, pagina_nombre=nombre, ciclo_id=ciclo_id, run_id=run_id
        )

    for path in files:
        orch.analytics.mark_staging_processed(
            path.name,
            worker_id=orch.worker_ctx.worker_id,
            run_id=run_id,
            ciclo_id=ciclo_id,
        )

    orch.lake.flush_run(run_id)
    orch._end_cycle(ciclo_id, "completed", orch.metrics.summary())
    print(orch.metrics.summary())


if __name__ == "__main__":
    asyncio.run(main())
