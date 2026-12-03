#!/usr/bin/env bash
# Prova que uma cópia se consegue restaurar, sem tocar nos dados reais.
# Restaura numa base temporária (filas_verificacao), mostra algumas contagens e apaga-a.
# Uso: scripts/verificar_backup.sh [backups/ficheiro.sql.gz]   (por omissão, a mais recente)
set -euo pipefail
export PATH="/usr/local/bin:/usr/bin:/bin:$PATH"
cd "$(dirname "$0")/.."

FICHEIRO="${1:-$(ls -1t backups/filas-*.sql.gz 2>/dev/null | head -1 || true)}"
if [ -z "$FICHEIRO" ] || [ ! -f "$FICHEIRO" ]; then
  echo "Não há cópias em backups/. Corra primeiro scripts/backup.sh" >&2
  exit 1
fi
gzip -t "$FICHEIRO"

pg() { docker compose exec -T db sh -c 'exec psql -U "$POSTGRES_USER" "$@"' sh "$@"; }
limpar() { pg -d postgres -q -c "DROP DATABASE IF EXISTS filas_verificacao" >/dev/null 2>&1 || true; }
trap limpar EXIT

limpar
pg -d postgres -q -c "CREATE DATABASE filas_verificacao"
gunzip -c "$FICHEIRO" | pg -d filas_verificacao -q -v ON_ERROR_STOP=1 >/dev/null

echo "Cópia: $FICHEIRO"
for tabela in filas_senha filas_atendimento filas_perfilutente filas_actividade; do
  total="$(pg -d filas_verificacao -t -A -c "SELECT count(*) FROM $tabela")"
  echo "  $tabela: $total linhas"
done
echo "Verificação concluída: a cópia restaura-se sem erros."
