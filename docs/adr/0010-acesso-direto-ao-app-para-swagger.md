# 0010. Expor o Swagger pelo acesso direto ao app, só em 127.0.0.1

<!-- TOC -->

- [0010. Expor o Swagger pelo acesso direto ao app, só em 127.0.0.1](#0010-expor-o-swagger-pelo-acesso-direto-ao-app-só-em-127001)
  - [Contexto](#contexto)
  - [Opções consideradas](#opções-consideradas)
  - [Decisão](#decisão)
  - [Consequências](#consequências)
  - [Evidência](#evidência)

<!-- TOC -->

- Status: aceita
- Data: 2026-11-27
- Nível: software
- Requisito: pedido adicional (endpoint OpenAPI/Swagger para facilitar os testes)

## Contexto

O FastAPI gera `/docs` e `/openapi.json`. Pela borda, essas rotas exigem token (`edge/nginx.conf` responde `401` sem `Authorization`), e o `edge/` não pode ser alterado. Mesmo com token, o Swagger UI não envia o header na requisição do `openapi.json`.

## Opções consideradas

1. Alterar a borda. Proibido pelo desafio.
2. Swagger só pela borda. Inviável pelo motivo acima.
3. Publicar a porta do `app` (`${APP_PORT:-8080}`) presa ao `127.0.0.1`, com os headers de identidade (`X-Tenant-Id`, `X-Employee-Id`, `X-Role`) documentados como parâmetros e a tabela de tokens na descrição da API.

## Decisão

Opção 3. O acesso direto contorna a borda (quem chega ao `127.0.0.1:8080` escolhe a identidade nos headers), por isso fica limitado à máquina local, serve só para testes e está declarado como fronteira no [threat model](../threat-model.md). O avaliador, a suíte e o gate usam sempre a borda.

## Consequências

- Facilita explorar a API e testar publicação, remoção e perguntas no navegador.
- Em um ambiente real, essa porta não seria publicada. Aqui ela existe só no compose de desenvolvimento.

## Evidência

- `curl -s localhost:8080/openapi.json | python3 -m json.tool | head` e `http://localhost:8080/docs`.
- `tests/integration/test_roteiro_avaliador.py::test_swagger_e_versao_no_acesso_direto_ao_app`.
