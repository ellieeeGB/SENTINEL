from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from playwright.async_api import Page

from sentinel.captura.utilidades_pagina import dismiss_blocking_ui
from sentinel.configuracion.ajustes import Settings

logger = logging.getLogger(__name__)

_POST_MEDIA_JS = """
() => {
  const unwrap = (src) => {
    try {
      const url = new URL(src, window.location.href);
      return url.href;
    } catch (_) {
      return src;
    }
  };
  const isVisible = (el) => {
    const rect = el.getBoundingClientRect();
    const style = window.getComputedStyle(el);
    return rect.width >= 180 && rect.height >= 140
      && style.visibility !== 'hidden'
      && style.display !== 'none'
      && rect.bottom > 0
      && rect.right > 0
      && rect.top < window.innerHeight * 2;
  };
  const badAncestor = (el) => {
    const bad = el.closest(
      '[aria-label*="comentario" i], [aria-label*="comment" i], ' +
      '[aria-label*="reacción" i], [aria-label*="reaction" i], ' +
      '[role="button"], [role="navigation"], [role="banner"]'
    );
    if (!bad) return false;
    const rect = el.getBoundingClientRect();
    return rect.width < 260 || rect.height < 220;
  };
  const containers = [
    ...document.querySelectorAll('[role="article"]'),
    document.querySelector('main'),
    document.body
  ].filter(Boolean);
  const seen = new Set();
  const results = [];
  for (const container of containers) {
    for (const img of container.querySelectorAll('img')) {
      const src = unwrap(img.currentSrc || img.src || '');
      if (!src || seen.has(src)) continue;
      seen.add(src);
      const rect = img.getBoundingClientRect();
      const naturalWidth = img.naturalWidth || 0;
      const naturalHeight = img.naturalHeight || 0;
      if (!isVisible(img)) continue;
      if (badAncestor(img)) continue;
      const alt = img.getAttribute('alt') || '';
      const role = img.getAttribute('role') || '';
      const label = img.getAttribute('aria-label') || '';
      const score =
        Math.max(rect.width * rect.height, naturalWidth * naturalHeight)
        + (container.getAttribute('role') === 'article' ? 500000 : 0);
      results.push({
        source_url: src,
        width: Math.round(Math.max(rect.width, naturalWidth)),
        height: Math.round(Math.max(rect.height, naturalHeight)),
        rendered_width: Math.round(rect.width),
        rendered_height: Math.round(rect.height),
        alt,
        role,
        label,
        score
      });
    }
  }
  return results.sort((a, b) => b.score - a.score).slice(0, 12);
}
"""


def _looks_like_post_media(url: str, width: int | None, height: int | None) -> bool:
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    path = parsed.path.lower()
    query = parsed.query.lower()
    if "static." in host or "/rsrc.php" in path:
        return False
    if "fbcdn" not in host and "scontent" not in host:
        return False
    if "/v/t39.30808-1/" in path or "/v/t1.30497-1/" in path:
        return False
    if "s50x50" in query or "s40x40" in query or "s32x32" in query:
        return False
    if width is not None and height is not None and max(width, height) < 220:
        return False
    return True


def _media_path(settings: Settings, post_id: str, order: int, url: str) -> Path:
    parsed = urlparse(url)
    ext = Path(parsed.path).suffix.lower()
    if ext not in {".avif", ".gif", ".jpg", ".jpeg", ".png", ".webp"}:
        ext = ".jpg"
    safe_post_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", post_id)[:120]
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]
    return Path(settings.lake_dir) / "media" / "posts" / safe_post_id / f"{order:02d}_{digest}{ext}"


async def extract_post_media(
    page: Page,
    *,
    settings: Settings,
    publicacion_id: str,
    post_url: str,
    max_items: int = 5,
) -> list[dict[str, Any]]:
    await page.goto(post_url, wait_until="domcontentloaded", timeout=90_000)
    await dismiss_blocking_ui(page)
    try:
        await page.wait_for_selector('[role="article"] img, main img', timeout=25_000)
    except Exception:
        logger.warning("No se detectaron imágenes visibles en %s", post_url)
    await page.wait_for_timeout(2500)
    await dismiss_blocking_ui(page)

    try:
        candidates = await page.evaluate(_POST_MEDIA_JS)
    except Exception as exc:
        logger.warning("No se pudo evaluar DOM de media en %s: %s", post_url, exc)
        return []

    media: list[dict[str, Any]] = []
    seen_files: set[str] = set()
    for item in candidates:
        url = item.get("source_url")
        width = item.get("width")
        height = item.get("height")
        if not isinstance(url, str) or not _looks_like_post_media(url, width, height):
            continue
        file_key = urlparse(url).path.rsplit("/", 1)[-1]
        if file_key in seen_files:
            continue
        seen_files.add(file_key)
        order = len(media)
        local = await _download_with_browser(page, settings, publicacion_id, order, url)
        media.append(
            {
                "tipo": "image",
                "source_url": url,
                "archivo_local": str(local) if local else None,
                "width": width,
                "height": height,
                "orden": order,
                "metodo": "dom_post",
                "confidence": 0.85 if local else 0.65,
            }
        )
        if len(media) >= max_items:
            break
    return media


async def _download_with_browser(
    page: Page,
    settings: Settings,
    post_id: str,
    order: int,
    url: str,
) -> Path | None:
    target = _media_path(settings, post_id, order, url)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and target.stat().st_size > 0:
        return target
    try:
        response = await page.context.request.get(
            url,
            timeout=int(settings.media_download_timeout_sec * 1000),
            headers={"user-agent": "Mozilla/5.0"},
        )
        if not response.ok:
            return None
        content_type = response.headers.get("content-type", "")
        if not content_type.startswith("image/"):
            return None
        target.write_bytes(await response.body())
        return target if target.stat().st_size > 0 else None
    except Exception as exc:
        logger.debug("No se pudo descargar media %s: %s", url, exc)
        target.unlink(missing_ok=True)
        return None
