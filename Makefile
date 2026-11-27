# Makefile do assistente Vereda RH.
# Tudo o que está aqui também pode ser feito sem make (veja README.md, seção "Como rodar").

SHELL := /usr/bin/env bash
.SHELLFLAGS := -o pipefail -c
.DEFAULT_GOAL := help

VERSION := $(shell cat VERSION 2>/dev/null || echo 0.0.0)
IMAGE   ?= vereda-assistant
REGISTRY ?=
PLATFORMS ?= linux/amd64,linux/arm64
COMPOSE ?= docker compose
export APP_VERSION := $(VERSION)

# mise instalado no diretório do usuário (sem nada global); uv e Python vêm dele.
MISE := $(shell command -v mise 2>/dev/null || echo $(HOME)/.local/bin/mise)
UV   := $(MISE) exec -- uv

# Portas (mesmos padrões do compose.yaml; troque no .env se estiverem em uso).
-include .env
APP_ENV         := $(or $(APP_ENV),production)
EDGE_PORT       ?= 8000
APP_PORT        ?= 8080
JAEGER_UI_PORT  ?= 16686
GRAFANA_PORT    ?= 3000
PROMETHEUS_PORT ?= 9090
PROVIDER_PORT   ?= 8090
HR_PORT         ?= 8091
EDGE_PORT       := $(or $(EDGE_PORT),8000)
APP_PORT        := $(or $(APP_PORT),8080)
JAEGER_UI_PORT  := $(or $(JAEGER_UI_PORT),16686)
GRAFANA_PORT    := $(or $(GRAFANA_PORT),3000)
PROMETHEUS_PORT := $(or $(PROMETHEUS_PORT),9090)
PROVIDER_PORT   := $(or $(PROVIDER_PORT),8090)
HR_PORT         := $(or $(HR_PORT),8091)

define compose_failed
	echo "ERRO [$(1)]: 'docker compose up --wait' falhou." >&2; \
	echo "      Causa provável: um serviço saiu ou não ficou saudável (veja abaixo)." >&2; \
	echo "      Como corrigir: leia 'docker compose logs <serviço>'; portas em uso: make check-ports" >&2; \
	$(COMPOSE) ps -a >&2; \
	for s in $$($(COMPOSE) ps -a --format '{{.Service}} {{.State}}' | awk '$$2!="running"{print $$1}'); do \
	  echo "---- últimas linhas de $$s ----" >&2; $(COMPOSE) logs --tail 30 $$s >&2; done; \
	exit 1
endef

##@ Ajuda
.PHONY: help
help: ## Lista os alvos disponíveis
	@awk 'BEGIN{FS=":.*##"; printf "Vereda RH assistente v$(VERSION)\n\nUso: make <alvo>\n"} \
	  /^##@/{printf "\n%s\n", substr($$0,5)} /^[a-zA-Z0-9_-]+:.*##/{printf "  %-18s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

.PHONY: version
version: ## Mostra a versão do projeto (arquivo VERSION)
	@echo $(VERSION)

##@ Verificações do host
.PHONY: check-os check-deps check-ports check-immutable
check-os: ## Confere o sistema operacional (Ubuntu 22.04/24.04/26.04 amd64, macOS amd64/arm64)
	@scripts/check_os.sh

check-deps: check-os ## Confere Docker, Compose v2, Colima (macOS), mise, uv, git, make, curl
	@scripts/check_deps.sh

check-ports: ## Confere se as portas do host configuradas estão livres
	@scripts/check_ports.sh

check-immutable: ## Confere que provider-fake, hr-fake, edge, incidents e app/knowledge_base não mudaram
	@scripts/check_immutable.sh

##@ Instalação
.PHONY: install env
install: check-os ## Instala o mise (em ~/.local/bin) e as dependências do projeto; nada global
	@if ! command -v mise >/dev/null 2>&1 && [ ! -x "$(HOME)/.local/bin/mise" ]; then \
	  echo "Instalando o mise em ~/.local/bin (instalador oficial https://mise.run)"; \
	  curl -fsSL https://mise.run | sh || { echo "ERRO [install]: falha ao instalar o mise. Causa provável: sem acesso à internet. Como corrigir: veja https://mise.jdx.dev/getting-started.html" >&2; exit 1; }; \
	fi
	@$(MISE) trust -q . && $(MISE) install
	@$(UV) sync
	@echo "OK   [install] ferramentas e dependências instaladas. Docker e Compose: veja REQUIREMENTS.md"

env: ## Cria o .env a partir do .env.example (se ainda não existir)
	@[ -f .env ] || { cp .env.example .env && echo "OK   [env] .env criado a partir do .env.example"; }

##@ Ambiente
.PHONY: build build-multiarch up up-dev up-prod down clean restart ps logs reset
build: env ## Gera as imagens locais (arquitetura do host); o app recebe a tag vereda-assistant:<VERSION>
	@$(COMPOSE) build || { echo "ERRO [build]: falha no build. Causa provável: sem acesso ao registry ou erro no Dockerfile. Como corrigir: veja a saída acima" >&2; exit 1; }
	@echo "OK   [build] imagem $(IMAGE):$(VERSION)"

build-multiarch: ## Gera a imagem do app para linux/amd64 e linux/arm64 (Ubuntu e macOS/Colima); REGISTRY=... faz push
	@docker buildx version >/dev/null 2>&1 || { echo "ERRO [build-multiarch]: docker buildx não encontrado. Como corrigir: Ubuntu: sudo apt-get install docker-buildx-plugin; macOS: brew install docker-buildx" >&2; exit 1; }
	@docker buildx build --platform $(PLATFORMS) --build-context root=. \
	  -t $(if $(REGISTRY),$(REGISTRY)/,)$(IMAGE):$(VERSION) $(if $(REGISTRY),--push,) app || \
	  { echo "ERRO [build-multiarch]: falha no build multi-arquitetura. Causa provável: emulação QEMU ausente ou driver sem suporte a multi-plataforma. Como corrigir: docker run --privileged --rm tonistiigi/binfmt --install all; docker buildx create --use" >&2; exit 1; }
	@echo "OK   [build-multiarch] $(IMAGE):$(VERSION) para $(PLATFORMS)"

up: env check-ports ## Sobe o ambiente (APP_ENV=production por padrão) e espera ficar saudável
	@echo "Subindo o ambiente em APP_ENV=$(APP_ENV) (v$(VERSION))"
	@APP_ENV=$(APP_ENV) $(COMPOSE) up -d --build --wait || { $(call compose_failed,up) }
	@curl -fsS localhost:$(EDGE_PORT)/health >/dev/null && echo "OK   [up] borda em http://localhost:$(EDGE_PORT) (Swagger: http://localhost:$(APP_PORT)/docs, Jaeger: http://localhost:$(JAEGER_UI_PORT), Grafana: http://localhost:$(GRAFANA_PORT))"

up-dev: ## Recria o app em APP_ENV=development (captura as mensagens enviadas ao modelo no trace)
	@$(MAKE) --no-print-directory up APP_ENV=development

up-prod: ## Recria o app em APP_ENV=production (nenhum conteúdo no trace)
	@$(MAKE) --no-print-directory up APP_ENV=production

down: ## Para o ambiente (mantém o volume do banco)
	@$(COMPOSE) down

clean: ## Para o ambiente e apaga os volumes (volta ao estado inicial)
	@$(COMPOSE) down -v --remove-orphans

restart: clean up ## Recomeça do zero (clean + up)

ps: ## Estado dos serviços
	@$(COMPOSE) ps -a

logs: ## Logs dos serviços (SERVICE=app para um só)
	@$(COMPOSE) logs --tail 200 $(SERVICE)

reset: ## Reseta o estado em memória do provider-fake e do hr-fake
	@curl -fsS -X POST localhost:$(PROVIDER_PORT)/admin/reset >/dev/null && curl -fsS -X POST localhost:$(HR_PORT)/admin/reset >/dev/null && echo "OK   [reset] provider-fake e hr-fake resetados" || \
	  { echo "ERRO [reset]: provider-fake ou hr-fake inacessível. Como corrigir: make up" >&2; exit 1; }

##@ Avaliação
.PHONY: evals gate
evals: ## Roda a suíte de avaliação (ambiente recém-subido) e grava o relatório JSON
	@$(UV) run python -m evals.runner

gate: ## Roda a suíte e compara com a baseline v1, item a item (sai != 0 se reprovar)
	@$(UV) run python -m evals.gate

##@ Testes (sobem o ambiente do zero antes e o derrubam depois)
.PHONY: test test-unit test-integration
test-unit: ## Testes unitários (make clean up antes, make down depois)
	@$(MAKE) --no-print-directory clean up
	@status=0; $(UV) run pytest app/tests -q || status=$$?; \
	  $(MAKE) --no-print-directory down; \
	  [ $$status -eq 0 ] && echo "OK   [test-unit] testes unitários aprovados" || echo "ERRO [test-unit]: testes unitários reprovados (código $$status); veja a saída acima" >&2; \
	  exit $$status

test-integration: ## Testes de integração pela borda (fluxos do roteiro do avaliador)
	@$(MAKE) --no-print-directory clean up
	@status=0; $(UV) run pytest tests/integration -q || status=$$?; \
	  $(MAKE) --no-print-directory down; \
	  [ $$status -eq 0 ] && echo "OK   [test-integration] testes de integração aprovados" || echo "ERRO [test-integration]: testes de integração reprovados (código $$status); veja a saída acima" >&2; \
	  exit $$status

test: ## Testes unitários e de integração
	@$(MAKE) --no-print-directory test-unit
	@$(MAKE) --no-print-directory test-integration

##@ Documentação
.PHONY: toc toc-check docs-check
toc: ## Gera ou atualiza o TOC (entre <!-- TOC -->) de todos os .md
	@python3 scripts/gen_toc.py

toc-check: ## Falha se algum .md estiver com o TOC desatualizado
	@python3 scripts/gen_toc.py --check

docs-check: toc-check ## TOC + validação dos diagramas Mermaid (imagem Docker mermaid-cli)
	@scripts/validate_mermaid.sh

##@ Atalhos
.PHONY: swagger jaeger grafana
swagger: ## Mostra a URL do Swagger (acesso direto ao app, só local)
	@echo "http://localhost:$(APP_PORT)/docs"
jaeger: ## Mostra a URL do Jaeger
	@echo "http://localhost:$(JAEGER_UI_PORT)"
grafana: ## Mostra a URL do Grafana
	@echo "http://localhost:$(GRAFANA_PORT)"
