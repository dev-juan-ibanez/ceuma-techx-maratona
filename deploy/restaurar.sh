#!/bin/sh
# Restaura um backup gerado por deploy/backup.sh. APAGA os dados atuais do banco!
# Uso: ./deploy/restaurar.sh backups/maratona_2026-11-23_201500.sql.gz
set -eu
[ -f "${1:-}" ] || { echo "Uso: $0 <arquivo .sql.gz>"; exit 1; }
printf "Isto SUBSTITUI todos os dados atuais pelo backup %s. Digite RESTAURAR para continuar: " "$1"
read -r ok
[ "$ok" = "RESTAURAR" ] || { echo "Cancelado."; exit 1; }
gunzip -c "$1" | docker compose exec -T db psql -U maratona -q -v ON_ERROR_STOP=1 maratona
echo "Restaurado. Reinicie a API: docker compose restart api"
