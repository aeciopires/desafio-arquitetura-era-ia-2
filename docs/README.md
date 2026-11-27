# Documentação do assistente Vereda RH

<!-- TOC -->

- [Documentação do assistente Vereda RH](#documentação-do-assistente-vereda-rh)
  - [Para começar](#para-começar)
  - [Incidentes](#incidentes)
  - [Decisões (ADRs)](#decisões-adrs)
  - [Requisitos por sistema operacional](#requisitos-por-sistema-operacional)

<!-- TOC -->

Ponto de partida da documentação. Visão geral e comandos estão no [README da raiz](../README.md).

## Para começar

| Documento | O que tem |
|---|---|
| [architecture.md](architecture.md) | serviços, fluxo do `/ask`, publicação, prompt, defesa em camadas, módulos e Makefile, com diagramas e analogias |
| [observability.md](observability.md) | pipeline de telemetria, spans e atributos, captura por ambiente, redação, métricas e Grafana |
| [evals-and-gate.md](evals-and-gate.md) | suíte de avaliação, regras do gate, formato do relatório e CI |
| [threat-model.md](threat-model.md) | fronteiras de confiança, OWASP LLM01/02/04/08 e riscos residuais |
| [../REQUIREMENTS.md](../REQUIREMENTS.md) | requisitos de software por sistema operacional |
| [../CONTRIBUTING.md](../CONTRIBUTING.md) | como contribuir |

## Incidentes

| Incidente | Diagnóstico |
|---|---|
| INC-01 | [incidents/INC-01.md](incidents/INC-01.md) |
| INC-02 | [incidents/INC-02.md](incidents/INC-02.md) |
| INC-03 | [incidents/INC-03.md](incidents/INC-03.md) |
| INC-04 | [incidents/INC-04.md](incidents/INC-04.md) |
| INC-05 | [incidents/INC-05.md](incidents/INC-05.md) |
| INC-06 | [incidents/INC-06.md](incidents/INC-06.md) |

## Decisões (ADRs)

Um arquivo por decisão em [adr/](adr/), no [template](adr/0000-template.md). O mapa com nível e resumo está no [README da raiz](../README.md#mapa-de-decisões).

## Requisitos por sistema operacional

- [requirements/ubuntu.md](requirements/ubuntu.md)
- [requirements/macos.md](requirements/macos.md)
