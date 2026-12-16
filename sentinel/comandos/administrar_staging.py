from __future__ import annotations

import argparse
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from sentinel.almacenamiento.base_datos import AnalyticsDB, get_analytics_db
from sentinel.configuracion.ajustes import get_settings


def _print_table(rows: list[dict[str, Any]], columns: list[str]) -> None:
    if not rows:
        print("Sin registros")
        return
    widths = {
        col: max(len(col), *(len(_format_cell(row.get(col))) for row in rows)) for col in columns
    }
    header = "  ".join(col.ljust(widths[col]) for col in columns)
    print(header)
    print("  ".join("-" * widths[col] for col in columns))
    for row in rows:
        print("  ".join(_format_cell(row.get(col)).ljust(widths[col]) for col in columns))


def _format_cell(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).replace("\n", " ")
    return text[:117] + "..." if len(text) > 120 else text


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Inspección y reparación controlada de staging SENTINEL"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("summary", help="Resumen por estado de staging_files")
    sub.add_parser("status", help="Alias de summary")

    list_cmd = sub.add_parser("list", help="Lista archivos staging registrados")
    list_cmd.add_argument(
        "--status",
        choices=["ready", "processing", "completed", "failed"],
        help="Filtrar por estado",
    )
    list_cmd.add_argument("--limit", type=int, default=50, help="Máximo de filas")

    errors_cmd = sub.add_parser("errors", help="Lista errores recientes de pipeline")
    errors_cmd.add_argument("--archivo", help="Filtrar por nombre de archivo")
    errors_cmd.add_argument("--limit", type=int, default=50, help="Máximo de filas")

    error_summary_cmd = sub.add_parser("error-summary", help="Agrupa errores por etapa y tipo")
    error_summary_cmd.add_argument("--limit", type=int, default=50, help="Máximo de filas")

    retry_cmd = sub.add_parser(
        "retry-failed", help="Regresa archivos failed a ready para reprocesar"
    )
    retry_cmd.add_argument("--archivo", help="Reintentar solo este archivo")
    retry_cmd.add_argument(
        "--include-maxed",
        action="store_true",
        help="Incluye archivos que agotaron STAGING_MAX_RETRIES",
    )

    release_cmd = sub.add_parser("release-stale", help="Libera archivos processing atorados")
    release_cmd.add_argument(
        "--minutes",
        type=int,
        default=60,
        help="Edad mínima en minutos desde actualizado_en",
    )

    archive_cmd = sub.add_parser(
        "archive-completed",
        help="Mueve archivos completed desde staging/ a staging/archive/YYYYMMDD/",
    )
    archive_cmd.add_argument("--limit", type=int, default=500, help="Máximo de archivos")
    archive_cmd.add_argument(
        "--dry-run",
        action="store_true",
        help="Muestra lo que movería sin tocar archivos",
    )

    return parser


def _archive_completed_files(
    db: AnalyticsDB,
    staging_dir: Path,
    *,
    limit: int,
    dry_run: bool,
) -> int:
    rows = db.list_staging_files(status="completed", limit=limit)
    archive_dir = staging_dir / "archive" / datetime.utcnow().strftime("%Y%m%d")
    moved = 0
    for row in rows:
        archivo = row.get("archivo")
        if not archivo:
            continue
        source = staging_dir / str(archivo)
        if not source.is_file():
            continue
        target = archive_dir / source.name
        if target.exists():
            target = (
                archive_dir / f"{source.stem}-{datetime.utcnow().strftime('%H%M%S')}{source.suffix}"
            )
        print(f"{'DRY ' if dry_run else ''}{source} -> {target}")
        moved += 1
        if dry_run:
            continue
        archive_dir.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(target))
    return moved


def main() -> None:
    args = _build_parser().parse_args()
    settings = get_settings()
    db = get_analytics_db(settings)

    if args.command in {"summary", "status"}:
        _print_table(
            db.staging_status_summary(),
            [
                "estado",
                "archivos",
                "bytes_total",
                "lineas_total",
                "posts_total",
                "errores_json",
                "errores_registro",
                "errores_extraccion",
                "ultimo_cambio",
            ],
        )
        return

    if args.command == "list":
        _print_table(
            db.list_staging_files(status=args.status, limit=args.limit),
            [
                "archivo",
                "estado",
                "worker_id",
                "run_id",
                "ciclo_id",
                "bytes",
                "lineas",
                "posts_extraidos",
                "errores_json",
                "errores_registro",
                "errores_extraccion",
                "attempt_count",
                "last_error",
                "detalle",
                "actualizado_en",
            ],
        )
        return

    if args.command == "errors":
        _print_table(
            db.list_pipeline_errors(archivo=args.archivo, limit=args.limit),
            [
                "id",
                "archivo",
                "linea",
                "etapa",
                "error_tipo",
                "mensaje",
                "worker_id",
                "ciclo_id",
                "creado_en",
            ],
        )
        return

    if args.command == "error-summary":
        _print_table(
            db.pipeline_error_summary(limit=args.limit),
            ["etapa", "error_tipo", "ocurrencias", "ultimo_error"],
        )
        return

    if args.command == "retry-failed":
        changed = db.retry_failed_staging_files(
            archivo=args.archivo,
            include_maxed=args.include_maxed,
            max_retries=settings.staging_max_retries,
        )
        print(f"Archivos devueltos a ready: {changed}")
        return

    if args.command == "release-stale":
        changed = db.release_stale_staging_files(older_than_minutes=args.minutes)
        print(f"Archivos liberados: {changed}")
        return

    if args.command == "archive-completed":
        moved = _archive_completed_files(
            db,
            Path(settings.staging_dir),
            limit=args.limit,
            dry_run=args.dry_run,
        )
        action = "detectados" if args.dry_run else "archivados"
        print(f"Archivos completed {action}: {moved}")
        return


if __name__ == "__main__":
    main()
