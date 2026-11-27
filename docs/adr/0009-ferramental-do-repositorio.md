# 0009. Padronizar o ferramental: mise, uv, Makefile e sistemas operacionais suportados

<!-- TOC -->

- [0009. Padronizar o ferramental: mise, uv, Makefile e sistemas operacionais suportados](#0009-padronizar-o-ferramental-mise-uv-makefile-e-sistemas-operacionais-suportados)
  - [Contexto](#contexto)
  - [Opções consideradas](#opções-consideradas)
  - [Decisão](#decisão)
  - [Consequências](#consequências)
  - [Evidência](#evidência)

<!-- TOC -->

- Status: aceita
- Data: 2026-11-27
- Nível: corporativa
- Requisito: pedidos adicionais (Makefile, mise, uv, VERSION, Ubuntu e macOS com Colima)

## Contexto

Qualquer pessoa do time precisa clonar, subir o ambiente, rodar um comando e ver os incidentes cobertos. Versões diferentes de Python, ferramentas instaladas globalmente e diferenças entre Ubuntu e macOS custam tempo e geram falsos problemas.

## Opções consideradas

1. Instruções manuais no README. Descartada: não há verificação, e cada máquina fica diferente.
2. Tudo em containers (inclusive a suíte). Descartada: dificulta depurar a suíte e os testes localmente.
3. mise para as ferramentas de desenvolvimento (Python 3.12 e uv, versões exatas em `mise.toml`), uv para as dependências Python (`pyproject.toml` + `uv.lock`), Makefile como interface única, e Docker e Docker Compose v2 instalados pelo sistema operacional.

## Decisão

Opção 3:

- `make install` instala o mise em `~/.local/bin` (instalador oficial), roda `mise install` e `uv sync`. Nada global, nada de Docker.
- `make check-os` aceita Ubuntu 22.04, 24.04 e 26.04 (amd64) e macOS (amd64 e arm64); `make check-deps` confere as dependências e mostra o link oficial de instalação.
- No macOS, o Docker roda via Colima (sem Docker Desktop).
- O `VERSION` (1.0.0) é a fonte única da versão: imagem (`additional_contexts`), `/version`, OpenAPI, `service.version` na telemetria e relatório da suíte.
- `make build-multiarch` gera a imagem do app para `linux/amd64` e `linux/arm64` (buildx).
- Tudo tem equivalente sem make (README, "Como rodar").

## Consequências

- Um caminho conhecido do clone ao gate, com mensagens de erro que apontam a causa e a correção.
- A atualização de versões só acontece quando pedida explicitamente, pelo procedimento do [CLAUDE.md](../../CLAUDE.md).

## Evidência

- `make help`, `make check-os`, `make check-deps`, `make version`.
- `app/tests/test_config_and_version.py::test_versao_vem_do_arquivo_version`.
