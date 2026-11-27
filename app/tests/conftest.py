import os
import sys
from pathlib import Path

# Os testes importam a aplicação como pacote `assistant` (app/assistant).
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# Banco do compose pela porta do host (para os testes que usam Postgres de verdade).
os.environ.setdefault("DATABASE_URL",
                      f"postgresql://vereda:vereda@localhost:{os.environ.get('POSTGRES_PORT') or '5432'}/vereda")
