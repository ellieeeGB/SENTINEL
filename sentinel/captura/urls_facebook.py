import re
from urllib.parse import parse_qs, urlparse, urlunparse

_ABOUT_SUFFIX = re.compile(r"/(about|posts|photos|videos|reels?)(/|$)", re.IGNORECASE)


def normalize_facebook_url(url: str) -> str:
    url = url.strip()
    if not url.startswith("http"):
        url = "https://" + url
    parsed = urlparse(url)
    path = _ABOUT_SUFFIX.sub("/", parsed.path.rstrip("/") + "/")
    path = path.rstrip("/") or "/"
    if "profile.php" in path:
        qs = parse_qs(parsed.query)
        pid = qs.get("id", [None])[0]
        if pid:
            return f"https://www.facebook.com/profile.php?id={pid}"
    clean = parsed._replace(
        query="", fragment="", path=path if path != "/" else parsed.path.split("?")[0]
    )
    return urlunparse(clean).rstrip("/")


def feed_url(url_facebook: str) -> str:
    base = normalize_facebook_url(url_facebook)
    if "/groups/" in base:
        return base
    if "profile.php?id=" in base:
        return base
    return f"{base}/posts"
