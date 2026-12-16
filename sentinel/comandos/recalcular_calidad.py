from __future__ import annotations

import argparse

from sentinel.almacenamiento.base_datos import get_analytics_db
from sentinel.configuracion.ajustes import get_settings


def main() -> None:
    parser = argparse.ArgumentParser(description="Recalcula calidad de datos y refresca vistas")
    parser.add_argument("--limit", type=int, default=0, help="Máximo de posts (0 = todos)")
    parser.add_argument(
        "--trend-days", type=int, default=30, help="Ventana para rollups analíticos"
    )
    args = parser.parse_args()

    settings = get_settings()
    db = get_analytics_db(settings)
    processed = db.recalcular_calidad_datos_checks(
        limit=args.limit,
        min_confidence=settings.nlp_min_confidence,
        min_content_length=settings.nlp_min_content_length,
    )
    rollups = db.refresh_analytic_rollups(days=args.trend_days)
    print(f"Publicaciones evaluadas: {processed}")
    print(f"Vistas analíticas verificadas: {rollups.get('vistas', 0)}")
    print("Resumen de calidad:")
    for row in db.data_quality_summary(limit=20):
        print(f"  {row['severity']:7} {row['signal']:35} {row['publicaciones']:6} posts")


if __name__ == "__main__":
    main()
