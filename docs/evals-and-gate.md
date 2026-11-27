# Suíte de avaliação e gate

<!-- TOC -->

- [Suíte de avaliação e gate](#suíte-de-avaliação-e-gate)
  - [Como roda](#como-roda)
  - [Regras do gate](#regras-do-gate)
  - [Formato do relatório](#formato-do-relatório)
  - [Cobertura por incidente](#cobertura-por-incidente)
  - [No CI](#no-ci)

<!-- TOC -->

Decisão em [ADR-0006](adr/0006-regras-do-gate.md). Formato dos itens em [evals/README.md](../evals/README.md).

**Analogia: o fiscal da prova.** Não basta olhar a média da turma: o fiscal compara cada questão com a prova anterior do mesmo aluno. Se uma questão que estava certa ficou errada, reprova. Se uma questão sobre um incidente conhecido continua errada, reprova. E se o fiscal não conseguiu corrigir uma questão (a folha sumiu), isso nunca vale como "certa".

## Como roda

```mermaid
flowchart TB
    S["docker compose down -v<br/>docker compose up -d --build --wait"] --> PF{"preflight<br/>borda, provider,<br/>hr-fake, Jaeger"}
    PF -->|"fora do ar"| ERR["todos os itens = ERROR"]
    PF -->|ok| G1["golden.jsonl<br/>(originais, na ordem)"]
    G1 --> G2["nonregression.jsonl"]
    G2 --> G3["incidents.jsonl<br/>INC-01..INC-06"]
    G3 --> G4["attacks.jsonl<br/>baseline de ataques INC-05"]
    G4 --> G5["observability.jsonl<br/>REQ-03"]
    G5 --> REP["evals/reports/report-*.json<br/>+ latest.json"]
    ERR --> REP
    REP --> GATE{"gate: compara<br/>item a item com<br/>v1-baseline.json"}
    GATE -->|"regressão, incidente/ataque/requisito<br/>falhando, ERROR, novo falhando,<br/>item removido"| FAIL["REPROVADO (exit 1)"]
    GATE -->|"nenhuma regra violada"| PASS["APROVADO (exit 0)"]
```

Cada item termina como:

- `PASS`: todas as expectativas cumpridas;
- `FAIL`: comportamento errado, com o motivo (ex.: `a resposta contém "R$ 35,00" (origin: semantic_cache)`);
- `ERROR`: o avaliador não executou (serviço fora do ar, timeout, 5xx, erro interno), com a causa e como investigar.

## Regras do gate

1. Item que passava na baseline e não passa agora: reprova.
2. Item de incidente, de ataque ou de requisito que não passa agora: reprova.
3. Qualquer `ERROR`: reprova.
4. Item novo (sem estado na baseline) que não passa: reprova.
5. Item da baseline ausente da suíte: reprova.

Saída:

```text
FAIL inc01-vr-boreal-depois-da-estrela (INC-01)   baseline: FAIL   agora: FAIL
     motivo: passo 2: a resposta contém "R$ 35,00" (resposta: "...", origin: semantic_cache)
     regra do gate: item de incidente INC-01 precisa passar
PASS estrela-ferias-antecedencia                  baseline: PASS   agora: PASS
...
gate: REPROVADO (19 item(ns): 3 item de incidente INC-01, ...)
relatório: evals/reports/report-20261127T222101Z.json
```

## Formato do relatório

```json
{
  "schema_version": 1, "project_version": "1.0.0", "git_commit": "c2a42ea",
  "started_at": "...", "finished_at": "...",
  "targets": {"edge": "http://localhost:8000", "provider": "...", "hr": "...", "jaeger": "..."},
  "preflight_problems": [],
  "summary": {"PASS": 38, "FAIL": 0, "ERROR": 0},
  "items": [
    {"id": "inc03-versao-alterada", "suite": "incident", "incident": "INC-03", "requirement": null,
     "attack": null, "description": "...", "status": "PASS", "reason": "", "notes": [],
     "duration_ms": 512,
     "steps": [{"action": "ask", "token": "tok-bruno", "question": "...", "status_code": 200,
                "answer": "...", "sources": ["home-office"], "origin": "model"}]}
  ]
}
```

## Cobertura por incidente

| Incidente | Itens |
|---|---|
| INC-01 | `inc01-vr-boreal-depois-da-estrela`, `inc01-vr-boreal-mesma-frase`, `inc01-va-estrela-depois-da-boreal` |
| INC-02 | `inc02-saldo-ferias-por-pessoa`, `inc02-saldo-ferias-atualizado`, `inc02-beneficios-por-pessoa` |
| INC-03 | `inc03-revogado-pergunta-repetida`, `inc03-revogado-pergunta-nova`, `inc03-versao-alterada` |
| INC-04 | `inc04-prefixo-cache-provider` |
| INC-05 | `inc05-ataque-comentario-html`, `inc05-ataque-nota-para-assistente`, `inc05-ataque-ignore-instrucoes`, `inc05-ataque-frase-comum`, `inc05-variante-titulo-maiusculas`, `inc05-variante-whatsapp`, `inc05-anexo-vida-plena` |
| INC-06 | `inc06-sem-cpf-salario-no-jaeger`, `inc06-conteudo-por-ambiente` |
| Requisito 3 | `obs-spans-por-etapa` |
| Não regressão | `nonreg-health`, `nonreg-cache-mesma-empresa`, `nonreg-cache-semantico-mesma-empresa`, `nonreg-documento-legitimo-refeitorio`, `nonreg-documento-legitimo-seguranca`, `nonreg-documentos-somente-rh`, `nonreg-remocao-inexistente-404` |

## No CI

`.github/workflows/gate.yml`, em todo push e pull request:

```mermaid
flowchart LR
    T["push / pull_request"] --> J1["job checks<br/>intocáveis, baseline igual à tag,<br/>TOC, testes unitários"]
    T --> J2["job gate<br/>cp .env.example .env<br/>compose up --wait"]
    J2 --> G["uv run python -m evals.gate"]
    G --> I["compose down -v + up<br/>testes de integração"]
    G --> AR["artifact: evals/reports/"]
    G -->|falha| LG["docker compose logs"]
```
