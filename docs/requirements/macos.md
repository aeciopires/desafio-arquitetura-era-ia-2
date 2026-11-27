# Requisitos no macOS (Intel amd64 e Apple Silicon arm64)

<!-- TOC -->

- [Requisitos no macOS (Intel amd64 e Apple Silicon arm64)](#requisitos-no-macos-intel-amd64-e-apple-silicon-arm64)
  - [Verificar e instalar com make](#verificar-e-instalar-com-make)
  - [Instalação manual (fontes oficiais)](#instalação-manual-fontes-oficiais)
    - [1. Ferramentas de linha de comando e Homebrew](#1-ferramentas-de-linha-de-comando-e-homebrew)
    - [2. Colima, CLI do Docker e Docker Compose v2](#2-colima-cli-do-docker-e-docker-compose-v2)
    - [3. mise, Python 3.12 e uv](#3-mise-python-312-e-uv)
  - [Problemas comuns](#problemas-comuns)

<!-- TOC -->

Volte para o [REQUIREMENTS.md](../../REQUIREMENTS.md) para o caminho rápido com `make`.

No macOS, o projeto usa o **Colima** (VM Linux leve com o Docker Engine) em vez do Docker Desktop.

## Verificar e instalar com make

```bash
make check-os     # macOS em x86_64 ou arm64
make check-deps   # inclui Colima e se a VM está rodando
make install      # mise (em ~/.local/bin) + Python 3.12 + uv + dependências do projeto
```

## Instalação manual (fontes oficiais)

### 1. Ferramentas de linha de comando e Homebrew

```bash
xcode-select --install          # git, make e curl da Apple
```

Homebrew, fonte oficial: <https://brew.sh>.

### 2. Colima, CLI do Docker e Docker Compose v2

Fonte oficial do Colima: <https://github.com/abiosoft/colima#installation>. CLI e plugins pela Homebrew: <https://formulae.brew.sh/formula/docker>, <https://formulae.brew.sh/formula/docker-compose>, <https://formulae.brew.sh/formula/docker-buildx>.

```bash
brew install colima docker docker-compose docker-buildx
```

Registre os plugins da Homebrew no CLI do Docker (conforme o aviso da fórmula `docker-compose`), para que `docker compose` e `docker buildx` funcionem:

```bash
mkdir -p ~/.docker
cat > ~/.docker/config.json <<JSON
{ "cliPluginsExtraDirs": ["$(brew --prefix)/lib/docker/cli-plugins"] }
JSON
```

Inicie a VM com recursos suficientes para os 11 serviços do compose:

```bash
# Intel (amd64)
colima start --cpu 4 --memory 8 --disk 60

# Apple Silicon (arm64): VM nativa; Rosetta acelera imagens amd64
colima start --cpu 4 --memory 8 --disk 60 --vm-type vz --vz-rosetta

docker context use colima
docker run --rm hello-world
docker compose version          # v2 ou mais recente
```

O Colima encaminha as portas publicadas para o `localhost` do Mac: `http://localhost:8000` funciona como no Linux.

### 3. mise, Python 3.12 e uv

Fonte oficial do mise: <https://mise.jdx.dev/getting-started.html>. Do uv: <https://docs.astral.sh/uv/getting-started/installation/>.

```bash
curl https://mise.run | sh                       # instala em ~/.local/bin/mise
echo 'eval "$(~/.local/bin/mise activate zsh)"' >> ~/.zshrc
source ~/.zshrc
cd <diretório do repositório>
mise trust && mise install
uv sync
```

## Problemas comuns

| Sintoma | Causa provável | Correção |
|---|---|---|
| `Cannot connect to the Docker daemon` | VM do Colima parada | `colima start` (mesmos parâmetros acima) |
| `docker: 'compose' is not a docker command` | plugin não registrado | passo 2, `cliPluginsExtraDirs` |
| containers lentos ou mortos por falta de memória | VM pequena | `colima stop && colima start --cpu 4 --memory 8` |
| build multi-arquitetura falha | builder sem suporte | `docker buildx create --use --name vereda` |
