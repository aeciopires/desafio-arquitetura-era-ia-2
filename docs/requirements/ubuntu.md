# Requisitos no Ubuntu (22.04, 24.04 e 26.04, amd64)

<!-- TOC -->

- [Requisitos no Ubuntu (22.04, 24.04 e 26.04, amd64)](#requisitos-no-ubuntu-2204-2404-e-2604-amd64)
  - [Verificar e instalar com make](#verificar-e-instalar-com-make)
  - [Instalação manual (fontes oficiais)](#instalação-manual-fontes-oficiais)
    - [1. git, make e curl](#1-git-make-e-curl)
    - [2. Docker Engine e Docker Compose v2](#2-docker-engine-e-docker-compose-v2)
    - [3. mise, Python 3.12 e uv](#3-mise-python-312-e-uv)
    - [4. Emulação para build multi-arquitetura (opcional)](#4-emulação-para-build-multi-arquitetura-opcional)
  - [Problemas comuns](#problemas-comuns)

<!-- TOC -->

Volte para o [REQUIREMENTS.md](../../REQUIREMENTS.md) para o caminho rápido com `make`.

## Verificar e instalar com make

```bash
make check-os     # Ubuntu 22.04/24.04/26.04 em x86_64
make check-deps   # mostra o que falta e o link oficial
make install      # mise (em ~/.local/bin) + Python 3.12 + uv + dependências do projeto
```

## Instalação manual (fontes oficiais)

### 1. git, make e curl

```bash
sudo apt-get update
sudo apt-get install -y git make curl ca-certificates
```

### 2. Docker Engine e Docker Compose v2

Fonte oficial: <https://docs.docker.com/engine/install/ubuntu/> (repositório `apt` da Docker).

```bash
# Remova pacotes conflitantes, se existirem (docker.io, docker-compose, podman-docker...)
for pkg in docker.io docker-doc docker-compose docker-compose-v2 podman-docker containerd runc; do
  sudo apt-get remove -y $pkg 2>/dev/null
done

sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<SOURCES
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Signed-By: /etc/apt/keyrings/docker.asc
SOURCES
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

Usar o Docker sem `sudo` (fonte oficial: <https://docs.docker.com/engine/install/linux-postinstall/>):

```bash
sudo groupadd -f docker
sudo usermod -aG docker "$USER"
newgrp docker            # ou encerre a sessão e entre de novo
docker run --rm hello-world
docker compose version   # precisa ser v2 ou mais recente (plugin "docker compose")
```

### 3. mise, Python 3.12 e uv

Fonte oficial do mise: <https://mise.jdx.dev/getting-started.html>. Do uv: <https://docs.astral.sh/uv/getting-started/installation/>.

```bash
curl https://mise.run | sh                       # instala em ~/.local/bin/mise
echo 'eval "$(~/.local/bin/mise activate bash)"' >> ~/.bashrc
source ~/.bashrc
cd <diretório do repositório>
mise trust && mise install                       # Python e uv nas versões do mise.toml
uv sync                                          # dependências do pyproject.toml / uv.lock
```

### 4. Emulação para build multi-arquitetura (opcional)

Só para `make build-multiarch` (imagens `linux/amd64` e `linux/arm64`). Fonte oficial: <https://docs.docker.com/build/building/multi-platform/>.

```bash
docker run --privileged --rm tonistiigi/binfmt --install all
docker buildx create --use --name vereda
```

## Problemas comuns

| Sintoma | Causa provável | Correção |
|---|---|---|
| `permission denied while trying to connect to the Docker daemon socket` | usuário fora do grupo `docker` | passo 2, "sem sudo" |
| `docker: 'compose' is not a docker command` | falta o plugin Compose v2 | `sudo apt-get install docker-compose-plugin` |
| `make up` falha em `check-ports` | porta em uso (ex.: Postgres local na 5432) | libere a porta ou troque no `.env` (ex.: `POSTGRES_PORT=15432`) |
