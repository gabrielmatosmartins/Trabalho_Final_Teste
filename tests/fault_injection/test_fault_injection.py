"""Desafio 2 — Fault Injection (injeção de falhas).

Cada cenário segue o mesmo roteiro:
  1. prepara dados válidos;
  2. injeta a falha em um ponto específico do processamento (e confere que ela de fato ocorreu);
  3. executa a operação pela API HTTP;
  4. verifica a resposta (código HTTP, corpo padronizado, nenhum detalhe interno exposto);
  5. verifica a consistência do banco (nada gravado pela metade, regras preservadas);
  6. remove a falha e verifica que o sistema se recupera (mesma operação volta a funcionar).

Pontos de injeção usados:
  - fronteira aplicação <-> banco: listener `before_cursor_execute` do SQLAlchemy lança o mesmo
    erro que o driver sqlite3 lançaria (disco cheio, banco travado, erro de E/S);
  - camada de repositório: `monkeypatch` substitui uma função de consulta por uma que falha.
"""
import sqlite3
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.exc import OperationalError

from app import repository
from app.database import engine
from app.main import app

CORTE, MASSAGEM = 1, 4
CLIENT_NAME = "Cliente Fault Injection"
CLIENT_CONTACT = "fi@email.com"

# Nada disso pode aparecer para o cliente da API.
INTERNAL_DETAILS = ("Traceback", "sqlite3", "SQLAlchemy", "OperationalError", "INSERT", "UPDATE",
                    "SELECT", "disk I/O", "database is locked", "disk is full", "unable to open", ".py")


@contextmanager
def fail_sql(statement_prefix: str, driver_error: str):
    """Faz o banco falhar em todo comando SQL que começa com `statement_prefix`.

    O erro é lançado imediatamente antes de o driver executar o comando, com a mesma
    exceção (sqlite3.OperationalError) e mensagem que o SQLite real produziria.
    Retorna a lista de comandos interceptados, para provar que a falha ocorreu.
    """
    intercepted: list[str] = []

    def inject(_conn, _cursor, statement, _params, _context, _executemany):
        if statement.lstrip().upper().startswith(statement_prefix.upper()):
            intercepted.append(statement)
            raise sqlite3.OperationalError(driver_error)

    event.listen(engine, "before_cursor_execute", inject)
    try:
        yield intercepted
    finally:
        event.remove(engine, "before_cursor_execute", inject)


def observed(label: str, value) -> None:
    """Registra o comportamento observado (aparece na evidência com `pytest -s`)."""
    print(f"\n    [observado] {label}: {value}")


def assert_safe_error(response, status: int, code: str):
    observed("resposta HTTP", f"{response.status_code} {response.text}")
    assert response.status_code == status, response.text
    assert response.json()["code"] == code
    assert set(response.json()) == {"code", "detail"}
    for detail in INTERNAL_DETAILS:
        assert detail not in response.text, f"resposta expõe detalhe interno: {detail!r}"


def appointment_payload(start_at: str, service_id: int = MASSAGEM) -> dict:
    return {"client_name": CLIENT_NAME, "client_contact": CLIENT_CONTACT, "service_id": service_id, "start_at": start_at}


def available_starts(client, service_id: int, start_at: str) -> list[str]:
    response = client.get("/appointments/availability", params={"service_id": service_id, "date": start_at[:10]})
    assert response.status_code == 200, response.text
    return [s["start_at"] for s in response.json()["available_slots"]]


# --------------------------------------------------------------------------------------------
# FI-01 | RF02 Realizar agendamento | falha de ESCRITA ao gravar o agendamento
# --------------------------------------------------------------------------------------------
@pytest.mark.parametrize("driver_error", ["disk I/O error", "database or disk is full", "database is locked"])
def test_fi01_falha_ao_gravar_agendamento_nao_confirma_nada(client, at, db_rows, caplog, driver_error):
    start = at(1, 10)
    assert db_rows() == []

    with fail_sql("INSERT INTO appointments", driver_error) as intercepted:
        response = client.post("/appointments", json=appointment_payload(start))

    assert len(intercepted) == 1                                   # a falha realmente aconteceu
    assert_safe_error(response, 503, "DATABASE_UNAVAILABLE")       # resposta controlada
    assert response.headers["Retry-After"] == "5"
    observed("agendamentos no banco após a falha", db_rows())
    assert db_rows() == []                                         # RN07: nada confirmado pela metade
    assert start in available_starts(client, MASSAGEM, start)      # horário continua livre
    assert driver_error in caplog.text                             # causa registrada no log do servidor
    assert CLIENT_NAME not in caplog.text and CLIENT_CONTACT not in caplog.text  # sem dados pessoais no log

    retry = client.post("/appointments", json=appointment_payload(start))  # recuperação
    observed("nova tentativa sem a falha", retry.status_code)
    assert retry.status_code == 201
    assert [(row[1], row[5]) for row in db_rows()] == [(CLIENT_NAME, "active")]


# --------------------------------------------------------------------------------------------
# FI-02 | RF03/RF05 Consultas | falha de LEITURA no acesso aos dados
# --------------------------------------------------------------------------------------------
@pytest.mark.parametrize("repository_function, method, url", [
    ("find_active_overlapping", "GET", "/appointments/availability?service_id=4&date={day}"),  # RF05
    ("list_appointments", "GET", "/appointments"),                                              # RF03
    ("get_appointment", "GET", "/appointments/{id}"),                                           # RF03
], ids=["RF05-disponibilidade", "RF03-listar", "RF03-detalhar"])
def test_fi02_falha_na_consulta_retorna_503_sem_expor_detalhes(client, at, db_rows, monkeypatch,
                                                               repository_function, method, url):
    start = at(1, 14)
    created = client.post("/appointments", json=appointment_payload(start)).json()
    snapshot = db_rows()
    calls = []

    def broken_query(*_args, **_kwargs):
        calls.append(repository_function)
        raise OperationalError("SELECT ... FROM appointments", {}, sqlite3.OperationalError("unable to open database file"))

    monkeypatch.setattr(repository, repository_function, broken_query)
    response = client.request(method, url.format(day=start[:10], id=created["id"]))

    assert calls == [repository_function]                          # a falha realmente aconteceu
    assert_safe_error(response, 503, "DATABASE_UNAVAILABLE")
    observed("banco inalterado", db_rows() == snapshot)
    assert db_rows() == snapshot                                   # consulta com falha não altera dados

    monkeypatch.undo()                                             # recuperação
    assert client.request(method, url.format(day=start[:10], id=created["id"])).status_code == 200
    assert start not in available_starts(client, MASSAGEM, start)  # RN04 preservada após a falha


# --------------------------------------------------------------------------------------------
# FI-03 | RF02 + RN07 | erro INESPERADO durante a verificação de conflito
# --------------------------------------------------------------------------------------------
def test_fi03_erro_inesperado_na_verificacao_de_conflito_nao_agenda_sem_validar(at, db_rows, monkeypatch, caplog):
    # raise_server_exceptions=False: observa a resposta HTTP que o cliente real receberia.
    client = TestClient(app, raise_server_exceptions=False)
    start = at(1, 9)
    calls = []

    def buggy_conflict_check(*_args, **_kwargs):
        calls.append(1)
        raise RuntimeError("bug simulado no cálculo de sobreposição")

    monkeypatch.setattr(repository, "find_active_overlapping", buggy_conflict_check)
    response = client.post("/appointments", json=appointment_payload(start))

    assert calls == [1]
    assert_safe_error(response, 500, "INTERNAL_ERROR")
    assert "bug simulado" not in response.text
    observed("agendamentos no banco após a falha", db_rows())
    assert db_rows() == []                                         # fail-closed: sem validação, sem agendamento
    assert "bug simulado" in caplog.text                           # erro registrado para diagnóstico

    monkeypatch.undo()
    assert client.post("/appointments", json=appointment_payload(start)).status_code == 201


# --------------------------------------------------------------------------------------------
# FI-04 | RF04 Cancelar agendamento | falha ao ATUALIZAR o status
# --------------------------------------------------------------------------------------------
def test_fi04_falha_ao_cancelar_mantem_agendamento_ativo_e_horario_bloqueado(client, at, db_rows):
    start = at(1, 15)
    appointment_id = client.post("/appointments", json=appointment_payload(start)).json()["id"]
    snapshot = db_rows()

    with fail_sql("UPDATE appointments", "database is locked") as intercepted:
        response = client.patch(f"/appointments/{appointment_id}/cancel")

    assert len(intercepted) == 1
    assert_safe_error(response, 503, "DATABASE_UNAVAILABLE")
    observed("agendamento no banco após a falha", db_rows())
    assert db_rows() == snapshot                                   # rollback: continua "active", sem canceled_at
    assert client.get(f"/appointments/{appointment_id}").json()["status"] == "active"
    # Estado coerente: se o status é "active", o horário precisa continuar bloqueado (RN04/RN06).
    assert start not in available_starts(client, MASSAGEM, start)
    assert client.post("/appointments", json=appointment_payload(start)).status_code == 409

    retry = client.patch(f"/appointments/{appointment_id}/cancel")  # recuperação
    observed("nova tentativa sem a falha", f"{retry.status_code} status={retry.json()['status']}")
    assert retry.status_code == 200 and retry.json()["status"] == "canceled"
    assert start in available_starts(client, MASSAGEM, start)       # RN06: horário liberado
