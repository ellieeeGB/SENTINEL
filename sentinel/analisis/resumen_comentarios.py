from sentinel.validacion.esquemas import CommentRecord, CommentSummary


def build_comment_summary(post_id: str, comments: list[CommentRecord]) -> CommentSummary:
    if not comments:
        return CommentSummary(post_id=post_id)

    positive = sum(1 for c in comments if c.sentiment in ("positive", "positivo"))
    negative = sum(1 for c in comments if c.sentiment in ("negative", "negativo"))
    neutral = sum(1 for c in comments if c.sentiment in ("neutral", "neutro"))

    dominant = "neutral"
    if negative >= positive and negative >= neutral:
        dominant = "negativo"
    elif positive > negative and positive >= neutral:
        dominant = "positivo"

    return CommentSummary(
        post_id=post_id,
        scraped_count=len(comments),
        positive=positive,
        negative=negative,
        neutral=neutral,
        dominant_sentiment=dominant,
    )
