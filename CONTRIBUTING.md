# Como contribuir

<!-- TOC -->

- [Como contribuir](#como-contribuir)
  - [Antes de começar](#antes-de-começar)
  - [Fluxo de trabalho](#fluxo-de-trabalho)
  - [Regras que não se negociam](#regras-que-não-se-negociam)
  - [Sem make](#sem-make)

<!-- TOC -->

Obrigado por ajudar a manter o assistente Vereda RH confiável. Este guia vale para pessoas e para agentes de IA (veja também o [CLAUDE.md](CLAUDE.md)).

## Antes de começar

1. Confira o host e as dependências (detalhes em [REQUIREMENTS.md](REQUIREMENTS.md)):

   ```bash
   make check-os
   make check-deps
   make install
   ```

2. Suba o ambiente do zero e rode o gate:

   ```bash
   make restart      # docker compose down -v + up --wait
   make gate
   ```

## Fluxo de trabalho

1. Crie uma branch a partir da `main` (`git switch -c fix/descricao-curta`).
2. Faça a mudança. Uma correção ou decisão nova vem acompanhada de:
   - um item na suíte (`evals/*.jsonl`) que reprova sem a mudança e passa com ela, com id novo;
   - um ADR em `docs/adr/` (contexto, opções, decisão, consequências, evidência e `Nível:`);
   - a atualização do diagrama e da analogia afetados em `docs/`.
3. Rode, sempre a partir de um ambiente limpo:

   ```bash
   make test-unit           # sobe do zero, roda e derruba
   make test-integration
   make restart && make gate
   make toc docs-check      # TOC e diagramas Mermaid
   make check-immutable
   ```

4. Commits pequenos, no imperativo, em pt-BR (ex.: `fix(cache): filtra o cache semântico por empresa`).
5. Abra o pull request: o workflow `gate` precisa passar.

## Regras que não se negociam

- Não altere `provider-fake/`, `hr-fake/`, `edge/`, `incidents/` nem `app/knowledge_base/` (`make check-immutable`).
- O contrato do assistente (rotas, campos e valores de `origin`) é mantido.
- A baseline `evals/baselines/v1-baseline.json` nunca é regenerada na `main`, e itens existentes não são alterados nem removidos (os itens originais do `evals/golden.jsonl` também não).
- Nenhuma chave ou segredo versionado: o `.env` fica fora do Git, e o `.env.example` só tem os nomes.
- Toda documentação em pt-BR, com TOC entre duas linhas `<!-- TOC -->` (`make toc`).

## Sem make

Todos os alvos têm equivalente direto (veja a seção "Como rodar" do [README](README.md)), por exemplo:

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
uv run python -m evals.gate
uv run pytest app/tests tests/unit
uv run pytest tests/integration
python3 scripts/gen_toc.py
scripts/validate_mermaid.sh
```
