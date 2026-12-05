"""Testes de integração: requisições HTTP reais contra a API, com banco SQLite real."""
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

# IDs dos serviços iniciais (app/database.py -> SEED_SERVICES)
CORTE, BARBA, MANICURE, MASSAGEM, COLORACAO = 1, 2, 3, 4, 5  # 30, 30, 45, 60 e 90 minutos


def available_starts(client, service_id: int, start_at: str) -> list[str]:
    response = client.get("/appointments/availability", params={"service_id": service_id, "date": start_at[:10]})
    assert response.status_code == 200, response.text
    return [slot["start_at"] for slot in response.json()["available_slots"]]


# ---------------------------------------------------------------- RF01 – serviços
def test_rf01_lista_servicos_com_nome_descricao_preco_e_duracao(client):
    response = client.get("/services")
    assert response.status_code == 200
    services = response.json()
    assert len(services) == 5
    assert set(services[0]) == {"id", "name", "description", "price", "duration_minutes"}
    assert services[MASSAGEM - 1] == {
        "id": MASSAGEM, "name": "Massagem relaxante", "description": "Sessão de massagem corporal relaxante.",
        "price": 120.0, "duration_minutes": 60,
    }


def test_cadastro_de_servico_e_nome_duplicado(client):
    data = {"name": "Hidratação", "description": "Hidratação capilar.", "price": 80.5, "duration_minutes": 40}
    created = client.post("/services", json=data)
    assert created.status_code == 201
    assert created.json() | {"id": None} == data | {"id": None}
    assert client.post("/services", json=data).json()["code"] == "SERVICE_ALREADY_EXISTS"
    assert len(client.get("/services").json()) == 6


@pytest.mark.parametrize("field, value", [("price", -1), ("duration_minutes", 0), ("name", "  ")])
def test_cadastro_de_servico_rejeita_dados_invalidos(client, field, value):
    data = {"name": "Novo", "price": 10, "duration_minutes": 30} | {field: value}
    response = client.post("/services", json=data)
    assert response.status_code == 422
    assert response.json()["errors"][0]["field"] == field


# ---------------------------------------------------------------- RF02 – agendar
def test_rf02_agendamento_valido_e_confirmado_e_persistido(client, book, at, db_rows):
    response = book(MASSAGEM, at(1, 10), name="Ana Souza", contact="ana@email.com")
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "active"
    assert body["start_at"] == at(1, 10)
    assert body["end_at"] == at(1, 11)  # início + 60 minutos do serviço
    assert body["canceled_at"] is None
    # Persistência: lido do banco por outra sessão
    [(row_id, name, service_id, *_rest, status, _canceled)] = db_rows()
    assert (row_id, name, service_id, status) == (body["id"], "Ana Souza", MASSAGEM, "active")


def test_rf02_horario_com_offset_e_convertido_para_horario_local(book, at):
    utc = at(1, 13) + "Z"  # 13:00 UTC = 10:00 em Brasília (UTC-3)
    response = book(CORTE, utc)
    assert response.status_code == 201
    assert response.json()["start_at"] == at(1, 10)


@pytest.mark.parametrize("payload_change, field", [
    ({"client_name": ""}, "client_name"),
    ({"client_name": "   "}, "client_name"),
    ({"client_contact": ""}, "client_contact"),
    ({"client_contact": None}, "client_contact"),
])
def test_rn01_nome_e_contato_sao_obrigatorios(client, at, count, payload_change, field):
    payload = {"client_name": "Ana", "client_contact": "ana@email.com", "service_id": CORTE, "start_at": at(1, 10)}
    response = client.post("/appointments", json=payload | payload_change)
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert [e["field"] for e in response.json()["errors"]] == [field]
    assert count() == 0


def test_rn01_campos_ausentes_sao_todos_informados(client, count):
    response = client.post("/appointments", json={})
    assert response.status_code == 422
    assert {e["field"] for e in response.json()["errors"]} == {"client_name", "client_contact", "service_id", "start_at"}
    assert count() == 0


def test_rn02_servico_inexistente_nao_pode_ser_agendado(book, at, count):
    response = book(999, at(1, 10))
    assert response.status_code == 422
    assert response.json()["code"] == "SERVICE_NOT_FOUND"
    assert count() == 0


@pytest.mark.parametrize("days, hour", [(-1, 10), (-30, 9)])
def test_rn03_data_passada_e_rejeitada(book, at, count, days, hour):
    response = book(CORTE, at(days, hour))
    assert response.status_code == 422
    assert response.json()["code"] == "PAST_DATE"
    assert count() == 0


@pytest.mark.parametrize("service_id, start", [
    (CORTE, (1, 7, 30)),      # antes de abrir
    (MASSAGEM, (1, 17, 30)),  # 17:30 + 60 min termina 18:30
    (CORTE, (1, 18, 0)),      # começa no fechamento
])
def test_rn08_atendimento_deve_caber_no_expediente(book, at, count, service_id, start):
    response = book(service_id, at(*start))
    assert response.status_code == 422
    assert response.json()["code"] == "OUTSIDE_BUSINESS_HOURS"
    assert count() == 0


# ---------------------------------------------------------------- RN04 – conflitos
@pytest.mark.parametrize("service_id, start, expected_status", [
    (CORTE, (1, 14, 0), 409),       # mesmo início
    (CORTE, (1, 14, 30), 409),      # exemplo do enunciado: começa no meio do atendimento das 14h
    (MANICURE, (1, 13, 30), 409),   # 13:30–14:15 invade o início
    (COLORACAO, (1, 13, 0), 409),   # 13:00–14:30: serviço longo invade o início
    (COLORACAO, (1, 12, 30), 201),  # 12:30–14:00: termina exatamente quando o outro começa
    (CORTE, (1, 15, 0), 201),       # 15:00–15:30: começa exatamente quando o outro termina
], ids=["mesmo-inicio", "comeca-no-meio", "termina-no-meio", "servico-longo-invade", "encosta-antes", "encosta-depois"])
def test_rn04_conflito_considera_a_duracao_dos_servicos(book, at, count, service_id, start, expected_status):
    assert book(MASSAGEM, at(1, 14)).status_code == 201  # ocupado: 14:00–15:00
    response = book(service_id, at(*start))
    assert response.status_code == expected_status, response.text
    if expected_status == 409:
        assert response.json() == {"code": "SLOT_UNAVAILABLE", "detail": "Horário indisponível: conflita com outro agendamento ativo."}
        assert count("active") == 1
    else:
        assert count("active") == 2


def test_rn04_servico_longo_bloqueia_horarios_seguintes(book, at):
    assert book(COLORACAO, at(1, 9)).status_code == 201  # 09:00–10:30
    assert book(CORTE, at(1, 10)).status_code == 409       # dentro dos 90 minutos
    assert book(CORTE, at(1, 10, 30)).status_code == 201   # logo após o término


def test_rn04_requisicoes_simultaneas_para_o_mesmo_horario_confirmam_apenas_uma(client, at, count):
    barrier = threading.Barrier(10)

    def attempt(i: int) -> int:
        barrier.wait()  # dispara as 10 requisições ao mesmo tempo
        return client.post("/appointments", json={
            "client_name": f"Cliente {i}", "client_contact": f"c{i}@email.com",
            "service_id": MASSAGEM, "start_at": at(1, 16),
        }).status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        statuses = list(pool.map(attempt, range(10)))
    assert sorted(statuses) == [201] + [409] * 9
    assert count("active") == 1


# ---------------------------------------------------------------- RF03 – consultar
def test_rf03_consulta_lista_filtros_e_agendamento_especifico(client, book, at):
    first = book(CORTE, at(1, 9)).json()
    second = book(BARBA, at(2, 9)).json()
    client.patch(f"/appointments/{second['id']}/cancel")

    assert [a["id"] for a in client.get("/appointments").json()] == [first["id"], second["id"]]
    assert [a["id"] for a in client.get("/appointments", params={"status": "active"}).json()] == [first["id"]]
    assert [a["id"] for a in client.get("/appointments", params={"date": at(2, 0)[:10]}).json()] == [second["id"]]

    response = client.get(f"/appointments/{first['id']}")
    assert response.status_code == 200
    assert response.json() == first


def test_rf03_agendamento_inexistente_retorna_404(client):
    response = client.get("/appointments/9999")
    assert response.status_code == 404
    assert response.json()["code"] == "APPOINTMENT_NOT_FOUND"


def test_rf03_filtro_de_status_invalido_e_rejeitado(client):
    assert client.get("/appointments", params={"status": "pendente"}).status_code == 422


# ---------------------------------------------------------------- RF04 – cancelar
def test_rf04_cancelamento_atualiza_status_e_persiste(client, book, at, db_rows):
    appointment_id = book(MASSAGEM, at(1, 10)).json()["id"]
    response = client.patch(f"/appointments/{appointment_id}/cancel")
    assert response.status_code == 200
    assert response.json()["status"] == "canceled"
    assert response.json()["canceled_at"] is not None
    [(*_, status, canceled_at)] = db_rows()
    assert status == "canceled" and canceled_at is not None


def test_rn05_nao_cancela_agendamento_ja_cancelado(client, book, at, db_rows):
    appointment_id = book(MASSAGEM, at(1, 10)).json()["id"]
    client.patch(f"/appointments/{appointment_id}/cancel")
    before = db_rows()
    response = client.patch(f"/appointments/{appointment_id}/cancel")
    assert response.status_code == 409
    assert response.json()["code"] == "ALREADY_CANCELED"
    assert db_rows() == before  # canceled_at original preservado


def test_rn05_nao_cancela_agendamento_inexistente(client):
    response = client.patch("/appointments/9999/cancel")
    assert response.status_code == 404
    assert response.json()["code"] == "APPOINTMENT_NOT_FOUND"


def test_rn06_cancelamento_libera_o_horario(client, book, at):
    appointment_id = book(MASSAGEM, at(1, 10)).json()["id"]
    assert at(1, 10) not in available_starts(client, MASSAGEM, at(1, 10))
    assert book(MASSAGEM, at(1, 10)).status_code == 409

    client.patch(f"/appointments/{appointment_id}/cancel")

    assert at(1, 10) in available_starts(client, MASSAGEM, at(1, 10))
    assert book(MASSAGEM, at(1, 10), name="Outro Cliente").status_code == 201


# ---------------------------------------------------------------- RF05 – disponibilidade
def test_rf05_disponibilidade_considera_duracao_e_agendamentos_ativos(client, book, at):
    book(MASSAGEM, at(1, 14))  # ocupa 14:00–15:00
    response = client.get("/appointments/availability", params={"service_id": COLORACAO, "date": at(1, 0)[:10]})
    assert response.status_code == 200
    body = response.json()
    assert body["duration_minutes"] == 90
    starts = [s["start_at"] for s in body["available_slots"]]
    assert at(1, 12, 30) in starts       # 12:30–14:00 encosta
    assert at(1, 13) not in starts       # 13:00–14:30 conflita
    assert at(1, 14, 30) not in starts   # 14:30–16:00 conflita
    assert at(1, 15) in starts           # 15:00–16:30 livre
    assert starts[-1] == at(1, 16, 30)   # último que termina até 18:00


def test_rf05_dia_passado_nao_tem_horarios_disponiveis(client, at):
    response = client.get("/appointments/availability", params={"service_id": CORTE, "date": at(-1, 0)[:10]})
    assert response.status_code == 200
    assert response.json()["available_slots"] == []


@pytest.mark.parametrize("params, code", [
    ({"service_id": 999, "date": "2030-01-15"}, "SERVICE_NOT_FOUND"),
    ({"service_id": 1}, "VALIDATION_ERROR"),
    ({"service_id": 1, "date": "15/01/2030"}, "VALIDATION_ERROR"),
])
def test_rf05_parametros_invalidos(client, params, code):
    response = client.get("/appointments/availability", params=params)
    assert response.status_code == 422
    assert response.json()["code"] == code
