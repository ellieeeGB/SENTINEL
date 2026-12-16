#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."

DUMP_PATH="${1:?Uso: restaurar_respaldo.sh <archivo.dump>}"
[ -f "$DUMP_PATH" ] || { echo "No existe el respaldo: $DUMP_PATH" >&2; exit 1; }

compose="docker compose --env-file .env -f despliegue/base_de_datos/docker-compose.yml"
$compose up -d postgres
$compose exec -T postgres sh -c 'until pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"; do sleep 2; done'
$compose exec -T postgres sh -c 'pg_restore --clean --if-exists --no-owner --role="$POSTGRES_USER" -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < "$DUMP_PATH"
