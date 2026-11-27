# 0007. Versionar o .env.example sem valores e dar ao compose a chave padrão do simulador

<!-- TOC -->

- [0007. Versionar o .env.example sem valores e dar ao compose a chave padrão do simulador](#0007-versionar-o-envexample-sem-valores-e-dar-ao-compose-a-chave-padrão-do-simulador)
  - [Contexto](#contexto)
  - [Opções consideradas](#opções-consideradas)
  - [Decisão](#decisão)
  - [Consequências](#consequências)
  - [Evidência](#evidência)

<!-- TOC -->

- Status: aceita
- Data: 2026-11-27
- Nível: software
- Requisito: pedido adicional ("nenhuma chave de API versionada") sem quebrar `cp .env.example .env` do roteiro

## Contexto

O pedido adicional exige `.env.example` só com os nomes das variáveis, sem valores. O roteiro do avaliador exige que `docker compose down -v && cp .env.example .env && docker compose up -d --build --wait` funcione sem passo manual. O `provider-fake` recusa chave vazia (`authorized()` exige `FAKE_OPENAI_KEY` não vazia). Nesse conflito, o enunciado inicial prevalece.

## Opções consideradas

1. Manter a chave no `.env.example`, como no repositório base. Descartada: contraria o pedido adicional.
2. `.env.example` sem valores e um passo manual para preencher. Descartada: quebra o roteiro.
3. `.env.example` sem valores, e o `compose.yaml` com `FAKE_OPENAI_KEY: ${FAKE_OPENAI_KEY:-sk-fake-openai-0001}` no `provider-fake` e no `app`.

## Decisão

Opção 3. O valor padrão é a chave pública do simulador, que só funciona contra o `provider-fake` e não é segredo. Uma chave real seria definida só no `.env` (fora do Git) e prevaleceria sobre o padrão. Todas as variáveis vazias do `.env` contam como ausentes (`config.env`, `${VAR:-padrão}` no compose, `$(or ...)` no Makefile).

## Consequências

- O fluxo do avaliador continua sem passo manual, e o repositório não versiona nenhuma chave real.
- Se a aplicação apontar para um provider real, a chave precisa estar no `.env`. Sem ela, a aplicação registra no log: `ERRO [config]: FAKE_OPENAI_KEY vazia ...` / `o provider recusou a chave (401)`.

## Evidência

- `cat .env.example` mostra `FAKE_OPENAI_KEY=` vazio; `docker compose config | grep FAKE_OPENAI_KEY` mostra o padrão.
- Roteiro, passo 1, e o job `gate` do workflow (`cp .env.example .env` e subida sem passo manual).
