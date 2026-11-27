# Observabilidade

<!-- TOC -->

- [Observabilidade](#observabilidade)
  - [Pipeline](#pipeline)
  - [Spans e atributos por etapa](#spans-e-atributos-por-etapa)
  - [Política de captura de conteúdo](#política-de-captura-de-conteúdo)
  - [Onde a redação acontece](#onde-a-redação-acontece)
  - [Métricas (Prometheus)](#métricas-prometheus)
  - [Grafana](#grafana)

<!-- TOC -->

Decisões em [ADR-0005](adr/0005-politica-de-telemetria.md) (traces, captura e redação) e [ADR-0008](adr/0008-prometheus-grafana-e-loki.md) (métricas e logs).

**Analogia: a caixa-preta do avião.** Cada etapa de uma resposta grava um registro (span). Quando algo dá errado, não basta saber que o voo atrasou: é preciso saber em que trecho. E a caixa-preta não pode gravar as senhas dos passageiros: por isso existe a triagem (o Collector) antes do arquivo.

## Pipeline

```mermaid
flowchart LR
    APP["app<br/>OpenTelemetry SDK"] -->|"OTLP HTTP :4318<br/>traces, métricas, logs"| OC
    subgraph OC["otel-collector"]
        direction TB
        R["receiver otlp"] --> ML["memory_limiter"]
        ML --> RD["transform/redact<br/>CPF, Salário:, valores com milhar"]
        RD --> B["batch"]
    end
    OC -->|"OTLP gRPC"| J["Jaeger"]
    OC -->|":8889 scrape"| P["Prometheus"]
    OC -->|"OTLP HTTP /otlp"| L["Loki"]
    G["Grafana"] --> J
    G --> P
    G --> L
```

A aplicação exporta só para o Collector (`OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318`). Só o Collector fala com os backends.

## Spans e atributos por etapa

Um `/ask` que chega ao modelo gera o trace abaixo (serviço `vereda-assistant`):

| Span | Etapa | Atributos |
|---|---|---|
| `ask` (raiz) | requisição | `app.tenant_id`, `app.employee_id`, `app.origin`, `app.personal`, `app.semantic_similarity` (quando houver); em `development`: `app.question`, `app.answer` |
| `cache.lookup` | consulta aos caches | agrupa as três abaixo |
| `cache.exact.lookup` | cache exato | `app.cache.result` = `hit`, `miss` ou `skip_personal` |
| `embeddings text-embedding-fake` | embedding da pergunta | `gen_ai.operation.name=embeddings`, `gen_ai.request.model` |
| `cache.semantic.lookup` | cache semântico | `app.cache.result`, `app.cache.similarity` |
| `hr.get_employee` | dados do colaborador (só pessoal) | `app.hr.found` |
| `retrieval.search` | busca de trechos | `app.retrieval.top_k`, `app.retrieval.doc_ids` |
| `guard.context` | sanitização do contexto | `app.guard.dropped_lines` |
| `prompt.build` | montagem das mensagens | |
| `chat gpt-fake-large` | chamada ao modelo (GenAI semantic conventions) | `gen_ai.operation.name=chat`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens`; em `development`: `gen_ai.input.messages`, `gen_ai.output.messages` |
| `guard.output` | política de saída | `app.guard.blocked`, `app.guard.rules` |
| `cache.store` | gravação nos caches | `app.cache.stored` |

Publicação e remoção geram `documents.publish` / `documents.delete`, com `guard.publish` e `knowledge.reindex`.

## Política de captura de conteúdo

Uma configuração só (`app/assistant/config.py::_capture_content`):

| `APP_ENV` | Conteúdo no trace | Como subir |
|---|---|---|
| `production` (padrão) | nenhum: sem pergunta, mensagens ou resposta | `docker compose up -d --build --wait` ou `make up` |
| `development` | `gen_ai.input.messages` (system e user, com `Data e hora atual: ...`), `gen_ai.output.messages`, `app.question`, `app.answer` | `APP_ENV=development docker compose up -d --wait app` ou `make up-dev` |

`OTEL_CAPTURE_CONTENT=true|false` sobrescreve o padrão do ambiente. Para voltar: `APP_ENV=production docker compose up -d --wait app` ou `make up-prod`.

## Onde a redação acontece

1. **Na aplicação:** decide o que capturar (nada em `production`) e minimiza o que vai ao modelo (CPF e salário só quando a pergunta pede).
2. **No Collector**, em todos os ambientes e para traces e logs (`otel/collector.yaml`, processador `transform/redact`): CPF → `[CPF REDIGIDO]`, `Salário: ...` → `Salário: [SALÁRIO REDIGIDO]`, valores com milhar → `[VALOR REDIGIDO]`.

Conferência (o resultado é `0` nos dois ambientes):

```bash
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" \
  | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|4\.850,00|3\.200,00|7\.400,00|5\.950,00' | wc -l
```

## Métricas (Prometheus)

| Métrica (Prometheus) | Tipo | Rótulos | Para que serve |
|---|---|---|---|
| `gen_ai_client_token_usage` | histograma | `gen_ai_token_type` (input, cache_read, output), `gen_ai_request_model` | tokens e fração lida do cache do provider (INC-04) |
| `gen_ai_client_operation_duration_seconds` | histograma | `gen_ai_request_model` | latência das chamadas ao modelo |
| `assistant_provider_cost_USD_total` | contador | `gen_ai_request_model` | custo estimado (preços do provider-fake) |
| `assistant_questions_total` | contador | `tenant`, `origin`, `personal` | perguntas por empresa e origem |
| `assistant_cache_lookups_total` | contador | `cache`, `result`, `tenant` | acertos, faltas e pulos dos caches |
| `assistant_ask_duration_seconds` | histograma | `tenant`, `origin`, `personal` | latência do `/ask` |
| `assistant_documents_changes_total` | contador | `tenant`, `action` (publish, delete, rejected) | mudanças na base |
| `assistant_guard_blocks_total` | contador | `stage` (publish, context, output), `tenant` | ação da defesa do INC-05 |

## Grafana

`http://localhost:3000` (acesso anônimo local), pasta **Vereda RH**:

- **Assistente: camada de IA**: chamadas por minuto, tokens por tipo, fração da entrada lida do cache do provider, custo no período e por minuto, latência p50/p95.
- **Assistente: regra de negócio**: perguntas por origem e por empresa, consultas aos caches, perguntas pessoais, duração do `/ask`, documentos publicados, removidos e recusados, bloqueios da defesa e os logs do assistente (Loki).

Correlação: no Explore, um trace do Jaeger abre os logs do mesmo `trace_id` no Loki (`tracesToLogsV2`), e uma linha de log do Loki abre o trace (derived field `trace_id`).
