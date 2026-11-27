"""Versão do projeto. Fonte única: o arquivo VERSION da raiz do repositório.

Na imagem, o VERSION é copiado para /srv/VERSION (contexto de build `root` no compose).
Fora do container (testes), é lido da raiz do repositório. Sem arquivo, usa APP_VERSION.
"""

import os
from pathlib import Path

_CANDIDATES = [Path("/srv/VERSION"), Path(__file__).resolve().parents[2] / "VERSION"]


def read_version() -> str:
    for path in _CANDIDATES:
        try:
            value = path.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if value:
            return value
    return os.environ.get("APP_VERSION", "").strip() or "0.0.0+desconhecida"


VERSION = read_version()
