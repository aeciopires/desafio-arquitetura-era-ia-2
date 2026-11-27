# 0008. Adicionar Prometheus, Loki e Grafana para correlacionar métricas, traces e logs

<!-- TOC -->

- [0008. Adicionar Prometheus, Loki e Grafana para correlacionar métricas, traces e logs](#0008-adicionar-prometheus-loki-e-grafana-para-correlacionar-métricas-traces-e-logs)
  - [Contexto](#contexto)
  - [Opções consideradas](#opções-consideradas)
  - [Decisão](#decisão)
  - [Consequências](#consequências)
  - [Evidência](#evidência)

<!-- TOC -->

- Status: aceita
- Data: 2026-11-27
- Nível: solução
- Requisito: pedido adicional (Prometheus e Grafana com dashboards, Grafana integrado ao Jaeger, Loki para logs). A restrição do TASK.md exige um ADR para cada serviço além do `otel-collector`.

## Contexto

O Jaeger mostra cada requisição, mas não tendências: custo por minuto, taxa de acerto dos caches, fração da entrada lida do cache do provider (o sinal do INC-04), bloqueios da defesa (INC-05). Os logs ficavam só no `docker compose logs`, sem ligação com o trace. O TASK.md deixa métricas, dashboards e alertas fora do escopo avaliado; aqui eles entram como acréscimo de operação, sem mudar o que o avaliador confere.

## Opções consideradas

1. Nenhum serviço extra: só o Jaeger. Descartada: não atende o pedido.
2. Prometheus raspando a aplicação direto. Descartada: cria um segundo caminho de telemetria fora do Collector e contradiz o [ADR-0005](0005-politica-de-telemetria.md).
3. Tudo pelo Collector. A aplicação exporta métricas e logs por OTLP; o Collector expõe as métricas para o Prometheus e envia os logs ao Loki (OTLP), com a mesma redação. O Grafana lê os três (Prometheus, Loki, Jaeger).

## Decisão

Opção 3, com um papel para cada serviço:

- `prometheus` (`prom/prometheus`): guarda as métricas, raspando `otel-collector:8889`, com retenção de 2 dias.
- `loki` (`grafana/loki`, monolítico, disco local): guarda os logs, recebidos por OTLP, com `trace_id` em structured metadata.
- `grafana` (`grafana/grafana`): visualização, com datasources provisionados e correlação trace → logs (`tracesToLogsV2`) e log → trace (derived field `trace_id`). Dois dashboards versionados em `observability/grafana/dashboards/`: "Assistente: camada de IA" e "Assistente: regra de negócio".

Os três ficam presos ao `127.0.0.1`. Nenhum é dependência do `app`: se caírem, o assistente e o gate continuam. Prometheus e Grafana têm healthcheck. As imagens do Loki e do Collector não têm shell, então ficam com `service_started`.

## Consequências

- Melhor: métricas, traces e logs correlacionados para operar o assistente; os sinais dos incidentes viram painéis.
- Pior: mais três imagens para baixar no CI e na subida, e mais memória (o Grafana sem login fica com acesso anônimo de Editor, só local).
- Logs redigidos no Collector, como os traces: a busca por CPF e salário no Loki também dá zero (teste de integração).

## Evidência

- `docker compose ps` mostra `prometheus`, `loki` e `grafana` saudáveis ou no ar; `curl -s localhost:3000/api/datasources` lista Prometheus, Loki e Jaeger.
- `tests/integration/test_roteiro_avaliador.py::test_metricas_e_logs_chegam_ao_prometheus_e_ao_loki`.
- [docs/observability.md](../observability.md): métricas, painéis e consultas.
