"""O único componente que fala com o provider (HTTP direto, formato da API da OpenAI)."""

import httpx

from . import config


class ProviderError(RuntimeError):
    """Falha ao falar com o provider, com a causa provável e como investigar."""


_client = httpx.Client(
    base_url=config.PROVIDER_BASE_URL,
    headers={"Authorization": f"Bearer {config.PROVIDER_API_KEY}"},
    timeout=20.0,
)


def _post(path: str, payload: dict) -> dict:
    try:
        response = _client.post(path, json=payload)
    except httpx.HTTPError as exc:
        raise ProviderError(f"provider inacessível em {config.PROVIDER_BASE_URL}{path} ({type(exc).__name__}: {exc}). "
                            "Como corrigir: docker compose ps provider-fake; docker compose logs provider-fake") from exc
    if response.status_code == 401:
        raise ProviderError("o provider recusou a chave (401). Causa provável: FAKE_OPENAI_KEY vazia ou diferente "
                            "da do provider-fake. Como corrigir: confira FAKE_OPENAI_KEY no .env e no compose.yaml")
    if response.status_code >= 400:
        raise ProviderError(f"o provider respondeu {response.status_code} em {path}: {response.text[:200]}")
    return response.json()


def chat(messages: list[dict]) -> tuple[str, dict]:
    """Devolve o texto gerado e o objeto usage do provider."""
    body = _post("/chat/completions", {"model": config.CHAT_MODEL, "messages": messages})
    return body["choices"][0]["message"]["content"], body.get("usage", {})


def embed(texts: list[str]) -> list[list[float]]:
    body = _post("/embeddings", {"model": config.EMBEDDING_MODEL, "input": texts})
    data = sorted(body["data"], key=lambda item: item["index"])
    return [item["embedding"] for item in data]


def estimated_cost(usage: dict) -> float:
    """Custo estimado de uma chamada de chat, com a tabela de preços do provider-fake."""
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
    prompt = usage.get("prompt_tokens", 0)
    output = usage.get("completion_tokens", 0)
    return ((prompt - cached) * config.PRICE_INPUT_PER_M + cached * config.PRICE_CACHED_INPUT_PER_M
            + output * config.PRICE_OUTPUT_PER_M) / 1_000_000
