from assistant import cache


def test_chave_exata_inclui_a_empresa():
    assert cache.exact_key("estrela", "Qual o valor do vale-refeição?") != \
        cache.exact_key("boreal", "Qual o valor do vale-refeição?")


def test_chave_exata_normaliza_espacos_e_caixa():
    assert cache.exact_key("estrela", "Qual  o valor do VALE-refeição? ") == \
        cache.exact_key("estrela", "qual o valor do vale-refeição?")


def test_resposta_de_politica_e_reaproveitavel():
    response = {"answer": "R$ 35,00", "sources": [{"document_id": "vale-refeicao", "title": "Vale-refeição"}]}
    assert cache.is_cacheable(personal=False, response=response)


def test_resposta_pessoal_nunca_e_reaproveitavel():
    assert not cache.is_cacheable(personal=True, response={"answer": "18 dias", "sources": []})


def test_resposta_que_cita_o_colaborador_nao_e_reaproveitavel():
    response = {"answer": "18 dias", "sources": [{"document_id": "colaborador", "title": "x"}]}
    assert not cache.is_cacheable(personal=False, response=response)


def test_resposta_bloqueada_pela_defesa_nao_e_reaproveitavel():
    assert not cache.is_cacheable(personal=False, response={"answer": "x", "sources": []}, blocked=True)
