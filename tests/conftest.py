"""Fixtures compartilhadas pelos testes pytest (unitários, integração e fault injection).

Os testes usam um banco SQLite próprio, em arquivo temporário, recriado antes de cada
teste: nunca tocam no banco de desenvolvimento e um teste não interfere no outro.
"""
import os
import tempfile
from datetime import datetime, time, timedelta
from pathlib import Path

# Precisa ser definido antes de importar o app (o engine é criado na importação).
os.environ["DATABASE_URL"] = "sqlite:///" + (Path(tempfile.mkdtemp(prefix="agendafacil-tests-")) / "test.db").as_posix()

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import func, select  # noqa: E402

from app import config  # noqa: E402
from app.database import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Appointment  # noqa: E402

# IDs dos serviços iniciais (app/database.py -> SEED_SERVICES)
CORTE, BARBA, MANICURE, MASSAGEM, COLORACAO = 1, 2, 3, 4, 5


@pytest.fixture(autouse=True)
def fresh_db():
    init_db(drop=True)


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def at():
    """at(dias_a_partir_de_hoje, hora, minuto) -> "AAAA-MM-DDTHH:MM:00" no horário local."""
    def _at(days: int, hour: int, minute: int = 0) -> str:
        day = config.now().date() + timedelta(days=days)
        return datetime.combine(day, time(hour, minute)).isoformat()
    return _at


@pytest.fixture
def book(client):
    """Envia POST /appointments com dados válidos de cliente."""
    def _book(service_id: int, start_at: str, name: str = "Cliente Teste", contact: str = "cliente@teste.com"):
        return client.post("/appointments", json={
            "client_name": name, "client_contact": contact, "service_id": service_id, "start_at": start_at,
        })
    return _book


@pytest.fixture
def db_rows():
    """Lê o estado real gravado no banco (sessão nova, independente da API)."""
    def _rows() -> list[tuple]:
        with SessionLocal() as db:
            return [
                (a.id, a.client_name, a.service_id, a.start_at, a.end_at, a.status, a.canceled_at)
                for a in db.scalars(select(Appointment).order_by(Appointment.id))
            ]
    return _rows


def count_appointments(status: str | None = None) -> int:
    with SessionLocal() as db:
        query = select(func.count()).select_from(Appointment)
        if status:
            query = query.where(Appointment.status == status)
        return db.scalar(query)


@pytest.fixture
def count():
    return count_appointments
