from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from sentinel.almacenamiento.base_datos import get_analytics_db
from sentinel.comandos.generar_compose_scrapers import write_scrapers_compose
from sentinel.configuracion.ajustes import get_settings

ROOT = Path(__file__).resolve().parents[2]


def _chunk(ids: list[int], size: int) -> list[list[int]]:
    if size < 1:
        raise ValueError("pages-per-scraper debe ser >= 1")
    return [ids[i : i + size] for i in range(0, len(ids), size)]


def build_workers_map(
    pagina_ids: list[int],
    *,
    pages_per_scraper: int,
    num_scrapers: int | None,
) -> dict[str, dict]:
    if not pagina_ids:
        return {"processor-central": {"pagina_ids": None, "descripcion": "Processor"}}

    if num_scrapers and num_scrapers > 0:
        n = num_scrapers
        size = math.ceil(len(pagina_ids) / n)
        chunks = _chunk(pagina_ids, size)
        chunks = [c for c in chunks if c][:n]
        while len(chunks) < n and pagina_ids:
            chunks.append([])
    else:
        chunks = _chunk(pagina_ids, pages_per_scraper)

    workers: dict[str, dict] = {
        "processor-central": {
            "pagina_ids": None,
            "descripcion": "Procesa todo el staging pendiente",
        }
    }

    for i, chunk in enumerate(chunks, start=1):
        if not chunk:
            continue
        key = f"scraper-vm-{i:02d}"
        workers[key] = {
            "pagina_ids": chunk,
            "descripcion": f"Scraper {i:02d}: IDs {chunk[0]}–{chunk[-1]} ({len(chunk)} páginas)",
        }

    return workers


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Repartir páginas entre scrapers y generar Docker Compose"
    )
    parser.add_argument(
        "--pages-per-scraper",
        type=int,
        default=10,
        help="Cuántas páginas por contenedor scraper (default: 10)",
    )
    parser.add_argument(
        "--scrapers",
        type=int,
        default=0,
        help="Fijar número de scrapers (reparto equitativo). Si 0, se usa --pages-per-scraper",
    )
    parser.add_argument(
        "--shared-fb-session",
        action="store_true",
        help="Todos los scrapers usan la misma sesión FB (una cuenta, un PC)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Solo imprimir el plan, no escribir archivos",
    )
    parser.add_argument(
        "--max-scrapers",
        type=int,
        default=0,
        help="Tope en un solo PC (ej. 3). Si hay más grupos, aumenta páginas por scraper",
    )
    parser.add_argument(
        "--ram-gb",
        type=int,
        default=0,
        help=(
            "RAM del host en GB; calcula --max-scrapers automáticamente "
            "(reserva ~12 GB para SO/processor; ~3.5 GB por scraper Chromium)"
        ),
    )
    args = parser.parse_args()

    if args.ram_gb > 0:
        reserved_gb = 14
        gb_per_scraper = 4.0
        auto_max = max(1, int((args.ram_gb - reserved_gb) // gb_per_scraper))
        if args.max_scrapers > 0:
            args.max_scrapers = min(args.max_scrapers, auto_max)
        else:
            args.max_scrapers = auto_max
        print(
            f"RAM objetivo: {args.ram_gb} GB → máximo {args.max_scrapers} scrapers "
            f"(~{gb_per_scraper} GB c/u, reserva {reserved_gb} GB)"
        )

    settings = get_settings()
    db = get_analytics_db(settings)
    rows = db.list_paginas_activas()
    pagina_ids = [int(r["id"]) for r in rows]

    if not pagina_ids:
        print(
            "No hay páginas activas. Primero:\n  python -m sentinel importar-paginas-excel",
            file=sys.stderr,
        )
        sys.exit(1)

    workers = build_workers_map(
        pagina_ids,
        pages_per_scraper=args.pages_per_scraper,
        num_scrapers=args.scrapers if args.scrapers > 0 else None,
    )

    scraper_keys = [k for k in workers if k.startswith("scraper-vm-")]

    if args.max_scrapers > 0 and len(scraper_keys) > args.max_scrapers:
        print(
            f"Aviso: {len(scraper_keys)} scrapers supera --max-scrapers={args.max_scrapers}. "
            f"Reagrupando con más páginas por scraper."
        )
        workers = build_workers_map(
            pagina_ids,
            pages_per_scraper=math.ceil(len(pagina_ids) / args.max_scrapers),
            num_scrapers=None,
        )
        scraper_keys = [k for k in workers if k.startswith("scraper-vm-")][: args.max_scrapers]
        workers = {
            k: v for k, v in workers.items() if not k.startswith("scraper-vm-") or k in scraper_keys
        }
    print(f"Páginas activas: {len(pagina_ids)}")
    print(f"Scrapers generados: {len(scraper_keys)}")
    for key in scraper_keys:
        entry = workers[key]
        ids = entry["pagina_ids"]
        print(f"  {key}: {len(ids)} páginas → {ids}")

    if args.dry_run:
        return

    config_path = Path(settings.workers_config_path)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "meta": {
            "pages_per_scraper": args.pages_per_scraper,
            "total_paginas": len(pagina_ids),
            "total_scrapers": len(scraper_keys),
            "shared_fb_session": args.shared_fb_session,
        },
        "workers": workers,
    }
    config_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nEscrito: {config_path}")

    compose_path = ROOT / "despliegue/scraper/docker-compose.scrapers.yml"
    write_scrapers_compose(
        compose_path,
        scraper_worker_ids=scraper_keys,
        shared_fb_session=args.shared_fb_session,
        scraper_memory_limit="3G",
    )
    print(f"Escrito: {compose_path}")
    print(
        "\nSiguiente:\n"
        "  docker compose --env-file .env -f despliegue/scraper/docker-compose.yml -f despliegue/scraper/docker-compose.scrapers.yml build\n"
        "  docker compose --env-file .env -f despliegue/scraper/docker-compose.yml -f despliegue/scraper/docker-compose.scrapers.yml up -d"
    )


if __name__ == "__main__":
    main()
