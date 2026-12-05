"""Ambiente do Behave: API real em processo (FastAPI TestClient) + banco SQLite temporário,
recriado antes de cada cenário para que os cenários sejam independentes."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # raiz do projeto (pacote app)
# Precisa ser definido antes de importar o app (o engine é criado na importação).
os.environ["DATABASE_URL"] = "sqlite:///" + (Path(tempfile.mkdtemp(prefix="agendafacil-bdd-")) / "bdd.db").as_posix()

from fastapi.testclient import TestClient  # noqa: E402

from app.database import init_db  # noqa: E402
from app.main import app  # noqa: E402


def before_all(context):
    context.client = TestClient(app)


def before_scenario(context, scenario):
    init_db(drop=True)
    context.response = None
    context.appointment_id = None
