# 0003. Manter o prefixo do prompt estático e pôr a data e a hora depois dele

<!-- TOC -->

- [0003. Manter o prefixo do prompt estático e pôr a data e a hora depois dele](#0003-manter-o-prefixo-do-prompt-estático-e-pôr-a-data-e-a-hora-depois-dele)
  - [Contexto](#contexto)
  - [Opções consideradas](#opções-consideradas)
  - [Decisão](#decisão)
  - [Consequências](#consequências)
  - [Evidência](#evidência)

<!-- TOC -->

- Status: aceita
- Data: 2026-11-27
- Nível: software
- Incidente: [INC-04](../incidents/INC-04.md)

## Contexto

O cache de prompt do provider é por match de prefixo: a partir de 1.024 tokens em comum com uma chamada dos últimos 5 minutos ao mesmo modelo, a entrada repetida custa 10% (US$ 0,25 em vez de US$ 2,50 por 1M) e não paga a latência de 0,4 ms por token. Em 12/08 (`app/CHANGELOG.md`), a data e a hora (com microssegundos) passaram para o **início** do system prompt. Desde então, nenhuma chamada compartilha prefixo: `cached_tokens: 0` em chamadas seguidas, e o custo diário passou de US$ 1,59 para US$ 5,43 (relato).

O manual do system prompt tem ~1.250 tokens e é idêntico em toda chamada. A feature de 12/08 precisa continuar: o modelo recebe a data e a hora em toda chamada.

## Opções consideradas

1. Tirar a data. Descartada: viola a feature de 12/08.
2. Arredondar a data (por dia ou hora) e mantê-la no início. Descartada: perde precisão, e o prefixo quebra na virada de cada período.
3. Ordenar o prompt do estável para o variável: system prompt só com o manual fixo; na mensagem do usuário, a pergunta, a empresa, a data e a hora, depois o contexto.

## Decisão

Opção 3 (`app/assistant/prompt.py`):

- `system_prompt()` devolve só o manual (nenhum conteúdo variável).
- Mensagem do usuário: `TASK: answer` / `QUESTION: ...` / `EMPRESA: ...` / `Data e hora atual: <ISO, BRT>` / `CONTEXT: ...`. As linhas entre `QUESTION:` e `CONTEXT:` são ignoradas pela tarefa de resposta do provider (README do provider-fake), mas chegam ao modelo.
- Conta: o prefixo serializado comum (`<|system|>\n` + manual + `\n<|user|>\nTASK: answer\nQUESTION: `) tem ~1.260 tokens; arredondado em blocos de 128, dá 1.152 tokens lidos do cache, acima do mínimo de 1.024. Medido no roteiro: `cached_tokens: 1408` com `input_tokens: 1641`.

## Consequências

- Melhor: ~86% da entrada de cada chamada vem do cache. O custo de entrada por chamada cai de ~US$ 0,0041 para ~US$ 0,0009, e a latência deixa de pagar ~0,56 s pelos tokens repetidos.
- Regra para quem mexer no prompt: nada variável antes do fim do manual. O teste `test_prefixo_comum_entre_chamadas_passa_de_1024_tokens` reprova se isso mudar.
- Vigiar: painel "Entrada lida do cache do provider" (dashboard "Assistente: camada de IA") e `gen_ai.usage.cache_read.input_tokens` no span do modelo.

## Evidência

- Suíte: `inc04-prefixo-cache-provider` (segunda chamada `answer` com `cached_tokens >= 1024`).
- Roteiro, passo 5: `curl -s "localhost:8090/admin/calls?last=10"` mostra a chamada `answer` mais recente com `cached_tokens` 1408.
- Em `development`, o span `chat gpt-fake-large` traz `gen_ai.input.messages` com a linha `Data e hora atual: ...`.
- Testes unitários: `app/tests/test_prompt.py`.
