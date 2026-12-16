import re
from urllib.parse import parse_qs, urlparse

from sentinel.almacenamiento.identificadores import content_fingerprint

_FB_POST_RE = re.compile(r"/(posts|permalink|photo|videos|watch|reel)/(\d+)")


def make_publication_id(
    platform_post_id: str | None,
    permalink: str | None,
    content: str | None = None,
) -> str:
    if platform_post_id and str(platform_post_id).isdigit():
        return str(platform_post_id)

    if permalink:
        m = _FB_POST_RE.search(permalink)
        if m:
            return m.group(2)
        parsed = urlparse(permalink)
        qs = parse_qs(parsed.query)
        if "story_fbid" in qs:
            return qs["story_fbid"][0]
        if "fbid" in qs:
            return qs["fbid"][0]
        parts = [p for p in parsed.path.split("/") if p]
        if parts:
            return parts[-1][:64]

    if content:
        return f"content_{content_fingerprint(content, length=220)}"

    raise ValueError("No se pudo determinar un ID legible para la publicación")
