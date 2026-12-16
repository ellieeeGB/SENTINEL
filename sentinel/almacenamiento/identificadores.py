import hashlib
import re
import uuid

import ulid

_FINGERPRINT_RE = re.compile(r"\s+")


def new_run_id() -> str:
    try:
        return str(ulid.new())
    except Exception:
        return uuid.uuid4().hex


def new_alert_id() -> str:
    try:
        return str(ulid.new())
    except Exception:
        return uuid.uuid4().hex


def content_fingerprint(text: str, length: int = 160) -> str:
    normalized = _FINGERPRINT_RE.sub(" ", text.strip().lower())[:length]
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def make_author_id(
    platform: str, platform_author_id: str | None, author_display: str | None
) -> str:
    if platform_author_id:
        key = f"{platform}|author|{platform_author_id}"
    elif author_display:
        key = f"{platform}|author|{author_display.strip().lower()}"
    else:
        key = f"{platform}|author|anonymous"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def make_post_id(
    *,
    platform: str,
    platform_post_id: str | None,
    permalink: str | None,
    author_id: str,
    published_at_iso: str | None,
    content: str,
) -> str:
    if platform_post_id:
        key = f"{platform}|post|{platform_post_id}"
    elif permalink:
        key = f"{platform}|post|{permalink.strip().lower()}"
    else:
        fp = content_fingerprint(content)
        key = f"{platform}|post|{author_id}|{published_at_iso or 'unknown'}|{fp}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def make_hashtag_id(post_id: str, tag_normalized: str) -> str:
    key = f"{post_id}|tag|{tag_normalized}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]


def make_entity_id(post_id: str, text: str, label: str) -> str:
    key = f"{post_id}|ent|{label}|{text.lower()}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]


def make_comment_id(post_id: str, content: str, author_display: str | None) -> str:
    fp = content_fingerprint(f"{author_display or ''}|{content}")
    key = f"{post_id}|comment|{fp}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()
