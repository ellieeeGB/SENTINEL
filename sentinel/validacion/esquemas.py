from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field

from sentinel.configuracion.taxonomia import PostCategory


class PostStatus(str, Enum):
    ACTIVE = "activo"
    NOISE = "ruido"
    REJECTED = "rechazado"


class ClassificationResult(BaseModel):
    category: PostCategory
    label_es: str
    confidence: float
    method: str = "unknown"
    scores_top3: dict[str, float] = Field(default_factory=dict)


class SentimentResult(BaseModel):
    label: str


class SeverityResult(BaseModel):
    level: int = Field(ge=0, le=5)
    factores: dict = Field(default_factory=dict)


class EntityRecord(BaseModel):
    text: str
    label: str
    start: int = 0
    end: int = 0


class HashtagRecord(BaseModel):
    tag: str
    tag_normalized: str
    semantic_bucket: str = "unknown"
    confidence: float = 0.5


class CommentRecord(BaseModel):
    comment_id: str
    post_id: str
    author_display: str | None = None
    content: str
    sentiment: str
    scraped_at: datetime = Field(default_factory=datetime.utcnow)


class CommentSummary(BaseModel):
    post_id: str
    scraped_count: int = 0
    positive: int = 0
    negative: int = 0
    neutral: int = 0
    dominant_sentiment: str = "neutral"


class ProcessedPost(BaseModel):
    post_id: str
    platform: str = "facebook"
    permalink: str | None = None
    platform_post_id: str | None = None

    pagina_id: int | None = None
    author_display: str | None = None

    published_at: datetime | None = None
    scraped_at: datetime = Field(default_factory=datetime.utcnow)

    content: str
    language: str = "es"
    ubicacion: str | None = None
    ubicacion_confianza: float | None = None
    ubicacion_metodo: str | None = None
    municipio: str | None = None
    colonia: str | None = None
    vialidad: str | None = None
    zona: str | None = None
    calidad_score: float | None = None
    valor_analitico_score: float | None = None
    image_urls: list[str] = Field(default_factory=list)
    image_local_paths: dict[str, str] = Field(default_factory=dict)
    entities: list[EntityRecord] = Field(default_factory=list)
    hashtags: list[HashtagRecord] = Field(default_factory=list)

    metrics_likes: int = 0
    metrics_comments: int = 0
    metrics_shares: int = 0
    metrics_reactions: int = 0
    metrics_reaction_breakdown: dict[str, int] = Field(default_factory=dict)

    classification: ClassificationResult
    sentiment: SentimentResult
    severity: SeverityResult
    actividad: str = "desconocido"
    comment_summary: CommentSummary | None = None

    status: PostStatus = PostStatus.ACTIVE
    estado_validacion: str = "activo"
    factores_severidad: dict = Field(default_factory=dict)
    quality_signals: list[str] = Field(default_factory=list)
