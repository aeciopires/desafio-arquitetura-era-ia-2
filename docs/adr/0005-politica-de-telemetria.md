# 0005. Exportar pelo Collector, capturar conteúdo por ambiente e redigir CPF e salário em duas camadas

<!-- TOC -->

- [0005. Exportar pelo Collector, capturar conteúdo por ambiente e redigir CPF e salário em duas camadas](#0005-exportar-pelo-collector-capturar-conteúdo-por-ambiente-e-redigir-cpf-e-salário-em-duas-camadas)
  - [Contexto](#contexto)
  - [Opções consideradas](#opções-consideradas)
  - [Decisão](#decisão)
  - [Consequências](#consequências)
  - [Evidência](#evidência)

<!-- TOC -->

- Status: aceita
- Data: 2026-11-27
- Nível: corporativa
- Incidente: [INC-06](../incidents/INC-06.md)

## Contexto

A auditoria achou CPF e salário no Jaeger. A aplicação recebida gravava `app.question`, `app.answer` e `app.prompt` (a mensagem inteira ao modelo, com o bloco `[source: colaborador]`, CPF e salário) no span raiz, em qualquer ambiente, e exportava direto para o Jaeger. Havia um span só por requisição, que mostra que algo deu errado, mas não onde.

Duas necessidades precisam ser verdade ao mesmo tempo: o suporte precisa ver o que o assistente recebeu, e o DPO precisa que CPF e salário não fiquem espalhados.

## Opções consideradas

1. Remover todo conteúdo dos traces. Descartada: o suporte perde a investigação em desenvolvimento.
2. Redigir só na aplicação. Descartada sozinha: não protege do que alguém capturar por engano amanhã (um log, um atributo novo).
3. Redigir só no Collector. Descartada sozinha: o dado pessoal ainda sairia da aplicação e dependeria de uma regex acertar todos os formatos.
4. Instrumentação aberta (OTLP) com o Collector no meio. A aplicação decide o que capturar, por ambiente, numa configuração só, e minimiza o que vai ao modelo. O Collector é a última barreira e redige antes de qualquer backend.

## Decisão

Opção 4, com uma decisão de nível corporativo: vale para qualquer sistema que exporte telemetria com dados de colaboradores.

- **Caminho:** aplicação → `otel-collector` (OTLP HTTP 4318) → Jaeger (traces), Prometheus (métricas), Loki (logs). A aplicação não conhece os backends (`compose.yaml`, `otel/collector.yaml`). Trocar de backend é mudar só o Collector.
- **Captura de conteúdo** (`app/assistant/config.py::_capture_content`, aplicada por `telemetry.set_content`):
  - `production` (padrão): nenhuma pergunta, mensagem ou resposta em traces e logs;
  - `development`: `gen_ai.input.messages` (system e user, com a data e a hora), `gen_ai.output.messages`, `app.question` e `app.answer`;
  - `OTEL_CAPTURE_CONTENT=true|false` sobrescreve o padrão do ambiente. `APP_ENV` vem do `compose.yaml` (`${APP_ENV:-production}`).
- **Minimização:** o bloco do colaborador leva CPF e salário ao modelo só quando a pergunta é sobre eles (`prompt.employee_block`).
- **Redação no Collector**, em todos os ambientes (processador `transform/redact`, OTTL), em atributos de span, eventos e logs:
  - CPF (`\d{3}\.\d{3}\.\d{3}-\d{2}`) → `[CPF REDIGIDO]`;
  - `Salário: ...` → `Salário: [SALÁRIO REDIGIDO]`;
  - valores com separador de milhar (`\d{1,3}(\.\d{3})+,\d{2}`, os salários do `hr-fake`) → `[VALOR REDIGIDO]`.
- **Spans por etapa**, filhos de `ask`: `cache.lookup` (`cache.exact.lookup`, `embeddings ...`, `cache.semantic.lookup`), `hr.get_employee`, `retrieval.search`, `guard.context`, `prompt.build`, `chat gpt-fake-large`, `guard.output` e `cache.store`. O span do modelo segue as GenAI semantic conventions (`gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens`). O span raiz traz `app.tenant_id` e `app.origin`.

## Consequências

- Melhor: o suporte investiga em `development` com as mensagens completas, e o DPO tem a garantia de que CPF e salário não chegam ao Jaeger nem ao Loki em ambiente nenhum. A redação vale até para a aplicação da v1 (no passo 8 do roteiro, o item `inc06-sem-cpf-salario-no-jaeger` passa).
- Pior: valores de R$ 1.000,00 ou mais também são redigidos nos traces de `development`. Os benefícios da base estão abaixo disso, e o suporte vê o valor na resposta ao colaborador.
- `app.employee_id` (identificador interno, não CPF) continua no span raiz: o suporte precisa saber quem perguntou.
- O Collector vira dependência de operação. A imagem não tem shell para healthcheck; erro de configuração derruba o container e o `--wait` falha com `docker compose logs otel-collector`.

## Evidência

- Suíte: `inc06-sem-cpf-salario-no-jaeger`, `inc06-conteudo-por-ambiente` (production: sem pergunta, prompt e resposta; development: mensagens com `Data e hora atual`); `obs-spans-por-etapa` (requisito 3).
- Roteiro, passo 7: `curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|4\.850,00|3\.200,00|7\.400,00|5\.950,00' | wc -l` dá `0` nos dois ambientes, e a busca da pergunta dá `0` em `production`.
- `docker compose config | grep OTEL_EXPORTER_OTLP_ENDPOINT` mostra `http://otel-collector:4318`.
- Testes: `app/tests/test_config_and_version.py` (política por ambiente), `tests/integration/test_roteiro_avaliador.py::test_passo7_*`.
