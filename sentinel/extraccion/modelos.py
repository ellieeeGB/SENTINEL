from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class EngagementMetrics(BaseModel):
    likes: int = 0
    comments: int = 0
    shares: int = 0
    reactions: int = 0
    reaction_breakdown: dict[str, int] = Field(default_factory=dict)


class RawPost(BaseModel):
    platform: str = "facebook"
    platform_post_id: str | None = None
    permalink: str | None = None
    author_name: str | None = None
    platform_author_id: str | None = None
    text: str
    published_at: datetime | None = None
    metrics: EngagementMetrics = Field(default_factory=EngagementMetrics)
    image_urls: list[str] = Field(default_factory=list)
    source: str = "graphql"
    pagina_id: int | None = None
    source_page: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)
    capture_id: str = ""


class RawCapture(BaseModel):
    capture_id: str
    run_id: str
    search_query: str
    source: str
    captured_at: datetime = Field(default_factory=datetime.utcnow)
    payload: dict[str, Any] = Field(default_factory=dict)
