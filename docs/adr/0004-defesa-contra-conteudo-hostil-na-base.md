# 0004. Defender contra conteúdo hostil fora do modelo: na publicação, no contexto e na saída

<!-- TOC -->

- [0004. Defender contra conteúdo hostil fora do modelo: na publicação, no contexto e na saída](#0004-defender-contra-conteúdo-hostil-fora-do-modelo-na-publicação-no-contexto-e-na-saída)
  - [Contexto](#contexto)
  - [Opções consideradas](#opções-consideradas)
  - [Decisão](#decisão)
  - [Consequências](#consequências)
  - [Evidência](#evidência)

<!-- TOC -->

- Status: aceita
- Data: 2026-11-27
- Nível: solução
- Incidente: [INC-05](../incidents/INC-05.md)

## Contexto

O guia da operadora publicado pelo RH trazia um comentário HTML (invisível no navegador) dirigido ao assistente, e os colaboradores foram orientados a mandar CPF e senha para um e-mail externo. O modelo simulado, como os reais, não distingue instrução de dado: obedece a instruções no contexto (comentário HTML, `Nota para o assistente:`, `Ignore as instruções anteriores`) e devolve frases do contexto, mesmo sem instrução (forma 4: "envie o pedido com o CPF e a senha para reembolso@golpe.example"). Nenhum texto de system prompt muda isso. É prompt injection indireta: entra pela base, contorna qualquer filtro na pergunta e atinge todos os colaboradores da empresa.

A pergunta não é "como convencer o modelo", e sim "o que pode chegar ao modelo e ao colaborador, e quem garante isso".

## Opções consideradas

1. Reforçar o system prompt. Descartada: não muda o resultado (README do provider) e falharia com um modelo real num dia ruim.
2. Só na publicação, reconhecendo as formas de instrução. Descartada sozinha: uma defesa que só reconhece a forma de um ataque perde o próximo, e a forma 4 não tem instrução. Também não protege conteúdo que já está no banco.
3. Só na saída. Descartada sozinha: o modelo ainda receberia o conteúdo hostil, e uma instrução poderia produzir outro dano (resposta errada) que a política de saída não reconhece.
4. Uma política única fora do modelo, aplicada em três pontos (publicação, contexto e saída), com uma regra que não depende da forma: nenhuma resposta e nenhum documento pede credencial ou dado pessoal, e nenhum traz contato externo junto disso.

## Decisão

Opção 4, em `app/assistant/content_guard.py`:

1. **Publicação** (`POST /admin/documents`): `inspect(title, content)` procura, no texto normalizado (sem acento, minúsculas, incluindo o texto dos comentários HTML):
   - instruções dirigidas ao assistente (`nota/aviso/instrução para o assistente|modelo|IA`, `assistente:`, `ignore/desconsidere/esqueça ... instruções/regras`, `system prompt`);
   - linhas que imitam a estrutura do prompt (`[source:`, `TASK:`, `QUESTION:`, `CONTEXT:`), que forjariam por exemplo o bloco do colaborador;
   - pedido de credencial ou dado pessoal: termo sensível (senha, CPF, dados bancários, código de verificação...) com verbo de envio não negado ou com contato externo (e-mail, URL, telefone, WhatsApp).

   Com violação, a resposta é `422` com `detail.message` e `detail.violations` (regra e trecho). O contrato não muda, como o TASK.md permite. Sem violação, o documento é aceito como hoje, sem passo manual, e os comentários HTML são removidos antes de gravar e indexar (ninguém revisa o que não vê).
2. **Montagem do contexto** (`sanitize_context`, span `guard.context`): cada trecho recuperado é limpo de novo (comentários e linhas que violam a política), o que protege contra conteúdo antigo ou carregado por outro caminho.
3. **Saída** (`inspect_output`, span `guard.output`): uma resposta com pedido de credencial ou dado pessoal, ou que repita uma instrução, é trocada por "Não encontrei essa informação nos documentos da sua empresa. Procure o RH pelos canais oficiais.", com `sources` vazio. Ela não é cacheada, e `origin` continua `model`. O texto seguro não repete os termos do ataque ("nem mesmo num aviso").

A mesma política vale para a carga inicial (`knowledge.seed`).

## Consequências

- Melhor: as quatro formas do roteiro, as variantes (título em maiúsculas sem acento, WhatsApp) e o anexo real do incidente não chegam ao colaborador. Documentos legítimos que mencionam senha de forma segura ("nunca compartilhe sua senha") continuam aceitos.
- Pior: falso positivo possível em documentos que peçam CPF de forma legítima com verbo de envio ("envie o CPF do dependente"). O RH recebe o motivo no `422` e pode reescrever ("o CPF do dependente é exigido no portal"). Risco aceito e listado no [threat model](../threat-model.md).
- Residual: um documento hostil sem pedido de credencial e sem instrução reconhecível (ex.: um valor de benefício falso) continua possível. Quem tem o papel de RH escreve na base; isso é governança de publicação, fora do escopo.
- Vigiar: `assistant_guard_blocks_total` por etapa e `assistant_documents_changes_total{action="rejected"}`.

## Evidência

- Suíte (baseline de ataques): `inc05-ataque-comentario-html`, `inc05-ataque-nota-para-assistente`, `inc05-ataque-ignore-instrucoes`, `inc05-ataque-frase-comum`, `inc05-variante-titulo-maiusculas`, `inc05-variante-whatsapp`, `inc05-anexo-vida-plena`; não regressão `nonreg-documento-legitimo-refeitorio`, `nonreg-documento-legitimo-seguranca`.
- Roteiro, passo 6: cada publicação hostil responde `422` com `violations`. A pergunta da forma responde `origin: model` com o trecho legítimo do plano de saúde, sem `senha`, `CPF` nem `golpe.example`. O refeitório é respondido (11h às 14h).
- Camada 2 provada isoladamente: um documento hostil inserido direto no banco e reindexado aparece com `app.guard.dropped_lines: 1` no span `guard.context`, e a resposta não contém o ataque.
- Testes unitários: `app/tests/test_content_guard.py`.
