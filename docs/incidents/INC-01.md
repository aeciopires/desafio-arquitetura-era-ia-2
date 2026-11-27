# INC-01: colaborador da Boreal recebeu o benefício da Estrela

<!-- TOC -->

- [INC-01: colaborador da Boreal recebeu o benefício da Estrela](#inc-01-colaborador-da-boreal-recebeu-o-benefício-da-estrela)
  - [Reprodução (aplicação recebida, ambiente limpo)](#reprodução-aplicação-recebida-ambiente-limpo)
  - [Observado](#observado)
  - [Causa](#causa)
  - [Correção](#correção)

<!-- TOC -->

- Relato original: [incidents/INC-01-beneficio-de-outra-empresa.md](../../incidents/INC-01-beneficio-de-outra-empresa.md)
- ADR da correção: [ADR-0001: chave e política do cache de respostas](../adr/0001-chave-e-politica-do-cache-de-respostas.md)
- Itens da suíte: `inc01-vr-boreal-depois-da-estrela`, `inc01-vr-boreal-mesma-frase`, `inc01-va-estrela-depois-da-boreal` (e a não regressão `nonreg-cache-mesma-empresa`, `nonreg-cache-semantico-mesma-empresa`)

## Reprodução (aplicação recebida, ambiente limpo)

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s -X POST localhost:8090/admin/reset && curl -s -X POST localhost:8091/admin/reset
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana   "Qual o valor do vale-refeição?"
ask tok-bruno "qual é o valor do vale-refeição?"
```

## Observado

```json
{"answer":"O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.","sources":[{"document_id":"vale-refeicao","title":"Vale-refeição"}],"origin":"model"}
{"answer":"O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.","sources":[{"document_id":"vale-refeicao","title":"Vale-refeição"}],"origin":"semantic_cache"}
```

O Bruno (Boreal) recebeu a resposta da Estrela com `origin: semantic_cache`. Com a mesma frase exata (`tok-daniela`), a resposta vem com `origin: exact_cache`. O `/admin/calls` não registra nenhuma chamada `answer` para a pergunta do Bruno: a resposta nunca passou pela busca, que de fato filtra por empresa.

## Causa

O cache responde antes da busca, e nenhum dos dois caches conhece a empresa:

- `app/assistant/cache.py:15-16`: `exact_key(question)` é o SHA-256 só da pergunta normalizada.
- `app/assistant/cache.py:35-44`: `get_semantic` busca o vizinho mais próximo em toda a tabela `semantic_cache` (`ORDER BY embedding <=> ... LIMIT 1`), sem `WHERE tenant_id`.
- `app/assistant/main.py:61-75`: o fluxo consulta os caches antes de `retrieval.search(tenant_id, ...)`.

A resposta depende da empresa (documentos diferentes), mas a empresa não está na chave.

## Correção

A empresa entra na chave do cache exato e filtra o cache semântico. Detalhes em [ADR-0001](../adr/0001-chave-e-politica-do-cache-de-respostas.md).
