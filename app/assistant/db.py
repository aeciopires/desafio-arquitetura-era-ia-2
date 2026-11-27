import logging
import re
import time

import psycopg

from . import config

log = logging.getLogger("assistant.db")

SCHEMA = f"""
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS documents (
    tenant_id    TEXT NOT NULL,
    doc_id       TEXT NOT NULL,
    title        TEXT NOT NULL,
    content      TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (tenant_id, doc_id)
);

CREATE TABLE IF NOT EXISTS chunks (
    id        BIGSERIAL PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    doc_id    TEXT NOT NULL,
    doc_hash  TEXT NOT NULL,
    ordinal   INT NOT NULL,
    title     TEXT NOT NULL,
    content   TEXT NOT NULL,
    embedding VECTOR({config.EMBEDDING_DIMENSIONS}) NOT NULL
);

-- Caches de resposta: a empresa faz parte da chave (INC-01) e permite invalidar
-- tudo o que foi derivado da base de uma empresa quando ela muda (INC-03).
CREATE TABLE IF NOT EXISTS answer_cache (
    cache_key  TEXT PRIMARY KEY,
    tenant_id  TEXT NOT NULL,
    question   TEXT NOT NULL,
    response   JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS answer_cache_tenant ON answer_cache (tenant_id);

CREATE TABLE IF NOT EXISTS semantic_cache (
    id         BIGSERIAL PRIMARY KEY,
    tenant_id  TEXT NOT NULL,
    question   TEXT NOT NULL,
    embedding  VECTOR({config.EMBEDDING_DIMENSIONS}) NOT NULL,
    response   JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS semantic_cache_tenant ON semantic_cache (tenant_id);
"""


def connect() -> psycopg.Connection:
    return psycopg.connect(config.DATABASE_URL, autocommit=True)


def safe_url(url: str) -> str:
    """URL do banco sem a senha, para mensagens de erro."""
    return re.sub(r"//([^:/@]+):[^@]*@", r"//\1:***@", url)


def init(retries: int = 30) -> None:
    for attempt in range(retries):
        try:
            with connect() as conn:
                conn.execute(SCHEMA)
            return
        except psycopg.OperationalError as exc:
            if attempt == retries - 1:
                log.error("ERRO [db]: Postgres inacessível em %s depois de %d tentativas: %s. "
                          "Causa provável: serviço postgres parado ou DATABASE_URL errada. "
                          "Como corrigir: docker compose ps postgres; docker compose logs postgres",
                          safe_url(config.DATABASE_URL), retries, str(exc).strip())
                raise
            time.sleep(1)
        except psycopg.Error as exc:
            log.error("ERRO [db]: falha ao criar o schema: %s. Causa provável: volume com schema antigo "
                      "(CREATE TABLE IF NOT EXISTS não altera tabelas existentes). "
                      "Como corrigir: docker compose down -v e suba de novo", exc)
            raise


def vector_literal(values: list[float]) -> str:
    return "[" + ",".join(f"{v:.6f}" for v in values) + "]"
