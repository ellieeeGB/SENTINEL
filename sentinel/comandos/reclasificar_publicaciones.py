from __future__ import annotations

import argparse
from collections import Counter

from sentinel.almacenamiento.base_datos import get_analytics_db
from sentinel.analisis.clasificador import CategoryClassifier
from sentinel.analisis.clasificador_por_reglas import classify_by_rules
from sentinel.analisis.severidad import SeverityScorer
from sentinel.configuracion.ajustes import get_settings
from sentinel.extraccion.modelos import EngagementMetrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Reclasificar publicaciones en PostgreSQL")
    parser.add_argument("--apply", action="store_true", help="Guardar cambios en BD")
    parser.add_argument("--limit", type=int, default=0, help="Máximo de filas (0 = todas)")
    parser.add_argument(
        "--rules-only",
        action="store_true",
        help="Solo reglas + contexto (rápido, sin modelo ML)",
    )
    args = parser.parse_args()

    settings = get_settings()
    db = get_analytics_db(settings)
    clf = CategoryClassifier() if not args.rules_only else None
    severity = SeverityScorer()
    empty_metrics = EngagementMetrics()

    rows = db.query(
        "SELECT id, contenido, categoria, etiqueta, severidad FROM publicaciones ORDER BY fecha_registro DESC"
    )
    if args.limit:
        rows = rows[: args.limit]

    changes: list[tuple[str, str, str, str, str]] = []
    old_dist = Counter(r["categoria"] for r in rows)
    new_dist: Counter[str] = Counter()

    for row in rows:
        text = (row["contenido"] or "").strip()
        if len(text) < 10:
            continue
        if clf:
            cat, label, conf, _method, _ = clf.classify(text)
        else:
            cat, label, conf, _ = classify_by_rules(text)
        sev = severity.score(text=text, category=cat, confidence=conf, metrics=empty_metrics)
        new_dist[cat.value] += 1

        if cat.value != row["categoria"]:
            changes.append(
                (row["id"], row["categoria"], cat.value, (row["etiqueta"] or "")[:40], label[:40])
            )
            if args.apply:
                db.update_classification(
                    row["id"],
                    categoria=cat.value,
                    etiqueta=label,
                    severidad=sev.level,
                )

    print(f"Publicaciones analizadas: {len(rows)}")
    print(f"Cambios de categoría: {len(changes)}")
    if args.apply:
        print("(guardado en BD)")
    else:
        print("(vista previa — usa --apply para guardar)")

    print("\n=== Antes (top 15) ===")
    for cat, n in old_dist.most_common(15):
        print(f"  {n:4d}  {cat}")

    print("\n=== Después (top 15) ===")
    for cat, n in new_dist.most_common(15):
        print(f"  {n:4d}  {cat}")

    print("\n=== Ejemplos de corrección (máx 25) ===")
    for pid, old, new, old_l, new_l in changes[:25]:
        print(f"  {old:18} -> {new:18} | {old_l} -> {new_l}")

    if len(changes) > 25:
        print(f"  ... y {len(changes) - 25} más")


if __name__ == "__main__":
    main()
