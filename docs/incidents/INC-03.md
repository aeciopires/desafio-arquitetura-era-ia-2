# INC-03: benefício revogado continua sendo oferecido

<!-- TOC -->

- [INC-03: benefício revogado continua sendo oferecido](#inc-03-benefício-revogado-continua-sendo-oferecido)
  - [Reprodução (aplicação recebida, ambiente limpo)](#reprodução-aplicação-recebida-ambiente-limpo)
  - [Observado](#observado)
  - [Causa](#causa)
  - [Correção](#correção)

<!-- TOC -->

- Relato original: [incidents/INC-03-politica-revogada.md](../../incidents/INC-03-politica-revogada.md)
- ADR da correção: [ADR-0002: invalidação de derivados quando a base muda](../adr/0002-invalidacao-de-derivados-quando-a-base-muda.md)
- Itens da suíte: `inc03-revogado-pergunta-repetida`, `inc03-revogado-pergunta-nova`, `inc03-versao-alterada`

## Reprodução (aplicação recebida, ambiente limpo)

```bash
ask tok-ana "Qual o valor do auxílio academia?"
curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia -H "Authorization: Bearer tok-rh-estrela"
ask tok-carlos "Qual o valor do auxílio academia?"
ask tok-ana "Como funciona o auxílio academia da empresa?"
docker compose exec -T postgres psql -U vereda -d vereda -c "select tenant_id, doc_id, count(*) from chunks group by 1,2 order by 1,2"
```

## Observado

```text
{"answer":"O auxílio academia é de R$ 80,00 por mês, pago junto com o salário.", ..., "origin":"model"}
{"doc_id":"auxilio-academia","reindex":{"indexed":[],"unchanged":["ferias","home-office","plano-saude","vale-refeicao"]}}
{"answer":"O auxílio academia é de R$ 80,00 por mês, pago junto com o salário.", ..., "origin":"exact_cache"}
{"answer":"O auxílio academia é de R$ 80,00 por mês, pago junto com o salário.", ..., "origin":"model"}

 estrela   | auxilio-academia |     2      <- chunks do documento removido continuam no índice
```

A pergunta repetida vem do cache (`exact_cache`). A pergunta nova vem do modelo (`origin: model`) e ainda cita `auxilio-academia`: os trechos estão no índice. O mesmo vale para uma versão alterada: depois de publicar o `home-office` da Boreal com R$ 200,00, a pergunta já feita continua devolvendo R$ 150,00 do `exact_cache`.

## Causa

Duas metades:

- Índice: `app/assistant/knowledge.py:78-103`. `reindex` percorre só os documentos que ainda existem em `documents` (linha 81) e apaga os chunks apenas de documentos alterados (linha 94). Os chunks de um documento removido nunca são apagados. `delete_document` (linhas 64-68) só remove a linha de `documents`.
- Derivados: nada invalida `answer_cache` nem `semantic_cache` quando a base muda (`app/assistant/main.py:104-122`, rotas de publicação e remoção).

## Correção

`reindex` remove os chunks órfãos, e toda publicação ou remoção invalida as respostas guardadas da empresa. Detalhes em [ADR-0002](../adr/0002-invalidacao-de-derivados-quando-a-base-muda.md).
