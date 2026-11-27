"""Clientes dos serviços: borda, provider-fake, hr-fake e Jaeger.

Toda falha de execução (serviço fora do ar, timeout, 5xx) vira `EvaluatorError`, com a causa e
como investigar. Um avaliador que não executa nunca conta como aprovado.
"""

from __future__ import annotations

import re
import time

import httpx

from . import settings


class EvaluatorError(Exception):
    """O avaliador não conseguiu executar (não é falha de comportamento da aplicação)."""


def _hint(url: str) -> str:
    if url.startswith(settings.EDGE_URL):
        return "a borda (edge) e o serviço app estão no ar? veja 'docker compose ps' e 'docker compose logs app'"
    if url.startswith(settings.PROVIDER_URL):
        return "o provider-fake está no ar? veja 'docker compose logs provider-fake'"
    if url.startswith(settings.HR_URL):
        return "o hr-fake está no ar? veja 'docker compose logs hr-fake'"
    if url.startswith(settings.JAEGER_URL):
        return "o Jaeger está no ar? veja 'docker compose logs jaeger' e 'docker compose logs otel-collector'"
    return "confira o serviço com 'docker compose ps'"


_client = httpx.Client(timeout=settings.HTTP_TIMEOUT)


def request(method: str, url: str, *, allow_5xx: bool = False, **kwargs) -> httpx.Response:
    try:
        response = _client.request(method, url, **kwargs)
    except httpx.TimeoutException as exc:
        raise EvaluatorError(f"timeout em {method} {url} ({settings.HTTP_TIMEOUT:.0f} s): {_hint(url)}") from exc
    except httpx.HTTPError as exc:
        raise EvaluatorError(f"{method} {url} falhou ({type(exc).__name__}: {exc}); {_hint(url)}") from exc
    if response.status_code >= 500 and not allow_5xx:
        body = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", response.text)).strip()[:120]
        raise EvaluatorError(f"{method} {url} respondeu {response.status_code} ({body}); {_hint(url)}")
    return response


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


# ---- borda ---------------------------------------------------------------------------------

def ask(token: str, question: str) -> httpx.Response:
    return request("POST", f"{settings.EDGE_URL}/ask", headers=auth(token), json={"question": question})


def publish(token: str, doc_id: str, title: str, content: str) -> httpx.Response:
    return request("POST", f"{settings.EDGE_URL}/admin/documents", headers=auth(token),
                   json={"doc_id": doc_id, "title": title, "content": content})


def delete(token: str, doc_id: str) -> httpx.Response:
    return request("DELETE", f"{settings.EDGE_URL}/admin/documents/{doc_id}", headers=auth(token))


def health() -> httpx.Response:
    return request("GET", f"{settings.EDGE_URL}/health")


# ---- simuladores -----------------------------------------------------------------------------

def reset(target: str) -> None:
    url = {"provider": settings.PROVIDER_URL, "hr": settings.HR_URL}[target]
    response = request("POST", f"{url}/admin/reset")
    if response.status_code != 200:
        raise EvaluatorError(f"reset do {target} respondeu {response.status_code}: {response.text[:200]}")


def provider_calls() -> list[dict]:
    response = request("GET", f"{settings.PROVIDER_URL}/admin/calls", params={"last": 5000})
    if response.status_code != 200:
        raise EvaluatorError(f"/admin/calls respondeu {response.status_code}")
    return response.json()


def hr_patch(tenant: str, employee: str, data: dict) -> None:
    response = request("PATCH", f"{settings.HR_URL}/admin/tenants/{tenant}/employees/{employee}", json=data)
    if response.status_code != 200:
        raise EvaluatorError(f"PATCH no hr-fake respondeu {response.status_code}: {response.text[:200]}")


# ---- Jaeger ----------------------------------------------------------------------------------

def jaeger_traces(start_us: int | None = None, limit: int = 500) -> list[dict]:
    params = {"service": settings.SERVICE_NAME, "limit": limit}
    if start_us is not None:
        params["start"] = start_us
        params["end"] = int(time.time() * 1_000_000) + 60_000_000
    response = request("GET", f"{settings.JAEGER_URL}/api/traces", params=params)
    if response.status_code == 400 or response.status_code == 404:
        # Serviço ainda sem nenhum trace: o Jaeger responde erro em vez de lista vazia.
        return []
    if response.status_code != 200:
        raise EvaluatorError(f"API do Jaeger respondeu {response.status_code}: {response.text[:200]}")
    return response.json().get("data") or []


def jaeger_raw(limit: int = 500) -> str:
    response = request("GET", f"{settings.JAEGER_URL}/api/traces",
                       params={"service": settings.SERVICE_NAME, "limit": limit})
    if response.status_code not in (200, 400, 404):
        raise EvaluatorError(f"API do Jaeger respondeu {response.status_code}: {response.text[:200]}")
    return response.text


def preflight() -> list[str]:
    """Confere se todos os serviços de que a suíte depende respondem. Devolve os problemas."""
    problems = []
    checks = [
        ("borda /health", lambda: health()),
        ("provider-fake /admin/usage", lambda: request("GET", f"{settings.PROVIDER_URL}/admin/usage")),
        ("hr-fake", lambda: request("GET", f"{settings.HR_URL}/tenants/estrela/employees/E001")),
        ("Jaeger /api/services", lambda: request("GET", f"{settings.JAEGER_URL}/api/services")),
    ]
    for name, check in checks:
        try:
            response = check()
            if response.status_code != 200:
                problems.append(f"{name} respondeu {response.status_code}")
        except EvaluatorError as exc:
            problems.append(f"{name}: {exc}")
    return problems
