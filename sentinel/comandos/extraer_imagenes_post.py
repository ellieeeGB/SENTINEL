from __future__ import annotations

import argparse
import asyncio
import json
import logging
from pathlib import Path
from typing import Any


from sentinel.almacenamiento.base_datos import get_analytics_db
from sentinel.captura.extractor_imagenes import (
    _download_with_browser,
    extract_post_media,
)
from sentinel.captura.navegador import BrowserSession
from sentinel.configuracion.ajustes import get_settings
from sentinel.extraccion.mapeo_publicaciones import _image_urls_from_node


def _walk_dicts(node: Any):
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk_dicts(value)
    elif isinstance(node, list):
        for item in node:
            yield from _walk_dicts(item)


def _media_from_staging(post_id: str, staging_dir: str, max_items: int) -> list[str]:
    best: tuple[str, list[str]] | None = None
    for path in Path(staging_dir).rglob("*.jsonl"):
        if ".tmp." in path.name:
            continue
        try:
            handle = path.open(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        with handle:
            for line in handle:
                if post_id not in line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                payload = rec.get("payload") if isinstance(rec, dict) else None
                if not isinstance(payload, dict):
                    continue
                captured_at = str(rec.get("captured_at") or "")
                for node in _walk_dicts(payload):
                    if node.get("post_id") != post_id:
                        continue
                    urls = _image_urls_from_node(node)
                    if urls and (best is None or captured_at >= best[0]):
                        best = (captured_at, urls[:max_items])
    return best[1] if best else []


async def _run(
    post_id: str,
    *,
    headed: bool,
    max_items: int,
    fallback_staging: bool,
) -> dict[str, object]:
    settings = get_settings()
    if headed:
        settings.scrape_headless = False
    db = get_analytics_db(settings)
    post = db.get_post_for_media(post_id)
    if not post:
        raise SystemExit(f"No existe publicacion id={post_id}")
    if not post.get("enlace"):
        raise SystemExit(f"La publicacion id={post_id} no tiene enlace")

    async with BrowserSession(settings) as session:
        page = await session.new_page()
        try:
            media = await extract_post_media(
                page,
                settings=settings,
                publicacion_id=post_id,
                post_url=post["enlace"],
                max_items=max_items,
            )
            fallback_urls: list[str] = []
            if not media and fallback_staging:
                fallback_urls = _media_from_staging(post_id, settings.staging_dir, max_items)
                for order, url in enumerate(fallback_urls):
                    local = await _download_with_browser(page, settings, post_id, order, url)
                    media.append(
                        {
                            "tipo": "image",
                            "source_url": url,
                            "archivo_local": str(local) if local else None,
                            "width": None,
                            "height": None,
                            "orden": order,
                            "metodo": "graphql_attachment",
                            "confidence": 0.75 if local else 0.6,
                        }
                    )
        finally:
            await page.close()

    saved = db.save_post_media(post_id, media)
    return {
        "post_id": post_id,
        "enlace": post["enlace"],
        "categoria": post.get("categoria"),
        "media_detectada": len(media),
        "filas_guardadas": saved,
        "media": media,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Extrae imágenes reales de un post")
    parser.add_argument("--post-id", required=True, help="publicaciones.id")
    parser.add_argument("--headed", action="store_true", help="Abrir navegador visible")
    parser.add_argument("--max-items", type=int, default=5, help="Máximo de imágenes")
    parser.add_argument(
        "--no-fallback-staging",
        action="store_true",
        help="No buscar attachments en staging si el DOM no muestra imágenes",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    result = asyncio.run(
        _run(
            args.post_id,
            headed=args.headed,
            max_items=args.max_items,
            fallback_staging=not args.no_fallback_staging,
        )
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
