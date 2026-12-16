from __future__ import annotations

from urllib.parse import urlparse

from sentinel.almacenamiento.base_datos.constantes import (
    _CTP_SIZE,
    _IMAGE_URL_PATH,
    _SMALL_IMAGE_SIZE,
)


def _is_direct_image_url(value: str) -> bool:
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
    if not bool(_IMAGE_URL_PATH.search(parsed.path)):
        return False
    if _is_profile_or_tiny_image(parsed.path, parsed.query):
        return False
    return True


def _is_profile_or_tiny_image(path: str, query: str) -> bool:
    low_path = path.lower()
    if "/v/t39.30808-1/" in low_path or "/v/t1.30497-1/" in low_path:
        return True
    for pattern in (_SMALL_IMAGE_SIZE, _CTP_SIZE):
        for match in pattern.finditer(query):
            width, height = int(match.group(1)), int(match.group(2))
            if max(width, height) < 200:
                return True
    return False
