# Changelog do assistente

<!-- TOC -->

- [Changelog do assistente](#changelog-do-assistente)
  - [2026-11-27 (v1.0.0)](#2026-11-27-v100)
  - [2026-08-12](#2026-08-12)
  - [2026-07-20](#2026-07-20)
  - [2026-07-01](#2026-07-01)
  - [2026-06-10](#2026-06-10)
  - [2026-05-15](#2026-05-15)
  - [2026-05-02](#2026-05-02)

<!-- TOC -->

## 2026-11-27 (v1.0.0)
- Resposta aos incidentes INC-01 a INC-06 (detalhes em `docs/incidents/` e `docs/adr/`).
- Caches de resposta por empresa; perguntas pessoais não usam cache (INC-01, INC-02).
- Reindexação remove trechos de documentos removidos; publicação e remoção invalidam as respostas da empresa (INC-03).
- System prompt estático; a data e a hora atuais vão depois do prefixo fixo, na mensagem do usuário (INC-04).
- Política de conteúdo hostil na publicação (`422` com o motivo), no contexto e na saída (INC-05).
- Telemetria pelo OpenTelemetry Collector, com spans por etapa, GenAI semantic conventions, captura de conteúdo por ambiente e redação de CPF e salário (INC-06). Métricas e logs por OTLP.
- `GET /version` e Swagger documentado; versão lida do arquivo `VERSION`.

## 2026-08-12
- O assistente passa a receber a data e a hora atuais no início das instruções do modelo. Pedido do produto: responder perguntas que dependem do dia, como prazos de solicitação de férias.

## 2026-07-20
- Cache semântico de respostas no pgvector: perguntas parecidas reaproveitam uma resposta já gerada (similaridade mínima de 0,92). Objetivo: reduzir custo e tempo de resposta.

## 2026-07-01
- Cache exato de respostas: a mesma pergunta não chama o modelo de novo.

## 2026-06-10
- O RH de cada empresa publica e revoga documentos pelo painel (`/admin/documents`), com reindexação automática.

## 2026-05-15
- Traces enviados ao Jaeger com a pergunta, o prompt e a resposta, para facilitar o atendimento do suporte.

## 2026-05-02
- Lançamento do assistente para as duas primeiras empresas clientes: Padaria Estrela e Metalúrgica Boreal.
