from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    project_name: str = "Sentinel"
    environment: str = "development"

    fb_state_path: str = "data/lake/session/fb_state.json"
    fb_session_pool: str = ""
    fb_session_block_cooldown_sec: float = 1800.0
    staging_dir: str = "data/staging"
    lake_dir: str = "data/lake"
    paginas_excel_path: str = "data/paginas_oficiales.xlsx"
    media_download_enabled: bool = False
    media_max_images_per_post: int = 3
    media_download_timeout_sec: float = 12.0
    media_storage_backend: str = "local"
    minio_endpoint: str = "http://localhost:9000"
    minio_internal_endpoint: str = "http://minio:9000"
    minio_public_endpoint: str = "http://localhost:9000"
    minio_bucket: str = "sentinel-media"
    minio_access_key: str = "sentinel_minio"
    minio_secret_key: str = ""
    minio_secure: bool = False
    postgres_host: str = "localhost"
    postgres_port: int = 5433
    postgres_db: str = "sentinel"
    postgres_user: str = "sentinel"
    postgres_password: str = ""

    worker_id: str = "local"
    worker_mode: str = "full"
    pagina_ids: str = ""
    pagina_id_min: int = 0
    pagina_id_max: int = 0
    workers_config_path: str = "data/trabajadores.json"
    persist_discarded: bool = False
    revision_interval_hours: int = 6


    dedup_lookback_days: int = 14
    scrape_headless: bool = True
    scrape_slow_mo_ms: int = 0
    min_delay_between_profiles_sec: float = 45.0
    min_delay_between_cycles_sec: float = 1800.0
    smart_scroll_max_passes: int = 30
    smart_scroll_idle_limit: int = 3
    graphql_max_staging_payload_bytes: int = 2_000_000
    session_invalid_backoff_sec: float = 300.0
    stale_cycle_after_minutes: int = 120
    staging_processing_ttl_minutes: int = 60
    staging_max_retries: int = 3
    archive_completed_staging: bool = True

    nlp_min_confidence: float = 0.55
    nlp_min_content_length: int = 20
    nlp_zero_shot_model: str = "AyoubChLin/distilbert-base-multilingual-cased-zeroshot-nli"
    nlp_zero_shot_hypothesis_template: str = "Este texto trata sobre {}."

    sentiment_ml_enabled: bool = True
    sentiment_ml_blend_weight: float = 0.75

    comment_scrape_enabled: bool = True
    comment_min_post_severity: int = 0
    comment_min_reported_count: int = 1
    comment_max_per_post: int = 50
    comment_max_posts_per_cycle: int = 25
    comment_scroll_passes: int = 4
    comment_delay_sec: float = 8.0

    fuentes_api_url: str = ""
    fuentes_api_token: str = ""
    fuentes_api_verify_ssl: bool = False
    fuentes_api_timeout_sec: float = 30.0
    fuentes_api_state_path: str = "data/lake/fuentes_api_sync.json"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
