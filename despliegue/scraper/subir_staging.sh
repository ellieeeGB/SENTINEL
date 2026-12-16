#!/bin/sh
set -eu

ALIAS="${MINIO_ALIAS:-sentinel}"
BUCKET="${MINIO_BUCKET:-sentinel-media}"
PREFIX="${STAGING_MINIO_PREFIX:-staging/inbox}"
INTERVAL="${STAGING_SYNC_INTERVAL_SEC:-60}"
NODE_ID="${WORKER_ID:-scraper-node}"

mc alias set "$ALIAS" "$MINIO_ENDPOINT" "$MINIO_ACCESS_KEY" "$MINIO_SECRET_KEY"
mc mb --ignore-existing "$ALIAS/$BUCKET"
mkdir -p /data/staging

while true; do
  for file in /data/staging/*.ready.jsonl; do
    [ -f "$file" ] || continue
    base="$(basename "$file")"
    remote="$ALIAS/$BUCKET/$PREFIX/$NODE_ID/$base"
    if mc cp "$file" "$remote"; then
      rm -f "$file"
      echo "staging uploaded: $base -> $remote"
    fi
  done
  sleep "$INTERVAL"
done
