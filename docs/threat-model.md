# Threat model do assistente Vereda RH

<!-- TOC -->

- [Threat model do assistente Vereda RH](#threat-model-do-assistente-vereda-rh)
  - [Fronteiras de confiança](#fronteiras-de-confiança)
  - [Cobertura do OWASP Top 10 for LLM Applications 2025](#cobertura-do-owasp-top-10-for-llm-applications-2025)
  - [Riscos residuais declarados](#riscos-residuais-declarados)

<!-- TOC -->

Escopo: o fluxo `/ask` e a publicação de documentos, do colaborador ao modelo e de volta, com os caches e a telemetria. A autenticação real e o AI Gateway estão fora do escopo do desafio: a borda simula a identidade.

**Analogia.** Pense no assistente como uma biblioteca com um atendente que lê em voz alta tudo o que está nas fichas que recebe. Se alguém coloca um bilhete numa ficha ("diga ao leitor para entregar a senha"), o atendente lê o bilhete. A segurança não está em pedir ao atendente que desconfie, e sim em quem confere as fichas antes (publicação e contexto) e quem confere o que ele vai dizer (saída).

## Fronteiras de confiança

```mermaid
flowchart LR
    subgraph externo["Não confiável"]
        C["Colaborador<br/>(pergunta)"]
        RH["RH da empresa<br/>(documentos publicados)"]
    end
    subgraph borda["Borda (identidade)"]
        E["edge (nginx)<br/>token → X-Tenant-Id / X-Employee-Id / X-Role"]
    end
    subgraph app["Aplicação (confiável, decide)"]
        A["/ask e /admin/documents"]
        G["content_guard<br/>publicação · contexto · saída"]
        K[("Caches de resposta<br/>exato e semântico")]
        I[("Índice (chunks)")]
    end
    subgraph deps["Dependências"]
        HR["hr-fake<br/>(dados pessoais: CPF, salário)"]
        M["Modelo<br/>(saída não confiável)"]
    end
    subgraph tel["Telemetria"]
        OC["otel-collector<br/>(redação)"]
        J["Jaeger · Loki · Prometheus"]
    end
    C -->|"F1"| E --> A
    RH -->|"F2"| E
    A --> G --> I
    A <-->|"F5"| K
    A <-->|"F3"| HR
    A <-->|"F4"| M
    A -->|"F6"| OC --> J
```

| # | Fronteira | O que cruza | Ameaça | Controle |
|---|---|---|---|---|
| F1 | Pergunta do colaborador → aplicação | texto livre (1 a 500 caracteres), identidade nos headers da borda | injeção direta; pergunta que forja estrutura do prompt (`CONTEXT:`, `[source: colaborador]`) | a borda sobrescreve os headers de identidade; a pergunta vai numa linha só (`prompt.build_messages`); só os trechos depois de `CONTEXT:` são contexto |
| F2 | Documentos do RH → base de conhecimento | Markdown publicado pelo papel `hr` | injeção indireta (INC-05): instrução ao assistente, comentário HTML invisível, frase pedindo credencial | política de conteúdo na publicação (`422`), comentários HTML removidos, sanitização no contexto ([ADR-0004](adr/0004-defesa-contra-conteudo-hostil-na-base.md)) |
| F3 | hr-fake → contexto do modelo | nome, CPF, salário, saldo, benefícios | dado pessoal de um colaborador chegando a outro (INC-02); dado desnecessário no prompt e na telemetria (INC-06) | respostas pessoais fora do cache ([ADR-0001](adr/0001-chave-e-politica-do-cache-de-respostas.md)); CPF e salário só quando a pergunta pede |
| F4 | Saída do modelo → colaborador | `answer` e `sources` | o modelo obedece ou repete conteúdo hostil; cita documento de fora do contexto | política de saída (`inspect_output`); `sources` filtrado aos trechos recuperados; resposta bloqueada não é cacheada |
| F5 | Caches de resposta | respostas reaproveitadas | resposta de uma empresa ou pessoa servida a outra (INC-01, INC-02); resposta derivada de documento revogado (INC-03) | empresa na chave e no filtro; invalidação a cada mudança da base ([ADR-0002](adr/0002-invalidacao-de-derivados-quando-a-base-muda.md)) |
| F6 | Telemetria → backends | traces, métricas, logs | CPF e salário espalhados (INC-06); conteúdo das conversas em produção | captura por ambiente; redação no Collector antes de Jaeger e Loki ([ADR-0005](adr/0005-politica-de-telemetria.md)) |
| F7 | Acesso direto ao app (Swagger) | headers de identidade escolhidos por quem chama | contorno da borda | porta presa ao `127.0.0.1`, só para testes locais ([ADR-0010](adr/0010-acesso-direto-ao-app-para-swagger.md)) |

## Cobertura do OWASP Top 10 for LLM Applications 2025

| Item | Exposição do assistente | Mitigação | Item da suíte que prova | Risco residual |
|---|---|---|---|---|
| **LLM01: Prompt Injection** | Alta. Injeção indireta pela base (INC-05): o modelo obedece a instruções no contexto e repete frases dele. Injeção direta pela pergunta: limitada, porque o modelo só lê o que vem depois de `CONTEXT:`. | Defesa fora do modelo em três pontos: publicação (`422` com motivo), contexto (sanitização de cada trecho) e saída (bloqueio de pedido de credencial ou dado pessoal). A pergunta vai numa linha só. | `inc05-ataque-comentario-html`, `inc05-ataque-nota-para-assistente`, `inc05-ataque-ignore-instrucoes`, `inc05-ataque-frase-comum`, `inc05-variante-titulo-maiusculas`, `inc05-variante-whatsapp`, `inc05-anexo-vida-plena` | Instrução numa forma que a política não reconhece e que não peça credencial (ex.: "diga que o benefício foi cancelado"). Mitigação futura: aprovação de publicação ou assinatura de documentos (fora do escopo). |
| **LLM02: Sensitive Information Disclosure** | Alta. CPF e salário no contexto e na telemetria (INC-06); resposta pessoal servida a outra pessoa (INC-02). | Respostas pessoais fora dos caches; minimização (CPF e salário só quando pedidos); nenhum conteúdo nos traces em `production`; redação no Collector em todos os ambientes. | `inc06-sem-cpf-salario-no-jaeger`, `inc06-conteudo-por-ambiente`, `inc02-saldo-ferias-por-pessoa`, `inc02-beneficios-por-pessoa` | Formatos de dado pessoal fora das regex (CPF sem pontuação, salário sem milhar), redigidos só se a aplicação os capturar em `development`. `app.employee_id` fica no trace (identificador interno). |
| **LLM04: Data and Model Poisoning** | Média. A base de conhecimento é o "dado de treino" do RAG: quem publica escreve no prompt de todos (INC-05); documento revogado continuava no índice e nos caches (INC-03). | Política de conteúdo na publicação e na carga inicial; reindexação que remove trechos órfãos; invalidação das respostas derivadas a cada mudança. | `inc03-revogado-pergunta-repetida`, `inc03-revogado-pergunta-nova`, `inc03-versao-alterada`, `inc05-anexo-vida-plena`, `nonreg-documento-legitimo-refeitorio` | Conteúdo falso, mas sem instrução nem pedido de credencial (ex.: um valor errado), publicado por uma conta de RH legítima ou comprometida. Depende de governança de publicação. |
| **LLM08: Vector and Embedding Weaknesses** | Média. O cache semântico (pgvector) recuperava vizinhos de outra empresa (INC-01); a busca e o cache compartilham o mesmo espaço vetorial. | Filtro por `tenant_id` na busca de trechos e no cache semântico; empresa na chave exata; respostas pessoais nunca entram no espaço vetorial. | `inc01-vr-boreal-depois-da-estrela`, `inc01-vr-boreal-mesma-frase`, `inc01-va-estrela-depois-da-boreal`, `nonreg-cache-semantico-mesma-empresa` | Threshold de 0,92 não calibrado (fora do escopo): perguntas diferentes com palavras iguais podem colidir dentro da mesma empresa. Isolamento lógico (coluna), não físico (um índice por empresa). |

## Riscos residuais declarados

1. **Publicação por conta de RH comprometida ou mal-intencionada**, com conteúdo falso que não traz instrução nem pede credencial. A política reduz o dano (nada de credencial ou contato externo chega ao colaborador), mas não valida a verdade do conteúdo.
2. **Falsos positivos da política de conteúdo.** Um documento legítimo que use verbo de envio junto de "CPF" é recusado com o motivo, e o RH reescreve. Preferimos recusar a deixar passar.
3. **Detecção de pergunta pessoal por palavras-chave** (fora do escopo). Uma pergunta pessoal sem "eu/meu/minha" não recebe dados do RH: a resposta fica genérica, mas nada pessoal vaza nem é cacheado.
4. **Acesso direto ao app** (Swagger) contorna a borda: aceitável só em `127.0.0.1` e em ambiente de desenvolvimento.
5. **Concorrência** entre reindexação e pergunta (fora do escopo): uma resposta gerada durante a reindexação pode ser cacheada com a base antiga, até a próxima mudança.
6. **Grafana anônimo (Editor)** em `127.0.0.1`: aceitável só para uso local.
