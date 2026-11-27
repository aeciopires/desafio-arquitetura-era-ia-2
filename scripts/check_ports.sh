#!/usr/bin/env bash
# Confere se as portas do host usadas pelo compose estão livres.
# Cada porta pode ser trocada por uma variável no .env (veja .env.example).
set -u
. "$(dirname "$0")/lib.sh"
# Valores do .env só valem quando não vazios e quando a variável não veio do ambiente.
if [ -f .env ]; then
  while IFS='=' read -r key value; do
    case "$key" in ''|\#*) continue ;; esac
    value="${value%\"}"; value="${value#\"}"
    if [ -n "$value" ] && [ -z "${!key:-}" ]; then export "$key=$value"; fi
  done < .env
fi

PORTS="EDGE_PORT:8000 PROVIDER_PORT:8090 HR_PORT:8091 POSTGRES_PORT:5432 JAEGER_UI_PORT:16686 \
APP_PORT:8080 PROMETHEUS_PORT:9090 GRAFANA_PORT:3000 LOKI_PORT:3100"

project="${COMPOSE_PROJECT_NAME:-$(basename "$PWD")}"
running="$(docker compose ps -q 2>/dev/null | wc -l)"
errors=0

port_in_use() {
  if command -v ss >/dev/null 2>&1; then ss -Hltn "sport = :$1" 2>/dev/null | grep -q .
  elif command -v lsof >/dev/null 2>&1; then lsof -nP -iTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1
  else return 1; fi
}
who_uses() { _who "$1" || echo "processo desconhecido (rode: sudo ss -ltnp | grep :$1)"; }
_who() {
  local out=""
  if command -v lsof >/dev/null 2>&1; then out="$(lsof -nP -iTCP:"$1" -sTCP:LISTEN 2>/dev/null | awk 'NR==2{print $1" (pid "$2")"}')"; fi
  if [ -z "$out" ] && command -v ss >/dev/null 2>&1; then out="$(ss -Hltnp "sport = :$1" 2>/dev/null | grep -o 'users:(("[^"]*' | head -1 | cut -d'"' -f2)"; fi
  [ -n "$out" ] && echo "$out"
}

for entry in $PORTS; do
  var="${entry%%:*}"; default="${entry#*:}"
  value="${!var:-$default}"
  if port_in_use "$value"; then
    if [ "$running" -gt 0 ] && docker compose ps --format '{{.Ports}}' 2>/dev/null | grep -q ":$value->"; then
      ok check-ports "$var=$value já usada por este projeto ($project)"
    else
      fail check-ports "porta $value ($var) em uso por $(who_uses "$value")" \
        "outro processo ou container escuta nessa porta" \
        "libere a porta ou defina outra no .env, por exemplo: $var=$((value+10000))"
      errors=$((errors+1))
    fi
  else
    ok check-ports "$var=$value livre"
  fi
done
[ "$errors" -eq 0 ] || exit 1
