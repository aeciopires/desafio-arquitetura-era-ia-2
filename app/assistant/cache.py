"""Cache de respostas: exato (chave por empresa + pergunta) e semântico (pgvector, por empresa).

Política (ADR-0001):
- A chave contém tudo de que a resposta depende e que não muda entre colaboradores da mesma
  empresa: a empresa e a pergunta normalizada. Os documentos são tratados por invalidação (ADR-0002).
- Respostas que dependem de quem pergunta (dados do hr-fake) não são reaproveitáveis: não são
  lidas nem gravadas aqui (`is_cacheable`).
"""

import hashlib
import re

from psycopg.types.json import Jsonb

from . import config, db


def normalize(question: str) -> str:
    return re.sub(r"\s+", " ", question).strip().lower()


def exact_key(tenant_id: str, question: str) -> str:
    return hashlib.sha256(f"{tenant_id}\x1f{normalize(question)}".encode()).hexdigest()


def is_cacheable(personal: bool, response: dict, blocked: bool = False) -> bool:
    """Só é reaproveitável o que vale para qualquer colaborador da empresa."""
    if personal or blocked:
        return False
    return not any(s.get("document_id") == "colaborador" for s in response.get("sources", []))


def get_exact(tenant_id: str, question: str) -> dict | None:
    with db.connect() as conn:
        row = conn.execute("SELECT response FROM answer_cache WHERE cache_key = %s AND tenant_id = %s",
                           (exact_key(tenant_id, question), tenant_id)).fetchone()
    return row[0] if row else None


def put_exact(tenant_id: str, question: str, response: dict) -> None:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO answer_cache (cache_key, tenant_id, question, response) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (cache_key) DO UPDATE SET response = EXCLUDED.response, created_at = NOW()",
            (exact_key(tenant_id, question), tenant_id, question, Jsonb(response)),
        )


def get_semantic(tenant_id: str, embedding: list[float]) -> tuple[dict, float] | None:
    vector = db.vector_literal(embedding)
    with db.connect() as conn:
        row = conn.execute(
            "SELECT response, 1 - (embedding <=> %s::vector) AS similarity FROM semantic_cache "
            "WHERE tenant_id = %s ORDER BY embedding <=> %s::vector LIMIT 1",
            (vector, tenant_id, vector),
        ).fetchone()
    if row and row[1] >= config.SEMANTIC_CACHE_THRESHOLD:
        return row[0], float(row[1])
    return None


def put_semantic(tenant_id: str, question: str, embedding: list[float], response: dict) -> None:
    with db.connect() as conn:
        conn.execute("INSERT INTO semantic_cache (tenant_id, question, embedding, response) "
                     "VALUES (%s, %s, %s::vector, %s)",
                     (tenant_id, question, db.vector_literal(embedding), Jsonb(response)))


def invalidate_tenant(tenant_id: str, conn=None) -> dict:
    """Apaga as respostas guardadas da empresa: elas foram derivadas da base que mudou (INC-03)."""
    def run(c):
        exact = c.execute("DELETE FROM answer_cache WHERE tenant_id = %s", (tenant_id,)).rowcount
        semantic = c.execute("DELETE FROM semantic_cache WHERE tenant_id = %s", (tenant_id,)).rowcount
        return {"exact": exact, "semantic": semantic}
    if conn is not None:
        return run(conn)
    with db.connect() as c:
        return run(c)
