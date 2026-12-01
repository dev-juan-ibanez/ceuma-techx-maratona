#!/bin/sh
# Entrada da API no Docker: aplica migrações, cria dados de demonstração (se SEED_DEMO=true) e sobe.
set -e

# O Postgres pode levar alguns segundos além do healthcheck para aceitar conexões da rede.
tentativas=0
until alembic upgrade head; do
  tentativas=$((tentativas + 1))
  [ "$tentativas" -ge 10 ] && echo "Banco indisponível" && exit 1
  echo "Aguardando o banco... ($tentativas)"; sleep 2
done

# Questão padrão "Boas-vindas" (aquecimento): sempre, também em produção. Idempotente.
python -m scripts.questao_padrao || echo "Aviso: não foi possível garantir a questão padrão"

if [ "${SEED_DEMO:-false}" = "true" ]; then
  python -m scripts.init_db --demo
fi

# Sem --proxy-headers: quem decide em qual IP confiar é TRUST_PROXY (app/core/ratelimit.py).
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers
