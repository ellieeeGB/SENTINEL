import asyncio
import logging
import random
import re
from pathlib import Path

from playwright.async_api import Page
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from sentinel.captura.extractor_dom import extract_posts_from_dom
from sentinel.captura.interceptor_graphql import GraphQLInterceptor
from sentinel.captura.navegador import BrowserSession
from sentinel.captura.urls_facebook import feed_url
from sentinel.captura.utilidades_pagina import dismiss_blocking_ui
from sentinel.configuracion.ajustes import Settings
from sentinel.extraccion.mapeo_publicaciones import friendly_name_from_request
from sentinel.extraccion.modelos import RawPost
from sentinel.orquestacion.metricas import PipelineMetrics

logger = logging.getLogger(__name__)

_FEED_RE = re.compile(r"CometFeed|Timeline|ProfileComet|GroupsComet", re.IGNORECASE)

_RATE_LIMIT_MARKERS = (
    "se te bloqueó temporalmente",
    "you're temporarily blocked",
    "te bloqueó su uso temporalmente",
)


async def _is_rate_limited(page: Page) -> bool:
    try:
        body_text = (await page.inner_text("body"))[:2000].lower()
    except Exception:
        return False
    return any(marker in body_text for marker in _RATE_LIMIT_MARKERS)


class ProfileRunner:
    def __init__(self, session: BrowserSession, settings: Settings, metrics: PipelineMetrics):
        self.session = session
        self.settings = settings
        self.metrics = metrics

    async def run_profile(
        self,
        *,
        pagina_id: int,
        nombre: str,
        url_facebook: str,
        run_id: str,
    ) -> list[RawPost]:
        page = await self.session.new_page()
        target_url = feed_url(url_facebook)
        label = nombre or url_facebook

        try:
            if not await self._session_is_valid(page):
                self.metrics.session_invalid += 1
                raise RuntimeError(
                    "Sesión de Facebook inválida. Ejecuta: python -m sentinel iniciar-sesion-facebook"
                )

            interceptor = GraphQLInterceptor(
                metrics=self.metrics,
                staging_dir=Path(self.settings.staging_dir),
                search_query=label,
                run_id=run_id,
                capture_all_graphql=True,
                max_staging_payload_bytes=self.settings.graphql_max_staging_payload_bytes,
                media_cache_dir=(
                    Path(self.settings.lake_dir) / "media" / "url_cache"
                    if self.settings.media_download_enabled
                    else None
                ),
                max_media_cache_per_post=self.settings.media_max_images_per_post,
                media_download_timeout_sec=self.settings.media_download_timeout_sec,
            )
            interceptor.attach(page)

            logger.info("Navegando perfil: %s (%s)", label, target_url)
            await dismiss_blocking_ui(page)

            await page.goto(target_url, wait_until="domcontentloaded", timeout=90_000)
            await asyncio.sleep(random.uniform(2.5, 4.5))
            await dismiss_blocking_ui(page)

            if await _is_rate_limited(page):
                self.metrics.session_invalid += 1
                raise RuntimeError(
                    f"Facebook bloqueó temporalmente la sesión (rate limit) en '{label}'. "
                    "Reduce la frecuencia de scraping o espera antes de reintentar."
                )

            await self._wait_for_initial_feed_response(page, interceptor, label)

            try:
                await page.wait_for_selector(
                    '[role="feed"], [role="article"]',
                    timeout=20_000,
                )
            except Exception:
                logger.warning("Feed no visible para '%s'", label)

            await self._smart_scroll(page, interceptor, label)

            posts = list(interceptor.buffer.posts)

            if len(posts) < 3:
                dom_posts = await extract_posts_from_dom(
                    page,
                    search_query=label,
                    run_id=run_id,
                    metrics=self.metrics,
                )

                posts = self._merge_posts(posts, dom_posts)

            for p in posts:
                p.pagina_id = pagina_id
                p.source_page = nombre

            self.metrics.posts_per_profile[label] = len(posts)

            logger.info(
                "Perfil terminado: %s | posts=%d | graphql=%d | payloads_sin_posts=%d",
                label,
                len(posts),
                self.metrics.posts_extracted_graphql,
                self.metrics.graphql_payloads_without_posts,
            )

            return posts

        finally:
            await page.close()

    async def _wait_for_initial_feed_response(
        self,
        page: Page,
        interceptor: GraphQLInterceptor,
        label: str,
    ) -> None:
        if interceptor.buffer.posts:
            return

        try:
            async with page.expect_response(
                lambda r: self._is_feed_response(r),
                timeout=45_000,
            ):
                await page.mouse.wheel(0, random.randint(500, 900))

        except PlaywrightTimeoutError:
            if interceptor.buffer.posts:
                logger.info(
                    "GraphQL del feed tras scroll inicial; %d posts — continuando",
                    len(interceptor.buffer.posts),
                )
            else:
                logger.warning(
                    "Timeout esperando GraphQL del feed en '%s' — se usará scroll + fallback DOM",
                    label,
                )

        await asyncio.sleep(random.uniform(2.0, 3.5))

    async def _smart_scroll(
        self,
        page: Page,
        interceptor: GraphQLInterceptor,
        label: str,
    ) -> None:
        max_scrolls = int(getattr(self.settings, "smart_scroll_max_passes", 30))
        idle_limit = int(getattr(self.settings, "smart_scroll_idle_limit", 3))

        if not max_scrolls or max_scrolls < 1:
            max_scrolls = 30

        idle_rounds = 0
        previous_count = len(interceptor.buffer.posts)

        logger.info(
            "Scroll inteligente iniciado: %s | posts_iniciales=%d | max=%d | idle_limit=%d",
            label,
            previous_count,
            max_scrolls,
            idle_limit,
        )

        for i in range(max_scrolls):
            await page.mouse.wheel(0, random.randint(1100, 2200))
            await asyncio.sleep(random.uniform(2.8, 5.2))
            await dismiss_blocking_ui(page)

            current_count = len(interceptor.buffer.posts)

            try:
                article_count = await page.locator('[role="article"]').count()
            except Exception:
                article_count = 0

            if current_count > previous_count:
                gained = current_count - previous_count
                previous_count = current_count
                idle_rounds = 0

                logger.info(
                    "Scroll %d/%d: +%d posts GraphQL en '%s' | total=%d | articles_dom=%d",
                    i + 1,
                    max_scrolls,
                    gained,
                    label,
                    current_count,
                    article_count,
                )
            else:
                idle_rounds += 1
                logger.debug(
                    "Scroll %d/%d: sin nuevos posts en '%s' | idle=%d/%d | articles_dom=%d",
                    i + 1,
                    max_scrolls,
                    label,
                    idle_rounds,
                    idle_limit,
                    article_count,
                )

            if idle_rounds >= idle_limit:
                logger.info(
                    "Scroll detenido en '%s': %d rondas sin posts nuevos",
                    label,
                    idle_rounds,
                )
                break

    def _merge_posts(self, a: list[RawPost], b: list[RawPost]) -> list[RawPost]:
        merged: dict[str, RawPost] = {}

        for post in a + b:
            key = post.platform_post_id or post.permalink or post.text.strip().lower()[:160]

            if not key:
                continue

            if key not in merged:
                merged[key] = post

        return list(merged.values())

    def _is_feed_response(self, response) -> bool:
        if response.request.method != "POST" or "/api/graphql" not in response.url:
            return False

        friendly = friendly_name_from_request(response.request.post_data)
        if friendly and _FEED_RE.search(friendly):
            return True

        body = response.request.post_data or ""
        return bool(_FEED_RE.search(body))

    async def _session_is_valid(self, page: Page) -> bool:
        await page.goto(
            "https://www.facebook.com/",
            wait_until="domcontentloaded",
            timeout=60_000,
        )
        await asyncio.sleep(2)
        await dismiss_blocking_ui(page)

        url = page.url.lower()
        if "login" in url or "checkpoint" in url:
            return False

        content = (await page.content()).lower()
        if "iniciar sesión" in content and "correo electrónico" in content:
            return False

        if await _is_rate_limited(page):
            return False

        return True
