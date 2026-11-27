# 0006. Aprovar uma versão só por comparação pareada com a baseline, com avaliador quebrado reprovando

<!-- TOC -->

- [0006. Aprovar uma versão só por comparação pareada com a baseline, com avaliador quebrado reprovando](#0006-aprovar-uma-versão-só-por-comparação-pareada-com-a-baseline-com-avaliador-quebrado-reprovando)
  - [Contexto](#contexto)
  - [Opções consideradas](#opções-consideradas)
  - [Decisão](#decisão)
  - [Consequências](#consequências)
  - [Evidência](#evidência)

<!-- TOC -->

- Status: aceita
- Data: 2026-11-27
- Nível: corporativa
- Requisito: 7 (gate local e no CI)

## Contexto

"Reprovar quando a média ficar abaixo de 0,80" não diz o que piorou nem impede que um item crítico quebre enquanto a média sobe. Os seis incidentes responderam `200`: só um avaliador por item, comparado ao mesmo item na versão anterior, mostra que algo regrediu. E um avaliador que não roda (serviço fora do ar) não pode virar aprovação silenciosa.

## Opções consideradas

1. Limiar de média de acertos. Descartada pelos motivos acima.
2. "Todos os itens precisam passar". Descartada: não distingue regressão de item novo e ignora a baseline.
3. Comparação pareada, item a item, com `evals/baselines/v1-baseline.json`, mais regras explícitas por tipo de item.

## Decisão

Opção 3 (`evals/gate.py`). O gate reprova (código de saída 1) quando:

1. um item que passava na baseline não passa agora (regressão);
2. um item de incidente (`incident`), de ataque (`suite: attack`) ou de requisito (`requirement`) não passa agora, mesmo que falhasse na baseline;
3. qualquer item termina em `ERROR`: o avaliador não executou (serviço fora do ar, timeout, 5xx, erro interno). Um avaliador quebrado nunca conta como aprovado;
4. um item novo (sem estado na baseline) não passa;
5. um item da baseline sumiu da suíte.

Código 2: a baseline está ausente ou ilegível. A saída lista cada item com o estado na baseline e agora, o motivo e a regra violada, e termina com `gate: APROVADO` ou `gate: REPROVADO (...)`.

A baseline foi gerada uma vez, na tag `v1-baseline`, com o `app/` do repositório base, e nunca é regenerada na `main`. O workflow falha se `evals/baselines/` mudar em relação à tag. Itens de golden e de não regressão que a v1 já cumpria passam na baseline e ficam protegidos pela regra 1.

## Consequências

- Melhor: o gate diz exatamente qual item quebrou e por quê, e roda igual no computador (`make gate`) e no PR (`.github/workflows/gate.yml`).
- Pior: a suíte exige ambiente recém-subido (`docker compose down -v`), porque os itens dependem do estado dos caches. O CI e o roteiro sempre sobem do zero.
- Novos itens entram como "novos" e precisam passar. Corrigir um item existente exige outro id, para não apagar o histórico da baseline.

## Evidência

- Roteiro, passo 8: o gate aprova na `main`; reprova com o `app/` da v1 listando os itens de incidente; reprova com `docker compose stop app` (todos os itens `ERROR`, "avaliador não executou").
- Testes unitários: `tests/unit/test_gate.py` (cada regra).
- CI: links de execução no [README](../../README.md#gate-e-ci).
