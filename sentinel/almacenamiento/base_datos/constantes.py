from __future__ import annotations

import re

_SCHEMA_VERSION = 6


_IMAGE_URL_PATH = re.compile(r"\.(?:avif|gif|jpe?g|png|webp)(?:$|[?#])", re.IGNORECASE)


_SMALL_IMAGE_SIZE = re.compile(r"(?:^|[_&?=])s(\d{2,4})x(\d{2,4})(?:[_&]|$)", re.IGNORECASE)


_CTP_SIZE = re.compile(r"(?:^|[&?])ctp=s(\d{2,4})x(\d{2,4})(?:&|$)", re.IGNORECASE)


_VALUE_VIEWS = """
DROP VIEW IF EXISTS vista_publicaciones_completas;
CREATE VIEW vista_publicaciones_completas AS
SELECT
    pub.id,
    pag.nombre AS pagina,
    pag.categoria AS tipo_pagina,
    pub.autor,
    pub.categoria,
    pub.etiqueta,
    pub.severidad,
    pub.sentimiento,
    pub.sentimiento_comentarios,
    pub.actividad,
    pub.estado_validacion,
    pub.ubicacion,
    pub.municipio,
    pub.colonia,
    pub.vialidad,
    pub.zona,
    pub.ubicacion_confianza,
    pub.ubicacion_metodo,
    pub.confianza_clasificacion,
    pub.metodo_clasificacion,
    pub.calidad_score,
    pub.valor_analitico_score,
    pub.me_gusta,
    pub.comentarios,
    pub.compartidos,
    pub.reacciones,
    pub.engagement_total,
    pub.total_comentarios_analizados,
    pub.fecha_publicacion,
    pub.fecha_registro,
    pub.fecha_actualizacion,
    pub.enlace,
    pub.contenido
FROM publicaciones pub
LEFT JOIN paginas pag ON pag.id = pub.pagina_id;

DROP VIEW IF EXISTS vista_resumen_paginas;
CREATE VIEW vista_resumen_paginas AS
SELECT
    pag.id AS pagina_id,
    pag.nombre AS pagina,
    pag.categoria AS tipo_pagina,
    pag.activa,
    COUNT(pub.id) AS publicaciones,
    SUM(CASE WHEN date(pub.fecha_registro) >= date('now', '-6 days') THEN 1 ELSE 0 END) AS publicaciones_7_dias,
    COALESCE(MAX(pub.severidad), 0) AS severidad_maxima,
    ROUND(COALESCE(AVG(pub.severidad), 0), 2) AS severidad_promedio,
    COALESCE(SUM(pub.engagement_total), 0) AS interacciones,
    ROUND(COALESCE(AVG(pub.calidad_score), 0), 2) AS calidad_promedio,
    ROUND(COALESCE(AVG(pub.valor_analitico_score), 0), 2) AS valor_promedio,
    SUM(CASE WHEN pub.severidad >= 3 THEN 1 ELSE 0 END) AS publicaciones_relevantes,
    SUM(CASE WHEN pub.severidad >= 3 AND (pub.ubicacion IS NULL OR pub.ubicacion = '') THEN 1 ELSE 0 END) AS relevantes_sin_ubicacion,
    MAX(pub.fecha_registro) AS ultima_publicacion
FROM paginas pag
LEFT JOIN publicaciones pub ON pub.pagina_id = pag.id
GROUP BY pag.id;

DROP VIEW IF EXISTS vista_incidentes_recientes;
CREATE VIEW vista_incidentes_recientes AS
SELECT
    pub.id,
    pag.nombre AS pagina,
    pub.categoria,
    pub.etiqueta,
    pub.severidad,
    pub.ubicacion,
    pub.municipio,
    pub.colonia,
    pub.vialidad,
    pub.actividad,
    pub.engagement_total,
    pub.valor_analitico_score,
    pub.fecha_publicacion,
    pub.fecha_registro,
    pub.enlace,
    substr(pub.contenido, 1, 280) AS resumen
FROM publicaciones pub
LEFT JOIN paginas pag ON pag.id = pub.pagina_id
WHERE pub.severidad >= 3
ORDER BY pub.fecha_registro DESC, pub.severidad DESC, pub.engagement_total DESC;

DROP VIEW IF EXISTS vista_eventos_completos;
CREATE VIEW vista_eventos_completos AS
SELECT
    ev.id,
    ev.titulo,
    ev.categoria,
    ev.ubicacion,
    ev.estado,
    ev.severidad_max,
    ev.post_count AS publicaciones,
    ev.fuentes_count AS fuentes,
    ev.first_seen_at AS primer_registro,
    ev.last_seen_at AS ultimo_registro,
    ev.enlaces
FROM eventos ev
ORDER BY ev.last_seen_at DESC, ev.severidad_max DESC;

DROP VIEW IF EXISTS vista_estado_staging;
CREATE VIEW vista_estado_staging AS
SELECT
    estado,
    COUNT(*) AS archivos,
    COALESCE(SUM(bytes), 0) AS bytes,
    COALESCE(SUM(lineas), 0) AS lineas,
    COALESCE(SUM(posts_extraidos), 0) AS posts_extraidos,
    COALESCE(SUM(errores_json), 0) AS errores_json,
    COALESCE(SUM(errores_registro), 0) AS errores_registro,
    COALESCE(SUM(errores_extraccion), 0) AS errores_extraccion,
    MAX(actualizado_en) AS ultimo_cambio
FROM staging_files
GROUP BY estado;

DROP VIEW IF EXISTS vista_calidad_datos;
CREATE VIEW vista_calidad_datos AS
SELECT
    q.signal AS senal,
    q.severity AS severidad_senal,
    COUNT(*) AS publicaciones,
    MAX(q.actualizado_en) AS ultimo_registro
FROM data_quality_checks q
GROUP BY q.signal, q.severity
ORDER BY publicaciones DESC;

DROP VIEW IF EXISTS vista_tendencia_diaria_categoria;
CREATE VIEW vista_tendencia_diaria_categoria AS
SELECT
    date(pub.fecha_registro) AS fecha,
    pub.categoria,
    COUNT(*) AS publicaciones,
    COALESCE(MAX(pub.severidad), 0) AS severidad_maxima,
    ROUND(COALESCE(AVG(pub.severidad), 0), 2) AS severidad_promedio,
    COALESCE(SUM(pub.engagement_total), 0) AS interacciones,
    ROUND(COALESCE(AVG(pub.valor_analitico_score), 0), 2) AS valor_promedio
FROM publicaciones pub
GROUP BY date(pub.fecha_registro), pub.categoria
ORDER BY fecha DESC, publicaciones DESC;

DROP VIEW IF EXISTS vista_ubicaciones;
CREATE VIEW vista_ubicaciones AS
SELECT
    COALESCE(pub.municipio, 'sin_municipio') AS municipio,
    COALESCE(pub.ubicacion, 'sin_ubicacion') AS ubicacion,
    COUNT(*) AS publicaciones,
    SUM(CASE WHEN pub.severidad >= 3 THEN 1 ELSE 0 END) AS publicaciones_relevantes,
    COALESCE(MAX(pub.severidad), 0) AS severidad_maxima,
    ROUND(COALESCE(AVG(pub.ubicacion_confianza), 0), 2) AS confianza_promedio,
    COALESCE(SUM(pub.engagement_total), 0) AS interacciones,
    MAX(pub.fecha_registro) AS ultimo_registro
FROM publicaciones pub
GROUP BY COALESCE(pub.municipio, 'sin_municipio'), COALESCE(pub.ubicacion, 'sin_ubicacion')
ORDER BY publicaciones_relevantes DESC, publicaciones DESC;

DROP VIEW IF EXISTS vista_hashtags;
CREATE VIEW vista_hashtags AS
SELECT
    h.tag_normalized AS hashtag,
    h.semantic_bucket AS tema,
    COUNT(DISTINCT h.publicacion_id) AS publicaciones,
    COALESCE(MAX(pub.severidad), 0) AS severidad_maxima,
    COALESCE(SUM(pub.engagement_total), 0) AS interacciones,
    MAX(pub.fecha_registro) AS ultimo_registro
FROM post_hashtags h
LEFT JOIN publicaciones pub ON pub.id = h.publicacion_id
GROUP BY h.tag_normalized, h.semantic_bucket
ORDER BY publicaciones DESC, interacciones DESC;

DROP VIEW IF EXISTS vista_crecimiento_interacciones;
CREATE VIEW vista_crecimiento_interacciones AS
SELECT
    pub.id AS publicacion_id,
    pag.nombre AS pagina,
    pub.categoria,
    pub.severidad,
    pub.enlace,
    MIN(s.engagement_total) AS interacciones_minimas,
    MAX(s.engagement_total) AS interacciones_maximas,
    MAX(s.engagement_total) - MIN(s.engagement_total) AS crecimiento_interacciones,
    MIN(s.capturado_en) AS primer_snapshot,
    MAX(s.capturado_en) AS ultimo_snapshot
FROM engagement_snapshots s
JOIN publicaciones pub ON pub.id = s.publicacion_id
LEFT JOIN paginas pag ON pag.id = pub.pagina_id
GROUP BY pub.id
HAVING COUNT(*) >= 2
ORDER BY crecimiento_interacciones DESC, ultimo_snapshot DESC;
"""


_POSTGRES_RUNTIME_SQL = """
CREATE SEQUENCE IF NOT EXISTS paginas_id_seq OWNED BY paginas.id;
SELECT setval('paginas_id_seq', GREATEST((SELECT last_value FROM paginas_id_seq), COALESCE((SELECT MAX(id) FROM paginas), 0), 1), true);
ALTER TABLE paginas ALTER COLUMN id SET DEFAULT nextval('paginas_id_seq');

CREATE TABLE IF NOT EXISTS post_media (
    id TEXT PRIMARY KEY,
    publicacion_id TEXT NOT NULL,
    tipo TEXT NOT NULL DEFAULT 'image',
    source_url TEXT NOT NULL,
    archivo_local TEXT,
    storage_provider TEXT,
    bucket TEXT,
    object_key TEXT,
    object_url TEXT,
    content_type TEXT,
    size_bytes BIGINT,
    etag TEXT,
    uploaded_at TEXT,
    width BIGINT,
    height BIGINT,
    orden BIGINT DEFAULT 0,
    metodo TEXT NOT NULL,
    confidence DOUBLE PRECISION DEFAULT 0.5,
    creado_en TEXT NOT NULL,
    actualizado_en TEXT NOT NULL,
    CONSTRAINT ux_post_media_publicacion_source UNIQUE(publicacion_id, source_url)
);
ALTER TABLE post_media ADD COLUMN IF NOT EXISTS storage_provider TEXT;
ALTER TABLE post_media ADD COLUMN IF NOT EXISTS bucket TEXT;
ALTER TABLE post_media ADD COLUMN IF NOT EXISTS object_key TEXT;
ALTER TABLE post_media ADD COLUMN IF NOT EXISTS object_url TEXT;
ALTER TABLE post_media ADD COLUMN IF NOT EXISTS content_type TEXT;
ALTER TABLE post_media ADD COLUMN IF NOT EXISTS size_bytes BIGINT;
ALTER TABLE post_media ADD COLUMN IF NOT EXISTS etag TEXT;
ALTER TABLE post_media ADD COLUMN IF NOT EXISTS uploaded_at TEXT;
CREATE INDEX IF NOT EXISTS idx_post_media_publicacion ON post_media(publicacion_id);
CREATE INDEX IF NOT EXISTS idx_post_media_metodo ON post_media(metodo);

CREATE SEQUENCE IF NOT EXISTS ciclos_id_seq OWNED BY ciclos.id;
SELECT setval('ciclos_id_seq', GREATEST((SELECT last_value FROM ciclos_id_seq), COALESCE((SELECT MAX(id) FROM ciclos), 0), 1), true);
ALTER TABLE ciclos ALTER COLUMN id SET DEFAULT nextval('ciclos_id_seq');

CREATE SEQUENCE IF NOT EXISTS engagement_snapshots_id_seq OWNED BY engagement_snapshots.id;
SELECT setval('engagement_snapshots_id_seq', GREATEST((SELECT last_value FROM engagement_snapshots_id_seq), COALESCE((SELECT MAX(id) FROM engagement_snapshots), 0), 1), true);
ALTER TABLE engagement_snapshots ALTER COLUMN id SET DEFAULT nextval('engagement_snapshots_id_seq');

CREATE SEQUENCE IF NOT EXISTS pipeline_errors_id_seq OWNED BY pipeline_errors.id;
SELECT setval('pipeline_errors_id_seq', GREATEST((SELECT last_value FROM pipeline_errors_id_seq), COALESCE((SELECT MAX(id) FROM pipeline_errors), 0), 1), true);
ALTER TABLE pipeline_errors ALTER COLUMN id SET DEFAULT nextval('pipeline_errors_id_seq');

CREATE UNIQUE INDEX IF NOT EXISTS ux_paginas_url_facebook ON paginas(url_facebook);
CREATE UNIQUE INDEX IF NOT EXISTS ux_publicaciones_id_facebook ON publicaciones(id_facebook) WHERE id_facebook IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS ux_publicaciones_enlace ON publicaciones(enlace) WHERE enlace IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS ux_post_entities_pub_text_label ON post_entities(publicacion_id, text, label);
CREATE UNIQUE INDEX IF NOT EXISTS ux_post_hashtags_pub_tag ON post_hashtags(publicacion_id, tag_normalized);
CREATE UNIQUE INDEX IF NOT EXISTS ux_ciclos_run_id ON ciclos(run_id);
"""
