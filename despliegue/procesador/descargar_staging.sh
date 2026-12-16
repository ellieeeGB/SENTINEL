#!/bin/sh
set -eu

ALIAS="${MINIO_ALIAS:-sentinel}"
BUCKET="${MINIO_BUCKET:-sentinel-media}"
PREFIX="${STAGING_MINIO_PREFIX:-staging/inbox}"
INTERVAL="${STAGING_SYNC_INTERVAL_SEC:-60}"

mc alias set "$ALIAS" "$MINIO_ENDPOINT" "$MINIO_ACCESS_KEY" "$MINIO_SECRET_KEY"
mkdir -p /data/staging

while true; do
  mc find "$ALIAS/$BUCKET/$PREFIX" --name "*.ready.jsonl" 2>/dev/null | while read -r object; do
    [ -n "$object" ] || continue
    base="$(basename "$object")"
    tmp="/data/staging/$base.downloading"
    target="/data/staging/$base"
    if [ -e "$target" ] || [ -e "$tmp" ]; then
      continue
    fi
    if mc cp "$object" "$tmp"; then
      mv "$tmp" "$target"
      mc rm "$object"
      echo "staging downloaded: $object -> $target"
    else
      rm -f "$tmp"
    fi
  done
  sleep "$INTERVAL"
done
