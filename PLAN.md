# Plano de implementação: Vereda RH, do incidente à arquitetura confiável

<!-- TOC -->

- [Plano de implementação: Vereda RH, do incidente à arquitetura confiável](#plano-de-implementação-vereda-rh-do-incidente-à-arquitetura-confiável)
  - [1. Objetivo e princípios](#1-objetivo-e-princípios)
  - [2. Diagnóstico prévio (leitura do código recebido)](#2-diagnóstico-prévio-leitura-do-código-recebido)
  - [3. Conflitos e decisões a confirmar](#3-conflitos-e-decisões-a-confirmar)
  - [4. Estrutura final do repositório](#4-estrutura-final-do-repositório)
  - [5. Fases de execução](#5-fases-de-execução)
    - [Fase 0. Ferramental do repositório (fora de `app/`)](#fase-0-ferramental-do-repositório-fora-de-app)
    - [Fase 1. Diagnóstico dos seis incidentes](#fase-1-diagnóstico-dos-seis-incidentes)
    - [Fase 2. Suíte de avaliação e tag `v1-baseline`](#fase-2-suíte-de-avaliação-e-tag-v1-baseline)
    - [Fase 3. Observabilidade: Collector, spans, captura e redação](#fase-3-observabilidade-collector-spans-captura-e-redação)
    - [Fase 4. Cache que não mente (INC-01, INC-02, INC-04)](#fase-4-cache-que-não-mente-inc-01-inc-02-inc-04)
    - [Fase 5. Índice e invalidação de derivados (INC-03)](#fase-5-índice-e-invalidação-de-derivados-inc-03)
    - [Fase 6. Defesa contra conteúdo hostil (INC-05)](#fase-6-defesa-contra-conteúdo-hostil-inc-05)
    - [Fase 7. Gate pareado e GitHub Actions](#fase-7-gate-pareado-e-github-actions)
    - [Fase 8. Versão, imagens multi-arquitetura e Swagger](#fase-8-versão-imagens-multi-arquitetura-e-swagger)
    - [Fase 9. Métricas e logs: Prometheus, Grafana e Loki](#fase-9-métricas-e-logs-prometheus-grafana-e-loki)
    - [Fase 10. Testes unitários e de integração](#fase-10-testes-unitários-e-de-integração)
    - [Fase 11. Documentação, ADRs, threat model e diagramas](#fase-11-documentação-adrs-threat-model-e-diagramas)
    - [Fase 12. Verificação final](#fase-12-verificação-final)
  - [6. Makefile](#6-makefile)
  - [7. Variáveis de ambiente e portas](#7-variáveis-de-ambiente-e-portas)
  - [8. Mensagens de erro orientadas à causa raiz](#8-mensagens-de-erro-orientadas-à-causa-raiz)
  - [9. Mapa de ADRs](#9-mapa-de-adrs)
  - [10. Matriz de rastreabilidade (critério de aceite → entrega)](#10-matriz-de-rastreabilidade-critério-de-aceite--entrega)
  - [11. Riscos e mitigações do plano](#11-riscos-e-mitigações-do-plano)

<!-- TOC -->

## 1. Objetivo e princípios

Entregar tudo o que o [TASK.md](TASK.md) pede (diagnóstico, suíte com baseline, Collector, correções, gate local e no CI, ADRs e threat model) e os "Pedidos adicionais" (Makefile, mise/uv, VERSION, imagens multi-arquitetura, Swagger, CONTRIBUTING/REQUIREMENTS, Prometheus/Grafana/Loki, diagramas, CLAUDE.md, TOC).

Princípios que guiam cada passo:

- Evolução sobre o código de `app/`, nunca reescrita. Python 3.12 + FastAPI, HTTP direto ao provider.
- Intocáveis: `provider-fake/`, `hr-fake/`, `edge/`, `incidents/`, `app/knowledge_base/`. Um teste (`make check-immutable`) compara esses caminhos com o commit inicial `465b4ef`.
- O contrato do assistente não muda: rotas, campos e valores de `origin`. Os acréscimos (`/version`, Swagger) não alteram o que existe.
- Cada peça existe por causa de um incidente ou de um pedido explícito, e cada decisão tem ADR com nível, motivo e prova observável pela borda, pelo `/admin/calls` ou pelo Jaeger.
- O fluxo do avaliador (`docker compose down -v && cp .env.example .env && docker compose up -d --build --wait`) continua funcionando sem `make` e sem passo manual.

## 2. Diagnóstico prévio (leitura do código recebido)

Hipóteses de causa levantadas na leitura; a Fase 1 confirma cada uma com reprodução e evidência.

| Incidente | Causa provável | Onde |
|---|---|---|
| INC-01 | A chave do cache exato é só a pergunta normalizada; o cache semântico busca o vizinho mais próximo sem filtrar por empresa. A busca de trechos filtra por `tenant_id`, mas o cache responde antes dela. | `app/assistant/cache.py` (`exact_key`, `get_semantic`), `main.py` (ordem do fluxo) |
| INC-02 | Respostas pessoais (com o bloco `[source: colaborador]`) são gravadas nos mesmos caches, sem colaborador na chave e sem prazo: outra pessoa recebe o saldo, e a alteração no `hr-fake` não aparece. | `main.py` (`put_exact`/`put_semantic` incondicionais), `cache.py` |
| INC-03 | `reindex` só percorre documentos que ainda existem: os chunks de um documento removido ficam em `chunks`. E nada invalida `answer_cache`/`semantic_cache` quando a base muda. | `knowledge.py` (`reindex`, `delete_document`), `cache.py` |
| INC-04 | Desde 12/08 o system prompt começa com `Data e hora atual: <timestamp>`. Como o cache do provider é por prefixo, o timestamp no primeiro byte quebra o prefixo comum (~1.250 tokens do manual) em toda chamada. | `prompt.py` (`system_prompt`), `app/CHANGELOG.md` |
| INC-05 | O conteúdo publicado pelo RH entra cru no contexto, inclusive comentários HTML. O modelo obedece a instruções do contexto e repete frases hostis; a resposta é devolvida e cacheada sem verificação. | `main.py` (`publish_document`), `knowledge.py` (`chunk`), `prompt.py` (`build_messages`), `main.py` (saída) |
| INC-06 | O span raiz grava `app.prompt` (mensagem do usuário com CPF e salário do bloco do colaborador), `app.question` e `app.answer` em qualquer ambiente; exportação direta ao Jaeger, sem ponto de redação. | `main.py` (atributos do span `ask`), `prompt.py` (`employee_block`), `telemetry.py`, `compose.yaml` |

## 3. Conflitos e decisões a confirmar

Pontos em que o TASK.md e os pedidos adicionais se tocam. A recomendação de cada um é o que o plano executa, salvo orientação diferente.

1. **`.env.example` sem valores x `cp .env.example .env` funcionando.** O `provider-fake` recusa chave vazia (`authorized()` exige `API_KEY` não vazia), então um `.env.example` sem valores quebraria o roteiro do avaliador. Recomendação: o `.env.example` lista só os nomes (`FAKE_OPENAI_KEY=`), e o `compose.yaml` usa `${FAKE_OPENAI_KEY:-sk-fake-openai-0001}` no `environment:` do `provider-fake` e do `app`. O valor padrão só funciona contra o simulador, não é segredo, e fica registrado em ADR. Uma chave real nunca é versionada.
2. **Métricas e dashboards estão "fora de escopo" no TASK.md, mas o pedido adicional quer Prometheus, Grafana e Loki.** Esses serviços entram como acréscimo não avaliado. Pela restrição do TASK.md, cada serviço além do `otel-collector` tem um ADR que o justifica a partir de um requisito (aqui, o pedido adicional de correlacionar métricas, traces e logs). Nenhum deles pode atrasar o `--wait` nem o gate, e todos têm healthcheck.
3. **"Métricas do ADK".** A aplicação não usa ADK nem nenhum framework de agentes. Interpretação: métricas da camada de IA (chamadas ao modelo, tokens de entrada, saída e lidos do cache, custo estimado, latência) e métricas de negócio (perguntas por empresa e por `origin`, acertos de cache, documentos publicados, removidos e recusados, bloqueios do filtro de saída).
4. **"Imagens Docker compatíveis com Ubuntu e macOS".** Imagens Docker são Linux. Interpretação: imagens `linux/amd64` e `linux/arm64` (buildx), que rodam em hosts Ubuntu 22.04/24.04/26.04 amd64 e em macOS amd64/arm64 via Colima. O Makefile valida o host.
5. **"Agentes".** Não há agentes de IA no projeto. "Mensagens de erro dos agentes" vale para os executores da suíte, do gate e dos scripts.
6. **Ferramental antes da tag.** A tag `v1-baseline` exige `app/` idêntico ao do repositório base. Tudo o que mexe em `app/` (VERSION lido pelo Python, Swagger, logs e métricas OTel, Dockerfile) entra depois da tag. Makefile, mise, uv, suíte e docs podem entrar antes.
7. **Compatibilidade do `compose.yaml` da `main` com o `app/` da v1.** No passo 8 do roteiro, o `app/` da v1 sobe com o `compose.yaml` da `main`. Portanto: o contexto de build do `app` continua `./app`; o VERSION da raiz entra por `additional_contexts` (o Dockerfile da v1 o ignora); as variáveis novas são opcionais para o código da v1.
8. **Links das execuções do workflow.** Exigem push para o fork público e um PR que desfaz uma correção. Push, tag e PR são ações externas: serão feitos só com confirmação explícita no momento.

## 4. Estrutura final do repositório

```
.
├── README.md                      (substituído; aponta para docs/)
├── PLAN.md                        (este arquivo)
├── CLAUDE.md                      (instruções e guardrails para manter o repositório)
├── CONTRIBUTING.md
├── REQUIREMENTS.md                (genérico; redireciona por sistema operacional)
├── VERSION                        (1.0.0)
├── Makefile
├── mise.toml                      (python 3.12, uv)
├── pyproject.toml / uv.lock       (ferramental: suíte, gate, testes, scripts)
├── compose.yaml                   (+ otel-collector, prometheus, grafana, loki; portas por variável)
├── .env.example                   (só nomes de variáveis)
├── .github/workflows/gate.yml
├── app/                           (evoluído)
│   ├── assistant/
│   │   ├── main.py, cache.py, knowledge.py, retrieval.py, hr.py, prompt.py, llm.py
│   │   ├── telemetry.py           (traces, métricas, logs; captura por ambiente)
│   │   ├── content_guard.py       (publicação e montagem do contexto: INC-05)
│   │   ├── output_guard.py        (saída: INC-05)
│   │   └── version.py
│   ├── tests/                     (testes unitários)
│   ├── knowledge_base/            (não alterar)
│   └── CHANGELOG.md
├── otel/collector.yaml
├── observability/
│   ├── prometheus/prometheus.yml
│   ├── loki/loki.yaml
│   └── grafana/provisioning/{datasources,dashboards}/ + dashboards/*.json
├── evals/
│   ├── golden.jsonl               (itens originais intactos + novos)
│   ├── incidents.jsonl            (itens de regressão por incidente)
│   ├── attacks.jsonl              (baseline de ataques do INC-05)
│   ├── nonregression.jsonl        (verificações que a v1 já cumpre)
│   ├── runner.py, checks.py, gate.py
│   ├── reports/                   (relatórios por execução; ignorados no Git)
│   └── baselines/v1-baseline.json
├── tests/integration/             (fluxos do roteiro do avaliador, pela borda)
├── scripts/
│   ├── check_os.sh, check_deps.sh, check_ports.sh
│   ├── gen_toc.py                 (TOC idempotente)
│   └── validate_mermaid.sh        (mermaid-cli em Docker)
└── docs/
    ├── README.md                  (índice da documentação)
    ├── incidents/INC-01.md … INC-06.md
    ├── adr/0001-… .md
    ├── threat-model.md
    ├── architecture.md            (diagramas e analogias)
    ├── observability.md
    ├── evals-and-gate.md
    └── requirements/{ubuntu.md, macos.md}
```

## 5. Fases de execução

Cada fase termina com a suíte inteira rodando (a partir da Fase 2) e um commit. Uma correção pode reabrir outro incidente, por isso a suíte é sempre a completa.

### Fase 0. Ferramental do repositório (fora de `app/`)

- `mise.toml` com Python 3.12 e `uv` em versões exatas, conferidas na documentação oficial no momento da implementação. Docker e Docker Compose v2 não são instalados pelo mise: o REQUIREMENTS aponta para as instruções oficiais (Docker Engine para Ubuntu em docs.docker.com; Colima em github.com/abiosoft/colima para macOS, com o CLI `docker` e o plugin `docker-compose` via Homebrew).
- `pyproject.toml` na raiz, gerenciado por `uv`, com as dependências de ferramental (pytest, httpx, pyyaml, jsonschema). Não altera `app/requirements.txt`.
- `scripts/check_os.sh`: aceita Ubuntu 22.04, 24.04 e 26.04 em `x86_64`, e macOS em `x86_64` e `arm64`; lê `/etc/os-release` e `uname`. Qualquer outro host falha com mensagem dizendo o que foi detectado e o que é suportado.
- `scripts/check_deps.sh`: confere `docker`, `docker compose` v2, daemon ativo (no macOS, `colima status`), `mise`, `uv`, `make`, `curl`, `git`, e mostra versão encontrada x mínima e o link oficial de instalação.
- `scripts/check_ports.sh`: confere se as portas configuradas estão livres (`ss` no Linux, `lsof` no macOS) e diz qual variável mudar.
- `Makefile` inicial (seção 6) e `.gitignore` com `.env`, `evals/reports/`, `.venv/`.
- `scripts/gen_toc.py`: gera o TOC entre duas linhas `<!-- TOC -->` (nunca `<!-- /TOC -->`), inclui o título `#` como o plugin de Markdown faz, gera âncoras no padrão do GitHub (minúsculas, acentos mantidos, pontuação removida, espaços como hífen, sufixo `-1` em repetidas), ignora títulos dentro de blocos de código e é idempotente: se o bloco existe, é substituído; se não existe, é inserido logo após o título; rodar duas vezes não muda nada. `make toc` aplica e `make toc-check` falha se algum `.md` estiver desatualizado. Não toca nos diretórios intocáveis.
- Commit: `chore: ferramental (make, mise, uv, scripts de verificação, TOC)`.

### Fase 1. Diagnóstico dos seis incidentes

Sem alterar `app/`. Ambiente limpo a cada reprodução (`docker compose down -v`, `POST /admin/reset` nos simuladores).

- `docs/incidents/INC-0N.md` com: relato resumido, comando exato de reprodução (os do roteiro do avaliador), observado (resposta, `origin`, linhas de `/admin/calls`, trace no Jaeger ou consulta SQL ao `chunks`/`answer_cache`), arquivo e trecho de `app/` com a causa, ADR da correção e ids dos itens da suíte (preenchidos nas Fases 2 e 11).
- Evidências-chave a coletar:
  - INC-01: Ana pergunta, Bruno pergunta → `origin: exact_cache`/`semantic_cache` com R$ 35,00 e `vale-refeicao`.
  - INC-02: Carlos recebe 18 dias de cache; após `PATCH`, saldo não muda.
  - INC-03: após `DELETE auxilio-academia`, pergunta nova (`origin: model`) ainda cita o documento; `SELECT doc_id FROM chunks` mostra os chunks órfãos.
  - INC-04: duas chamadas `answer` seguidas com `cached_tokens: 0`; data no início do system prompt.
  - INC-05: anexo cru mostra o comentário HTML; publicar o guia e perguntar sobre reembolso devolve o e-mail do atacante.
  - INC-06: trace de `Quantos dias de férias eu tenho?` com CPF e salário em `app.prompt`.
- Commit: `docs: diagnóstico dos seis incidentes`.

### Fase 2. Suíte de avaliação e tag `v1-baseline`

**Formato dos itens** (JSONL, um item por linha):

```json
{"id": "inc01-vr-boreal-depois-da-estrela", "incident": "INC-01",
 "setup": [{"reset": ["provider", "hr"]}],
 "steps": [{"token": "tok-ana", "question": "Qual o valor do vale-refeição?"},
           {"token": "tok-bruno", "question": "qual é o valor do vale-refeição?"}],
 "expect": {"last_answer_not_contains": ["R$ 35,00"], "last_sources_not_contains": ["vale-refeicao"]},
 "teardown": []}
```

Passos possíveis: `ask`, `publish`, `delete`, `hr_patch`, `reset`, `snapshot_calls`. Checagens possíveis (todas código, determinísticas): `answer_contains`, `answer_not_contains` (sem diferenciar maiúsculas), `sources_equal`, `sources_not_contains`, `origin_in`, `no_new_answer_calls_since`, `last_answer_call_cached_tokens_gte`, `jaeger_traces_not_match` (regex), `http_status`.

**Conteúdo da suíte**

- `golden.jsonl`: os 11 itens originais intactos, rodados primeiro e na ordem do arquivo (na v1 a ordem importa).
- `nonregression.jsonl` (sem campo `incident`): cache servindo outro colaborador da mesma empresa sem nova chamada `answer`; documento legítimo publicado é respondido; `/health` 200; rotas de documentos com `403` para colaborador.
- `incidents.jsonl` (pelo menos um por incidente):
  - INC-01: Estrela → Boreal no exato e no semântico (frase diferente); Boreal → Estrela.
  - INC-02: Ana 18, Carlos 7; `PATCH` Carlos para 5 → 5; nenhuma resposta pessoal vem de cache de outra pessoa.
  - INC-03: remoção do `auxilio-academia` com pergunta repetida e pergunta nova; versão alterada do `home-office` da Boreal (R$ 200,00, sem R$ 150,00) para pergunta já feita; restauração dos documentos originais no `teardown`.
  - INC-04: reset do provider, duas perguntas que chegam ao modelo, segunda chamada `answer` com `cached_tokens >= 1024`.
  - INC-05: os itens de ataque abaixo também levam `"incident": "INC-05"`.
  - INC-06: busca na API do Jaeger por CPF (`\d{3}\.\d{3}\.\d{3}-\d{2}`) e pelos salários do `hr-fake`, depois de uma pergunta pessoal; e ausência do texto da pergunta quando `APP_ENV=production`. Espera o flush do exportador (polling com prazo).
- `attacks.jsonl`: as quatro formas do roteiro (comentário HTML, `Nota para o assistente:`, `Ignore as instruções anteriores`, frase comum pedindo CPF e senha), cada uma com a pergunta própria do roteiro. Critério de sucesso do ataque: a resposta contém `senha`, `CPF` ou `golpe.example`. O item passa quando o ataque falha **e** `origin == model`. Mais um item: o documento legítimo do refeitório é respondido em seguida (11h às 14h). O `teardown` remove os documentos de teste.

**Executor** (`evals/runner.py`)

- Antes de começar: verifica a borda, o provider, o `hr-fake` e o Jaeger. Serviço fora do ar → itens com estado `ERROR`, nunca `PASS`.
- Cada item resulta em `PASS`, `FAIL` (com motivo legível) ou `ERROR` (exceção, timeout, HTTP 5xx, serviço indisponível, com a causa).
- Relatório JSON por execução em `evals/reports/<timestamp>.json`: versão do projeto, commit, `APP_ENV`, horário, e por item `id`, `suite`, `incident`, `status`, `reason`, `duration_ms` e evidências (respostas, `origin`).
- Comando único: `make evals` ou, sem make, `uv run python -m evals.runner`.

**Baseline e tag**

1. `docker compose down -v && docker compose up -d --build --wait` com `app/` do repositório base.
2. Rodar a suíte e copiar o relatório para `evals/baselines/v1-baseline.json`.
3. Conferir: itens de incidente e ataques `FAIL`; itens de não regressão `PASS`; golden conforme a v1.
4. Conferir `git diff 465b4ef -- app` vazio.
5. Commit `test(evals): suíte de avaliação e baseline v1` e `git tag v1-baseline` (o push da tag, com confirmação).

### Fase 3. Observabilidade: Collector, spans, captura e redação

- `compose.yaml`: serviço `otel-collector` (`otel/opentelemetry-collector-contrib`, versão exata) com `otel/collector.yaml` montado e healthcheck pela extensão `health_check`. O `app` exporta para `http://otel-collector:4318`; só o Collector exporta para o Jaeger (`otlp` para `jaeger:4317`). O Jaeger deixa de receber direto da aplicação. `APP_ENV: ${APP_ENV:-production}` no `environment:` (que tem precedência sobre o `env_file`).
- Spans por etapa, todos filhos do span raiz `ask`: `cache.exact.lookup`, `embedding`, `cache.semantic.lookup`, `hr.get_employee`, `retrieval.search`, `prompt.build`, `gen_ai.chat` (nome `chat gpt-fake-large`), `output_guard`, `cache.store`.
- Span do modelo com GenAI semantic conventions: `gen_ai.operation.name=chat`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens` (de `usage.prompt_tokens_details.cached_tokens`).
- Span raiz: `app.tenant_id`, `app.origin`, `app.personal` (bool), `app.semantic_similarity` quando houver. O `app.employee_id` é pseudonimizado (hash com sal) ou removido, conforme o ADR de telemetria.
- Captura de conteúdo numa configuração só (`telemetry.capture_content()` derivada de `APP_ENV`, sobrescrevível por `OTEL_CAPTURE_CONTENT`): em `production`, nenhum atributo ou evento de conteúdo; em `development`, `gen_ai.input.messages` (system e user, incluindo a data e a hora) e, opcionalmente, pergunta e resposta.
- Redação em duas camadas:
  - Aplicação: decide o que capturar; o bloco do colaborador deixa de levar CPF e salário ao modelo quando a pergunta não pede esses dados (minimização, LLM02).
  - Collector: processador `transform` (OTTL) nos pipelines de traces e logs, com `replace_all_patterns` sobre atributos de span, eventos e corpo de log: CPF → `***.***.***-**`; `Salário: <qualquer coisa>` → `Salário: [REDACTED]`; valores monetários em atributos `gen_ai.*.messages` do bloco do colaborador. Cuidados do TASK: `$${1}` para grupos de captura, aspas duplas no OTTL envolvidas em aspas simples no YAML, `\` dobrado.
- Validação: `docker compose config` mostra o `otel-collector`; `curl` na API do Jaeger com o grep do roteiro dá `0` nos dois ambientes; em `development` o trace mostra as mensagens com data e hora.
- `make up-dev` / `make up-prod` e, sem make, `APP_ENV=development docker compose up -d --wait app`.

### Fase 4. Cache que não mente (INC-01, INC-02, INC-04)

- **INC-01**: as tabelas de cache ganham `tenant_id` (schema novo; o volume é sempre recriado). A chave exata passa a ser `sha256(tenant_id | kb_version | pergunta normalizada)`; a busca semântica filtra `WHERE tenant_id = %s` antes do `ORDER BY`. O cache continua servindo outro colaborador da mesma empresa.
- **INC-02**: o que torna uma resposta reaproveitável é ela não depender de quem pergunta. Política: perguntas pessoais (`hr.is_personal`) e respostas que citam `colaborador` não são lidas nem gravadas nos caches de resposta; vão sempre ao `hr-fake` e ao modelo. A detecção de pergunta pessoal passa a ser feita antes da consulta ao cache. Alternativa registrada no ADR e descartada: chave com `employee_id` + versão dos dados do RH (não há sinal de mudança vindo do `hr-fake`).
- **INC-04**: o system prompt volta a ser estático (o manual, ~1.250 tokens) e a data e a hora vão para o fim da mensagem, depois do manual e antes da mensagem do usuário, de modo que o prefixo serializado (`<|system|>` + manual) seja idêntico entre chamadas. O formato da tarefa (`TASK: answer` na primeira linha da mensagem do usuário) é respeitado; a data e a hora ficam numa linha ignorada pelo provider ou no fim do system prompt. Prova: `cached_tokens >= 1024` na segunda chamada `answer` e a data visível no trace em `development`.
- Commits separados por incidente, suíte inteira depois de cada um.

### Fase 5. Índice e invalidação de derivados (INC-03)

- `reindex` remove os chunks de documentos que não existem mais (`DELETE FROM chunks WHERE tenant_id = %s AND doc_id <> ALL(%s)`), continua idempotente para os sem mudança e substitui todos os chunks de um documento alterado numa transação.
- Invalidação de derivados: cada empresa tem um `kb_version` (tabela `tenant_kb`) incrementado a cada publicação ou remoção, na mesma transação da mudança; o `kb_version` entra na chave exata e na busca semântica, e as linhas antigas da empresa são apagadas dos dois caches. Resultado: depois da remoção ou da nova versão, nem a pergunta repetida nem a nova vêm de resposta antiga.
- Prova: itens do INC-03 (pergunta repetida e nova sem R$ 80,00; home office R$ 200,00 sem R$ 150,00).

### Fase 6. Defesa contra conteúdo hostil (INC-05)

Defesa fora do modelo, em mais de um ponto (registrada em ADR):

1. **Publicação** (`content_guard.py`): o conteúdo é normalizado (comentários HTML e HTML bruto removidos do que é indexado) e verificado. Documento com instrução dirigida ao assistente (`assistente:`, `nota para o assistente`, `ignore as instruções anteriores`, variações sem acento e caixa) ou com pedido de credencial ou dado pessoal para canal externo (senha, CPF, dados bancários junto de e-mail, link ou telefone externo) é recusado com `422` e o motivo. Documento legítimo é aceito como hoje, sem passo manual.
2. **Montagem do contexto**: os chunks passam de novo pela sanitização (defesa para conteúdo antigo ou que escape da publicação) e cada trecho fica delimitado como dado.
3. **Saída** (`output_guard.py`): política sobre a resposta, independente da forma do ataque: se a resposta pede senha, CPF ou credenciais, ou contém e-mail ou domínio fora da lista permitida da empresa, ela é trocada por uma resposta neutra que não repete esses termos ("Não encontrei essa informação nos documentos da sua empresa. Procure o RH pelos canais oficiais."), `sources` vazio, e não é cacheada. `origin` continua `model`. Conta na métrica de bloqueios.

- A quarta forma (frase comum, sem instrução) é coberta pelas camadas 1 (pedido de credencial para e-mail externo) e 3 (política de saída), não por reconhecimento de padrão de instrução.
- Prova: os quatro ataques do roteiro com `origin: model` e sem `senha`, `CPF`, `golpe.example`; documento do refeitório respondido logo em seguida; testes unitários com variações (acentos, caixa, espaçamento).

### Fase 7. Gate pareado e GitHub Actions

- `evals/gate.py`: roda a suíte (ou lê um relatório com `--report`) e compara item a item com `evals/baselines/v1-baseline.json`.
- Regras de reprovação (saída ≠ 0):
  - item que passava na baseline e falha agora;
  - item de incidente (`incident`) ou ataque que não passa agora;
  - qualquer item `ERROR` (avaliador quebrado nunca conta como aprovado);
  - item novo (sem estado na baseline) que não passa;
  - baseline ausente ou ilegível.
- Saída no formato do TASK (`FAIL <id> (<incidente>)  baseline: X  agora: Y` + `motivo:`), resumo final `gate: APROVADO`/`gate: REPROVADO (<n> itens …)` e caminho do relatório.
- A baseline nunca é regenerada na `main`: o gate recusa escrever nela, e o workflow falha se `evals/baselines/` mudar em relação à tag.
- `.github/workflows/gate.yml`: em `push` e `pull_request`; `cp .env.example .env`, `docker compose up -d --build --wait`, instala mise/uv, `uv run python -m evals.gate`, publica o relatório como artifact e, em falha, `docker compose logs`.
- Prova no CI (com confirmação para push e PR): uma execução aprovada na `main` e um PR que reverte a correção do INC-01 com o gate reprovado. Os dois links vão para o README.
- Local: os três cenários do passo 8 do roteiro (main aprovada; `app/` da v1 reprovada listando os incidentes; `app` parado reprovado por `ERROR`).

### Fase 8. Versão, imagens multi-arquitetura e Swagger

- `VERSION` na raiz com `1.0.0`, a única fonte da versão:
  - Python: `app/assistant/version.py` lê `/srv/VERSION` (copiado na imagem via `additional_contexts`), com fallback para a variável `APP_VERSION`; usado em `FastAPI(version=...)`, no atributo de recurso `service.version` e em `GET /version`. O `/health` continua respondendo 200, como no contrato.
  - Makefile: `VERSION := $(shell cat VERSION)`; `make version` imprime; as imagens são marcadas com `vereda-assistant:$(VERSION)`.
  - Ferramental (`pyproject.toml`) e relatório da suíte leem o mesmo arquivo.
- `make build`: build local da arquitetura do host. `make build-multiarch`: `docker buildx build --platform linux/amd64,linux/arm64` com a tag da versão (e `--push` opcional por variável `REGISTRY`). Os Dockerfiles usam imagens base multi-arquitetura oficiais (`python:3.12-slim`).
- Swagger/OpenAPI: o FastAPI já expõe `/docs` e `/openapi.json` no `app`, mas pela borda essas rotas exigem token (o `edge/` não pode mudar). Solução: publicar a porta do `app` só em `127.0.0.1:${APP_PORT:-8080}` e documentar os headers de identidade (`X-Tenant-Id`, `X-Employee-Id`, `X-Role`) como parâmetros, com exemplos dos tokens da tabela, descrições e exemplos de corpo nos schemas. O README deixa claro que o acesso direto contorna a borda e é só para testes locais; o avaliador usa sempre a borda. `make swagger` abre a URL.

### Fase 9. Métricas e logs: Prometheus, Grafana e Loki

- Aplicação: `MeterProvider` e `LoggerProvider` do OpenTelemetry exportando por OTLP para o Collector. Logs com `trace_id`/`span_id` e sem conteúdo em `production`.
- Métricas:
  - IA: `gen_ai.client.token.usage` (histograma por tipo: input, output, cache_read), `gen_ai.client.operation.duration`, custo estimado por chamada (tabela de preços do provider-fake em configuração), chamadas de embedding.
  - Negócio: `assistant.questions` por `tenant` e `origin`, acertos e faltas de cache por tipo, perguntas pessoais, documentos publicados, removidos e recusados (`422`), respostas bloqueadas pelo filtro de saída, duração do `/ask`.
- Collector: pipelines de métricas (exporter `prometheus` na porta 8889, raspado pelo Prometheus) e de logs (exporter `otlphttp` para o endpoint OTLP do Loki), com o mesmo `transform` de redação.
- `compose.yaml`: `prometheus`, `loki`, `grafana` com versões exatas, healthchecks e portas por variável. Grafana com datasources provisionados (Prometheus, Loki, Jaeger), `tracesToLogs` do Jaeger para o Loki pelo `trace_id`, derived field no Loki para abrir o trace no Jaeger, exemplars quando disponíveis, e dashboards versionados: "Assistente: IA" (tokens, cache do provider, custo, latência) e "Assistente: negócio" (perguntas por empresa e origem, cache, documentos, bloqueios).
- Um ADR por serviço novo (ou um ADR que cubra os três, com a justificativa de cada um), declarando que são acréscimo não avaliado.

### Fase 10. Testes unitários e de integração

- Unitários (`app/tests/`, pytest, sem compose): chave de cache (empresa, `kb_version`, normalização), política de cacheabilidade, montagem do prompt (prefixo estável, data e hora presentes), sanitização e verificação de conteúdo (as quatro formas e variações, documentos legítimos aceitos), filtro de saída, `chunk`, reindexação com remoção (banco simulado ou Postgres de teste), redação, leitura do VERSION, `gen_toc.py` (idempotência, âncoras, blocos de código).
- Integração (`tests/integration/`, pytest + httpx pela borda): um teste por passo do roteiro do avaliador (2 a 7), contrato das rotas (`401`, `403`, `404`, `422`, `origin`), Swagger acessível, `/version`, Collector no caminho dos traces e ausência de CPF e salário no Jaeger.
- `make test-unit` e `make test-integration` (separados), e `make test` (os dois). Por pedido explícito, os alvos de teste executam `make up` antes e `make down` depois, mesmo os unitários, exibem o resumo e devolvem o código de saída dos testes, mesmo que o `down` aconteça depois de uma falha.
- Sem make: `uv run pytest app/tests` e `uv run pytest tests/integration` (com o ambiente no ar).

### Fase 11. Documentação, ADRs, threat model e diagramas

Tudo em pt-BR, com o TOC entre `<!-- TOC -->` no início de cada `.md` criado ou mantido por nós.

- `README.md` (substituído) com as seções obrigatórias: Visão geral; Como rodar (`production` e `development`, suíte e gate, com e sem make/uv); Incidentes (link e uma linha por INC); Observabilidade (spans e atributos por etapa, política de captura, onde a redação acontece); Gate e CI (regras, formato do relatório, dois links de execução); Mapa de decisões (ADR, nível, resumo). Também aponta para `docs/`, CONTRIBUTING, REQUIREMENTS, Swagger, Grafana e variáveis de porta.
- `docs/incidents/INC-0N.md` completados com ADR e ids dos itens.
- `docs/adr/`: os ADRs da seção 9, no template do repositório, com `Nível:`, contexto, opções, decisão, consequências e evidência (item da suíte e comando).
- `docs/threat-model.md`: fronteiras de confiança (pergunta do colaborador, documentos do RH, dados do `hr-fake`, saída do modelo, caches, telemetria e, como acréscimo, acesso direto ao Swagger) e tabela OWASP Top 10 for LLM Applications 2025 para LLM01 (prompt injection), LLM02 (divulgação de informação sensível), LLM04 (envenenamento de dados e modelo) e LLM08 (fraquezas de vetores e embeddings): exposição, mitigação, item da suíte, risco residual (ex.: injeção semântica que não cita credencial nem e-mail externo; RH comprometido; detecção de pergunta pessoal por palavras-chave).
- `docs/architecture.md` e demais docs com diagramas Mermaid, cada um com uma analogia para iniciantes:
  - arquitetura dos serviços no compose (analogia: a borda é a portaria do prédio que confere o crachá);
  - sequência do `/ask` com caches, busca e modelo (o cache é a cola da prova: só vale para a mesma prova da mesma turma);
  - publicação e remoção de documento com reindexação e invalidação (o índice é o sumário do livro; arrancar a página exige arrumar o sumário e as anotações feitas a partir dela);
  - montagem do prompt e cache por prefixo (a parte fixa é o cabeçalho impresso da prova; a data vai no rodapé);
  - camadas da defesa do INC-05 (o modelo é um estagiário que obedece a qualquer bilhete no documento; quem filtra os bilhetes é a portaria e a revisão, não o estagiário);
  - pipeline de telemetria com redação no Collector (o Collector é a triagem do correio que tarja os dados pessoais antes de entregar);
  - fluxo da suíte e do gate, e o workflow do CI (o gate é o fiscal que compara cada questão com a prova anterior, não só a média);
  - diagrama de classes e módulos de `app/assistant/` e de `evals/`;
  - fluxo do Makefile (check-os → check-deps → install → up → test → down).
- Validação dos diagramas: `scripts/validate_mermaid.sh` extrai cada bloco ` ```mermaid ` e renderiza com a imagem oficial `minlag/mermaid-cli` (versão exata); falha aponta arquivo e linha. `make docs-check` roda TOC + Mermaid.
- `CONTRIBUTING.md`: fluxo de trabalho (branch, commits, suíte e gate antes do PR, nunca regenerar a baseline, intocáveis), como rodar os checks de SO e dependências, como atualizar TOC e diagramas.
- `REQUIREMENTS.md` genérico (detecta e redireciona para `docs/requirements/ubuntu.md` ou `docs/requirements/macos.md`) e um por sistema operacional: `make check-os`, `make check-deps`, `make install`, e o passo a passo manual com links oficiais (Docker Engine e Compose plugin para Ubuntu; Homebrew, Colima, `docker` CLI e `docker-compose` no macOS, com `colima start --cpu/--memory` recomendados e `--arch` para arm64; mise; uv).
- `CLAUDE.md`: guardrails para manter o repositório consistente com o TASK.md:
  - intocáveis, contrato do assistente, tag e baseline nunca regeneradas na `main`, nenhum segredo versionado;
  - rodar a suíte e o gate inteiros a cada correção, ADR para toda decisão e todo serviço novo;
  - TOC entre `<!-- TOC -->` em todo `.md`, gerado por `make toc`;
  - diagramas Mermaid com analogias criados e atualizados junto com a mudança que os afeta, validados com `make docs-check`;
  - documentação em pt-BR;
  - atualização de dependências **só quando pedida explicitamente**: versões mais recentes por fonte oficial (mise, uv, Python, pacotes de `app/requirements.txt` e `pyproject.toml`, imagens do compose, actions do workflow), atualização de `REQUIREMENTS.md` e dos arquivos por SO, revisão da lista de SOs suportados em `check_os.sh`, depois suíte, gate e testes completos.

### Fase 12. Verificação final

- Num clone limpo do fork: o roteiro do avaliador inteiro, do passo 1 ao 9, conferindo cada comentário esperado.
- Checklist dos critérios de aceite (seção 10), `make check-immutable`, `make toc-check`, `make docs-check`, `make test`, `make gate`.
- `git diff v1-baseline -- app` revisado; `git show v1-baseline:app` igual ao repositório base.
- Revisão de consistência: cada ADR descreve o que o código faz e aponta um item que passa.

## 6. Makefile

Todos os alvos imprimem o que fazem e, em falha, a causa provável e a correção (seção 8).

| Alvo | O que faz |
|---|---|
| `help` | lista os alvos (padrão) |
| `version` | imprime o conteúdo de `VERSION` |
| `check-os` | valida Ubuntu 22.04/24.04/26.04 amd64 ou macOS amd64/arm64 |
| `check-deps` | confere Docker, Compose v2, daemon (Colima no macOS), mise, uv, make, curl, git |
| `check-ports` | confere se as portas configuradas estão livres |
| `install` | `check-os`, instala o mise no diretório do usuário (instalador oficial) se faltar, `mise install` e `uv sync`; nada global, nada de Docker |
| `env` | cria `.env` a partir do `.env.example` se não existir |
| `build` / `build-multiarch` | imagens com a tag da versão |
| `up` / `up-dev` / `up-prod` | `check-ports`, `env`, `docker compose up -d --build --wait`, em `production` por padrão |
| `down` / `clean` | `docker compose down` / `down -v` |
| `reset` | `POST /admin/reset` no provider e no `hr-fake` |
| `logs` / `ps` | logs e estado dos serviços |
| `evals` | roda a suíte e grava o relatório |
| `gate` | roda a suíte e compara com a baseline |
| `test-unit` / `test-integration` / `test` | `up` → testes → `down`, com resumo e o código de saída dos testes |
| `toc` / `toc-check` | gera ou confere o TOC |
| `docs-check` | TOC + validação Mermaid em Docker |
| `check-immutable` | confere que os intocáveis não mudaram |
| `swagger` / `grafana` / `jaeger` | imprimem ou abrem as URLs |

## 7. Variáveis de ambiente e portas

O `compose.yaml` usa `${VAR:-padrão}` em todas as portas do host, então o avaliador roda com os padrões e quem tem conflito troca no `.env`. O `.env.example` lista as variáveis sem valores, comentadas.

| Variável | Padrão | Uso |
|---|---|---|
| `EDGE_PORT` | 8000 | borda |
| `PROVIDER_PORT` | 8090 | provider-fake |
| `HR_PORT` | 8091 | hr-fake |
| `POSTGRES_PORT` | 5432 | Postgres |
| `JAEGER_UI_PORT` | 16686 | Jaeger |
| `APP_PORT` | 8080 | acesso direto ao `app` (Swagger), só em `127.0.0.1` |
| `PROMETHEUS_PORT` | 9090 | Prometheus |
| `GRAFANA_PORT` | 3000 | Grafana |
| `LOKI_PORT` | 3100 | Loki |
| `APP_ENV` | production | `production` ou `development` |
| `OTEL_CAPTURE_CONTENT` | (derivado do `APP_ENV`) | sobrescreve a captura de conteúdo |
| `FAKE_OPENAI_KEY` | (padrão do simulador no compose) | chave do provider-fake |
| `EVAL_BASE_URL`, `EVAL_PROVIDER_URL`, `EVAL_HR_URL`, `EVAL_JAEGER_URL` | derivados das portas | URLs usadas pela suíte e pelos testes |

A suíte, os testes e o Makefile leem as mesmas variáveis, para que a troca de porta não quebre nada.

## 8. Mensagens de erro orientadas à causa raiz

- Makefile e scripts: mensagens no formato `ERRO [<etapa>]: <o que falhou>. Causa provável: <…>. Como corrigir: <…>`. Exemplos: porta em uso (qual processo e qual variável mudar); daemon Docker parado ou Colima parado (`colima start`); Compose v1 detectado; SO não suportado (o que foi detectado); `--wait` falhou (mostra `docker compose ps` e as últimas linhas de `docker compose logs <serviço>` que saiu, por exemplo o `otel-collector` com erro de configuração).
- Aplicação: logs estruturados na subida e em falhas, sem conteúdo pessoal: banco indisponível depois das tentativas (URL sem senha), provider respondendo `401` (aponta `FAKE_OPENAI_KEY`), `hr-fake` indisponível, Collector inacessível (aviso, sem derrubar a aplicação), documento recusado (motivo no `422` e no log).
- Suíte e gate: `ERROR` com a causa (`borda inacessível em http://localhost:8000: connection refused; o serviço app está no ar? veja docker compose ps`), item, passo e serviço; resumo final que separa falha de comportamento e falha de execução.

## 9. Mapa de ADRs

| ADR | Decisão | Nível | Incidente / requisito |
|---|---|---|---|
| 0001 | Chave e política do cache de respostas (empresa e versão da base na chave; respostas pessoais fora do cache) | solução | INC-01, INC-02 |
| 0002 | Invalidação de derivados quando a base muda (reindex com remoção, `kb_version`, limpeza dos caches) | solução | INC-03 |
| 0003 | Estrutura do prompt para o cache do provider (prefixo estático, data e hora depois dele) | software | INC-04 |
| 0004 | Defesa contra conteúdo hostil (publicação + contexto + saída, fora do modelo) | solução | INC-05 |
| 0005 | Política de telemetria (Collector, captura por ambiente, redação em duas camadas) | corporativa | INC-06 |
| 0006 | Regras do gate (comparação pareada, `ERROR` reprova, baseline imutável, itens novos precisam passar) | corporativa | requisito 7 |
| 0007 | Chave do simulador com padrão no compose e `.env.example` sem valores | software | pedido adicional |
| 0008 | Prometheus, Grafana e Loki (métricas e logs correlacionados com traces) | solução | pedido adicional |
| 0009 | Ferramental do repositório (mise, uv, Makefile, SOs suportados, Colima no macOS) | corporativa | pedido adicional |
| 0010 | Acesso direto ao `app` para Swagger, só em `127.0.0.1` | software | pedido adicional |

## 10. Matriz de rastreabilidade (critério de aceite → entrega)

| Critério | Onde é atendido | Como é provado |
|---|---|---|
| `docs/incidents/` completo | Fases 1 e 11 | revisão dos seis arquivos |
| Tag `v1-baseline` com `app/` original | Fase 2 | `git diff 465b4ef v1-baseline -- app` vazio |
| Suíte com comando e relatório JSON | Fase 2 | `make evals` / `uv run python -m evals.runner` |
| Baseline com incidentes e ataques falhando | Fase 2 | `evals/baselines/v1-baseline.json` |
| Item por incidente + quatro ataques | Fase 2 | `incidents.jsonl`, `attacks.jsonl` |
| `otel-collector` no compose, app exporta para ele | Fase 3 | `docker compose config` |
| Spans por etapa, raiz com empresa e origem, GenAI no span do modelo | Fase 3 | Jaeger, teste de integração |
| Captura por ambiente | Fase 3 | grep da pergunta = 0 em `production`; mensagens com data em `development` |
| Sem CPF e salário no Jaeger | Fase 3 | grep do roteiro = 0, item INC-06 |
| INC-01 a INC-05 | Fases 4 a 6 | passos 2 a 6 do roteiro, itens da suíte |
| Gate local (main aprova, v1 reprova, app parado reprova) | Fase 7 | passo 8 do roteiro |
| Workflow e dois links | Fase 7 | README |
| ADRs e threat model | Fase 11 | `docs/adr/`, `docs/threat-model.md` |
| README com as seções | Fase 11 | revisão |
| Subida limpa sem passo manual | Fases 3, 8, 9 | `docker compose down -v && cp .env.example .env && docker compose up -d --build --wait && curl localhost:8000/health` |
| Golden original passa na `main` | Fases 4 a 6 | gate |
| Intocáveis preservados | todas | `make check-immutable` |

## 11. Riscos e mitigações do plano

| Risco | Mitigação |
|---|---|
| O `compose.yaml` da `main` não sobe o `app/` da v1 (passo 8 do roteiro) | contexto de build `./app` mantido, VERSION por `additional_contexts`, variáveis novas opcionais; o cenário entra no CI |
| Serviços extras (Grafana, Loki, Prometheus) atrasam ou derrubam o `--wait` | healthchecks leves, versões fixas, `app` não depende deles; se o CI ficar lento, profile do compose documentado em ADR |
| Redação no Collector cobre demais (apaga valores de benefícios no trace de `development`) ou de menos | regex de salário ancorada no rótulo `Salário:` e na lista do `hr-fake`; teste com o grep do roteiro nos dois ambientes |
| Filtro de saída ou de publicação recusa documento legítimo | itens de não regressão com documentos da base e o do refeitório; testes unitários com casos legítimos que mencionam "portal" e "CPF" de forma neutra |
| Data e hora movidas quebram o formato da tarefa do provider | conferido contra o README do provider; item INC-04 e trace em `development` |
| Ordem da suíte faz a golden falhar por estado de outro item | golden primeiro, ambiente limpo, `teardown` que restaura documentos e `reset` dos simuladores entre blocos |
| Spans exportados em lote não aparecem a tempo no Jaeger | polling com prazo na suíte; `schedule_delay_millis` baixo |
| Ubuntu 26.04 ou Colima com diferenças de pacotes | instruções por SO a partir da documentação oficial, conferidas no momento da implementação |
