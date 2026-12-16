FROM python:3.12-slim-bookworm

WORKDIR /app

COPY dependencias/base.txt dependencias/procesador.txt ./
RUN pip install --no-cache-dir --upgrade pip wheel \
    && pip install --no-cache-dir -r procesador.txt

RUN pip install --no-cache-dir \
    "https://github.com/explosion/spacy-models/releases/download/es_core_news_sm-3.8.0/es_core_news_sm-3.8.0-py3-none-any.whl"

COPY sentinel ./sentinel

ENV PYTHONUNBUFFERED=1
ENV LAKE_DIR=/data/lake
ENV STAGING_DIR=/data/staging
ENV WORKER_MODE=processor
ENV COMMENT_SCRAPE_ENABLED=false

CMD ["python", "-m", "sentinel", "ejecutar-worker"]
