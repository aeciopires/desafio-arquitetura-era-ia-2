# Requisitos de software

<!-- TOC -->

- [Requisitos de software](#requisitos-de-software)
  - [Caminho rápido (com make)](#caminho-rápido-com-make)
  - [O que cada ferramenta faz](#o-que-cada-ferramenta-faz)

<!-- TOC -->

O projeto roda em:

| Sistema operacional | Arquiteturas | Docker | Instruções |
|---|---|---|---|
| Ubuntu 22.04, 24.04 e 26.04 | amd64 (x86_64) | Docker Engine + plugin Compose v2 | [docs/requirements/ubuntu.md](docs/requirements/ubuntu.md) |
| macOS | amd64 (Intel) e arm64 (Apple Silicon) | Colima + CLI `docker` + `docker-compose` (sem Docker Desktop) | [docs/requirements/macos.md](docs/requirements/macos.md) |

## Caminho rápido (com make)

```bash
make check-os      # confere se o sistema operacional é suportado e diz qual arquivo seguir
make check-deps    # confere Docker, Compose v2, daemon/Colima, mise, uv, git, make e curl
make install       # instala o mise em ~/.local/bin e as dependências do projeto (nada global)
```

`make check-deps` mostra, para cada dependência faltando, a causa provável e o link oficial de instalação. Docker e Docker Compose **não** são instalados pelo `make install`: siga o arquivo do seu sistema operacional.

## O que cada ferramenta faz

| Ferramenta | Para que | Gerenciada por |
|---|---|---|
| Docker Engine (ou Colima no macOS) e Docker Compose v2 | sobe todos os serviços | sistema operacional |
| git, make, curl | clone, atalhos e verificações | sistema operacional |
| mise | instala as versões exatas de Python e uv (`mise.toml`) | `make install` (em `~/.local/bin`) |
| Python 3.12 | suíte, gate, testes e scripts | mise |
| uv | ambiente virtual e dependências Python (`pyproject.toml`, `uv.lock`) | mise |
