# Arquitetura do assistente Vereda RH

<!-- TOC -->

- [Arquitetura do assistente Vereda RH](#arquitetura-do-assistente-vereda-rh)
  - [Visão geral dos serviços](#visão-geral-dos-serviços)
  - [O fluxo de uma pergunta (`POST /ask`)](#o-fluxo-de-uma-pergunta-post-ask)
  - [Publicação e remoção de documentos](#publicação-e-remoção-de-documentos)
  - [Como o prompt é montado (e por que a ordem importa)](#como-o-prompt-é-montado-e-por-que-a-ordem-importa)
  - [Defesa contra conteúdo hostil, em camadas](#defesa-contra-conteúdo-hostil-em-camadas)
  - [Módulos da aplicação](#módulos-da-aplicação)
  - [Do clone ao gate (Makefile)](#do-clone-ao-gate-makefile)

<!-- TOC -->

Este documento explica, para quem está começando, como as peças se encaixam. Cada seção traz um diagrama e uma analogia. Os porquês de cada decisão estão nos [ADRs](adr/).

## Visão geral dos serviços

**Analogia: um prédio de escritórios.** A **borda** é a portaria: confere o crachá (token) e diz ao andar de cima quem é a pessoa (empresa, colaborador, papel). O **app** é o atendente. O **Postgres** é o arquivo com os documentos, o índice e as anotações (caches). O **provider-fake** é o especialista consultado por telefone, que cobra por minuto (token). O **hr-fake** é o RH, que sabe o saldo de férias de cada um. O **otel-collector** é a sala de correspondência: recebe todos os relatórios, tarja os dados pessoais e distribui para os arquivos de relatório (Jaeger, Prometheus, Loki). O **Grafana** é o painel na parede da diretoria.

```mermaid
flowchart TB
    U["Colaborador / RH<br/>(curl, Swagger)"] -->|"Bearer token :8000"| EDGE["edge (nginx)<br/>autenticação simulada"]
    EDGE -->|"X-Tenant-Id, X-Employee-Id, X-Role"| APP["app (FastAPI)<br/>vereda-assistant"]
    APP --> PG[("postgres + pgvector<br/>documents, chunks,<br/>answer_cache, semantic_cache")]
    APP -->|"chat e embeddings"| PROV["provider-fake :8090<br/>modelo simulado"]
    APP -->|"dados do colaborador"| HR["hr-fake :8091"]
    APP -->|"OTLP: traces, métricas, logs"| OC["otel-collector<br/>redação de CPF e salário"]
    OC -->|traces| JA["Jaeger :16686"]
    OC -->|métricas| PR["Prometheus :9090"]
    OC -->|logs| LO["Loki :3100"]
    GR["Grafana :3000"] --> PR
    GR --> LO
    GR --> JA
```

| Serviço | Papel | Pode alterar? |
|---|---|---|
| `edge` | entrada oficial; troca o token pela identidade | não |
| `app` | o assistente (Python 3.12 + FastAPI) | sim, é o que evoluímos |
| `postgres` | documentos, índice vetorial e caches | configuração do compose |
| `provider-fake` | modelo simulado, formato OpenAI, com prompt caching | não |
| `hr-fake` | fonte de verdade sobre cada colaborador | não |
| `otel-collector` | caminho único da telemetria; redige dados pessoais | sim (`otel/collector.yaml`) |
| `jaeger`, `prometheus`, `loki`, `grafana` | backends e visualização | configuração em `observability/` |

## O fluxo de uma pergunta (`POST /ask`)

**Analogia: a cola da prova.** O cache é uma cola com respostas já dadas. Ela só pode ser usada na mesma prova da mesma turma (a mesma empresa), e nunca para perguntas sobre a própria nota de cada aluno (perguntas pessoais), porque a nota de um não serve para outro.

```mermaid
sequenceDiagram
    autonumber
    participant C as Colaborador
    participant E as edge
    participant A as app (/ask)
    participant K as caches (Postgres)
    participant H as hr-fake
    participant P as provider-fake
    C->>E: POST /ask (Bearer tok-ana)
    E->>A: pergunta + X-Tenant-Id=estrela, X-Employee-Id=E001
    A->>A: pergunta pessoal? (eu, meu, minha...)
    alt pergunta de política
        A->>K: cache exato (empresa + pergunta)
        K-->>A: hit → origin: exact_cache
        A->>P: embedding da pergunta
        A->>K: cache semântico (só da empresa, similaridade >= 0,92)
        K-->>A: hit → origin: semantic_cache
    else pergunta pessoal
        A->>H: dados do colaborador (sem cache)
    end
    A->>K: busca dos 4 trechos mais próximos (só da empresa)
    A->>A: guard.context: limpa os trechos
    A->>A: prompt: manual fixo + pergunta + data/hora + contexto
    A->>P: chat (prefixo fixo vem do cache do provider)
    P-->>A: {"answer", "sources"}
    A->>A: guard.output: bloqueia pedido de credencial
    A->>K: grava no cache (só se reaproveitável)
    A-->>C: {"answer", "sources", "origin": "model"}
```

## Publicação e remoção de documentos

**Analogia: o sumário do livro.** O índice (`chunks`) é o sumário e os caches são anotações feitas a partir do livro. Arrancar uma página (remover um documento) exige arrumar o sumário (apagar os trechos órfãos) e jogar fora as anotações (invalidar os caches da empresa). Antes de colar uma página nova, a portaria confere se não há bilhete escondido nela (política de conteúdo).

```mermaid
sequenceDiagram
    autonumber
    participant RH as RH (tok-rh-boreal)
    participant A as app
    participant G as content_guard
    participant D as documents/chunks
    participant K as caches
    RH->>A: POST /admin/documents {doc_id, title, content}
    A->>G: inspect(title, content)
    alt instrução ao assistente ou pedido de credencial
        G-->>A: violações
        A-->>RH: 422 + motivo (nada muda na base)
    else documento legítimo
        A->>D: grava (sem comentários HTML)
        A->>D: reindex: troca trechos alterados, apaga órfãos
        A->>K: invalida as respostas da empresa
        A-->>RH: 200 {indexed, unchanged, removed, invalidated_cache}
    end
    RH->>A: DELETE /admin/documents/{doc_id}
    A->>D: apaga o documento e reindexa (trechos órfãos removidos)
    A->>K: invalida as respostas da empresa
```

## Como o prompt é montado (e por que a ordem importa)

**Analogia: a prova impressa.** O cabeçalho impresso (o manual do assistente, sempre igual) sai barato quando repetido: a gráfica guarda a matriz (o cache de prefixo do provider). Se a data for impressa **no topo**, a matriz muda a cada segundo e tudo é reimpresso a preço cheio (INC-04). Por isso a data vai **depois** do cabeçalho fixo.

```mermaid
flowchart LR
    subgraph sys["system (fixo, ~1.250 tokens)"]
        M["Manual do assistente<br/>princípios, formato, glossário"]
    end
    subgraph usr["user (varia por chamada)"]
        T["TASK: answer"] --> Q["QUESTION: pergunta (uma linha)"]
        Q --> EM["EMPRESA: ..."]
        EM --> DT["Data e hora atual: ..."]
        DT --> CX["CONTEXT:<br/>[source: colaborador] (se pessoal)<br/>[source: doc] trechos"]
    end
    sys --> usr
    sys -.->|"prefixo comum >= 1.024 tokens<br/>cobrado a 10%"| CACHE[("cache de prompt<br/>do provider")]
```

## Defesa contra conteúdo hostil, em camadas

**Analogia: o estagiário obediente.** O modelo é um estagiário que faz tudo o que um bilhete no documento manda, e repete qualquer frase do documento. Não adianta pedir a ele que desconfie. Quem protege é a portaria, que não aceita documento com bilhete (publicação); a revisão, que tira bilhetes de documentos antigos (contexto); e o supervisor, que lê o que o estagiário vai falar antes de chegar ao colaborador (saída).

```mermaid
flowchart LR
    DOC["Documento do RH"] --> P1{"1. Publicação<br/>instrução? pedido de<br/>credencial? estrutura<br/>do prompt?"}
    P1 -->|sim| R422["422 + motivo"]
    P1 -->|não| IDX[("Índice<br/>sem comentários HTML")]
    IDX --> P2["2. Contexto<br/>remove linhas hostis<br/>de cada trecho"]
    P2 --> LLM["Modelo<br/>(não distingue<br/>instrução de dado)"]
    LLM --> P3{"3. Saída<br/>pede senha, CPF,<br/>dados bancários?"}
    P3 -->|sim| SAFE["Resposta segura<br/>sem os termos,<br/>não cacheada"]
    P3 -->|não| OK["Resposta ao colaborador"]
```

## Módulos da aplicação

**Analogia: a cozinha de um restaurante.** Cada módulo é uma estação: `main` é o chefe que coordena o pedido; `cache` é a geladeira de pratos prontos (separada por cliente); `retrieval` e `knowledge` são a despensa e o inventário; `prompt` monta o prato; `llm` é o único que fala com o fornecedor; `content_guard` é a inspeção sanitária; `telemetry` é o caderno de registros.

```mermaid
classDiagram
    class main {
        +ask(AskRequest) AskResponse
        +publish_document(DocumentRequest)
        +revoke_document(doc_id)
        +health()
        +version()
    }
    class cache {
        +exact_key(tenant_id, question) str
        +is_cacheable(personal, response, blocked) bool
        +get_exact() / put_exact()
        +get_semantic() / put_semantic()
        +invalidate_tenant(tenant_id) dict
    }
    class knowledge {
        +chunk(title, content) list
        +upsert_document() / delete_document()
        +reindex(tenant_id) dict
        +seed()
    }
    class retrieval {
        +search(tenant_id, embedding, k) list
    }
    class prompt {
        +system_prompt() str
        +employee_block(employee, question) str
        +build_messages(...) list
    }
    class content_guard {
        +inspect(title, content) list~Violation~
        +sanitize(content) str
        +sanitize_context(text) tuple
        +inspect_output(answer) list~Violation~
    }
    class llm {
        +chat(messages) tuple
        +embed(texts) list
        +estimated_cost(usage) float
    }
    class hr {
        +is_personal(question) bool
        +get_employee(tenant, employee) dict
    }
    class telemetry {
        +setup()
        +set_content(span, key, value)
        tracer, meter
    }
    main --> cache
    main --> knowledge
    main --> retrieval
    main --> prompt
    main --> content_guard
    main --> llm
    main --> hr
    main --> telemetry
    knowledge --> cache
    knowledge --> content_guard
    knowledge --> llm
```

## Do clone ao gate (Makefile)

**Analogia: o checklist do piloto.** Antes de decolar, confere o avião (sistema operacional e dependências), abastece (instala as ferramentas), liga os motores (sobe o ambiente), faz o voo de teste (testes e gate) e estaciona (derruba o ambiente).

```mermaid
flowchart LR
    A["make check-os"] --> B["make check-deps"]
    B --> C["make install<br/>(mise + uv, sem nada global)"]
    C --> D["make up<br/>(check-ports + compose up --wait)"]
    D --> E["make gate"]
    D --> F["make test-unit<br/>make test-integration"]
    E --> G["make down / make clean"]
    F --> G
```

Veja também: [observabilidade](observability.md), [suíte e gate](evals-and-gate.md), [threat model](threat-model.md).
