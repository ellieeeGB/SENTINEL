import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from sentinel.almacenamiento.base_datos import AnalyticsDB, _sanitize_db_value
from sentinel.analisis.clasificador import CategoryClassifier
from sentinel.configuracion.ajustes import Settings
from sentinel.extraccion.mapeo_publicaciones import _image_urls_from_node
from sentinel.limpieza.normalizador import TextNormalizer


class NormalizerRegressionTests(unittest.TestCase):
    def test_clean_removes_nul_and_control_characters(self):
        text = TextNormalizer().clean("hola\x00 mundo\x07\nqueretaro")

        self.assertNotIn("\x00", text)
        self.assertNotIn("\x07", text)
        self.assertEqual(text, "hola mundo queretaro")


class NLPConfigRegressionTests(unittest.TestCase):
    def test_settings_use_distilbert_zero_shot_model(self):
        settings = Settings(_env_file=None)

        self.assertEqual(settings.min_delay_between_cycles_sec, 1800.0)
        self.assertEqual(
            settings.nlp_zero_shot_model,
            "AyoubChLin/distilbert-base-multilingual-cased-zeroshot-nli",
        )
        self.assertEqual(
            settings.nlp_zero_shot_hypothesis_template,
            "Este texto trata sobre {}.",
        )

    def test_classifier_passes_spanish_hypothesis_template_to_zero_shot_pipeline(self):
        calls = []
        classifier = CategoryClassifier(
            model_name="test-model",
            hypothesis_template="Tema: {}.",
        )
        classifier._classifier = lambda *args, **kwargs: (
            calls.append((args, kwargs))
            or {
                "labels": ["Balacera"],
                "scores": [0.9],
            }
        )

        classifier._classify_ml("disparos reportados en avenida principal")

        self.assertEqual(calls[0][1]["hypothesis_template"], "Tema: {}.")
        self.assertTrue(calls[0][1]["multi_label"])


class DatabaseUtilityRegressionTests(unittest.TestCase):
    def test_sanitize_db_value_removes_nested_nul_bytes(self):
        value = ("a\x00b", {"k": ["c\x00d"]})

        self.assertEqual(_sanitize_db_value(value), ("a b", {"k": ["c d"]}))


@unittest.skipUnless(
    os.getenv("RUN_POSTGRES_TESTS") == "1",
    "requiere PostgreSQL Sentinel local; exporta RUN_POSTGRES_TESTS=1 para ejecutarlos",
)
class DatabaseRegressionTests(unittest.TestCase):
    def setUp(self):
        db = AnalyticsDB(Settings(_env_file=None))
        with db._cursor() as cur:
            cur.execute("TRUNCATE publicaciones, staging_files RESTART IDENTITY CASCADE")

    def _settings(self, path: Path) -> Settings:
        return Settings(
            _env_file=None,
            lake_dir=str(path.parent / "lake"),
            staging_dir=str(path.parent / "staging"),
            media_download_enabled=False,
        )

    def test_release_stale_staging_makes_file_listable_again(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            staging = root / "staging"
            staging.mkdir()
            path = staging / "run.ready.jsonl"
            path.write_text("{}", encoding="utf-8")
            db = AnalyticsDB(self._settings(root / "sentinel.db"))
            old = (datetime.utcnow() - timedelta(minutes=90)).isoformat()

            with db._cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO staging_files (
                        archivo, estado, worker_id, run_id, ciclo_id,
                        bytes, attempt_count, creado_en, actualizado_en
                    ) VALUES (?, 'processing', 'w1', 'r1', NULL, 2, 1, ?, ?)
                    """,
                    (path.name, old, old),
                )

            self.assertEqual(db.list_unprocessed_staging_files(staging), [])
            self.assertEqual(db.release_stale_staging_files(older_than_minutes=60), 1)
            self.assertEqual(db.list_unprocessed_staging_files(staging), [path])

    def test_comment_scrape_query_respects_thresholds(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = AnalyticsDB(self._settings(root / "sentinel.db"))
            now = datetime.utcnow().isoformat()

            with db._cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO publicaciones (
                        id, enlace, contenido, categoria, severidad, comentarios,
                        engagement_total, actividad, estado_validacion,
                        fecha_registro, fecha_actualizacion
                    ) VALUES
                        ('low', 'https://facebook.com/posts/low', 'bajo', 'gobierno', 1, 0, 1, 'desconocido', 'activo', ?, ?),
                        ('sev', 'https://facebook.com/posts/sev', 'sev', 'trafico', 3, 0, 2, 'desconocido', 'activo', ?, ?),
                        ('com', 'https://facebook.com/posts/com', 'com', 'gobierno', 0, 5, 3, 'desconocido', 'activo', ?, ?)
                    """,
                    (now, now, now, now, now, now),
                )

            rows = db.list_posts_for_comment_scrape(
                limit=10,
                min_severity=2,
                min_comments=3,
            )

            self.assertEqual({row["id"] for row in rows}, {"sev", "com"})

    def test_save_images_ignores_non_image_facebook_urls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = AnalyticsDB(self._settings(root / "sentinel.db"))

            with db._cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO publicaciones (
                        id, contenido, categoria, fecha_registro, fecha_actualizacion
                    ) VALUES ('post-1', 'texto', 'trafico', '2026-01-01', '2026-01-01')
                    """
                )

            db._save_images(
                "post-1",
                [
                    "https://www.facebook.com/page/posts/12345",
                    "https://scontent.fmex10-1.fna.fbcdn.net/v/t39.30808-6/abc.jpg?stp=dst-jpg",
                    "https://scontent.fmex10-1.fna.fbcdn.net/v/t39.30808-1/avatar.jpg?stp=cp0_dst-jpg_s50x50_tt6",
                    "https://static.xx.fbcdn.net/rsrc.php/v4/yx/r/icon.png",
                ],
            )

            rows = db.get_media_for_post("post-1")
            self.assertEqual(len(rows), 1)
            self.assertEqual(
                rows[0]["source_url"],
                "https://scontent.fmex10-1.fna.fbcdn.net/v/t39.30808-6/abc.jpg?stp=dst-jpg",
            )
            self.assertEqual(rows[0]["archivo_local"], None)
            self.assertEqual(rows[0]["orden"], 1)


class GraphQLMapperRegressionTests(unittest.TestCase):
    def test_image_urls_from_node_keeps_only_direct_images(self):
        node = {
            "url": "https://www.facebook.com/page/posts/12345",
            "attachments": [
                {
                    "styles": {
                        "attachment": {
                            "media": {
                                "image": {
                                    "uri": "https://scontent.fmex10-1.fna.fbcdn.net/v/t39.30808-6/photo.webp?ccb=1"
                                }
                            }
                        }
                    }
                }
            ],
            "actor": {"url": "https://www.facebook.com/profile.php?id=123"},
            "profile": {
                "uri": "https://scontent.fmex10-1.fna.fbcdn.net/v/t39.30808-1/avatar.jpg?stp=cp0_dst-jpg_s50x50_tt6"
            },
        }

        self.assertEqual(
            _image_urls_from_node(node),
            ["https://scontent.fmex10-1.fna.fbcdn.net/v/t39.30808-6/photo.webp?ccb=1"],
        )


if __name__ == "__main__":
    unittest.main()
