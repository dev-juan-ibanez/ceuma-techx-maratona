#!/usr/bin/env sh
# Gera o .env de PRODUÇÃO na VPS (atrás do Traefik). Uso, na raiz do projeto:
#
#   sh deploy/gerar-env.sh techx-maratona.sentinel-tech.cloud
#
# Descobre sozinho a rede do Traefik e a faixa de IPs dela. Confira o resultado antes de subir.
set -eu
DOMINIO="${1:?uso: sh deploy/gerar-env.sh <dominio>}"
[ -f .env ] && { echo "Já existe um .env: apague ou renomeie antes (para não perder a senha do banco)."; exit 1; }

TRAEFIK=$(docker ps --filter "ancestor=traefik" --format '{{.Names}}' | head -n1)
[ -z "$TRAEFIK" ] && TRAEFIK=$(docker ps --format '{{.Names}} {{.Image}}' | awk '$2 ~ /traefik/ {print $1; exit}')
[ -z "$TRAEFIK" ] && { echo "Não achei o container do Traefik."; exit 1; }
REDE=$(docker inspect "$TRAEFIK" --format '{{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}' | awk '{print $1}')
FAIXA=$(docker network inspect "$REDE" --format '{{range .IPAM.Config}}{{.Subnet}} {{end}}' | awk '{print $1}')
ARGS=$(docker inspect "$TRAEFIK" --format '{{range .Config.Cmd}}{{println .}}{{end}}{{range .Args}}{{println .}}{{end}}')
EP_HTTPS=$(echo "$ARGS" | sed -n 's/.*--entrypoints\.\([^.]*\)\.address=:443.*/\1/p' | head -n1)
EP_HTTP=$(echo "$ARGS" | sed -n 's/.*--entrypoints\.\([^.]*\)\.address=:80$/\1/p' | head -n1)
RESOLVER=$(echo "$ARGS" | sed -n 's/.*--certificatesresolvers\.\([^.]*\)\..*/\1/p' | head -n1)
SENHA=$(head -c 32 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 40)

cat > .env <<CONF
# Gerado por deploy/gerar-env.sh em $(date '+%Y-%m-%d %H:%M'). NÃO versionar (o .gitignore já ignora).
COMPOSE_FILE=docker-compose.yml:docker-compose.traefik.yml

DOMINIO=$DOMINIO
TRAEFIK_NETWORK=$REDE
TRAEFIK_ENTRYPOINT=${EP_HTTPS:-websecure}
TRAEFIK_ENTRYPOINT_HTTP=${EP_HTTP:-web}
TRAEFIK_CERTRESOLVER=${RESOLVER:-letsencrypt}
REAL_IP_FROM=$FAIXA

# O nginx da maratona não fica exposto na internet: só o Traefik fala com ele.
PUBLIC_BIND=127.0.0.1
PUBLIC_PORT=8090

POSTGRES_PASSWORD=$SENHA
# true na primeira subida se quiser os usuários e a sala de demonstração (senha pública!).
SEED_DEMO=false
CONF
chmod 600 .env
echo "Gerado .env para https://$DOMINIO"
echo "  Traefik: $TRAEFIK | rede: $REDE ($FAIXA) | entrypoints: ${EP_HTTPS:-websecure?}/${EP_HTTP:-web?} | certresolver: ${RESOLVER:-letsencrypt?}"
echo "  (os que aparecem com '?' não foram encontrados: confira com 'docker inspect $TRAEFIK')"
