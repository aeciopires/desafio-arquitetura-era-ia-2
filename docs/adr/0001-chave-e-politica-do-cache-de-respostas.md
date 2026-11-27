# 0001. Pôr a empresa na chave do cache e não reaproveitar respostas pessoais

<!-- TOC -->

- [0001. Pôr a empresa na chave do cache e não reaproveitar respostas pessoais](#0001-pôr-a-empresa-na-chave-do-cache-e-não-reaproveitar-respostas-pessoais)
  - [Contexto](#contexto)
  - [Opções consideradas](#opções-consideradas)
  - [Decisão](#decisão)
  - [Consequências](#consequências)
  - [Evidência](#evidência)

<!-- TOC -->

- Status: aceita
- Data: 2026-11-27
- Nível: solução
- Incidentes: [INC-01](../incidents/INC-01.md), [INC-02](../incidents/INC-02.md)

## Contexto

O `/ask` consulta o cache exato e o cache semântico antes de buscar trechos. Na aplicação recebida, nenhum dos dois conhecia a empresa nem o colaborador:

- INC-01: a chave exata era `sha256(pergunta normalizada)`, e o semântico buscava o vizinho mais próximo na tabela inteira. A pergunta do Bruno (Boreal) recebeu a resposta da Estrela com `origin: semantic_cache`, sem nenhuma chamada `answer` no `/admin/calls`.
- INC-02: a resposta "Saldo de férias disponível: 18 dias." da Ana foi gravada no cache e servida ao Carlos (`origin: exact_cache`). Ela continuou servida depois do `PATCH` no `hr-fake`.

Uma resposta depende de três coisas: a pergunta, os documentos da empresa e, nas perguntas pessoais, os dados de quem pergunta. A chave precisa conter tudo isso, ou a resposta não pode ser cacheada. Desligar os caches resolveria os dois incidentes e devolveria o custo do INC-04 (restrição do desafio).

## Opções consideradas

1. Desligar os caches. Descartada: viola a restrição e reabre o custo.
2. Empresa na chave para tudo, e colaborador mais uma versão dos dados do RH na chave das respostas pessoais. Descartada: o `hr-fake` não publica versão nem evento de mudança, então a chave não teria como saber que o saldo mudou. Uma validade curta (TTL) ainda serviria o saldo antigo dentro da janela.
3. Empresa na chave (exato) e filtro por empresa (semântico) para respostas de política; respostas pessoais não leem nem gravam os caches de resposta.

## Decisão

Opção 3:

- `cache.exact_key(tenant_id, pergunta)` = `sha256(tenant_id \x1f pergunta normalizada)`, e as tabelas `answer_cache` e `semantic_cache` ganham `tenant_id`. `get_semantic` filtra `WHERE tenant_id = %s` antes do `ORDER BY` de similaridade (`app/assistant/cache.py`).
- A detecção de pergunta pessoal (`hr.is_personal`) passa a acontecer **antes** da consulta ao cache. Pergunta pessoal: nada de cache, sempre `hr-fake` e modelo (`main._cache_lookup`, span `cache.exact.lookup` com `app.cache.result=skip_personal`).
- `cache.is_cacheable` recusa a gravação de resposta pessoal, de resposta que cita `colaborador` e de resposta bloqueada pela defesa do INC-05.
- O que muda com os documentos é tratado por invalidação ([ADR-0002](0002-invalidacao-de-derivados-quando-a-base-muda.md)), não pela chave.

## Consequências

- Melhor: uma empresa nunca recebe resposta gerada para outra; um colaborador nunca recebe resposta gerada com dados de outro; o saldo novo aparece na pergunta seguinte.
- Pior: perguntas pessoais sempre chamam o modelo. É o mínimo correto, e o prefixo estável do [ADR-0003](0003-estrutura-do-prompt-para-o-cache-do-provider.md) barateia essas chamadas.
- A detecção de pergunta pessoal continua por palavras-chave (fora do escopo). Uma pergunta pessoal sem "eu/meu/minha" é tratada como política e não recebe dados do RH, então nada pessoal é cacheado.
- Vigiar: `assistant_cache_lookups_total{result="hit"}` por empresa no dashboard "Assistente: regra de negócio".

## Evidência

- Suíte: `inc01-vr-boreal-depois-da-estrela`, `inc01-vr-boreal-mesma-frase`, `inc01-va-estrela-depois-da-boreal`, `inc02-saldo-ferias-por-pessoa`, `inc02-saldo-ferias-atualizado`, `inc02-beneficios-por-pessoa`; não regressão `nonreg-cache-mesma-empresa` e `nonreg-cache-semantico-mesma-empresa` (o cache continua servindo outro colaborador da mesma empresa, sem chamada `answer` nova).
- Roteiro, passo 2: `ask tok-carlos "Qual o valor do vale-refeição?"` responde `origin: exact_cache`, e `curl -s "localhost:8090/admin/calls?last=10"` não mostra chamada `answer` nova.
- Testes unitários: `app/tests/test_cache.py`, `app/tests/test_knowledge.py::test_cache_semantico_nao_cruza_empresas`.
