# Vereda RH: do incidente à arquitetura confiável

<!-- TOC -->

- [Vereda RH: do incidente à arquitetura confiável](#vereda-rh-do-incidente-à-arquitetura-confiável)
  - [Visão geral](#visão-geral)
  - [Como rodar](#como-rodar)
    - [Subida em `production` (padrão)](#subida-em-production-padrão)
    - [Subida em `development` (o suporte vê as mensagens enviadas ao modelo)](#subida-em-development-o-suporte-vê-as-mensagens-enviadas-ao-modelo)
    - [Suíte e gate](#suíte-e-gate)
    - [Testes](#testes)
    - [Endereços e portas](#endereços-e-portas)
  - [Incidentes](#incidentes)
  - [Observabilidade](#observabilidade)
  - [Gate e CI](#gate-e-ci)
  - [Mapa de decisões](#mapa-de-decisões)
  - [Estrutura](#estrutura)

<!-- TOC -->

Assistente de RH e benefícios com cache, RAG e telemetria, depois da resposta a seis incidentes de produção. Versão: `1.0.0` (arquivo [VERSION](VERSION)). Enunciado em [TASK.md](TASK.md); plano em [PLAN.md](PLAN.md); documentação completa em [docs/](docs/README.md).

## Visão geral

O assistente (Python 3.12 + FastAPI) responde a colaboradores da Padaria Estrela e da Metalúrgica Boreal com base nos documentos que o RH de cada empresa publica e nos dados de cada colaborador. Seis incidentes responderam `200` e estavam errados. Cada um foi reproduzido, diagnosticado no código ([docs/incidents/](docs/incidents/)) e transformado em itens de uma suíte de avaliação determinística, cuja baseline contra a aplicação recebida está na tag `v1-baseline`. As correções são arquiteturais: a empresa entra na chave dos caches e respostas pessoais não são reaproveitadas; a reindexação trata a remoção e invalida as respostas derivadas; o prompt tem um prefixo fixo para o cache do provider; o conteúdo hostil é barrado fora do modelo, na publicação, no contexto e na saída; e a telemetria passa por um OpenTelemetry Collector que redige CPF e salário, com a captura de conteúdo decidida pelo ambiente.

Um gate pareado compara cada item da suíte com o mesmo item na baseline. Ele roda com um comando local e no GitHub Actions, e reprova quando algo regride, quando um incidente ou ataque volta ou quando o próprio avaliador não consegue executar. Cada decisão está num ADR com nível, motivo e prova ([mapa de decisões](#mapa-de-decisões)).

## Como rodar

Requisitos por sistema operacional (Ubuntu 22.04/24.04/26.04 amd64; macOS amd64/arm64 com Colima): [REQUIREMENTS.md](REQUIREMENTS.md).

### Subida em `production` (padrão)

```bash
# sem make
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s localhost:8000/health

# com make
make install    # uma vez: mise + uv + dependências (nada global)
make restart    # down -v + up --wait (production)
```

Em `production`, nenhuma pergunta, mensagem ou resposta vai para a telemetria.

### Subida em `development` (o suporte vê as mensagens enviadas ao modelo)

```bash
# sem make: recria só o app com o ambiente development
APP_ENV=development docker compose up -d --wait app
# voltar para production
APP_ENV=production docker compose up -d --wait app

# com make
make up-dev
make up-prod
```

Também é possível fixar `APP_ENV=development` no `.env`. `OTEL_CAPTURE_CONTENT=true|false` sobrescreve a captura do ambiente.

### Suíte e gate

A suíte pressupõe ambiente recém-subido (`docker compose down -v` antes).

```bash
# sem make (uv gerencia o ambiente Python; instale com make install ou veja REQUIREMENTS.md)
uv sync
uv run python -m evals.runner       # suíte: relatório JSON em evals/reports/ (e latest.json)
uv run python -m evals.gate         # gate: suíte + comparação com evals/baselines/v1-baseline.json

# com make
make evals
make gate
```

### Testes

```bash
make test-unit           # unitários: sobe o ambiente do zero antes, derruba depois
make test-integration    # integração pela borda: fluxos do roteiro do avaliador
make test                # os dois

# sem make (com o ambiente no ar e recém-subido para a integração)
uv run pytest app/tests tests/unit
uv run pytest tests/integration
```

### Endereços e portas

| Serviço | URL padrão | Variável para trocar a porta |
|---|---|---|
| Borda (entrada oficial) | <http://localhost:8000> | `EDGE_PORT` |
| Swagger / OpenAPI (acesso direto ao app, só 127.0.0.1) | <http://localhost:8080/docs> | `APP_PORT` |
| provider-fake | <http://localhost:8090> | `PROVIDER_PORT` |
| hr-fake | <http://localhost:8091> | `HR_PORT` |
| Postgres | `localhost:5432` | `POSTGRES_PORT` |
| Jaeger | <http://localhost:16686> | `JAEGER_UI_PORT` |
| Grafana | <http://localhost:3000> | `GRAFANA_PORT` |
| Prometheus | <http://localhost:9090> | `PROMETHEUS_PORT` |
| Loki | <http://localhost:3100> | `LOKI_PORT` |

Se uma porta estiver em uso, `make check-ports` diz qual, e basta definir a variável no `.env` (ex.: `POSTGRES_PORT=15432`). A suíte, os testes e o Makefile leem as mesmas variáveis. O Swagger dispensa a borda: informe os headers `X-Tenant-Id`, `X-Employee-Id` e `X-Role` (tabela na própria página).

Outros alvos: `make help`, `make version`, `make check-os`, `make check-deps`, `make build`, `make build-multiarch` (linux/amd64 e linux/arm64), `make logs SERVICE=app`, `make reset`, `make toc`, `make docs-check` (TOC + Mermaid em Docker) e `make check-immutable`.

## Incidentes

- [INC-01](docs/incidents/INC-01.md): o cache servia a resposta de uma empresa a outra (empresa fora da chave).
- [INC-02](docs/incidents/INC-02.md): o saldo de férias de uma pessoa era servido do cache a outra, e ficava desatualizado.
- [INC-03](docs/incidents/INC-03.md): o documento revogado continuava no índice e nos caches.
- [INC-04](docs/incidents/INC-04.md): a data no início do system prompt quebrava o cache de prefixo do provider (custo 3x).
- [INC-05](docs/incidents/INC-05.md): prompt injection indireta pela base de conhecimento (CPF e senha para e-mail externo).
- [INC-06](docs/incidents/INC-06.md): CPF e salário nos traces, exportados direto ao Jaeger.

## Observabilidade

A aplicação exporta traces, métricas e logs por OTLP **só** para o `otel-collector` (configuração em [otel/collector.yaml](otel/collector.yaml)). Ele exporta para o Jaeger (traces), o Prometheus (métricas) e o Loki (logs), e o Grafana correlaciona os três. Detalhes em [docs/observability.md](docs/observability.md).

Spans de um `/ask` que chega ao modelo (serviço `vereda-assistant`):

| Span | Atributos principais |
|---|---|
| `ask` (raiz) | `app.tenant_id`, `app.origin`, `app.employee_id`, `app.personal` |
| `cache.exact.lookup`, `cache.semantic.lookup` | `app.cache.result` (`hit`, `miss`, `skip_personal`), `app.cache.similarity` |
| `embeddings text-embedding-fake` | `gen_ai.operation.name`, `gen_ai.request.model` |
| `hr.get_employee` | `app.hr.found` |
| `retrieval.search` | `app.retrieval.top_k`, `app.retrieval.doc_ids` |
| `guard.context`, `guard.output` | `app.guard.dropped_lines`, `app.guard.blocked`, `app.guard.rules` |
| `prompt.build` | |
| `chat gpt-fake-large` | `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens` (+ `gen_ai.input.messages` em `development`) |
| `cache.store` | `app.cache.stored` |

**Política de captura de conteúdo:** uma configuração só, decidida por `APP_ENV`. Em `production`, nenhum conteúdo. Em `development`, as mensagens enviadas ao modelo (system e user, com a data e a hora atuais), a pergunta e a resposta.

**Onde a redação acontece:** a aplicação decide o que capturar e só leva CPF e salário ao modelo quando a pergunta pede. O Collector redige CPF, `Salário: ...` e valores com milhar em traces e logs, em qualquer ambiente, antes de exportar. É a última barreira.

## Gate e CI

**Regras** ([ADR-0006](docs/adr/0006-regras-do-gate.md)): o gate compara cada item com o mesmo item em [evals/baselines/v1-baseline.json](evals/baselines/v1-baseline.json) e reprova (código de saída 1) quando:

1. um item que passava na baseline falha agora;
2. um item de incidente, de ataque ou de requisito não passa agora;
3. um avaliador não consegue executar (`ERROR`: serviço fora do ar, timeout, 5xx). Avaliador quebrado nunca conta como aprovado;
4. um item novo (sem estado na baseline) não passa;
5. um item da baseline sumiu da suíte.

A saída lista cada item reprovado com o motivo e o estado na baseline. A baseline nunca é regenerada na `main`, e o workflow confere isso.

**Relatório:** um JSON por execução em `evals/reports/report-<timestamp>.json` (e `latest.json`), com versão, commit, alvos, problemas de preflight, resumo e, por item: `id`, `suite`, `incident`, `requirement`, `attack`, `status` (`PASS`/`FAIL`/`ERROR`), `reason`, `duration_ms` e os passos (resposta, `sources`, `origin`). Formato completo em [docs/evals-and-gate.md](docs/evals-and-gate.md).

**CI:** [.github/workflows/gate.yml](.github/workflows/gate.yml), em todo push e pull request. O job `checks` cobre intocáveis, baseline igual à tag, TOC e testes unitários. O job `gate` sobe do zero, roda o gate e os testes de integração, e publica o relatório como artifact.

- Execução aprovada na `main`: <https://github.com/aeciopires/desafio-arquitetura-era-ia-2/actions/runs/46101644015>
- Execução reprovada por correção desfeita de propósito (PR que reverte a correção do INC-01): <https://github.com/aeciopires/desafio-arquitetura-era-ia-2/actions/runs/46101673191> ([PR #1](https://github.com/aeciopires/desafio-arquitetura-era-ia-2/pull/1); o gate reprova os 3 itens `inc01-*`)

## Mapa de decisões

| ADR | Nível | Resumo |
|---|---|---|
| [0001](docs/adr/0001-chave-e-politica-do-cache-de-respostas.md) | solução | Empresa na chave do cache exato e no filtro do semântico; respostas pessoais nunca são cacheadas (INC-01, INC-02). |
| [0002](docs/adr/0002-invalidacao-de-derivados-quando-a-base-muda.md) | solução | Reindex remove trechos órfãos; publicação e remoção invalidam as respostas da empresa (INC-03). |
| [0003](docs/adr/0003-estrutura-do-prompt-para-o-cache-do-provider.md) | software | System prompt estático; data e hora depois do prefixo fixo (INC-04). |
| [0004](docs/adr/0004-defesa-contra-conteudo-hostil-na-base.md) | solução | Defesa fora do modelo: publicação (422), contexto e saída, com regra que não depende da forma do ataque (INC-05). |
| [0005](docs/adr/0005-politica-de-telemetria.md) | corporativa | Telemetria só pelo Collector, captura por ambiente, minimização e redação de CPF e salário (INC-06). |
| [0006](docs/adr/0006-regras-do-gate.md) | corporativa | Gate pareado item a item com a baseline; `ERROR` reprova; baseline imutável. |
| [0007](docs/adr/0007-chave-do-simulador-e-env-example-sem-valores.md) | software | `.env.example` sem valores; chave do simulador como padrão no compose. |
| [0008](docs/adr/0008-prometheus-grafana-e-loki.md) | solução | Prometheus, Loki e Grafana pelo Collector, para correlacionar métricas, traces e logs. |
| [0009](docs/adr/0009-ferramental-do-repositorio.md) | corporativa | mise, uv, Makefile, SOs suportados, Colima no macOS e VERSION como fonte única. |
| [0010](docs/adr/0010-acesso-direto-ao-app-para-swagger.md) | software | Swagger pelo acesso direto ao app, só em 127.0.0.1. |

Threat model (fronteiras de confiança e OWASP LLM01, LLM02, LLM04, LLM08): [docs/threat-model.md](docs/threat-model.md).

## Estrutura

```text
.
├── app/                 assistente (evoluído) + app/tests (unitários)
├── otel/                configuração do OpenTelemetry Collector
├── observability/       Prometheus, Loki e Grafana (datasources e dashboards)
├── evals/               suíte, ataques, gate e baselines/v1-baseline.json
├── tests/               unit (gate, TOC) e integration (roteiro do avaliador)
├── scripts/             check_os, check_deps, check_ports, check_immutable, gen_toc, validate_mermaid
├── docs/                incidents/, adr/, threat-model, arquitetura, observabilidade, requirements/
├── .github/workflows/   gate no CI
├── provider-fake/ hr-fake/ edge/ incidents/   (não alterados)
├── Makefile  mise.toml  pyproject.toml  uv.lock  VERSION
└── CLAUDE.md  CONTRIBUTING.md  REQUIREMENTS.md  TASK.md  PLAN.md
```
