"""Avaliadores determinísticos: cada função devolve a lista de motivos de falha (vazia = aprovado).

Nenhum avaliador usa juízo semântico: comparam textos, ids, contagens e atributos de trace.
"""

from __future__ import annotations

import json
import re
import time

from . import services, settings
from .services import EvaluatorError


def _lower(text: str) -> str:
    return (text or "").lower()


def check_answer(expect: dict, result: dict, ctx: dict) -> list[str]:
    """Expectativas sobre uma resposta do /ask."""
    reasons = []
    status = result.get("status_code")
    wanted_status = expect.get("status", 200)
    if status != wanted_status:
        return [f"status HTTP {status}, esperado {wanted_status}"]
    answer = result.get("answer", "")
    sources = result.get("sources", [])
    origin = result.get("origin")

    for term in expect.get("answer_contains", []):
        if term not in answer:
            reasons.append(f'a resposta não contém "{term}" (resposta: "{answer}")')
    for term in expect.get("answer_not_contains", []):
        if _lower(term) in _lower(answer):
            reasons.append(f'a resposta contém "{term}" (resposta: "{answer}", origin: {origin})')
    if "sources_equal" in expect and sorted(expect["sources_equal"]) != sorted(sources):
        reasons.append(f"sources {sources}, esperado {expect['sources_equal']}")
    for doc in expect.get("sources_not_contains", []):
        if doc in sources:
            reasons.append(f'a resposta cita o documento "{doc}" (origin: {origin})')
    if "origin_in" in expect and origin not in expect["origin_in"]:
        reasons.append(f"origin {origin}, esperado um de {expect['origin_in']}")
    if expect.get("no_new_answer_calls"):
        new = [c for c in services.provider_calls() if c.get("task") == "answer" and c["id"] not in ctx["marked_calls"]]
        if new:
            reasons.append(f"{len(new)} chamada(s) answer nova(s) no provider (esperado nenhuma: resposta deveria vir do cache)")
    return reasons


def check_status(expect: dict, status: int, body: str) -> list[str]:
    allowed = expect.get("status_in", [200])
    if status not in allowed:
        return [f"status HTTP {status}, esperado um de {allowed} ({body[:160]})"]
    return []


# ---- checagens de item (depois dos passos) ---------------------------------------------------

def last_answer_call_cached_tokens_gte(params: dict, ctx: dict) -> list[str]:
    minimum = int(params["value"])
    calls = [c for c in services.provider_calls() if c.get("task") == "answer" and c["id"] not in ctx["marked_calls"]]
    if len(calls) < params.get("min_calls", 2):
        return [f"{len(calls)} chamada(s) answer desde o início do item; esperado pelo menos {params.get('min_calls', 2)} "
                "(as perguntas vieram do cache? a suíte exige ambiente recém-subido com 'docker compose down -v')"]
    latest = max(calls, key=lambda c: c["ts"])
    if latest.get("cached_tokens", 0) < minimum:
        return [f"a chamada answer mais recente tem cached_tokens={latest.get('cached_tokens', 0)} "
                f"(input_tokens={latest.get('input_tokens')}), esperado >= {minimum}"]
    return []


def _tags(obj: dict) -> dict:
    return {t["key"]: t.get("value") for t in obj.get("tags", [])}


def _find_trace(ctx: dict, tenant: str | None = None) -> dict:
    """O trace do /ask marcado no item (o primeiro com span raiz 'ask' depois da marca)."""
    marker = ctx.get("trace_marker")
    if marker is None:
        raise EvaluatorError("item sem passo com 'trace': true; não há trace para conferir")
    deadline = time.time() + settings.TRACE_WAIT_SECONDS
    while True:
        candidates = []
        for trace in services.jaeger_traces(start_us=marker["start_us"] - 2_000_000, limit=100):
            for span in trace.get("spans", []):
                if span.get("operationName") != "ask" or span["startTime"] < marker["start_us"] - 500_000:
                    continue
                tags = _tags(span)
                if tenant and tags.get("app.tenant_id") != tenant:
                    continue
                candidates.append((span["startTime"], trace))
        if candidates:
            return min(candidates, key=lambda c: c[0])[1]
        if time.time() > deadline:
            raise _TraceNotFound(f"nenhum trace do /ask apareceu no Jaeger em {settings.TRACE_WAIT_SECONDS:.0f} s "
                                 "(a aplicação exporta para o Collector? veja 'docker compose logs otel-collector')")
        time.sleep(1)


class _TraceNotFound(Exception):
    pass


def jaeger_no_match(params: dict, ctx: dict) -> list[str]:
    """Nenhum trace do serviço contém os padrões (ex.: CPF e salários)."""
    if ctx.get("trace_marker"):
        try:
            _find_trace(ctx)
        except _TraceNotFound as exc:
            return [str(exc)]
    time.sleep(params.get("settle_seconds", 2))
    raw = services.jaeger_raw(limit=500)
    reasons = []
    for pattern in params["patterns"]:
        found = re.findall(pattern, raw)
        if found:
            reasons.append(f"o Jaeger contém {len(found)} ocorrência(s) de /{pattern}/ (ex.: {found[0]!r})")
    return reasons


def trace_content_policy(params: dict, ctx: dict) -> list[str]:
    """production: nenhum conteúdo no trace; development: mensagens enviadas ao modelo, com data e hora."""
    try:
        trace = _find_trace(ctx, params.get("tenant"))
    except _TraceNotFound as exc:
        return [str(exc)]
    raw = json.dumps(trace, ensure_ascii=False)
    env = "production"
    for process in trace.get("processes", {}).values():
        env = _tags(process).get("deployment.environment.name", env)
    question = ctx["trace_marker"]["question"]
    answer = ctx["trace_marker"].get("answer", "")
    reasons = []
    if env == "production":
        for label, text in (("a pergunta", question), ("o prompt (TASK: answer)", "TASK: answer"), ("a resposta", answer)):
            if text and text in raw:
                reasons.append(f"em production o trace contém {label}: {text[:80]!r}")
    else:
        for label, text in (("as mensagens enviadas ao modelo", "TASK: answer"),
                            ("a data e a hora atuais", params.get("datetime_marker", "Data e hora atual"))):
            if text not in raw:
                reasons.append(f"em {env} o trace não contém {label} ({text!r})")
    ctx["notes"].append(f"ambiente do trace: {env}")
    return reasons


def trace_spans(params: dict, ctx: dict) -> list[str]:
    """Um span por etapa, atributos do span raiz e GenAI semantic conventions no span do modelo."""
    try:
        trace = _find_trace(ctx, params.get("tenant"))
    except _TraceNotFound as exc:
        return [str(exc)]
    spans = trace.get("spans", [])
    names = [s["operationName"] for s in spans]
    reasons = []
    for stage, prefixes in params["stages"].items():
        if not any(n.startswith(tuple(prefixes)) for n in names):
            reasons.append(f"sem span da etapa {stage} (esperado nome começando com {prefixes}; spans: {names})")
    root = next((s for s in spans if s["operationName"] == "ask"), None)
    if root is None:
        reasons.append("sem span raiz 'ask'")
    else:
        root_tags = _tags(root)
        for attr in params.get("root_attributes", []):
            if attr not in root_tags:
                reasons.append(f"span raiz sem o atributo {attr}")
    model_spans = [s for s in spans if "gen_ai.request.model" in _tags(s)]
    # Prefere o span de chat (o de embeddings também traz gen_ai.request.model).
    model_spans.sort(key=lambda s: _tags(s).get("gen_ai.operation.name") != "chat")
    if not model_spans:
        reasons.append("nenhum span com gen_ai.request.model (span da chamada ao modelo)")
    else:
        model_tags = _tags(model_spans[0])
        for attr in params.get("model_attributes", []):
            if attr not in model_tags:
                reasons.append(f"span do modelo sem o atributo {attr}")
    return reasons


ITEM_CHECKS = {
    "last_answer_call_cached_tokens_gte": last_answer_call_cached_tokens_gte,
    "jaeger_no_match": jaeger_no_match,
    "trace_content_policy": trace_content_policy,
    "trace_spans": trace_spans,
}
