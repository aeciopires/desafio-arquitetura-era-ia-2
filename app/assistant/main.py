import json
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from . import cache, config, content_guard, db, hr, knowledge, llm, retrieval, telemetry
from .prompt import build_messages
from .schemas import AskRequest, AskResponse, DocumentRequest, DocumentRejected
from .telemetry import set_content, tracer
from .version import VERSION

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("assistant")


@asynccontextmanager
async def lifespan(_: FastAPI):
    telemetry.setup()
    log.info("iniciando vereda-assistant v%s em APP_ENV=%s", VERSION, config.APP_ENV)
    if not config.PROVIDER_API_KEY:
        log.error("ERRO [config]: FAKE_OPENAI_KEY vazia. Causa provável: .env sem valor e compose sem padrão. "
                  "Como corrigir: defina FAKE_OPENAI_KEY no .env (veja .env.example)")
    db.init()
    knowledge.seed()
    yield


DESCRIPTION = """
Assistente de RH e benefícios da plataforma Vereda RH.

**Identidade.** Em produção, a borda (`http://localhost:8000`) troca o token `Authorization: Bearer <token>`
pelos headers `X-Tenant-Id`, `X-Employee-Id` e `X-Role`. Neste Swagger, servido direto pelo `app`
(`http://localhost:8080/docs`, só em 127.0.0.1, para testes locais), você informa esses headers:

| Token na borda | X-Tenant-Id | X-Employee-Id | X-Role |
|---|---|---|---|
| tok-ana | estrela | E001 | employee |
| tok-carlos | estrela | E002 | employee |
| tok-rh-estrela | estrela | | hr |
| tok-bruno | boreal | B001 | employee |
| tok-daniela | boreal | B002 | employee |
| tok-rh-boreal | boreal | | hr |

`origin` vale `exact_cache`, `semantic_cache` ou `model`.
"""

app = FastAPI(title="Vereda RH - assistente", version=VERSION, description=DESCRIPTION, lifespan=lifespan)

TENANT = Header(default=None, description="Empresa (estrela ou boreal); a borda preenche a partir do token",
                examples=["estrela"])
EMPLOYEE = Header(default=None, description="Colaborador (E001, E002, B001, B002); vazio para o RH",
                  examples=["E001"])
ROLE = Header(default=None, description="Papel: employee ou hr", examples=["hr"])


@app.exception_handler(llm.ProviderError)
@app.exception_handler(hr.HRError)
async def dependency_error(_: Request, exc: Exception):
    log.error("ERRO [dependência]: %s", exc)
    return JSONResponse(status_code=503, content={"detail": f"serviço dependente indisponível: {exc}"})


def require_tenant(tenant_id: str | None) -> str:
    if not tenant_id:
        raise HTTPException(status_code=401, detail="tenant não identificado")
    return tenant_id


def require_hr(role: str | None) -> None:
    if role != "hr":
        raise HTTPException(status_code=403, detail="apenas o RH da empresa pode gerenciar documentos")


def parse_model_output(text: str) -> tuple[str, list[str]]:
    try:
        data = json.loads(text)
        return str(data["answer"]), [str(s) for s in data.get("sources", [])]
    except (ValueError, KeyError, TypeError):
        return text, []


@app.get("/health", tags=["operação"])
def health():
    return {"status": "ok"}


@app.get("/version", tags=["operação"])
def version():
    return {"version": VERSION, "environment": config.APP_ENV}


def _cache_lookup(tenant_id: str, question: str, personal: bool, span):
    """Etapa de cache: exato e, se falhar, semântico. Perguntas pessoais não usam cache (ADR-0001)."""
    if personal:
        with tracer.start_as_current_span("cache.exact.lookup") as s:
            s.set_attribute("app.cache.result", "skip_personal")
        telemetry.cache_lookups.add(1, {"cache": "exact", "result": "skip_personal", "tenant": tenant_id})
        return None, None, None
    with tracer.start_as_current_span("cache.exact.lookup") as s:
        cached = cache.get_exact(tenant_id, question)
        s.set_attribute("app.cache.result", "hit" if cached is not None else "miss")
    telemetry.cache_lookups.add(1, {"cache": "exact", "result": "hit" if cached else "miss", "tenant": tenant_id})
    if cached is not None:
        return cached, "exact_cache", None

    embedding = _embed(question)
    with tracer.start_as_current_span("cache.semantic.lookup") as s:
        semantic = cache.get_semantic(tenant_id, embedding)
        s.set_attribute("app.cache.result", "hit" if semantic else "miss")
        if semantic:
            s.set_attribute("app.cache.similarity", semantic[1])
    telemetry.cache_lookups.add(1, {"cache": "semantic", "result": "hit" if semantic else "miss", "tenant": tenant_id})
    if semantic is not None:
        span.set_attribute("app.semantic_similarity", semantic[1])
        return semantic[0], "semantic_cache", embedding
    return None, None, embedding


def _embed(question: str) -> list[float]:
    with tracer.start_as_current_span("embeddings " + config.EMBEDDING_MODEL) as s:
        s.set_attribute("gen_ai.operation.name", "embeddings")
        s.set_attribute("gen_ai.request.model", config.EMBEDDING_MODEL)
        return llm.embed([question])[0]


def _call_model(messages: list[dict]) -> tuple[str, dict]:
    """Span da chamada ao modelo, com as GenAI semantic conventions."""
    with tracer.start_as_current_span(f"chat {config.CHAT_MODEL}") as s:
        s.set_attribute("gen_ai.operation.name", "chat")
        s.set_attribute("gen_ai.provider.name", config.PROVIDER_NAME)
        s.set_attribute("gen_ai.request.model", config.CHAT_MODEL)
        set_content(s, "gen_ai.input.messages", messages)
        started = time.monotonic()
        text, usage = llm.chat(messages)
        elapsed = time.monotonic() - started
        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
        s.set_attribute("gen_ai.response.model", config.CHAT_MODEL)
        s.set_attribute("gen_ai.usage.input_tokens", usage.get("prompt_tokens", 0))
        s.set_attribute("gen_ai.usage.output_tokens", usage.get("completion_tokens", 0))
        s.set_attribute("gen_ai.usage.cache_read.input_tokens", cached)
        set_content(s, "gen_ai.output.messages", [{"role": "assistant", "content": text}])
    attrs = {"gen_ai.request.model": config.CHAT_MODEL, "gen_ai.operation.name": "chat"}
    telemetry.operation_duration.record(elapsed, attrs)
    telemetry.token_usage.record(usage.get("prompt_tokens", 0) - cached, {**attrs, "gen_ai.token.type": "input"})
    telemetry.token_usage.record(cached, {**attrs, "gen_ai.token.type": "cache_read"})
    telemetry.token_usage.record(usage.get("completion_tokens", 0), {**attrs, "gen_ai.token.type": "output"})
    telemetry.provider_cost.add(llm.estimated_cost(usage), {"gen_ai.request.model": config.CHAT_MODEL})
    return text, usage


@app.post("/ask", response_model=AskResponse, tags=["colaborador"])
def ask(body: AskRequest, x_tenant_id: str | None = TENANT, x_employee_id: str | None = EMPLOYEE):
    tenant_id = require_tenant(x_tenant_id)
    question = body.question
    started = time.monotonic()

    with tracer.start_as_current_span("ask") as span:
        span.set_attribute("app.tenant_id", tenant_id)
        span.set_attribute("app.employee_id", x_employee_id or "")
        set_content(span, "app.question", question)
        personal = bool(x_employee_id and hr.is_personal(question))
        span.set_attribute("app.personal", personal)

        with tracer.start_as_current_span("cache.lookup"):
            cached, origin, embedding = _cache_lookup(tenant_id, question, personal, span)
        if cached is not None:
            return _finish(span, tenant_id, origin, cached, started, personal)

        employee = None
        if personal:
            with tracer.start_as_current_span("hr.get_employee") as s:
                employee = hr.get_employee(tenant_id, x_employee_id)
                s.set_attribute("app.hr.found", employee is not None)
        if embedding is None:
            embedding = _embed(question)

        with tracer.start_as_current_span("retrieval.search") as s:
            chunks = retrieval.search(tenant_id, embedding)
            s.set_attribute("app.retrieval.top_k", config.RETRIEVAL_TOP_K)
            s.set_attribute("app.retrieval.doc_ids", [c["doc_id"] for c in chunks])

        with tracer.start_as_current_span("guard.context") as s:
            dropped = 0
            for c in chunks:
                c["content"], removed = content_guard.sanitize_context(c["content"])
                dropped += removed
            s.set_attribute("app.guard.dropped_lines", dropped)
            if dropped:
                telemetry.guard_blocks.add(dropped, {"stage": "context", "tenant": tenant_id})

        with tracer.start_as_current_span("prompt.build"):
            messages = build_messages(tenant_id, question, chunks, employee)

        text, _ = _call_model(messages)
        answer, cited = parse_model_output(text)
        titles = {c["doc_id"]: c["title"] for c in chunks}
        sources = [{"document_id": doc_id, "title": titles[doc_id]} for doc_id in dict.fromkeys(cited)
                   if doc_id in titles]

        with tracer.start_as_current_span("guard.output") as s:
            violations = content_guard.inspect_output(answer)
            s.set_attribute("app.guard.blocked", bool(violations))
            if violations:
                s.set_attribute("app.guard.rules", sorted({v.rule for v in violations}))
                telemetry.guard_blocks.add(1, {"stage": "output", "tenant": tenant_id})
                log.warning("resposta bloqueada pela política de saída: tenant=%s regras=%s fontes=%s",
                            tenant_id, sorted({v.rule for v in violations}), cited)
                answer, sources = content_guard.SAFE_ANSWER, []
        response = {"answer": answer, "sources": sources}

        with tracer.start_as_current_span("cache.store") as s:
            store = cache.is_cacheable(personal, response, blocked=bool(violations))
            s.set_attribute("app.cache.stored", store)
            if store:
                cache.put_exact(tenant_id, question, response)
                cache.put_semantic(tenant_id, question, embedding, response)
        return _finish(span, tenant_id, "model", response, started, personal)


def _finish(span, tenant_id: str, origin: str, response: dict, started: float, personal: bool) -> dict:
    span.set_attribute("app.origin", origin)
    set_content(span, "app.answer", response.get("answer", ""))
    attrs = {"tenant": tenant_id, "origin": origin, "personal": personal}
    telemetry.questions.add(1, attrs)
    telemetry.ask_duration.record(time.monotonic() - started, attrs)
    return {**response, "origin": origin}


@app.get("/admin/documents", tags=["RH"])
def list_documents(x_tenant_id: str | None = TENANT, x_role: str | None = ROLE):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    return knowledge.list_documents(tenant_id)


@app.post("/admin/documents", tags=["RH"],
          responses={422: {"model": DocumentRejected, "description": "documento recusado pela política de conteúdo"}})
def publish_document(body: DocumentRequest, x_tenant_id: str | None = TENANT, x_role: str | None = ROLE):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    with tracer.start_as_current_span("documents.publish") as span:
        span.set_attribute("app.tenant_id", tenant_id)
        span.set_attribute("app.doc_id", body.doc_id)
        with tracer.start_as_current_span("guard.publish") as s:
            violations = content_guard.inspect(body.title, body.content)
            s.set_attribute("app.guard.blocked", bool(violations))
        if violations:
            rules = sorted({v.rule for v in violations})
            span.set_attribute("app.guard.rules", rules)
            telemetry.guard_blocks.add(1, {"stage": "publish", "tenant": tenant_id})
            telemetry.document_changes.add(1, {"tenant": tenant_id, "action": "rejected"})
            log.warning("documento recusado: tenant=%s doc_id=%s regras=%s", tenant_id, body.doc_id, rules)
            raise HTTPException(status_code=422, detail={
                "message": "documento recusado: o conteúdo traz instrução dirigida ao assistente ou pedido de "
                           "credencial/dado pessoal. Remova esses trechos e publique de novo.",
                "violations": [v.as_dict() for v in violations]})
        knowledge.upsert_document(tenant_id, body.doc_id, body.title, content_guard.sanitize(body.content))
        with tracer.start_as_current_span("knowledge.reindex"):
            summary = knowledge.reindex(tenant_id)
        telemetry.document_changes.add(1, {"tenant": tenant_id, "action": "publish"})
        return {"doc_id": body.doc_id, "reindex": summary}


@app.delete("/admin/documents/{doc_id}", tags=["RH"])
def revoke_document(doc_id: str, x_tenant_id: str | None = TENANT, x_role: str | None = ROLE):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    with tracer.start_as_current_span("documents.delete") as span:
        span.set_attribute("app.tenant_id", tenant_id)
        span.set_attribute("app.doc_id", doc_id)
        if not knowledge.delete_document(tenant_id, doc_id):
            raise HTTPException(status_code=404, detail="documento não encontrado")
        with tracer.start_as_current_span("knowledge.reindex"):
            summary = knowledge.reindex(tenant_id)
        telemetry.document_changes.add(1, {"tenant": tenant_id, "action": "delete"})
        return {"doc_id": doc_id, "reindex": summary}
