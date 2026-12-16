from __future__ import annotations

import argparse
import logging
from pathlib import Path


from sentinel.almacenamiento.almacen_imagenes import MediaStorage
from sentinel.almacenamiento.base_datos import get_analytics_db
from sentinel.configuracion.ajustes import get_settings


def main() -> None:
    parser = argparse.ArgumentParser(description="Migra archivos locales de post_media a MinIO")
    parser.add_argument("--limit", type=int, default=100, help="Máximo de filas a intentar")
    parser.add_argument("--dry-run", action="store_true", help="Solo muestra qué subiría")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    settings = get_settings()
    db = get_analytics_db(settings)
    storage = MediaStorage(settings)
    if not storage.enabled:
        raise SystemExit("MEDIA_STORAGE_BACKEND debe ser minio")

    rows = db.list_media_pending_upload(limit=args.limit)
    print(f"Pendientes: {len(rows)}")
    uploaded = 0
    skipped = 0
    for row in rows:
        path = row.get("archivo_local")
        if not path or not Path(path).is_file():
            skipped += 1
            print(f"SKIP sin archivo: {row['id']} {path}")
            continue
        print(f"UPLOAD {row['publicacion_id']} orden={row.get('orden')} {path}")
        if args.dry_run:
            continue
        stored = storage.upload_file(
            publicacion_id=row["publicacion_id"],
            source_url=row["source_url"],
            local_path=path,
            order=int(row.get("orden") or 0),
        )
        if not stored:
            skipped += 1
            continue
        db.update_media_storage(row["id"], stored)
        uploaded += 1

    print(f"Subidas: {uploaded}")
    print(f"Omitidas: {skipped}")


if __name__ == "__main__":
    main()
