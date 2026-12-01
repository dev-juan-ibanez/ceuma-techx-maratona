#!/bin/sh
# Backup do banco da maratona (PostgreSQL do docker compose) em backups/AAAA-MM-DD_HHMM.sql.gz
# Uso: ./deploy/backup.sh            (rode da raiz do projeto)
# Dica: agende no cron, ex.: a cada 10 min durante a prova:  */10 * * * * cd /caminho && ./deploy/backup.sh
set -eu
mkdir -p backups
ARQ="backups/maratona_$(date +%Y-%m-%d_%H%M%S).sql.gz"
docker compose exec -T db pg_dump -U maratona --clean --if-exists maratona | gzip > "$ARQ"
# mantém só os 50 backups mais recentes
ls -1t backups/maratona_*.sql.gz 2>/dev/null | tail -n +51 | xargs -r rm -f
echo "Backup salvo em $ARQ ($(du -h "$ARQ" | cut -f1))"
