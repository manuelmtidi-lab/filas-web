#!/usr/bin/env bash
# Restaura uma cópia e SUBSTITUI os dados actuais. Antes, guarda uma cópia do estado actual.
# Uso: scripts/restaurar.sh backups/filas-AAAAMMDD-HHMMSS.sql.gz
set -euo pipefail
export PATH="/usr/local/bin:/usr/bin:/bin:$PATH"
cd "$(dirname "$0")/.."

FICHEIRO="${1:-}"
if [ -z "$FICHEIRO" ] || [ ! -f "$FICHEIRO" ]; then
  echo "Uso: scripts/restaurar.sh backups/<ficheiro>.sql.gz" >&2
  exit 1
fi
gzip -t "$FICHEIRO"

echo "Isto SUBSTITUI os dados actuais pelos de: $FICHEIRO"
read -r -p "Escreva SIM para continuar: " RESPOSTA
if [ "$RESPOSTA" != "SIM" ]; then
  echo "Cancelado."
  exit 1
fi

echo "A guardar uma cópia do estado actual..."
scripts/backup.sh

docker compose stop web
trap 'docker compose start web' EXIT
gunzip -c "$FICHEIRO" | docker compose exec -T db sh -c 'exec psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -q -v ON_ERROR_STOP=1' >/dev/null
echo "Restauro concluído."
