#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."

: "${PROCESSOR_SSH:?define PROCESSOR_SSH=usuario@host}"
SSH_KEY="${SSH_KEY:-$HOME/.ssh/trabajadores_sync_ed25519}"
TARGET="data/trabajadores.json"
TMP="data/.trabajadores.json.tmp"

ssh -i "$SSH_KEY" -o BatchMode=yes -o ConnectTimeout=15 "$PROCESSOR_SSH" > "$TMP"

if ! python3 -c "import json; json.load(open('$TMP'))" 2>/dev/null; then
    echo "$(date -Is) respuesta invalida, se descarta" >&2
    rm -f "$TMP"
    exit 1
fi

if [ -f "$TARGET" ] && cmp -s "$TMP" "$TARGET"; then
    rm -f "$TMP"
    exit 0
fi

mv "$TMP" "$TARGET"
docker compose --env-file .env -f despliegue/scraper/docker-compose.yml \
    -f despliegue/scraper/docker-compose.scrapers.yml restart
echo "$(date -Is) reparto actualizado"
