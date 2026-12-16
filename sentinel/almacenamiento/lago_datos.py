import json
import logging
from pathlib import Path
from typing import Any

from sentinel.almacenamiento.reacciones import engagement_total
from sentinel.configuracion.ajustes import Settings
from sentinel.validacion.esquemas import ProcessedPost

logger = logging.getLogger(__name__)


class DataLakeStore:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.silver_dir = Path(settings.lake_dir) / "silver" / "posts"
        self.silver_dir.mkdir(parents=True, exist_ok=True)
        self._batch: list[dict[str, Any]] = []

    def append_post(self, post: ProcessedPost) -> None:
        eng = engagement_total(
            post.metrics_likes,
            post.metrics_comments,
            post.metrics_shares,
            post.metrics_reactions,
        )
        row = {
            "id": post.post_id,
            "enlace": post.permalink,
            "autor": post.author_display,
            "pagina_id": post.pagina_id,
            "contenido": post.content,
            "categoria": post.classification.category.value,
            "etiqueta": post.classification.label_es,
            "sentimiento": post.sentiment.label,
            "severidad": post.severity.level,
            "actividad": post.actividad,
            "ubicacion": post.ubicacion,
            "engagement_total": eng,
            "fecha_publicacion": post.published_at.isoformat() if post.published_at else None,
            "fecha_registro": post.scraped_at.isoformat(),
        }
        self._batch.append(row)

    def flush_run(self, run_id: str) -> Path | None:
        if not self._batch:
            return None

        partition = self.silver_dir / f"run_id={run_id}"
        partition.mkdir(parents=True, exist_ok=True)
        parquet_path = partition / "posts.parquet"

        try:
            import pyarrow as pa
            import pyarrow.parquet as pq

            table = pa.Table.from_pylist(self._batch)
            pq.write_table(table, parquet_path)
            logger.info("Lake: %d publicaciones en %s", len(self._batch), parquet_path)
        except ImportError:
            jsonl_path = partition / "posts.jsonl"
            with jsonl_path.open("w", encoding="utf-8") as handle:
                for row in self._batch:
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            parquet_path = jsonl_path

        self._batch.clear()
        return parquet_path
