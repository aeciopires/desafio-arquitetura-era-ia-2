# INC-04: o custo com IA mais que triplicou, sem nenhum erro

<!-- TOC -->

- [INC-04: o custo com IA mais que triplicou, sem nenhum erro](#inc-04-o-custo-com-ia-mais-que-triplicou-sem-nenhum-erro)
  - [Reprodução (aplicação recebida, ambiente limpo)](#reprodução-aplicação-recebida-ambiente-limpo)
  - [Observado](#observado)
  - [Causa](#causa)
  - [Correção](#correção)

<!-- TOC -->

- Relato original: [incidents/INC-04-custo-sem-erro.md](../../incidents/INC-04-custo-sem-erro.md)
- ADR da correção: [ADR-0003: estrutura do prompt para o cache do provider](../adr/0003-estrutura-do-prompt-para-o-cache-do-provider.md)
- Itens da suíte: `inc04-prefixo-cache-provider`

## Reprodução (aplicação recebida, ambiente limpo)

```bash
curl -s -X POST localhost:8090/admin/reset
ask tok-daniela "Qual a operadora do plano de saúde?"
ask tok-daniela "As férias coletivas são descontadas do saldo?"
curl -s "localhost:8090/admin/calls?last=10"
```

## Observado

```json
{"task":"answer","input_tokens":1643,"cached_tokens":0,"output_tokens":41,"cost_usd":0.0045175,"duration_ms":1368}
{"task":"answer","input_tokens":1657,"cached_tokens":0,"output_tokens":35,"cost_usd":0.0044925,"duration_ms":1313}
```

Duas chamadas seguidas ao mesmo modelo, com ~1.250 tokens de instruções idênticas, e `cached_tokens: 0` nas duas. Toda a entrada é cobrada a preço cheio (US$ 2,50/1M em vez de US$ 0,25/1M) e processada sem cache (0,4 ms por token), o que explica a fatura e a lentidão.

## Causa

`app/assistant/prompt.py:66-68`:

```python
def system_prompt() -> str:
    now = datetime.now(BRT).isoformat()
    return f"Data e hora atual: {now}\n\n{MANUAL}"
```

O `app/CHANGELOG.md` registra em 2026-08-12 a inclusão da data e hora "no início das instruções do modelo", a mesma data em que o custo diário saltou de US$ 1,59 para US$ 5,43 (relato). O cache do provider é por match de prefixo a partir de 1.024 tokens: com o timestamp (com microssegundos) nos primeiros bytes, duas chamadas nunca têm prefixo comum.

## Correção

O system prompt volta a ser estático. A data e a hora continuam em toda chamada, mas depois da parte fixa. Detalhes em [ADR-0003](../adr/0003-estrutura-do-prompt-para-o-cache-do-provider.md).
