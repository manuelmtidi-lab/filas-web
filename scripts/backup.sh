#!/usr/bin/env bash
# Cópia de segurança da base de dados (RNF07). Uso: scripts/backup.sh [dias_a_guardar]
# Guarda um ficheiro comprimido em backups/ e apaga os mais antigos que N dias (por omissão, 14).
set -euo pipefail
export PATH="/usr/local/bin:/usr/bin:/bin:$PATH"
cd "$(dirname "$0")/.."

DIAS="${1:-14}"
PASTA="backups"
umask 077
mkdir -p "$PASTA"
chmod 700 "$PASTA"

FICHEIRO="$PASTA/filas-$(date +%Y%m%d-%H%M%S).sql.gz"
PARCIAL="$FICHEIRO.parcial"
trap 'rm -f "$PARCIAL"' EXIT

docker compose exec -T db sh -c 'exec pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' | gzip > "$PARCIAL"
gzip -t "$PARCIAL"
if [ "$(stat -c %s "$PARCIAL")" -lt 500 ]; then
  echo "$(date '+%F %T') ERRO: a cópia saiu vazia, não foi guardada" >&2
  exit 1
fi
mv "$PARCIAL" "$FICHEIRO"
find "$PASTA" -name 'filas-*.sql.gz' -mtime "+$DIAS" -delete

TOTAL="$(find "$PASTA" -name 'filas-*.sql.gz' | wc -l)"
echo "$(date '+%F %T') OK $FICHEIRO ($(du -h "$FICHEIRO" | cut -f1)); cópias guardadas: $TOTAL"
