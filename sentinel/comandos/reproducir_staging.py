import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path

from sentinel.almacenamiento.identificadores import new_run_id
from sentinel.configuracion.ajustes import get_settings
from sentinel.extraccion.filtros_graphql import should_extract_from_operation
from sentinel.extraccion.mapeo_publicaciones import extract_posts_from_payload
from sentinel.orquestacion.orquestador import SentinelOrchestrator


async def main() -> None:
    parser = argparse.ArgumentParser(description="Replay de un JSONL de staging")
    parser.add_argument("staging_file", type=Path, help="Ruta al archivo .jsonl")
    parser.add_argument("--save", action="store_true", help="Persistir en PostgreSQL")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    settings = get_settings()
    orchestrator = SentinelOrchestrator(settings)
    run_id = new_run_id()

    all_posts = []
    for line in args.staging_file.open(encoding="utf-8"):
        rec = json.loads(line)
        if not should_extract_from_operation(rec.get("friendly_name")):
            continue
        payload = rec.get("payload")
        if isinstance(payload, dict):
            all_posts.extend(
                extract_posts_from_payload(payload, capture_id=rec.get("capture_id", ""))
            )

    print(f"Extraídos {len(all_posts)} posts de {args.staging_file.name}")
    for i, post in enumerate(all_posts[:5], 1):
        print(f"\n--- {i} ---\n{post.text[:200]}")

    if args.save:
        paginas = orchestrator.analytics.list_paginas_activas()
        if not paginas:
            print("Importa páginas: python -m sentinel importar-paginas-excel", file=sys.stderr)
            sys.exit(1)
        pag = paginas[0]
        await orchestrator._process_posts(
            all_posts,
            pagina_id=pag["id"],
            pagina_nombre=pag["nombre"],
            run_id=run_id,
        )
        orchestrator.lake.flush_run(run_id)
        print(orchestrator.metrics.summary())


if __name__ == "__main__":
    asyncio.run(main())
