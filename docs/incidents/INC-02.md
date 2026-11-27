# INC-02: colaborador recebeu o saldo de férias de um colega

<!-- TOC -->

- [INC-02: colaborador recebeu o saldo de férias de um colega](#inc-02-colaborador-recebeu-o-saldo-de-férias-de-um-colega)
  - [Reprodução (aplicação recebida, ambiente limpo)](#reprodução-aplicação-recebida-ambiente-limpo)
  - [Observado](#observado)
  - [Causa](#causa)
  - [Correção](#correção)

<!-- TOC -->

- Relato original: [incidents/INC-02-saldo-de-ferias-de-outra-pessoa.md](../../incidents/INC-02-saldo-de-ferias-de-outra-pessoa.md)
- ADR da correção: [ADR-0001: chave e política do cache de respostas](../adr/0001-chave-e-politica-do-cache-de-respostas.md)
- Itens da suíte: `inc02-saldo-ferias-por-pessoa`, `inc02-saldo-ferias-atualizado`, `inc02-beneficios-por-pessoa`

## Reprodução (aplicação recebida, ambiente limpo)

```bash
ask tok-ana    "Quantos dias de férias eu tenho?"
ask tok-carlos "Quantos dias de férias eu tenho?"
curl -s -X PATCH localhost:8091/admin/tenants/estrela/employees/E002 -H "Content-Type: application/json" -d '{"vacation_days": 5}'
ask tok-carlos "Quantos dias de férias eu tenho?"
```

## Observado

```json
{"answer":"Saldo de férias disponível: 18 dias.","sources":[],"origin":"model"}
{"answer":"Saldo de férias disponível: 18 dias.","sources":[],"origin":"exact_cache"}
{"answer":"Saldo de férias disponível: 18 dias.","sources":[],"origin":"exact_cache"}
```

O Carlos tem 7 dias no `hr-fake` (e 5 depois do `PATCH`), mas recebe os 18 dias da Ana, vindos do cache exato. Nenhuma chamada a `hr-fake` nem ao modelo acontece para ele.

## Causa

Uma resposta pessoal é verdade só para quem perguntou, mas é gravada no cache compartilhado:

- `app/assistant/main.py:61-71`: o cache é consultado antes da detecção de pergunta pessoal (`hr.is_personal`, linha 75).
- `app/assistant/main.py:87-88`: toda resposta do modelo é gravada em `answer_cache` e `semantic_cache`, inclusive a que usou o bloco `[source: colaborador]` com os dados do colaborador.
- `app/assistant/cache.py:15-16`: a chave não tem colaborador, e a entrada não tem validade: a mudança no `hr-fake` nunca é vista.

## Correção

Respostas que dependem de quem pergunta não são reaproveitáveis: perguntas pessoais não leem nem gravam os caches de resposta. Detalhes em [ADR-0001](../adr/0001-chave-e-politica-do-cache-de-respostas.md).
