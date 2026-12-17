#!/usr/bin/env bash
# Sube los JSON cifrados de la carpeta $1 a la rama «marfeel-datos», reemplazando su único commit
# (así el repo no acumula versiones viejas). Conserva el otro archivo que ya estuviera publicado.
set -euo pipefail
SALIDA="$(cd "$1" && pwd)"
ls "$SALIDA"/*.json >/dev/null 2>&1 || { echo "No hay datos para publicar."; exit 0; }
REPO="https://x-access-token:${TOKEN}@github.com/${GITHUB_REPOSITORY}"
TMP="$(mktemp -d)"; cd "$TMP"
git init -q -b marfeel-datos
git remote add origin "$REPO"
if git fetch -q --depth=1 origin marfeel-datos 2>/dev/null; then git checkout -q FETCH_HEAD -- . 2>/dev/null || true; fi
cp "$SALIDA"/* .
git add -A
git -c user.name="github-actions[bot]" -c user.email="41898699+github-actions[bot]@users.noreply.github.com" \
  commit -q -m "Datos cifrados del tablero Marfeel ($(date '+%d/%m %H:%M'))"
git push -q -f origin HEAD:marfeel-datos
echo "Publicado: $(ls *.json | tr '\n' ' ')"
