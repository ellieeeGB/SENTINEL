#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON="${PYTHON:-python3}"
"$PYTHON" -c "import sys; assert sys.version_info >= (3, 11)" || { echo "Se requiere Python 3.11 o superior" >&2; exit 1; }

[ -d .venv ] || "$PYTHON" -m venv .venv
source .venv/bin/activate

pip install --upgrade pip wheel
pip install -r requirements.txt
playwright install --with-deps chromium
python -m spacy download es_core_news_sm

mkdir -p data/staging data/lake/session
[ -f .env ] || cp .env.example .env

echo "Listo. Edita .env y ejecuta: python -m sentinel ejecutar-worker --once"
