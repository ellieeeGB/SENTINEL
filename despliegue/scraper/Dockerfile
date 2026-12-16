FROM python:3.12-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 \
    libdbus-1-3 libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 \
    libxrandr2 libgbm1 libasound2 libpango-1.0-0 libcairo2 \
    fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY dependencias/base.txt dependencias/scraper.txt ./
RUN pip install --no-cache-dir --upgrade pip wheel \
    && pip install --no-cache-dir -r scraper.txt

RUN playwright install chromium

COPY sentinel ./sentinel

ENV PYTHONUNBUFFERED=1
ENV LAKE_DIR=/data/lake
ENV STAGING_DIR=/data/staging
ENV FB_STATE_PATH=/data/lake/session/fb_state.json
ENV WORKER_MODE=scraper
ENV COMMENT_SCRAPE_ENABLED=false

CMD ["python", "-m", "sentinel", "ejecutar-worker"]
