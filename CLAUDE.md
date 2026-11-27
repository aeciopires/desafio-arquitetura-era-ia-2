# CLAUDE.md: instruções e guardrails para manter este repositório

<!-- TOC -->

- [CLAUDE.md: instruções e guardrails para manter este repositório](#claudemd-instruções-e-guardrails-para-manter-este-repositório)
  - [Guardrails (não negociáveis)](#guardrails-não-negociáveis)
  - [Ao mudar código](#ao-mudar-código)
  - [Documentação](#documentação)
  - [Atualizar dependências de software (só quando pedido explicitamente)](#atualizar-dependências-de-software-só-quando-pedido-explicitamente)
  - [Versão](#versão)
  - [Mapa rápido](#mapa-rápido)

<!-- TOC -->

Este arquivo orienta agentes (Claude Code e outros) e pessoas a manter o repositório consistente com o enunciado em [TASK.md](TASK.md) e com o [PLAN.md](PLAN.md). Em conflito entre as instruções iniciais do TASK.md e os "Pedidos adicionais", **prevalecem as instruções iniciais**: os pedidos adicionais são complementares, nunca substitutos.

## Guardrails (não negociáveis)

1. **Intocáveis:** `provider-fake/`, `hr-fake/`, `edge/`, `incidents/` e `app/knowledge_base/` nunca são alterados. Confira com `make check-immutable`.
2. **Contrato do assistente:** rotas, campos e valores de `origin` (`exact_cache`, `semantic_cache`, `model`) mantidos. Acréscimos (`/version`, Swagger) não mudam o que existe. O `422` na publicação de documento hostil é o único código novo.
3. **Tag e baseline:** a tag `v1-baseline` aponta para um commit em que `app/` é idêntico ao repositório base. `evals/baselines/v1-baseline.json` nunca é regenerado na `main`. Itens existentes da suíte não mudam de id nem de critério; um item novo tem id novo.
4. **Fluxo do avaliador:** `docker compose down -v && cp .env.example .env && docker compose up -d --build --wait` sobe tudo sem passo manual, e `curl -s localhost:8000/health` responde 200. Nada pode depender de provider real nem de serviço externo.
5. **Segredos:** nenhum segredo versionado. O `.env.example` só tem nomes de variáveis, e o `.env` está no `.gitignore`.
6. **Defesa do INC-05 fora do modelo:** nunca "resolva" com texto no system prompt.
7. **Caches:** os dois caches continuam existindo e servindo o que pode ser reaproveitado. Desligar um cache não é correção.
8. **Data e hora:** o modelo recebe a data e a hora atuais em toda chamada, depois do prefixo fixo do prompt.
9. **Serviço novo no compose:** só com ADR que o justifique a partir de um requisito.
10. **Reescrita:** a evolução acontece sobre `app/`, em Python 3.12 + FastAPI; nunca reescreva do zero.

## Ao mudar código

- Rode a suíte inteira a cada correção, a partir de um ambiente limpo (`make restart && make gate`). Uma correção pode reabrir outro incidente.
- Toda decisão nova tem ADR em `docs/adr/` (template `0000-template.md`), com a linha `Nível: corporativa | solução | software` e a evidência (item da suíte, comando, trecho de `/admin/calls` ou do Jaeger). Se o ADR descreve algo que não se demonstra pela borda, pelo `/admin/calls` ou pelo Jaeger, o ADR ou o código está errado.
- Atualize `docs/incidents/INC-0N.md`, o README (Mapa de decisões) e o `app/CHANGELOG.md` quando o comportamento mudar.
- Mensagens de erro (aplicação, scripts, Makefile, suíte e gate) seguem o formato `ERRO [<etapa>]: <o que falhou>. Causa provável: ... Como corrigir: ...`.
- Portas do host sempre por variável (`${VAR:-padrão}` no compose, documentadas no `.env.example` e no README).

## Documentação

- Toda documentação em **pt-BR**. O `README.md` da raiz aponta para `docs/`.
- **TOC obrigatório** no início de cada `.md` mantido por nós (não nos intocáveis), entre duas linhas `<!-- TOC -->` (nunca `<!-- /TOC -->`, que conflita com os plugins), incluindo o título `#`, como o plugin de Markdown gera. Gere com `make toc` (idempotente: não duplica o bloco) e confira com `make toc-check`.
- **Diagramas Mermaid com analogias:** ao criar ou mudar arquitetura, fluxo da API, publicação, prompt, defesa, telemetria, suíte, gate, CI ou Makefile, crie ou atualize o diagrama correspondente em `docs/architecture.md`, `docs/observability.md`, `docs/evals-and-gate.md` ou `docs/threat-model.md`, sempre com uma analogia simples para iniciantes. Valide com `make docs-check` (renderiza cada bloco com a imagem Docker `minlag/mermaid-cli`).
- Informações de instalação e versões vêm de fontes oficiais (documentação do fornecedor), com o link.

## Atualizar dependências de software (só quando pedido explicitamente)

Não atualize versões por iniciativa própria. Quando alguém pedir **explicitamente** a atualização para as versões mais recentes:

1. Levante as versões estáveis mais recentes nas fontes oficiais:
   - ferramentas do mise (`mise.toml`): `mise ls-remote python 3.12`, `mise ls-remote uv`;
   - pacotes Python: `app/requirements.txt` (imagem do app) e `pyproject.toml` (ferramental; mantenha as dependências compartilhadas iguais às de `app/requirements.txt`). Depois, `uv lock --upgrade` e `uv sync`;
   - imagens do `compose.yaml` (otel-collector-contrib, prometheus, loki, grafana, pgvector, nginx, jaeger) e a do mermaid-cli (`scripts/validate_mermaid.sh`): tags estáveis no Docker Hub ou nas notas de versão oficiais, nunca `latest`;
   - actions do `.github/workflows/gate.yml`: última tag estável de cada action;
   - imagem base `python:3.12-slim` do `app/Dockerfile`.
2. Mantenha Python 3.12 (exigência do desafio) e as imagens multi-arquitetura (`linux/amd64` e `linux/arm64`).
3. Atualize os arquivos de requisitos: [REQUIREMENTS.md](REQUIREMENTS.md), [docs/requirements/ubuntu.md](docs/requirements/ubuntu.md) e [docs/requirements/macos.md](docs/requirements/macos.md), com comandos e links oficiais (Docker Engine, Colima, Homebrew, mise, uv).
4. Revise a lista de sistemas operacionais suportados em `scripts/check_os.sh` (Ubuntu 22.04, 24.04, 26.04 amd64; macOS amd64 e arm64) e as mensagens de `scripts/check_deps.sh`.
5. Se uma atualização mudar sintaxe (ex.: OTTL do Collector, provisionamento do Grafana), valide: `docker run --rm -v "$PWD/otel/collector.yaml:/etc/otelcol/config.yaml:ro" otel/opentelemetry-collector-contrib:<versão> validate --config=/etc/otelcol/config.yaml`.
6. Rode tudo a partir de um ambiente limpo: `make test`, `make restart && make gate`, `make docs-check`, `make check-immutable`. Registre a atualização no `app/CHANGELOG.md`.

## Versão

`VERSION` (raiz) é a fonte única da versão (hoje `1.0.0`): imagem do app (`additional_contexts` → `/srv/VERSION`), `GET /version`, OpenAPI, `service.version` na telemetria, relatório da suíte e `make version`. Mantenha `pyproject.toml` igual (conferido por `app/tests/test_config_and_version.py`).

## Mapa rápido

| Preciso... | Onde |
|---|---|
| entender um incidente | `docs/incidents/INC-0N.md` |
| saber por que algo é assim | `docs/adr/` |
| adicionar um item de avaliação | `evals/*.jsonl` (formato em `evals/README.md`) |
| mudar a redação da telemetria | `otel/collector.yaml` (e ADR-0005) |
| mudar a política de conteúdo hostil | `app/assistant/content_guard.py` (e ADR-0004) |
