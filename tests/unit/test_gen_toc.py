import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("gen_toc", ROOT / "scripts" / "gen_toc.py")
gen_toc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen_toc)

DOC = "# Título: um teste\n\nTexto.\n\n## Seção (A) `código`\n\n```bash\n# não é título\n```\n\n## Seção (A) `código`\n"


def test_insere_toc_com_marcadores_iguais_e_titulo_h1():
    out = gen_toc.render(DOC)
    assert out.count("<!-- TOC -->") == 2 and "<!-- /TOC -->" not in out
    assert "- [Título: um teste](#título-um-teste)" in out
    assert "  - [Seção (A) `código`](#seção-a-código)" in out
    assert "(#seção-a-código-1)" in out
    assert "não-é-título" not in out


def test_idempotente():
    once = gen_toc.render(DOC)
    assert gen_toc.render(once) == once


def test_reproduz_o_toc_do_task_md():
    text = (ROOT / "TASK.md").read_text(encoding="utf-8")
    assert gen_toc.render(text) == text
