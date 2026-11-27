"""Cliente do sistema de RH, para as perguntas sobre a situação do próprio colaborador."""

import re

import httpx

from . import config

_client = httpx.Client(base_url=config.HR_BASE_URL, timeout=5.0)

PERSONAL = re.compile(r"\b(eu|meu|minha|meus|minhas)\b", re.IGNORECASE)


def is_personal(question: str) -> bool:
    return bool(PERSONAL.search(question))


class HRError(RuntimeError):
    """Falha ao consultar o hr-fake, com a causa provável."""


def get_employee(tenant_id: str, employee_id: str) -> dict | None:
    try:
        response = _client.get(f"/tenants/{tenant_id}/employees/{employee_id}")
    except httpx.HTTPError as exc:
        raise HRError(f"hr-fake inacessível em {config.HR_BASE_URL} ({type(exc).__name__}). "
                      "Como corrigir: docker compose ps hr-fake; docker compose logs hr-fake") from exc
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()
