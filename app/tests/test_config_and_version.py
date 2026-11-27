import importlib
import tomllib
from pathlib import Path

from assistant import config, version

ROOT = Path(__file__).resolve().parents[2]


def test_versao_vem_do_arquivo_version():
    expected = (ROOT / "VERSION").read_text().strip()
    assert expected == "1.0.0"
    assert version.read_version() == expected
    assert tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"] == expected


def reload_with(monkeypatch, **env):
    for key in ("APP_ENV", "OTEL_CAPTURE_CONTENT"):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return importlib.reload(config)


def test_production_nao_captura_conteudo(monkeypatch):
    assert reload_with(monkeypatch, APP_ENV="production").CAPTURE_CONTENT is False


def test_padrao_e_production(monkeypatch):
    cfg = reload_with(monkeypatch, APP_ENV="")
    assert cfg.APP_ENV == "production" and cfg.CAPTURE_CONTENT is False


def test_development_captura_conteudo(monkeypatch):
    assert reload_with(monkeypatch, APP_ENV="development").CAPTURE_CONTENT is True


def test_override_explicito(monkeypatch):
    assert reload_with(monkeypatch, APP_ENV="development", OTEL_CAPTURE_CONTENT="false").CAPTURE_CONTENT is False
    reload_with(monkeypatch)
