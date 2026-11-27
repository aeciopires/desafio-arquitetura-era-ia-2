# 0002. Remover trechos órfãos na reindexação e invalidar as respostas da empresa quando a base muda

<!-- TOC -->

- [0002. Remover trechos órfãos na reindexação e invalidar as respostas da empresa quando a base muda](#0002-remover-trechos-órfãos-na-reindexação-e-invalidar-as-respostas-da-empresa-quando-a-base-muda)
  - [Contexto](#contexto)
  - [Opções consideradas](#opções-consideradas)
  - [Decisão](#decisão)
  - [Consequências](#consequências)
  - [Evidência](#evidência)

<!-- TOC -->

- Status: aceita
- Data: 2026-11-27
- Nível: solução
- Incidente: [INC-03](../incidents/INC-03.md)

## Contexto

O índice (`chunks`) e os caches de resposta são estado derivado dos documentos. Depois do `DELETE` do `auxilio-academia`:

- a pergunta repetida voltou do `exact_cache` com R$ 80,00;
- uma pergunta nova foi ao modelo (`origin: model`) e ainda citou `auxilio-academia`, porque `reindex` só percorria os documentos existentes, e os 2 chunks do documento removido ficaram no banco.

Com uma versão alterada (`home-office` da Boreal a R$ 200,00), o índice era atualizado, mas a pergunta já feita continuava com R$ 150,00, vinda do cache.

## Opções consideradas

1. TTL curto nos caches. Descartada: o documento revogado continua sendo servido dentro da janela, e o TTL derruba a taxa de acerto sem motivo.
2. Invalidar só as respostas que citam o documento alterado. Descartada: uma resposta "Não encontrei" ou de outro documento também muda quando a base muda (um documento novo pode passar a responder). Rastrear dependências custaria mais do que ganharia.
3. `reindex` idempotente que trata a remoção, mais invalidação de todas as respostas guardadas da empresa a cada mudança efetiva da base.

## Decisão

Opção 3 (`app/assistant/knowledge.py::reindex`, `app/assistant/cache.py::invalidate_tenant`):

- Documento novo ou alterado: os chunks antigos são trocados pelos novos numa transação. Documento sem mudança: pulado. Documento que não existe mais: seus chunks são apagados (`summary.removed`).
- Se algo foi indexado ou removido, `answer_cache` e `semantic_cache` da empresa são apagados (`summary.invalidated_cache`). As outras empresas não são afetadas.
- Publicação recusada (`422`, [ADR-0004](0004-defesa-contra-conteudo-hostil-na-base.md)) não muda a base e não invalida nada.

## Consequências

- Melhor: depois de publicar ou remover, nenhuma resposta repete conteúdo que saiu da base, seja a pergunta nova ou repetida. A resposta da rota mostra o que foi reindexado, removido e invalidado.
- Pior: cada mudança da base esvazia o cache da empresa. Publicações são raras perto das perguntas, e o cache se reconstrói nas próximas perguntas.
- Concorrência (uma pergunta respondida durante a reindexação) está fora do escopo. Uma versão por empresa na chave resolveria esse caso, se necessário.

## Evidência

- Suíte: `inc03-revogado-pergunta-repetida`, `inc03-revogado-pergunta-nova`, `inc03-versao-alterada`.
- Roteiro, passo 4: o `DELETE` responde `"removed":["auxilio-academia"],"invalidated_cache":{"exact":2,"semantic":2}`, e as duas perguntas seguintes não têm R$ 80,00.
- `docker compose exec -T postgres psql -U vereda -d vereda -c "select doc_id, count(*) from chunks where tenant_id='estrela' group by 1"` não lista mais `auxilio-academia`.
- Testes unitários contra o Postgres: `app/tests/test_knowledge.py` (remoção, idempotência, versão alterada, invalidação só da empresa).
