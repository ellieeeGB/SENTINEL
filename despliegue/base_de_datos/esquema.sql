CREATE TABLE IF NOT EXISTS paginas (
    id BIGSERIAL PRIMARY KEY,
    nombre TEXT NOT NULL,
    url_facebook TEXT NOT NULL UNIQUE,
    url_web TEXT,
    categoria TEXT,
    activa BIGINT NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_paginas_activa ON paginas(activa);

CREATE TABLE IF NOT EXISTS ciclos (
    id BIGSERIAL PRIMARY KEY,
    run_id TEXT NOT NULL UNIQUE,
    worker_id TEXT NOT NULL,
    modo TEXT NOT NULL,
    estado TEXT NOT NULL,
    paginas_asignadas TEXT,
    inicio TEXT NOT NULL,
    fin TEXT,
    metricas TEXT,
    detalle TEXT
);
CREATE INDEX IF NOT EXISTS idx_ciclos_worker ON ciclos(worker_id);
CREATE INDEX IF NOT EXISTS idx_ciclos_inicio ON ciclos(inicio);

CREATE TABLE IF NOT EXISTS publicaciones (
    id TEXT PRIMARY KEY,
    id_facebook TEXT UNIQUE,
    enlace TEXT UNIQUE,
    pagina_id BIGINT REFERENCES paginas(id),
    autor TEXT,
    contenido TEXT NOT NULL,
    categoria TEXT NOT NULL,
    etiqueta TEXT,
    sentimiento TEXT,
    severidad BIGINT DEFAULT 0,
    me_gusta BIGINT DEFAULT 0,
    comentarios BIGINT DEFAULT 0,
    compartidos BIGINT DEFAULT 0,
    reacciones BIGINT DEFAULT 0,
    reaccion_me_gusta BIGINT DEFAULT 0,
    reaccion_me_encanta BIGINT DEFAULT 0,
    reaccion_me_importa BIGINT DEFAULT 0,
    reaccion_me_divierte BIGINT DEFAULT 0,
    reaccion_me_enoja BIGINT DEFAULT 0,
    reaccion_me_entristece BIGINT DEFAULT 0,
    reaccion_me_asombra BIGINT DEFAULT 0,
    engagement_total BIGINT DEFAULT 0,
    ubicacion TEXT,
    ubicacion_confianza DOUBLE PRECISION,
    ubicacion_metodo TEXT,
    municipio TEXT,
    colonia TEXT,
    vialidad TEXT,
    zona TEXT,
    calidad_score DOUBLE PRECISION,
    valor_analitico_score DOUBLE PRECISION,
    actividad TEXT NOT NULL DEFAULT 'desconocido',
    fecha_publicacion TEXT,
    fecha_registro TEXT NOT NULL,
    fecha_actualizacion TEXT NOT NULL,
    fecha_ultima_revision TEXT,
    total_comentarios_analizados BIGINT DEFAULT 0,
    comentarios_positivos BIGINT DEFAULT 0,
    comentarios_negativos BIGINT DEFAULT 0,
    comentarios_neutros BIGINT DEFAULT 0,
    sentimiento_comentarios TEXT DEFAULT 'neutral',
    estado_validacion TEXT NOT NULL DEFAULT 'activo',
    factores_severidad TEXT,
    confianza_clasificacion DOUBLE PRECISION,
    metodo_clasificacion TEXT,
    scores_clasificacion TEXT,
    worker_id TEXT,
    ultimo_ciclo_id BIGINT REFERENCES ciclos(id)
);
CREATE INDEX IF NOT EXISTS idx_pub_fecha ON publicaciones(fecha_registro);
CREATE INDEX IF NOT EXISTS idx_pub_categoria ON publicaciones(categoria);
CREATE INDEX IF NOT EXISTS idx_pub_actividad ON publicaciones(actividad);
CREATE INDEX IF NOT EXISTS idx_pub_pagina ON publicaciones(pagina_id);
CREATE INDEX IF NOT EXISTS idx_pub_cat_sev_fecha ON publicaciones(categoria, severidad, fecha_registro);
CREATE INDEX IF NOT EXISTS idx_pub_ubicacion ON publicaciones(ubicacion);
CREATE INDEX IF NOT EXISTS idx_pub_municipio ON publicaciones(municipio);
CREATE INDEX IF NOT EXISTS idx_pub_valor ON publicaciones(valor_analitico_score);

CREATE TABLE IF NOT EXISTS comentarios (
    id TEXT PRIMARY KEY,
    publicacion_id TEXT NOT NULL REFERENCES publicaciones(id),
    autor TEXT,
    contenido TEXT NOT NULL,
    sentimiento TEXT,
    fecha TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_com_pub ON comentarios(publicacion_id);

CREATE TABLE IF NOT EXISTS engagement_snapshots (
    id BIGSERIAL PRIMARY KEY,
    publicacion_id TEXT NOT NULL REFERENCES publicaciones(id),
    ciclo_id BIGINT REFERENCES ciclos(id),
    worker_id TEXT NOT NULL,
    me_gusta BIGINT DEFAULT 0,
    comentarios BIGINT DEFAULT 0,
    compartidos BIGINT DEFAULT 0,
    reacciones BIGINT DEFAULT 0,
    engagement_total BIGINT DEFAULT 0,
    capturado_en TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_snap_pub ON engagement_snapshots(publicacion_id);
CREATE INDEX IF NOT EXISTS idx_snap_ciclo ON engagement_snapshots(ciclo_id);

CREATE TABLE IF NOT EXISTS post_entities (
    id TEXT PRIMARY KEY,
    publicacion_id TEXT NOT NULL REFERENCES publicaciones(id),
    text TEXT NOT NULL,
    label TEXT NOT NULL,
    start_pos BIGINT DEFAULT 0,
    end_pos BIGINT DEFAULT 0,
    creado_en TEXT NOT NULL,
    UNIQUE(publicacion_id, text, label)
);
CREATE INDEX IF NOT EXISTS idx_entities_publicacion ON post_entities(publicacion_id);
CREATE INDEX IF NOT EXISTS idx_entities_label_text ON post_entities(label, text);

CREATE TABLE IF NOT EXISTS post_hashtags (
    id TEXT PRIMARY KEY,
    publicacion_id TEXT NOT NULL REFERENCES publicaciones(id),
    tag TEXT NOT NULL,
    tag_normalized TEXT NOT NULL,
    semantic_bucket TEXT NOT NULL DEFAULT 'unknown',
    confidence DOUBLE PRECISION DEFAULT 0.5,
    creado_en TEXT NOT NULL,
    UNIQUE(publicacion_id, tag_normalized)
);
CREATE INDEX IF NOT EXISTS idx_hashtags_publicacion ON post_hashtags(publicacion_id);
CREATE INDEX IF NOT EXISTS idx_hashtags_tag ON post_hashtags(tag_normalized);
CREATE INDEX IF NOT EXISTS idx_hashtags_bucket ON post_hashtags(semantic_bucket);

CREATE TABLE IF NOT EXISTS data_quality_checks (
    publicacion_id TEXT NOT NULL REFERENCES publicaciones(id),
    signal TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'info',
    source TEXT NOT NULL DEFAULT 'validation',
    detail TEXT,
    worker_id TEXT,
    ciclo_id BIGINT REFERENCES ciclos(id),
    creado_en TEXT NOT NULL,
    actualizado_en TEXT NOT NULL,
    PRIMARY KEY (publicacion_id, signal)
);
CREATE INDEX IF NOT EXISTS idx_quality_signal ON data_quality_checks(signal);
CREATE INDEX IF NOT EXISTS idx_quality_severity ON data_quality_checks(severity);
CREATE INDEX IF NOT EXISTS idx_quality_ciclo ON data_quality_checks(ciclo_id);

CREATE TABLE IF NOT EXISTS post_media (
    id TEXT PRIMARY KEY,
    publicacion_id TEXT NOT NULL REFERENCES publicaciones(id),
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
    UNIQUE(publicacion_id, source_url)
);
CREATE INDEX IF NOT EXISTS idx_post_media_publicacion ON post_media(publicacion_id);
CREATE INDEX IF NOT EXISTS idx_post_media_metodo ON post_media(metodo);

CREATE TABLE IF NOT EXISTS eventos (
    id TEXT PRIMARY KEY,
    categoria TEXT NOT NULL,
    titulo TEXT NOT NULL,
    ubicacion TEXT,
    estado TEXT NOT NULL DEFAULT 'activo',
    severidad_max BIGINT DEFAULT 0,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    post_count BIGINT DEFAULT 0,
    fuentes_count BIGINT DEFAULT 0,
    paginas_ids TEXT DEFAULT '[]',
    enlaces TEXT DEFAULT '[]',
    creado_en TEXT NOT NULL,
    actualizado_en TEXT NOT NULL,
    ultimo_ciclo_id BIGINT REFERENCES ciclos(id)
);
CREATE INDEX IF NOT EXISTS idx_eventos_categoria_seen ON eventos(categoria, last_seen_at);
CREATE INDEX IF NOT EXISTS idx_eventos_ubicacion ON eventos(ubicacion);
CREATE INDEX IF NOT EXISTS idx_eventos_estado ON eventos(estado);

CREATE TABLE IF NOT EXISTS evento_publicaciones (
    evento_id TEXT NOT NULL REFERENCES eventos(id),
    publicacion_id TEXT NOT NULL REFERENCES publicaciones(id),
    match_method TEXT NOT NULL DEFAULT 'heuristic_v1',
    linked_at TEXT NOT NULL,
    PRIMARY KEY (evento_id, publicacion_id)
);
CREATE INDEX IF NOT EXISTS idx_evento_pub_publicacion ON evento_publicaciones(publicacion_id);

CREATE TABLE IF NOT EXISTS staging_files (
    archivo TEXT PRIMARY KEY,
    estado TEXT NOT NULL DEFAULT 'ready',
    worker_id TEXT,
    run_id TEXT,
    ciclo_id BIGINT REFERENCES ciclos(id),
    bytes BIGINT DEFAULT 0,
    lineas BIGINT DEFAULT 0,
    posts_extraidos BIGINT DEFAULT 0,
    errores_json BIGINT DEFAULT 0,
    errores_registro BIGINT DEFAULT 0,
    errores_extraccion BIGINT DEFAULT 0,
    attempt_count BIGINT DEFAULT 0,
    creado_en TEXT NOT NULL,
    actualizado_en TEXT NOT NULL,
    last_error TEXT,
    detalle TEXT
);
CREATE INDEX IF NOT EXISTS idx_staging_files_estado ON staging_files(estado);
CREATE INDEX IF NOT EXISTS idx_staging_files_run ON staging_files(run_id);

CREATE TABLE IF NOT EXISTS pipeline_errors (
    id BIGSERIAL PRIMARY KEY,
    run_id TEXT,
    worker_id TEXT,
    ciclo_id BIGINT REFERENCES ciclos(id),
    archivo TEXT,
    linea BIGINT,
    etapa TEXT NOT NULL,
    error_tipo TEXT NOT NULL,
    mensaje TEXT,
    payload_preview TEXT,
    creado_en TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pipeline_errors_ciclo ON pipeline_errors(ciclo_id);
CREATE INDEX IF NOT EXISTS idx_pipeline_errors_archivo ON pipeline_errors(archivo);
CREATE INDEX IF NOT EXISTS idx_pipeline_errors_etapa ON pipeline_errors(etapa);

CREATE TABLE IF NOT EXISTS metricas_diarias (
    fecha TEXT NOT NULL,
    categoria TEXT NOT NULL,
    total_publicaciones BIGINT DEFAULT 0,
    total_me_gusta BIGINT DEFAULT 0,
    total_reacciones BIGINT DEFAULT 0,
    total_comentarios BIGINT DEFAULT 0,
    total_compartidos BIGINT DEFAULT 0,
    severidad_promedio DOUBLE PRECISION DEFAULT 0,
    severidad_maxima BIGINT DEFAULT 0,
    total_comentarios_analizados BIGINT DEFAULT 0,
    comentarios_positivos BIGINT DEFAULT 0,
    comentarios_negativos BIGINT DEFAULT 0,
    comentarios_neutros BIGINT DEFAULT 0,
    PRIMARY KEY (fecha, categoria)
);
