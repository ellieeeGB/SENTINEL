from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def write_scrapers_compose(
    output_path: Path,
    *,
    scraper_worker_ids: list[str],
    shared_fb_session: bool = False,
    scraper_memory_limit: str = "3G",
) -> None:
    lines = [
        "# GENERADO — no editar a mano. Usa: python -m sentinel repartir-paginas",
        "services:",
    ]

    common_env = """
      POSTGRES_HOST: ${POSTGRES_HOST:?set_database_vps_ip}
      POSTGRES_PORT: ${POSTGRES_PORT:-5432}
      POSTGRES_DB: ${POSTGRES_DB:-sentinel}
      POSTGRES_USER: ${POSTGRES_USER:-sentinel}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?define_POSTGRES_PASSWORD_en_env}
      LAKE_DIR: /data/lake
      STAGING_DIR: /data/staging
      PAGINAS_EXCEL_PATH: /data/paginas_oficiales.xlsx
      MEDIA_STORAGE_BACKEND: ${MEDIA_STORAGE_BACKEND:-minio}
      MINIO_ENDPOINT: ${MINIO_ENDPOINT:?set_minio_endpoint}
      MINIO_PUBLIC_ENDPOINT: ${MINIO_PUBLIC_ENDPOINT:-http://localhost:9000}
      MINIO_BUCKET: ${MINIO_BUCKET:-sentinel-media}
      MINIO_ACCESS_KEY: ${MINIO_ACCESS_KEY:-sentinel_minio}
      MINIO_SECRET_KEY: ${MINIO_SECRET_KEY:?define_MINIO_SECRET_KEY_en_env}
      MINIO_SECURE: ${MINIO_SECURE:-false}
      WORKER_MODE: scraper
      COMMENT_SCRAPE_ENABLED: ${SCRAPER_COMMENT_SCRAPE_ENABLED:-true}
      SCRAPE_HEADLESS: "true"
      FB_SESSION_POOL: ${FB_SESSION_POOL:-}
      FB_SESSION_BLOCK_COOLDOWN_SEC: ${FB_SESSION_BLOCK_COOLDOWN_SEC:-1800}
"""

    for worker_id in scraper_worker_ids:
        suffix = worker_id.replace("scraper-vm-", "")
        service = f"scraper-{suffix}"
        container = f"sentinel-scraper-{suffix}"

        if shared_fb_session:
            fb_path = "/data/lake/session/fb_state.json"
        else:
            fb_path = f"/data/lake/session/scraper-{suffix}_fb_state.json"

        lines.extend(
            [
                f"  {service}:",
                "    build:",
                "      context: ../..",
                "      dockerfile: despliegue/scraper/Dockerfile",
                "    image: sentinel-scraper:latest",
                f"    container_name: {container}",
                "    restart: unless-stopped",
                "    env_file: ../../.env",
                "    environment:",
                f"      WORKER_ID: {worker_id}",
                "      PAGINA_IDS: ''",
                f"      FB_STATE_PATH: {fb_path}",
                "      WORKERS_CONFIG_PATH: /data/trabajadores.json",
                common_env.rstrip(),
                "    volumes:",
                "      - ../../data:/data",
                '    shm_size: "512mb"',
                '    command: ["python", "-m", "sentinel", "ejecutar-worker"]',
                "    deploy:",
                "      resources:",
                "        limits:",
                f"          memory: {scraper_memory_limit}",
                "",
            ]
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    from sentinel.configuracion.ajustes import get_settings

    settings = get_settings()
    path = Path(settings.workers_config_path)
    if not path.is_file():
        print(f"No existe {path}. Ejecuta repartir-paginas primero.", file=sys.stderr)
        sys.exit(1)

    data = json.loads(path.read_text(encoding="utf-8"))
    workers = data.get("workers") or {}
    scraper_ids = sorted(k for k in workers if k.startswith("scraper-vm-"))
    shared = bool(data.get("meta", {}).get("shared_fb_session"))

    out = ROOT / "despliegue/scraper/docker-compose.scrapers.yml"
    write_scrapers_compose(out, scraper_worker_ids=scraper_ids, shared_fb_session=shared)
    print(f"Generado {out} con {len(scraper_ids)} scrapers")


if __name__ == "__main__":
    main()
