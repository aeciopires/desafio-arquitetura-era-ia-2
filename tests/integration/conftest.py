import pytest

from evals import services


@pytest.fixture(scope="session", autouse=True)
def ambiente():
    """Os testes de integração exigem o ambiente recém-subido (make test-integration faz isso)."""
    problems = services.preflight()
    if problems:
        pytest.fail("ambiente indisponível: " + " | ".join(problems) +
                    ". Como corrigir: make clean up (ou docker compose down -v && docker compose up -d --build --wait)")
    services.reset("provider")
    services.reset("hr")
