import re
from datetime import UTC, datetime
from typing import Any
from urllib.parse import unquote, urlparse

from sentinel.extraccion.filtros_graphql import is_ui_junk_text
from sentinel.extraccion.modelos import EngagementMetrics, RawPost

_POST_PATH = re.compile(r"/(posts|permalink|story|photo|videos|watch|reel)/", re.IGNORECASE)
_IMAGE_PATH = re.compile(r"\.(?:avif|gif|jpe?g|png|webp)(?:$|[?#])", re.IGNORECASE)
_SMALL_IMAGE_SIZE = re.compile(r"(?:^|[_&?=])s(\d{2,4})x(\d{2,4})(?:[_&]|$)", re.IGNORECASE)
_CTP_SIZE = re.compile(r"(?:^|[&?])ctp=s(\d{2,4})x(\d{2,4})(?:&|$)", re.IGNORECASE)
_IMAGE_SIZE = re.compile(r"(?:^|[_&?=])(?:s|p)(\d{2,4})x(\d{2,4})(?:[_&]|$)", re.IGNORECASE)
_MX_SIZE = re.compile(r"(?:^|[&?])(?:cstp=)?mx(\d{2,4})x(\d{2,4})(?:&|$)", re.IGNORECASE)
_MIN_TEXT_LEN = 25


def _parse_fb_post_body(post_data: str | None) -> dict[str, str]:
    if not post_data:
        return {}
    out: dict[str, str] = {}
    for part in post_data.split("&"):
        if "=" not in part:
            continue
        key, _, value = part.partition("=")
        out[unquote(key)] = unquote(value)
    return out


def friendly_name_from_request(post_data: str | None) -> str | None:
    parsed = _parse_fb_post_body(post_data)
    return parsed.get("fb_api_req_friendly_name") or parsed.get("doc_id")


def _count_value(node: Any) -> int | None:
    if isinstance(node, dict):
        for key in ("count", "total_count"):
            val = node.get(key)
            if isinstance(val, (int, float)):
                return int(val)
    if isinstance(node, (int, float)):
        return int(node)
    return None


def _merge_metrics(base: EngagementMetrics, extra: EngagementMetrics) -> EngagementMetrics:
    breakdown = dict(base.reaction_breakdown)
    for name, count in extra.reaction_breakdown.items():
        breakdown[name] = max(breakdown.get(name, 0), count)
    return EngagementMetrics(
        likes=max(base.likes, extra.likes),
        comments=max(base.comments, extra.comments),
        shares=max(base.shares, extra.shares),
        reactions=max(base.reactions, extra.reactions),
        reaction_breakdown=breakdown,
    )


def _metrics_from_node(node: dict[str, Any]) -> EngagementMetrics:
    metrics = EngagementMetrics()
    likes = _count_value(node.get("reaction_count"))
    if likes is not None:
        metrics.likes = likes
        metrics.reactions = likes
    shares = _count_value(node.get("share_count"))
    if shares is not None:
        metrics.shares = shares
    comments = _count_value(node.get("comment_count"))
    if comments is None and "aggregated_comment_count" in node:
        comments = _count_value(node["aggregated_comment_count"])
    if comments is not None:
        metrics.comments = comments

    top_reactions = node.get("top_reactions")
    if isinstance(top_reactions, dict):
        for edge in top_reactions.get("edges") or []:
            if not isinstance(edge, dict):
                continue
            name = (edge.get("node") or {}).get("localized_name")
            count = edge.get("reaction_count")
            if isinstance(name, str) and isinstance(count, (int, float)):
                metrics.reaction_breakdown[name] = max(
                    metrics.reaction_breakdown.get(name, 0),
                    int(count),
                )
    return metrics


def _collect_metrics_subtree(node: Any) -> EngagementMetrics:
    accumulated = EngagementMetrics()

    def walk(n: Any) -> None:
        nonlocal accumulated
        if isinstance(n, dict):
            accumulated = _merge_metrics(accumulated, _metrics_from_node(n))
            for value in n.values():
                walk(value)
        elif isinstance(n, list):
            for item in n:
                walk(item)

    walk(node)
    if accumulated.reactions == 0 and accumulated.likes > 0:
        accumulated.reactions = accumulated.likes
    return accumulated


def _text_from_node(node: dict[str, Any]) -> str | None:
    for path in (
        ("comet_sections", "content", "story", "message", "text"),
        ("message", "text"),
        ("snippet",),
        ("story", "message", "text"),
        ("comet_sections", "content", "story", "message", "text"),
    ):
        cur: Any = node
        for key in path:
            if not isinstance(cur, dict):
                cur = None
                break
            if len(path) == 1 and key == "snippet":
                val = cur.get("snippet")
                if isinstance(val, str):
                    return val.strip()
                cur = None
                break
            cur = cur.get(key)
        if isinstance(cur, str) and cur.strip():
            return cur.strip()
    return None


def _permalink_from_node(node: dict[str, Any]) -> str | None:
    for key in ("permalink_url", "wwwURL", "url", "uri"):
        val = node.get(key)
        if isinstance(val, str) and "facebook.com" in val and _POST_PATH.search(val):
            return val.split("?")[0]
    return None


def _post_id_from_node(node: dict[str, Any]) -> str | None:
    for key in ("post_id", "legacy_story_id"):
        val = node.get(key)
        if isinstance(val, str) and val.isdigit():
            return val
    val = node.get("id")
    if isinstance(val, str) and val.isdigit() and len(val) > 8:
        return val
    return None


def _image_urls_from_node(node: dict[str, Any]) -> list[str]:
    def is_direct_image_url(value: str) -> bool:
        parsed = urlparse(value)
        host = parsed.netloc.lower()
        if not parsed.scheme.startswith("http") or not host:
            return False
        if "facebook.com" in host and "fbcdn" not in host:
            return False
        if "static." in host and "fbcdn" in host:
            return False
        if not any(marker in host for marker in ("scontent", "fbcdn", "fbsbx", "cdninstagram")):
            return False
        if not bool(_IMAGE_PATH.search(parsed.path)):
            return False
        if is_profile_or_tiny_image(parsed.path, parsed.query):
            return False
        return True

    def is_profile_or_tiny_image(path: str, query: str) -> bool:
        low_path = path.lower()
        if "/v/t39.30808-1/" in low_path or "/v/t1.30497-1/" in low_path:
            return True
        for pattern in (_SMALL_IMAGE_SIZE, _CTP_SIZE):
            for match in pattern.finditer(query):
                width, height = int(match.group(1)), int(match.group(2))
                if max(width, height) < 200:
                    return True
        return False

    def image_key(url: str) -> str:
        parsed = urlparse(url)
        name = parsed.path.rsplit("/", 1)[-1]
        return name or parsed.path

    def size_score(url: str) -> int:
        parsed = urlparse(url)
        score = 0
        for pattern in (_IMAGE_SIZE, _MX_SIZE):
            for match in pattern.finditer(parsed.query):
                width, height = int(match.group(1)), int(match.group(2))
                score = max(score, width * height)
        return score

    def add_candidate(candidates: list[tuple[int, str]], value: Any, priority: int) -> None:
        if isinstance(value, str) and is_direct_image_url(value):
            candidates.append((priority + size_score(value), value))

    def add_image_object(candidates: list[tuple[int, str]], obj: Any, priority: int) -> None:
        if isinstance(obj, dict):
            add_candidate(candidates, obj.get("uri") or obj.get("url") or obj.get("src"), priority)

    def collect_from_media(media: Any, base_priority: int) -> list[tuple[int, str]]:
        candidates: list[tuple[int, str]] = []
        if not isinstance(media, dict):
            return candidates
        for key, priority in (
            ("viewer_image", 900),
            ("photo_image", 850),
            ("preferred_thumbnail", 800),
            ("thumbnailImage", 760),
            ("large_share_image", 720),
            ("image", 680),
        ):
            value = media.get(key)
            if key == "preferred_thumbnail" and isinstance(value, dict):
                add_image_object(candidates, value.get("image"), base_priority + priority)
            else:
                add_image_object(candidates, value, base_priority + priority)
        return candidates

    def attachment_media_candidates(attachment: Any, base_priority: int) -> list[tuple[int, str]]:
        if not isinstance(attachment, dict):
            return []
        candidates: list[tuple[int, str]] = []
        style_attachment = (
            (attachment.get("styles") or {}).get("attachment")
            if isinstance(attachment.get("styles"), dict)
            else None
        )
        roots = [attachment, style_attachment]
        for root in roots:
            if not isinstance(root, dict):
                continue
            candidates.extend(collect_from_media(root.get("media"), base_priority))
            subattachments = root.get("all_subattachments")
            if isinstance(subattachments, dict):
                for idx, sub in enumerate(subattachments.get("nodes") or []):
                    if isinstance(sub, dict):
                        candidates.extend(collect_from_media(sub.get("media"), base_priority - idx))
        return candidates

    def find_attachment_containers(n: Any, depth: int = 0) -> list[list[Any]]:
        if depth > 10:
            return []
        containers: list[list[Any]] = []
        if isinstance(n, dict):
            attachments = n.get("attachments")
            if isinstance(attachments, list):
                containers.append(attachments)
            for key in ("attached_story", "story", "comet_sections", "content", "attachment"):
                value = n.get(key)
                if isinstance(value, (dict, list)):
                    containers.extend(find_attachment_containers(value, depth + 1))
        elif isinstance(n, list):
            for item in n:
                containers.extend(find_attachment_containers(item, depth + 1))
        return containers

    best_by_image: dict[str, tuple[int, str]] = {}
    for container_idx, attachments in enumerate(find_attachment_containers(node)):
        for attachment_idx, attachment in enumerate(attachments):
            priority_base = 10_000 - (container_idx * 100) - attachment_idx
            for score, url in attachment_media_candidates(attachment, priority_base):
                key = image_key(url)
                if key not in best_by_image or score > best_by_image[key][0]:
                    best_by_image[key] = (score, url)

    ordered = sorted(best_by_image.values(), key=lambda item: item[0], reverse=True)
    return [url for _, url in ordered[:12]]


def _author_from_node(node: dict[str, Any]) -> tuple[str | None, str | None]:
    for key in ("owning_profile", "actor", "owner", "author"):
        actor = node.get(key)
        if isinstance(actor, dict):
            name = actor.get("name") or actor.get("short_name")
            author_id = actor.get("id")
            if isinstance(name, str) or isinstance(author_id, str):
                return (
                    name if isinstance(name, str) else None,
                    author_id if isinstance(author_id, str) else None,
                )
    return None, None


def _published_at_from_node(node: dict[str, Any]) -> datetime | None:
    candidates: list[int] = []

    def walk(n: Any) -> None:
        if isinstance(n, dict):
            for key in (
                "creation_time",
                "created_time",
                "publish_time",
                "story_create_time",
                "timestamp",
            ):
                val = n.get(key)
                if isinstance(val, (int, float)) and val > 1_000_000_000:
                    ts = int(val)
                    if ts > 10_000_000_000:
                        ts //= 1000
                    candidates.append(ts)
            for v in n.values():
                walk(v)
        elif isinstance(n, list):
            for item in n:
                walk(item)

    walk(node)
    if not candidates:
        return None
    return datetime.fromtimestamp(max(candidates), tz=UTC).replace(tzinfo=None)


def _node_typename(node: dict[str, Any]) -> str:
    t = node.get("__typename")
    return t if isinstance(t, str) else ""


def _is_story_like_node(node: dict[str, Any]) -> bool:
    tn = _node_typename(node).lower()
    return any(x in tn for x in ("story", "post", "searchresult", "feedunit", "attachment"))


def _is_likely_real_post(
    text: str,
    permalink: str | None,
    platform_post_id: str | None,
    author_name: str | None,
    metrics: EngagementMetrics,
    node: dict[str, Any],
) -> bool:
    if is_ui_junk_text(text):
        return False
    if permalink and _POST_PATH.search(permalink):
        return True
    if platform_post_id and len(text) >= _MIN_TEXT_LEN:
        return True
    engagement = metrics.likes + metrics.comments + metrics.shares
    if engagement > 0 and len(text) >= _MIN_TEXT_LEN:
        return True
    if _is_story_like_node(node) and len(text) >= 35:
        return True
    if author_name and len(text) >= 40:
        return True
    if len(text) >= 60 and len(text.split()) >= 8:
        return True
    return False


def _get_story_from_edge(edge: dict[str, Any]) -> dict[str, Any] | None:
    try:
        story = edge["rendering_strategy"]["view_model"]["click_model"]["story"]
    except (KeyError, TypeError):
        return None
    return story if isinstance(story, dict) else None


def _raw_post_from_story(
    story: dict[str, Any],
    *,
    search_query: str,
    source: str,
    capture_id: str,
) -> RawPost | None:
    text = _text_from_node(story)
    if not text or len(text) < _MIN_TEXT_LEN:
        return None

    platform_post_id = _post_id_from_node(story)
    permalink = _permalink_from_node(story)
    author_name, platform_author_id = _author_from_node(story.get("feedback") or {})
    if not author_name:
        author_name, platform_author_id = _author_from_node(story)

    metrics = _collect_metrics_subtree(story)

    if not _is_likely_real_post(text, permalink, platform_post_id, author_name, metrics, story):
        return None

    return RawPost(
        platform_post_id=platform_post_id,
        permalink=permalink,
        author_name=author_name,
        platform_author_id=platform_author_id,
        text=text,
        published_at=_published_at_from_node(story),
        metrics=metrics,
        image_urls=_image_urls_from_node(story),
        source=source,
        capture_id=capture_id,
    )


def _extract_timeline_stories(
    payload: dict[str, Any],
    *,
    source: str,
    capture_id: str,
) -> list[RawPost]:
    posts: list[RawPost] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            edges = node.get("edges")
            if isinstance(edges, list) and node.get("__typename") in (
                None,
                "TimelineAppCollection",
                "Page",
                "User",
            ):
                for edge in edges:
                    if not isinstance(edge, dict):
                        continue
                    story = edge.get("node")
                    if isinstance(story, dict) and _is_story_like_node(story):
                        post = _raw_post_from_story(
                            story,
                            search_query="",
                            source=source,
                            capture_id=capture_id,
                        )
                        if post:
                            posts.append(post)
            if "timeline_list_feed_units" in node:
                walk(node["timeline_list_feed_units"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    data = payload.get("data") or payload
    walk(data)
    return posts


def _extract_serp_stories(
    payload: dict[str, Any],
    *,
    search_query: str,
    source: str,
    capture_id: str,
) -> list[RawPost]:
    try:
        edges = payload["data"]["serpResponse"]["results"]["edges"]
    except (KeyError, TypeError):
        return []

    posts: list[RawPost] = []
    if not isinstance(edges, list):
        return posts

    for edge in edges:
        if not isinstance(edge, dict):
            continue
        story = _get_story_from_edge(edge)
        if not story:
            continue
        post = _raw_post_from_story(
            story,
            search_query=search_query,
            source=source,
            capture_id=capture_id,
        )
        if post:
            posts.append(post)
    return posts


def _walk(
    node: Any,
    posts: list[RawPost],
    search_query: str,
    source: str,
    capture_id: str,
    metrics_acc: EngagementMetrics,
    author_acc: tuple[str | None, str | None],
    permalink_acc: str | None,
    post_id_acc: str | None,
) -> None:
    if isinstance(node, dict):
        metrics_acc = _merge_metrics(metrics_acc, _metrics_from_node(node))

        author_name, platform_author_id = _author_from_node(node)
        if author_name or platform_author_id:
            author_acc = (
                author_name or author_acc[0],
                platform_author_id or author_acc[1],
            )

        permalink = _permalink_from_node(node)
        if permalink:
            permalink_acc = permalink

        platform_post_id = _post_id_from_node(node)
        if platform_post_id:
            post_id_acc = platform_post_id

        text = _text_from_node(node)
        if text and len(text) >= _MIN_TEXT_LEN:
            if _is_likely_real_post(
                text,
                permalink_acc,
                post_id_acc,
                author_acc[0],
                metrics_acc,
                node,
            ):
                posts.append(
                    RawPost(
                        platform_post_id=post_id_acc,
                        permalink=permalink_acc,
                        author_name=author_acc[0],
                        platform_author_id=author_acc[1],
                        text=text,
                        metrics=metrics_acc.model_copy(deep=True),
                        image_urls=_image_urls_from_node(node),
                        source=source,
                        capture_id=capture_id,
                    )
                )

        child_metrics = EngagementMetrics()
        child_author = author_acc
        child_permalink = permalink_acc
        child_post_id = post_id_acc
        for value in node.values():
            _walk(
                value,
                posts,
                search_query,
                source,
                capture_id,
                child_metrics,
                child_author,
                child_permalink,
                child_post_id,
            )

    elif isinstance(node, list):
        for item in node:
            _walk(
                item,
                posts,
                search_query,
                source,
                capture_id,
                metrics_acc,
                author_acc,
                permalink_acc,
                post_id_acc,
            )


def extract_posts_from_payload(
    payload: dict[str, Any],
    *,
    search_query: str = "",
    source: str = "graphql",
    capture_id: str = "",
) -> list[RawPost]:
    timeline_posts = _extract_timeline_stories(payload, source=source, capture_id=capture_id)
    if timeline_posts:
        return _dedupe_posts(timeline_posts)

    serp_posts = _extract_serp_stories(
        payload,
        search_query=search_query,
        source=source,
        capture_id=capture_id,
    )
    if serp_posts:
        return _dedupe_posts(serp_posts)

    posts: list[RawPost] = []
    _walk(
        payload,
        posts,
        search_query,
        source,
        capture_id,
        EngagementMetrics(),
        (None, None),
        None,
        None,
    )
    return _dedupe_posts(posts)


def _merge_posts(a: RawPost, b: RawPost) -> RawPost:
    imgs = list(dict.fromkeys(a.image_urls + b.image_urls))[:12]
    return a.model_copy(
        update={
            "platform_post_id": a.platform_post_id or b.platform_post_id,
            "permalink": a.permalink or b.permalink,
            "author_name": a.author_name or b.author_name,
            "platform_author_id": a.platform_author_id or b.platform_author_id,
            "metrics": _merge_metrics(a.metrics, b.metrics),
            "text": a.text if len(a.text) >= len(b.text) else b.text,
            "image_urls": imgs,
            "pagina_id": a.pagina_id or b.pagina_id,
            "source_page": a.source_page or b.source_page,
            "published_at": a.published_at or b.published_at,
        }
    )


def _dedupe_posts(posts: list[RawPost]) -> list[RawPost]:
    by_key: dict[str, RawPost] = {}
    for post in posts:
        key = post.platform_post_id or post.permalink or post.text[:120]
        if key in by_key:
            by_key[key] = _merge_posts(by_key[key], post)
        else:
            by_key[key] = post
    return list(by_key.values())
