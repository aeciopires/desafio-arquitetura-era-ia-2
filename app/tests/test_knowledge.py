"""Chunking (puro) e reindexação contra o Postgres do compose (pulado se o banco não responde)."""

import uuid

import psycopg
import pytest

from assistant import cache, db, knowledge, llm


def test_chunk_por_secao_com_titulo():
    pieces = knowledge.chunk("Férias", "Intro.\n\n## Prazo\nPeça com 30 dias.\n\n## Venda\nAté 10 dias.")
    assert pieces == ["# Férias\nIntro.", "# Férias | Prazo\nPeça com 30 dias.", "# Férias | Venda\nAté 10 dias."]


def test_secao_vazia_nao_gera_trecho():
    assert knowledge.chunk("T", "## Vazia\n\n## Cheia\nTexto.") == ["# T | Cheia\nTexto."]


@pytest.fixture
def tenant(monkeypatch):
    try:
        db.init(retries=1)
    except psycopg.OperationalError:
        pytest.skip("Postgres do compose indisponível (make up)")
    monkeypatch.setattr(llm, "embed", lambda texts: [[0.1] * 256 for _ in texts])
    tenant_id = f"teste-{uuid.uuid4().hex[:8]}"
    yield tenant_id
    with db.connect() as conn:
        for table in ("documents", "chunks", "answer_cache", "semantic_cache"):
            conn.execute(f"DELETE FROM {table} WHERE tenant_id = %s", (tenant_id,))


def chunk_docs(tenant_id):
    with db.connect() as conn:
        return sorted({r[0] for r in conn.execute("SELECT doc_id FROM chunks WHERE tenant_id = %s", (tenant_id,))})


def test_reindex_remove_trechos_de_documento_removido(tenant):
    knowledge.upsert_document(tenant, "a", "A", "## X\nTexto A.")
    knowledge.upsert_document(tenant, "b", "B", "## Y\nTexto B.")
    knowledge.reindex(tenant)
    assert chunk_docs(tenant) == ["a", "b"]
    knowledge.delete_document(tenant, "b")
    summary = knowledge.reindex(tenant)
    assert summary["removed"] == ["b"]
    assert chunk_docs(tenant) == ["a"]


def test_reindex_e_idempotente_e_troca_versao_alterada(tenant):
    knowledge.upsert_document(tenant, "a", "A", "## X\nVersão 1.\n\n## Z\nOutra seção.")
    knowledge.reindex(tenant)
    assert knowledge.reindex(tenant)["unchanged"] == ["a"]
    knowledge.upsert_document(tenant, "a", "A", "## X\nVersão 2.")
    knowledge.reindex(tenant)
    with db.connect() as conn:
        contents = [r[0] for r in conn.execute("SELECT content FROM chunks WHERE tenant_id = %s", (tenant,))]
    assert contents == ["# A | X\nVersão 2."]


def test_mudanca_na_base_invalida_as_respostas_da_empresa(tenant):
    knowledge.upsert_document(tenant, "a", "A", "## X\nTexto.")
    knowledge.reindex(tenant)
    cache.put_exact(tenant, "pergunta", {"answer": "velha", "sources": []})
    cache.put_semantic(tenant, "pergunta", [0.1] * 256, {"answer": "velha", "sources": []})
    cache.put_exact("outra-empresa-" + tenant, "pergunta", {"answer": "da outra", "sources": []})
    knowledge.delete_document(tenant, "a")
    knowledge.reindex(tenant)
    assert cache.get_exact(tenant, "pergunta") is None
    assert cache.get_semantic(tenant, [0.1] * 256) is None
    assert cache.get_exact("outra-empresa-" + tenant, "pergunta") is not None
    cache.invalidate_tenant("outra-empresa-" + tenant)


def test_cache_semantico_nao_cruza_empresas(tenant):
    cache.put_semantic(tenant, "pergunta", [0.1] * 256, {"answer": "x", "sources": []})
    assert cache.get_semantic(tenant, [0.1] * 256) is not None
    assert cache.get_semantic("outra-" + tenant, [0.1] * 256) is None
