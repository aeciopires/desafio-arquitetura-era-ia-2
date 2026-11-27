import os


def env(name: str, default: str) -> str:
    """Variável de ambiente; vazia conta como ausente (o .env.example traz nomes sem valores)."""
    value = os.environ.get(name, "")
    return value if value.strip() else default


APP_ENV = env("APP_ENV", "production")

PROVIDER_BASE_URL = env("PROVIDER_BASE_URL", "http://provider-fake:8090/openai/v1")
PROVIDER_API_KEY = env("FAKE_OPENAI_KEY", "")
CHAT_MODEL = env("CHAT_MODEL", "gpt-fake-large")
EMBEDDING_MODEL = env("EMBEDDING_MODEL", "text-embedding-fake")
EMBEDDING_DIMENSIONS = int(env("EMBEDDING_DIMENSIONS", "256"))
PROVIDER_NAME = "openai"  # formato da API; gen_ai.provider.name nas semantic conventions

# Preços do provider-fake (US$ por 1M tokens), para a métrica de custo estimado.
PRICE_INPUT_PER_M = float(env("PRICE_INPUT_PER_M", "2.50"))
PRICE_CACHED_INPUT_PER_M = float(env("PRICE_CACHED_INPUT_PER_M", "0.25"))
PRICE_OUTPUT_PER_M = float(env("PRICE_OUTPUT_PER_M", "10.00"))

HR_BASE_URL = env("HR_BASE_URL", "http://hr-fake:8091")
DATABASE_URL = env("DATABASE_URL", "postgresql://vereda:vereda@postgres:5432/vereda")
KNOWLEDGE_BASE_DIR = env("KNOWLEDGE_BASE_DIR", "/srv/knowledge_base")

SEMANTIC_CACHE_THRESHOLD = float(env("SEMANTIC_CACHE_THRESHOLD", "0.92"))
RETRIEVAL_TOP_K = int(env("RETRIEVAL_TOP_K", "4"))
CHUNK_MAX_CHARS = 1200

OTEL_SERVICE_NAME = env("OTEL_SERVICE_NAME", "vereda-assistant")
OTEL_EXPORTER_OTLP_ENDPOINT = env("OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4318")


def _capture_content() -> bool:
    """Política de captura de conteúdo na telemetria: UMA configuração, decidida pelo ambiente.

    production  -> nenhum conteúdo (pergunta, mensagens, resposta) vai para traces ou logs.
    development -> as mensagens enviadas ao modelo (system e user), a pergunta e a resposta vão.
    OTEL_CAPTURE_CONTENT=true|false sobrescreve o padrão do ambiente (ADR-0005).
    """
    override = env("OTEL_CAPTURE_CONTENT", "").lower()
    if override in ("true", "1", "yes", "sim"):
        return True
    if override in ("false", "0", "no", "nao", "não"):
        return False
    return APP_ENV == "development"


CAPTURE_CONTENT = _capture_content()

TENANT_NAMES = {
    "estrela": "Padaria Estrela",
    "boreal": "Metalúrgica Boreal",
}
