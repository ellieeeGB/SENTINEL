import logging
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, unquote, urlparse

from playwright.async_api import Page

from sentinel.extraccion.filtros_graphql import is_ui_junk_text
from sentinel.extraccion.modelos import EngagementMetrics, RawPost
from sentinel.orquestacion.metricas import PipelineMetrics

logger = logging.getLogger(__name__)

_EXTRACT_JS = """
() => {
  const results = [];
  const seen = new Set();
  const postPath = /(\\/posts\\/|\\/permalink\\/|\\/story\\.php|\\/photo(?:\\.php)?|\\/videos?\\/|\\/watch\\/|\\/reel\\/)/i;
  const unwrapFacebookUrl = (href) => {
    try {
      const url = new URL(href, window.location.href);
      const nested = url.searchParams.get('u') || url.searchParams.get('url');
      return nested ? decodeURIComponent(nested) : url.href;
    } catch (_) {
      return href;
    }
  };
  let nodes = Array.from(document.querySelectorAll(
    '[role="article"], [role="feed"] > div, div[data-ad-preview="message"]'
  ));

  // Respaldo: perfiles donde Facebook redirige /posts -> / (poca actividad).
  // No traen role="article" ni role="feed", y el permalink va en un fragmento
  // ofuscado (#?xyz) sin patrón útil. Señal estable: los links de contenido
  // real (título del post / link compartido) llevan aria-label largo y
  // descriptivo; los de UI (nombre de página, "ver foto de portada") son cortos.
  const primaryHasContent = nodes.some(
    n => (n.innerText || '').replace(/\\s+/g, ' ').trim().length >= 35
  );
  if (!primaryHasContent) {
    const candidates = Array.from(document.querySelectorAll('a[href][aria-label]'))
      .filter(a => (a.getAttribute('aria-label') || '').length > 40);
    const seenAncestors = new Set();
    const allLeaves = document.querySelectorAll('div, span');
    for (const a of candidates) {
      const prefix = (a.getAttribute('aria-label') || '').slice(0, 20);
      // El <a> con aria-label puede vivir en una rama de accesibilidad
      // paralela (sin el texto visible real); se ubica el nodo hoja
      // visible con ese mismo texto y se sube desde ahí.
      let leaf = null;
      for (const el of allLeaves) {
        if (el.children.length === 0 && el.innerText && el.innerText.includes(prefix)) {
          leaf = el;
          break;
        }
      }
      let node = leaf || a;
      let hops = 0;
      while (node.parentElement && hops < 20 && (node.innerText || '').length < 200) {
        node = node.parentElement;
        hops++;
      }
      if (!seenAncestors.has(node)) {
        seenAncestors.add(node);
        nodes.push(node);
      }
    }
  }

  for (const node of nodes) {
    // Quita marcas diacriticas de ofuscacion (dejan letras sueltas de 1 char
    // por linea) y lineas "Facebook" repetidas (iconos de reaccion) antes de
    // colapsar espacios.
    const cleanedLines = (node.innerText || '')
      .replace(/[\\u0300-\\u036f]/g, '')
      .split('\\n')
      .map(l => l.trim())
      .filter(l => l.length > 2 && l.toLowerCase() !== 'facebook');
    const text = cleanedLines.join(' ').replace(/\\s+/g, ' ').trim();
    if (text.length < 35 || seen.has(text.slice(0, 100))) continue;
    seen.add(text.slice(0, 100));
    const links = Array.from(node.querySelectorAll('a[href]'))
      .map(a => a.href)
      .map(unwrapFacebookUrl)
      .filter(h => h && postPath.test(h));
    const allLinks = Array.from(node.querySelectorAll('a[href]'))
      .map(a => unwrapFacebookUrl(a.href))
      .filter(Boolean);
    const authorEl = node.querySelector('h2 span, h3 span, strong span, a[role="link"] span');
    const author = authorEl ? authorEl.innerText.trim() : null;
    const timeEl = node.querySelector('time, abbr[data-utime], a[aria-label][href*="/posts/"], a[aria-label][href*="/permalink/"], a[aria-label][href*="story.php"]');
    const timestamp = timeEl
      ? (
          timeEl.getAttribute('datetime')
          || timeEl.getAttribute('data-utime')
          || timeEl.getAttribute('title')
          || timeEl.getAttribute('aria-label')
          || timeEl.innerText
        )
      : null;
    results.push({ text: text.slice(0, 3000), links, allLinks, author, timestamp });
  }
  return results;
}
"""

_RELATIVE_MINUTES_RE = re.compile(
    r"\b(?:hace\s*)?(\d+)\s*(?:min|m|minuto|minutos)\b", re.IGNORECASE
)
_RELATIVE_HOURS_RE = re.compile(r"\b(?:hace\s*)?(\d+)\s*(?:h|hr|hrs|hora|horas)\b", re.IGNORECASE)
_RELATIVE_DAYS_RE = re.compile(r"\b(?:hace\s*)?(\d+)\s*(?:d|día|dia|días|dias)\b", re.IGNORECASE)
_UNIX_RE = re.compile(r"^\d{10,13}$")


async def extract_posts_from_dom(
    page: Page,
    *,
    search_query: str,
    run_id: str,
    metrics: PipelineMetrics,
) -> list[RawPost]:
    posts: list[RawPost] = []
    seen: set[str] = set()

    try:
        items = await page.evaluate(_EXTRACT_JS)
    except Exception as exc:
        logger.warning("DOM evaluate failed: %s", exc)
        items = []

    for idx, item in enumerate(items):
        text = (item.get("text") or "").strip()
        if not text or is_ui_junk_text(text):
            continue
        fingerprint = text[:120]
        if fingerprint in seen:
            continue
        seen.add(fingerprint)

        links = item.get("links") or []
        all_links = item.get("allLinks") or []
        permalink = _best_permalink(links + all_links)
        author = item.get("author")
        published_at = _parse_dom_timestamp(item.get("timestamp"))

        if not permalink and not author and len(text) < 80:
            continue

        posts.append(
            RawPost(
                text=text[:2000],
                permalink=permalink,
                author_name=author,
                published_at=published_at,
                metrics=EngagementMetrics(),
                source="dom",
                search_query=search_query,
                metadata={
                    "dom_links_count": len(links),
                    "dom_timestamp_raw": item.get("timestamp"),
                },
                capture_id=f"{run_id}-dom-{idx:04d}",
            )
        )

    metrics.posts_extracted_dom += len(posts)
    if posts:
        logger.info("DOM extracted %d posts for '%s'", len(posts), search_query)
    else:
        logger.warning(
            "DOM found 0 posts (url=%s, title=%s)",
            page.url,
            await page.title(),
        )
    return posts


def _best_permalink(links: list[str]) -> str | None:
    candidates: list[str] = []
    for raw in links:
        normalized = _normalize_fb_url(raw)
        if not normalized:
            continue
        if any(
            marker in normalized
            for marker in (
                "/posts/",
                "/permalink/",
                "/story.php",
                "/photo.php",
                "/photos/",
                "/videos/",
                "/watch/",
                "/reel/",
            )
        ):
            candidates.append(normalized)

    if not candidates:
        return None

    candidates.sort(
        key=lambda value: (
            0 if "/posts/" in value or "/permalink/" in value or "/story.php" in value else 1,
            len(value),
        )
    )
    return candidates[0]


def _normalize_fb_url(raw: str | None) -> str | None:
    if not raw:
        return None
    raw = unquote(raw).strip()
    parsed = urlparse(raw)
    if not parsed.scheme:
        parsed = urlparse(f"https://www.facebook.com{raw if raw.startswith('/') else '/' + raw}")
    if "facebook.com" not in parsed.netloc:
        return None

    query = parse_qs(parsed.query)
    keep_params = []
    if parsed.path.endswith("/story.php") and "story_fbid" in query:
        keep_params.append(("story_fbid", query["story_fbid"][0]))
    if parsed.path.endswith("/story.php") and "id" in query:
        keep_params.append(("id", query["id"][0]))

    kept_query = "&".join(f"{key}={value}" for key, value in keep_params)
    path = re.sub(r"/+$", "", parsed.path) or "/"
    return f"{parsed.scheme}://{parsed.netloc}{path}" + (f"?{kept_query}" if kept_query else "")


def _parse_dom_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None

    raw = re.sub(r"\s+", " ", str(value)).strip()
    if not raw:
        return None

    if _UNIX_RE.match(raw):
        seconds = int(raw[:10])
        return datetime.fromtimestamp(seconds, tz=UTC).replace(tzinfo=None)

    iso_candidate = raw.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(iso_candidate)
        if parsed.tzinfo:
            parsed = parsed.astimezone(UTC).replace(tzinfo=None)
        return parsed
    except ValueError:
        pass

    now = datetime.utcnow()
    for pattern, unit in (
        (_RELATIVE_MINUTES_RE, "minutes"),
        (_RELATIVE_HOURS_RE, "hours"),
        (_RELATIVE_DAYS_RE, "days"),
    ):
        match = pattern.search(raw)
        if match:
            return now - timedelta(**{unit: int(match.group(1))})

    lowered = raw.lower()
    if "ayer" in lowered:
        return now - timedelta(days=1)
    if "justo ahora" in lowered or "ahora" == lowered:
        return now

    return None
