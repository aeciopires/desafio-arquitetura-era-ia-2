#!/usr/bin/env bash
# Mostra por que o "docker compose up --wait" falhou: estado dos serviços e as últimas linhas
# de log de cada serviço que não está rodando ou não ficou saudável.
. "$(dirname "$0")/lib.sh"
COMPOSE="${COMPOSE:-docker compose}"
fail "${1:-up}" "'docker compose up --wait' falhou" \
  "um serviço saiu ou não ficou saudável (veja abaixo); porta em uso também derruba a subida" \
  "leia os logs abaixo ('docker compose logs <serviço>'); confira portas com 'make check-ports'"
$COMPOSE ps -a >&2
$COMPOSE ps -a --format '{{.Service}} {{.State}} {{.Health}}' | while read -r service state health; do
  if [ "$state" != "running" ] || [ "$health" = "unhealthy" ] || [ "$health" = "starting" ]; then
    echo "---- últimas linhas de $service ($state ${health:-}) ----" >&2
    $COMPOSE logs --tail 30 "$service" >&2
  fi
done
exit 1
