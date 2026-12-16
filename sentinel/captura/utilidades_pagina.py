import asyncio
import logging

from playwright.async_api import Page

logger = logging.getLogger(__name__)

_DISMISS_SELECTORS = [
    '[aria-label="Cerrar"]',
    '[aria-label="Close"]',
    '[aria-label="Rechazar cookies no esenciales"]',
    '[aria-label="Decline optional cookies"]',
    '[aria-label="Permitir todas las cookies"]',
    '[aria-label="Allow all cookies"]',
    'motion.div[role="dialog"] [aria-label="Cerrar"]',
    'div[role="dialog"] [aria-label="Close"]',
]

_POSTS_FILTER_SELECTORS = [
    'a[href*="/search/posts"]',
    'span:has-text("Publicaciones")',
    'span:has-text("Posts")',
]


async def dismiss_blocking_ui(page: Page) -> None:
    for selector in _DISMISS_SELECTORS:
        try:
            btn = page.locator(selector).first
            if await btn.is_visible(timeout=800):
                await btn.click(timeout=2000)
                await asyncio.sleep(0.5)
                logger.debug("Dismissed UI: %s", selector)
        except Exception:
            pass


async def ensure_posts_search_tab(page: Page, search_url: str) -> None:
    if "/search/posts" in page.url:
        return
    for selector in _POSTS_FILTER_SELECTORS:
        try:
            tab = page.locator(selector).first
            if await tab.is_visible(timeout=1500):
                await tab.click(timeout=3000)
                await asyncio.sleep(1.5)
                logger.info("Selected Posts/Publicaciones search tab")
                return
        except Exception:
            pass
    if "/search/posts" not in page.url:
        await page.goto(search_url, wait_until="domcontentloaded", timeout=90_000)
