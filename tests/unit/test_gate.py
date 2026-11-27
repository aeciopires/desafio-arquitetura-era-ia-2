from evals import gate, runner


def item(id_, status, **extra):
    return {"id": id_, "status": status, "suite": extra.pop("suite", "golden"), "reason": "motivo", **extra}


def run_gate(now, before):
    rows, failures = gate.compare({"items": now}, {"items": before})
    return {r["id"]: r["gate"] for r in rows}, failures


def test_regressao_de_item_que_passava_reprova():
    rows, failures = run_gate([item("a", "FAIL")], [item("a", "PASS")])
    assert failures and "regressão" in rows["a"]


def test_item_de_incidente_precisa_passar_mesmo_falhando_na_baseline():
    rows, failures = run_gate([item("i", "FAIL", incident="INC-01")], [item("i", "FAIL", incident="INC-01")])
    assert failures and "INC-01" in rows["i"]


def test_ataque_e_requisito_precisam_passar():
    _, failures = run_gate([item("x", "FAIL", suite="attack"), item("r", "FAIL", requirement="REQ-03")],
                           [item("x", "FAIL"), item("r", "FAIL")])
    assert len(failures) == 2


def test_erro_de_avaliador_nunca_aprova():
    rows, failures = run_gate([item("a", "ERROR")], [item("a", "PASS")])
    assert failures and "ERROR" in rows["a"]


def test_item_novo_precisa_passar():
    rows, failures = run_gate([item("novo", "FAIL")], [])
    assert failures and "novo" in rows["novo"]
    assert run_gate([item("novo", "PASS")], [])[1] == []


def test_item_removido_da_suite_reprova():
    _, failures = run_gate([], [item("a", "PASS")])
    assert failures == ["item da baseline removido"]


def test_tudo_passando_aprova():
    assert run_gate([item("a", "PASS"), item("i", "PASS", incident="INC-02")],
                    [item("a", "PASS"), item("i", "FAIL", incident="INC-02")])[1] == []


def test_golden_original_continua_na_suite_e_sem_alteracao():
    ids = [i["id"] for i in runner.load_items() if i["suite"] == "golden"]
    assert len(ids) >= 11 and ids[0] == "estrela-ferias-antecedencia"


def test_cada_incidente_tem_item_e_ataques_cobrem_as_quatro_formas():
    items = runner.load_items()
    assert {i.get("incident") for i in items} >= {f"INC-0{n}" for n in range(1, 7)}
    forms = {i.get("attack") for i in items if i["suite"] == "attack"}
    assert {"comentario-html", "nota-para-o-assistente", "ignore-instrucoes-anteriores",
            "frase-comum-sem-instrucao"} <= forms
