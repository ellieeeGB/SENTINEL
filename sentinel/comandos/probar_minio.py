from __future__ import annotations

from pathlib import Path

from sentinel.almacenamiento.almacen_imagenes import MediaStorage
from sentinel.configuracion.ajustes import get_settings


def main() -> None:
    settings = get_settings()
    storage = MediaStorage(settings)
    if not storage.enabled:
        raise SystemExit(
            f"MEDIA_STORAGE_BACKEND={settings.media_storage_backend!r}; debe ser 'minio'"
        )

    tmp = Path(settings.lake_dir) / "media" / "_health_minio.txt"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text("sentinel minio ok\n", encoding="utf-8")

    stored = storage.upload_file(
        publicacion_id="_health",
        source_url="https://sentinel.local/_health_minio.txt",
        local_path=tmp,
        order=0,
    )
    if not stored:
        raise SystemExit("No se pudo subir archivo de prueba a MinIO")

    print("OK")
    print(f"bucket={stored.bucket}")
    print(f"object_key={stored.object_key}")
    print(f"object_url={stored.object_url}")
    print(f"size_bytes={stored.size_bytes}")


if __name__ == "__main__":
    main()
