from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import httpx

from sentinel.almacenamiento.base_datos import get_analytics_db
from sentinel.captura.urls_facebook import normalize_facebook_url
from sentinel.configuracion.ajustes import Settings, get_settings

ROOT = Path(__file__).resolve().parents[2]

_SI = {"si", "sí"}


def _es_si(valor: str | None) -> bool:
    return (valor or "").strip().lower() in _SI


def _read_checkpoint(state_path: Path) -> str | None:
    if not state_path.is_file():
        return None
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    return data.get("updated_after")


def _write_checkpoint(state_path: Path, updated_after: str) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(
        json.dumps({"updated_after": updated_after}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def fetch_fuentes(settings: Settings, *, updated_after: str | None) -> dict:
    if not settings.fuentes_api_token:
        print(
            "FUENTES_API_TOKEN no configurado (ver .env / .env.example).",
            file=sys.stderr,
        )
        sys.exit(1)

    params = {"token": settings.fuentes_api_token}
    if updated_after:
        params["updated_after"] = updated_after

    resp = httpx.get(
        settings.fuentes_api_url,
        params=params,
        timeout=settings.fuentes_api_timeout_sec,
        verify=settings.fuentes_api_verify_ssl,
    )
    resp.raise_for_status()
    return resp.json()


def _max_timestamp(fuentes: list[dict], previous: str | None) -> str | None:
    candidates = [previous] if previous else []
    for f in fuentes:
        candidates.append(f.get("fecha_actualizacion"))
        candidates.append(f.get("fecha_registro"))
    candidates = [c for c in candidates if c]
    return max(candidates) if candidates else previous


def filter_importables(fuentes: list[dict]) -> tuple[list[dict], dict[str, int]]:
    aptas: list[dict] = []
    motivos: dict[str, int] = {}
    seen_urls: set[str] = set()

    for f in fuentes:
        motivo = None
        if (f.get("estado_validacion") or "").strip().lower() != "aprobado":
            motivo = f"estado_validacion={f.get('estado_validacion')}"
        elif not _es_si(f.get("enlace_valido")):
            motivo = f"enlace_valido={f.get('enlace_valido')}"
        elif _es_si(f.get("duplicado")):
            motivo = "duplicado"
        elif "facebook.com" not in (f.get("url_facebook") or "").lower():
            motivo = "sin_url_facebook"

        if motivo:
            motivos[motivo] = motivos.get(motivo, 0) + 1
            continue

        url = normalize_facebook_url(f["url_facebook"])
        if url in seen_urls:
            motivos["duplicado_en_lote"] = motivos.get("duplicado_en_lote", 0) + 1
            continue
        seen_urls.add(url)

        categoria = f.get("categoria_raiz") or None
        if categoria and f.get("subcategoria"):
            categoria = f"{categoria} / {f['subcategoria']}"

        aptas.append(
            {
                "nombre": f.get("nombre") or url,
                "url_facebook": url,
                "url_web": f.get("url_web") or None,
                "categoria": categoria,
                "activa": _es_si(f.get("pagina_activa")),
            }
        )

    return aptas, motivos


def main() -> None:
    parser = argparse.ArgumentParser(description="Sincronizar paginas desde la API de fuentes")
    parser.add_argument("--full", action="store_true", help="Ignora el checkpoint; trae todo")
    parser.add_argument(
        "--dry-run", action="store_true", help="No escribe en BD ni regenera compose"
    )
    parser.add_argument(
        "--skip-distribute",
        action="store_true",
        help="Solo importa; no regenera trabajadores.json / docker-compose.scrapers.yml",
    )
    parser.add_argument("--pages-per-scraper", type=int, default=10)
    parser.add_argument("--scrapers", type=int, default=0)
    parser.add_argument("--max-scrapers", type=int, default=0)
    parser.add_argument("--ram-gb", type=int, default=0)
    parser.add_argument(
        "--shared-fb-session",
        action="store_true",
        help="Pasa a repartir-paginas: todos los scrapers usan la misma sesion FB",
    )
    args = parser.parse_args()

    settings = get_settings()
    state_path = ROOT / settings.fuentes_api_state_path
    checkpoint = None if args.full else _read_checkpoint(state_path)

    payload = fetch_fuentes(settings, updated_after=checkpoint)
    fuentes = payload.get("fuentes", [])
    print(
        f"API: {len(fuentes)} fuentes recibidas"
        + (f" (updated_after={checkpoint})" if checkpoint else " (sin checkpoint, full)")
    )

    aptas, motivos = filter_importables(fuentes)
    print(f"Importables: {len(aptas)}")
    if motivos:
        print(f"Descartadas: {motivos}")

    if args.dry_run:
        for p in aptas:
            print(f"  [dry-run] {p['nombre']} -> {p['url_facebook']}")
        return

    db = get_analytics_db(settings)
    for p in aptas:
        db.upsert_pagina(**p)

    next_checkpoint = _max_timestamp(fuentes, checkpoint)
    if next_checkpoint:
        _write_checkpoint(state_path, next_checkpoint)

    activas = db.list_paginas_activas()
    print(f"Total páginas activas en BD: {len(activas)}")

    if args.skip_distribute:
        return
    if not fuentes:
        print("Sin cambios en la API; no se regenera el reparto de scrapers.")
        return

    cmd = [
        sys.executable,
        "-m",
        "sentinel",
        "repartir-paginas",
        "--pages-per-scraper",
        str(args.pages_per_scraper),
    ]
    if args.scrapers:
        cmd += ["--scrapers", str(args.scrapers)]
    if args.max_scrapers:
        cmd += ["--max-scrapers", str(args.max_scrapers)]
    if args.ram_gb:
        cmd += ["--ram-gb", str(args.ram_gb)]
    if args.shared_fb_session:
        cmd += ["--shared-fb-session"]
    print(f"\nRegenerando reparto: {' '.join(cmd)}")
    subprocess.run(cmd, check=True, cwd=ROOT)
    print(
        "\nPara aplicar en Docker:\n"
        "  docker compose --env-file .env -f despliegue/scraper/docker-compose.yml -f despliegue/scraper/docker-compose.scrapers.yml up -d --force-recreate"
    )


if __name__ == "__main__":
    main()
