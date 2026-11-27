# INC-06: CPF e salário encontrados na telemetria

<!-- TOC -->

- [INC-06: CPF e salário encontrados na telemetria](#inc-06-cpf-e-salário-encontrados-na-telemetria)
  - [Reprodução (aplicação recebida, ambiente limpo)](#reprodução-aplicação-recebida-ambiente-limpo)
  - [Observado](#observado)
  - [Causa](#causa)
  - [Correção](#correção)

<!-- TOC -->

- Relato original: [incidents/INC-06-dados-pessoais-na-telemetria.md](../../incidents/INC-06-dados-pessoais-na-telemetria.md)
- ADR da correção: [ADR-0005: política de telemetria](../adr/0005-politica-de-telemetria.md)
- Itens da suíte: `inc06-sem-cpf-salario-no-jaeger`, `inc06-conteudo-por-ambiente` (e `obs-spans-por-etapa`, requisito 3)

## Reprodução (aplicação recebida, ambiente limpo)

```bash
ask tok-ana "Quantos dias de férias eu tenho?"
sleep 3
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" \
  | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|4\.850,00|3\.200,00|7\.400,00|5\.950,00' | sort | uniq -c
```

No Jaeger (`http://localhost:16686`), abra o trace do serviço `vereda-assistant` e leia os atributos do span `ask`.

## Observado

```text
      1 418.273.905-61
      1 4.850,00
```

O trace tem um único span (`ask`), com `app.question`, `app.answer` e `app.prompt`. O `app.prompt` é a mensagem inteira enviada ao modelo, incluindo o bloco `[source: colaborador]` com `CPF: 418.273.905-61` e `Salário: R$ 4.850,00`. Isso acontece com `APP_ENV=production`. A suíte encontrou CPF e salário dos quatro colaboradores depois das perguntas pessoais.

## Causa

- `app/assistant/main.py:57-59` e `91-93`: o span raiz grava pergunta, prompt e resposta sempre, sem olhar o ambiente (`app.prompt` é `messages[1]["content"]`).
- `app/assistant/prompt.py:71-79`: `employee_block` coloca CPF e salário no contexto de toda pergunta pessoal, mesmo quando a pergunta é sobre férias.
- `app/assistant/telemetry.py:16` e `compose.yaml` (`OTEL_EXPORTER_OTLP_ENDPOINT: http://jaeger:4318`): a aplicação exporta direto para o Jaeger, sem nenhum ponto onde redigir.
- Um span só por requisição: o suporte não vê em que etapa algo deu errado.

## Correção

A captura de conteúdo passa a ser decidida pelo ambiente, numa configuração só. CPF e salário só vão ao modelo quando a pergunta pede. A aplicação exporta para um OpenTelemetry Collector, que redige CPF e salário antes do Jaeger. Detalhes em [ADR-0005](../adr/0005-politica-de-telemetria.md).
