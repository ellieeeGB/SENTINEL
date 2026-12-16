import asyncio
import logging
import random

from playwright.async_api import Page

from sentinel.almacenamiento.identificadores import make_comment_id
from sentinel.captura.utilidades_pagina import dismiss_blocking_ui
from sentinel.configuracion.ajustes import Settings
from sentinel.extraccion.filtros_graphql import is_ui_junk_text
from sentinel.limpieza.normalizador import TextNormalizer
from sentinel.orquestacion.metricas import PipelineMetrics
from sentinel.validacion.esquemas import ProcessedPost

logger = logging.getLogger(__name__)

_EXTRACT_COMMENTS_JS = """
() => {
  const results = [];
  const seen = new Set();
  const junk = /^(me gusta|like|responder|reply|compartir|share|\\d+[hmd]|hace \\d+)/i;

  const roots = document.querySelectorAll(
    '[aria-label*="omment"], [aria-label*="omentario"], ul[role="list"]'
  );

  const collectFrom = (root) => {
    const blocks = root.querySelectorAll('[role="article"], li, div[dir="auto"]');
    for (const block of blocks) {
      const text = (block.innerText || '').replace(/\\s+/g, ' ').trim();
      if (text.length < 8 || text.length > 1200) continue;
      if (junk.test(text)) continue;
      const fp = text.slice(0, 80);
      if (seen.has(fp)) continue;
      seen.add(fp);

      const authorEl = block.querySelector('a[role="link"] span, strong span, h3 span');
      const author = authorEl ? authorEl.innerText.trim() : null;
      const lines = text.split('\\n').map(l => l.trim()).filter(Boolean);
      const body = lines.length > 1 ? lines.slice(1).join(' ') : text;
      if (body.length < 5) continue;
      results.push({ text: body.slice(0, 800), author });
    }
  };

  if (roots.length) {
    roots.forEach(collectFrom);
  } else {
    collectFrom(document.body);
  }

  return results.slice(0, 80);
}
"""


class CommentScraper:
    def __init__(
        self,
        settings: Settings,
        metrics: PipelineMetrics,
    ):
        self.settings = settings
        self.metrics = metrics
        self.normalizer = TextNormalizer()

    def should_scrape(self, post: ProcessedPost) -> bool:
        if not self.settings.comment_scrape_enabled:
            return False
        if not post.permalink:
            return False
        if post.severity.level >= self.settings.comment_min_post_severity:
            return True
        return post.metrics_comments >= self.settings.comment_min_reported_count

    async def scrape_post(self, page: Page, post: ProcessedPost) -> list[dict]:
        url = post.permalink
        if not url:
            return []

        logger.info("Scraping comments for post %s", post.post_id[:12])
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=90_000)
            await asyncio.sleep(random.uniform(2.0, 4.0))
            await dismiss_blocking_ui(page)

            for label in (
                "Ver más comentarios",
                "View more comments",
                "Mostrar más comentarios",
            ):
                try:
                    btn = page.get_by_text(label, exact=False)
                    if await btn.count() > 0:
                        await btn.first.click(timeout=3000)
                        await asyncio.sleep(1.5)
                except Exception:
                    pass

            for _ in range(self.settings.comment_scroll_passes):
                await page.mouse.wheel(0, random.randint(400, 900))
                await asyncio.sleep(random.uniform(1.5, 2.5))

            raw_items = await page.evaluate(_EXTRACT_COMMENTS_JS)
        except Exception as exc:
            logger.warning("Comment scrape failed for %s: %s", post.post_id[:12], exc)
            self.metrics.comment_scrape_errors += 1
            return []

        records: list[dict] = []
        seen: set[str] = set()

        for item in raw_items or []:
            text = self.normalizer.clean(item.get("text") or "")
            if not text or is_ui_junk_text(text):
                continue
            if text == post.content[: min(len(text), len(post.content))]:
                continue
            fp = text[:100]
            if fp in seen:
                continue
            seen.add(fp)

            author = (item.get("author") or "").strip() or None
            comment_id = make_comment_id(post.post_id, text, author)

            records.append(
                {
                    "comment_id": comment_id,
                    "post_id": post.post_id,
                    "author_display": author,
                    "content": text,
                }
            )
            if len(records) >= self.settings.comment_max_per_post:
                break

        self.metrics.comments_scraped += len(records)
        logger.info(
            "Scraped %d comments for post %s",
            len(records),
            post.post_id[:12],
        )
        return records
