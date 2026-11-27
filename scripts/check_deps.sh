#!/usr/bin/env bash
# Confere as dependências de software do projeto e mostra como instalar o que faltar.
# Docker e Docker Compose v2 são instalados pelo sistema operacional (não pelo mise).
set -u
. "$(dirname "$0")/lib.sh"
errors=0
kernel="$(uname -s)"

if [ "$kernel" = "Darwin" ]; then
  DOCKER_DOC="https://github.com/abiosoft/colima#installation (brew install colima docker docker-compose)"
else
  DOCKER_DOC="https://docs.docker.com/engine/install/ubuntu/"
fi

need() { # need <comando> <link oficial>
  if command -v "$1" >/dev/null 2>&1; then ok check-deps "$1 encontrado: $(command -v "$1")"
  else fail check-deps "$1 não encontrado" "$1 não está instalado ou não está no PATH" "instale: $2"; errors=$((errors+1)); fi
}

need git  "https://git-scm.com/downloads"
need make "sudo apt-get install -y make (Ubuntu) | xcode-select --install (macOS)"
need curl "sudo apt-get install -y curl (Ubuntu) | já incluso no macOS"
need docker "$DOCKER_DOC"

if command -v docker >/dev/null 2>&1; then
  if docker compose version >/dev/null 2>&1; then
    ok check-deps "Docker Compose: $(docker compose version --short 2>/dev/null)"
  else
    fail check-deps "plugin 'docker compose' (v2) não encontrado" "Compose v1 (docker-compose) ou plugin ausente" \
      "Ubuntu: sudo apt-get install docker-compose-plugin; macOS: brew install docker-compose e configure cliPluginsExtraDirs (REQUIREMENTS)"
    errors=$((errors+1))
  fi
  if docker info >/dev/null 2>&1; then
    ok check-deps "daemon Docker acessível"
  else
    if [ "$kernel" = "Darwin" ]; then
      fail check-deps "daemon Docker inacessível" "a VM do Colima está parada" "colima start --cpu 4 --memory 8"
    else
      fail check-deps "daemon Docker inacessível" "serviço parado ou usuário fora do grupo docker" \
        "sudo systemctl start docker; sudo usermod -aG docker \$USER (e abra nova sessão)"
    fi
    errors=$((errors+1))
  fi
fi

if [ "$kernel" = "Darwin" ]; then need colima "https://github.com/abiosoft/colima#installation"; fi

if command -v mise >/dev/null 2>&1 || [ -x "$HOME/.local/bin/mise" ]; then
  ok check-deps "mise encontrado"
else
  warn check-deps "mise não encontrado: rode 'make install' (instala em ~/.local/bin, https://mise.jdx.dev/getting-started.html)"
  errors=$((errors+1))
fi
if command -v uv >/dev/null 2>&1 || mise which uv >/dev/null 2>&1; then
  ok check-deps "uv disponível"
else
  warn check-deps "uv não encontrado: rode 'make install' (gerenciado pelo mise, https://docs.astral.sh/uv/)"
  errors=$((errors+1))
fi

if [ "$errors" -gt 0 ]; then
  fail check-deps "$errors dependência(s) com problema" "veja as mensagens acima" "siga REQUIREMENTS.md"; exit 1
fi
ok check-deps "todas as dependências presentes"
