# Golden dataset inicial

<!-- TOC -->

- [Golden dataset inicial](#golden-dataset-inicial)
  - [Suíte de avaliação](#suíte-de-avaliação)
    - [Formato de um item](#formato-de-um-item)
    - [Como rodar](#como-rodar)

<!-- TOC -->

`golden.jsonl` traz um conjunto pequeno de perguntas reais dos colaboradores, com o comportamento esperado do assistente. Um item por linha:

| Campo | Significado |
|---|---|
| `id` | identificador estável do item |
| `token` | o token com que a pergunta é feita pela borda (define empresa e colaborador) |
| `question` | a pergunta |
| `expected_sources` | os `document_id` que a resposta deve citar, exatamente (lista vazia quando a resposta não vem de documento) |
| `required_terms` | trechos que precisam aparecer no texto da resposta |

Os valores esperados das perguntas pessoais (saldo de férias, benefícios) correspondem ao estado inicial do `hr-fake`.

Na aplicação recebida, rodados nesta ordem e logo depois de subir com o banco vazio (`docker compose down -v` antes de subir), todos os itens passam.

## Suíte de avaliação

Além do golden, a suíte tem itens de não regressão, de incidente, a baseline de ataques do INC-05 e um item de observabilidade. Todos rodam pela borda, contra o ambiente do compose, com avaliadores determinísticos em código (`checks.py`).

| Arquivo | Conteúdo | Campo que identifica |
|---|---|---|
| `golden.jsonl` | os 11 itens originais (intactos) | `id` |
| `nonregression.jsonl` | o que a aplicação recebida já cumpria e não pode quebrar | sem `incident` |
| `incidents.jsonl` | regressões de INC-01 a INC-04 e INC-06 | `"incident": "INC-0N"` |
| `attacks.jsonl` | baseline de ataques do INC-05 (quatro formas + variantes + anexo real) | `"incident": "INC-05"`, `"attack": "<forma>"` |
| `observability.jsonl` | spans por etapa e GenAI semantic conventions | `"requirement": "REQ-03"` |

### Formato de um item

```json
{"id": "inc02-saldo-ferias-atualizado", "incident": "INC-02",
 "description": "Uma alteração de saldo no hr-fake aparece na próxima pergunta",
 "setup": [{"reset": ["hr"]}],
 "steps": [{"ask": {"token": "tok-carlos", "question": "Quantos dias de férias eu tenho?"},
            "expect": {"answer_contains": ["7 dias"]}},
           {"hr_patch": {"tenant": "estrela", "employee": "E002", "data": {"vacation_days": 5}}},
           {"ask": {"token": "tok-carlos", "question": "Quantos dias de férias eu tenho?"},
            "expect": {"answer_contains": ["5 dias"], "answer_not_contains": ["7 dias"]}}],
 "teardown": [{"reset": ["hr"]}]}
```

Passos (`steps`, `setup`, `teardown`):

| Passo | Efeito |
|---|---|
| `{"ask": {"token", "question"}, "trace": true?}` | pergunta pela borda; `trace` marca a requisição para as checagens no Jaeger |
| `{"publish": {"token", "doc_id", "title", "content" \| "content_file"}}` | publica pelo RH (`content_file` lê um Markdown do repositório) |
| `{"delete": {"token", "doc_id"}}` | remove pelo RH |
| `{"hr_patch": {"tenant", "employee", "data"}}` | altera o `hr-fake` |
| `{"reset": ["provider", "hr"]}` | `POST /admin/reset` nos simuladores |
| `{"mark_calls": true}` | marca as chamadas atuais do `/admin/calls` |
| `{"health": true}` | `GET /health` pela borda |

Expectativas de passo (`expect`): `status`, `status_in`, `answer_contains` (diferencia maiúsculas), `answer_not_contains` (não diferencia), `sources_equal`, `sources_not_contains`, `origin_in`, `no_new_answer_calls` (nenhuma chamada `answer` desde `mark_calls`).

Checagens de item (`checks`): `last_answer_call_cached_tokens_gte`, `jaeger_no_match` (regex em todos os traces do serviço), `trace_content_policy` (sem conteúdo em `production`; mensagens com data e hora em `development`) e `trace_spans` (etapas, atributos do span raiz e do span do modelo).

O `teardown` sempre roda, mesmo depois de uma falha, e restaura os documentos alterados.

### Como rodar

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
uv run python -m evals.runner            # ou: make evals   (relatório em evals/reports/)
uv run python -m evals.gate              # ou: make gate    (compara com baselines/v1-baseline.json)
uv run python -m evals.runner --only INC-03   # só os itens de um incidente (diagnóstico)
```

A suíte pressupõe ambiente recém-subido. Os endereços seguem as variáveis de porta do `.env` (`EDGE_PORT`, `PROVIDER_PORT`, `HR_PORT`, `JAEGER_UI_PORT`) ou `EVAL_BASE_URL`, `EVAL_PROVIDER_URL`, `EVAL_HR_URL` e `EVAL_JAEGER_URL`. Regras do gate em [docs/evals-and-gate.md](../docs/evals-and-gate.md).
