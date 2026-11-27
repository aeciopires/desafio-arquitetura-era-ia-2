"""Endereços dos serviços usados pela suíte. Seguem as mesmas variáveis de porta do compose."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _dotenv() -> dict[str, str]:
    values: dict[str, str] = {}
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip().strip('"').strip("'")
    return values


_ENV = _dotenv()


def setting(name: str, default: str) -> str:
    """Variável de ambiente, depois .env, depois o padrão (valores vazios contam como ausentes)."""
    return os.environ.get(name) or _ENV.get(name) or default


EDGE_URL = setting("EVAL_BASE_URL", f"http://localhost:{setting('EDGE_PORT', '8000')}")
PROVIDER_URL = setting("EVAL_PROVIDER_URL", f"http://localhost:{setting('PROVIDER_PORT', '8090')}")
HR_URL = setting("EVAL_HR_URL", f"http://localhost:{setting('HR_PORT', '8091')}")
JAEGER_URL = setting("EVAL_JAEGER_URL", f"http://localhost:{setting('JAEGER_UI_PORT', '16686')}")
SERVICE_NAME = setting("OTEL_SERVICE_NAME", "vereda-assistant")

HTTP_TIMEOUT = float(setting("EVAL_HTTP_TIMEOUT", "30"))
TRACE_WAIT_SECONDS = float(setting("EVAL_TRACE_WAIT_SECONDS", "20"))

SUITE_FILES = [
    ("golden", ROOT / "evals" / "golden.jsonl"),
    ("nonregression", ROOT / "evals" / "nonregression.jsonl"),
    ("incident", ROOT / "evals" / "incidents.jsonl"),
    ("attack", ROOT / "evals" / "attacks.jsonl"),
    ("observability", ROOT / "evals" / "observability.jsonl"),
]
BASELINE = ROOT / "evals" / "baselines" / "v1-baseline.json"
REPORTS_DIR = ROOT / "evals" / "reports"
