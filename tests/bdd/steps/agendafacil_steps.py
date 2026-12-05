"""Implementação dos passos BDD do AgendaFácil.

Os passos chamam a API HTTP real e, quando o cenário fala em "banco de dados",
conferem o que foi de fato gravado no SQLite usando uma sessão independente da API.
"""
from datetime import datetime, time, timedelta

import parse
from behave import given, register_type, then, when
from sqlalchemy import func, select

from app import config
from app.database import SessionLocal
from app.models import Appointment


@parse.with_pattern(r'[^"]*')
def parse_optional_text(text):
    return text


register_type(Texto=parse_optional_text)  # permite valores vazios: nome ""

DAYS = {"ontem": -1, "hoje": 0, "amanhã": 1}


def moment(dia: str, hora: str) -> str:
    """("amanhã", "10:00") -> "AAAA-MM-DDT10:00:00" no horário local do estabelecimento."""
    hour, minute = map(int, hora.split(":"))
    day = config.now().date() + timedelta(days=DAYS[dia])
    return datetime.combine(day, time(hour, minute)).isoformat()


def service_id_by_name(context, nome: str) -> int:
    services = context.client.get("/services").json()
    return next(s["id"] for s in services if s["name"] == nome)


def available_starts(context, nome: str, dia: str) -> list[str]:
    response = context.client.get("/appointments/availability", params={
        "service_id": service_id_by_name(context, nome), "date": moment(dia, "00:00")[:10],
    })
    assert response.status_code == 200, response.text
    return [slot["start_at"] for slot in response.json()["available_slots"]]


def request_appointment(context, nome, contato, service_id, dia, hora):
    context.response = context.client.post("/appointments", json={
        "client_name": nome, "client_contact": contato, "service_id": service_id, "start_at": moment(dia, hora),
    })
    if context.response.status_code == 201:
        context.appointment_id = context.response.json()["id"]
    return context.response


def count_in_db(status: str | None = None) -> int:
    with SessionLocal() as db:
        query = select(func.count()).select_from(Appointment)
        if status:
            query = query.where(Appointment.status == status)
        return db.scalar(query)


# ------------------------------------------------------------------------- Dado (contexto)
@given("que o catálogo possui os serviços iniciais cadastrados")
def step_catalogo_inicial(context):
    assert len(context.client.get("/services").json()) == 5


@given('que existe o serviço "{nome}" com duração de {minutos:d} minutos')
def step_servico_existe(context, nome, minutos):
    services = {s["name"]: s for s in context.client.get("/services").json()}
    assert nome in services, f"serviço {nome!r} não cadastrado"
    assert services[nome]["duration_minutes"] == minutos


@given('que o horário de {dia} às {hora} está disponível para o serviço "{nome}"')
def step_horario_disponivel(context, dia, hora, nome):
    assert moment(dia, hora) in available_starts(context, nome, dia)


@given('que existe um agendamento ativo de "{nome}" para {dia} às {hora}')
def step_agendamento_ativo(context, nome, dia, hora):
    response = request_appointment(context, "Cliente Existente", "existente@email.com",
                                   service_id_by_name(context, nome), dia, hora)
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "active"


@given("que esse agendamento já foi cancelado")
def step_ja_cancelado(context):
    response = context.client.patch(f"/appointments/{context.appointment_id}/cancel")
    assert response.status_code == 200, response.text


# ------------------------------------------------------------------------- Quando (ação)
@when("o cliente consulta os serviços disponíveis")
def step_consulta_servicos(context):
    context.response = context.client.get("/services")


@when('o cliente "{nome}" com contato "{contato}" agenda "{servico}" para {dia} às {hora}')
def step_agenda(context, nome, contato, servico, dia, hora):
    request_appointment(context, nome, contato, service_id_by_name(context, servico), dia, hora)


@when('o cliente envia um agendamento com nome "{nome:Texto}", contato "{contato:Texto}" e serviço {servico:d} para {dia} às {hora}')
def step_agenda_dados_brutos(context, nome, contato, servico, dia, hora):
    request_appointment(context, nome, contato, servico, dia, hora)


@when("o cliente consulta esse agendamento pelo identificador")
def step_consulta_agendamento(context):
    context.response = context.client.get(f"/appointments/{context.appointment_id}")


@when("o cliente solicita o cancelamento desse agendamento")
def step_cancela(context):
    context.response = context.client.patch(f"/appointments/{context.appointment_id}/cancel")


@when("o cliente solicita o cancelamento do agendamento {appointment_id:d}")
def step_cancela_id(context, appointment_id):
    context.response = context.client.patch(f"/appointments/{appointment_id}/cancel")


# ------------------------------------------------------------------------- Então (resultado)
@then("o sistema responde com o status {status:d}")
def step_status(context, status):
    assert context.response.status_code == status, f"{context.response.status_code}: {context.response.text}"


@then('o código de erro é "{code}"')
def step_codigo_erro(context, code):
    assert context.response.json()["code"] == code, context.response.text


@then("a mensagem informa que o horário está indisponível")
def step_mensagem_indisponivel(context):
    assert context.response.json() == {
        "code": "SLOT_UNAVAILABLE", "detail": "Horário indisponível: conflita com outro agendamento ativo.",
    }


@then("cada serviço apresenta nome, descrição, preço e duração")
def step_campos_servico(context):
    for service in context.response.json():
        assert {"name", "description", "price", "duration_minutes"} <= set(service)
        assert service["name"] and service["description"]
        assert service["price"] > 0 and service["duration_minutes"] > 0


@then('o serviço "{nome}" custa {preco:f} reais e dura {minutos:d} minutos')
def step_preco_duracao(context, nome, preco, minutos):
    service = next(s for s in context.response.json() if s["name"] == nome)
    assert (service["price"], service["duration_minutes"]) == (preco, minutos)


@then('o agendamento é confirmado com status "{status}" das {inicio} às {fim}')
def step_confirmado(context, status, inicio, fim):
    body = context.response.json()
    assert body["status"] == status
    assert body["start_at"] == moment("amanhã", inicio)
    assert body["end_at"] == moment("amanhã", fim)


@then('o agendamento está gravado no banco de dados como "{status}"')
def step_gravado(context, status):
    with SessionLocal() as db:
        appointment = db.get(Appointment, context.appointment_id)
    assert appointment is not None, "agendamento não foi persistido"
    assert appointment.status == status


@then('o agendamento passa a ter o status "{status}"')
def step_status_agendamento(context, status):
    assert context.response.json()["status"] == status
    assert context.response.json()["canceled_at"] is not None


@then('o horário de {dia} às {hora} deixa de aparecer como disponível para "{nome}"')
def step_horario_ocupado(context, dia, hora, nome):
    assert moment(dia, hora) not in available_starts(context, nome, dia)


@then('o horário de {dia} às {hora} volta a aparecer como disponível para "{nome}"')
def step_horario_liberado(context, dia, hora, nome):
    assert moment(dia, hora) in available_starts(context, nome, dia)


@then('outro cliente consegue agendar "{nome}" para {dia} às {hora}')
def step_outro_cliente_agenda(context, nome, dia, hora):
    response = request_appointment(context, "Outro Cliente", "outro@email.com", service_id_by_name(context, nome), dia, hora)
    assert response.status_code == 201, response.text


@then("existe apenas {total:d} agendamento ativo no banco de dados")
def step_total_ativos(context, total):
    assert count_in_db("active") == total


@then("nenhum agendamento é gravado no banco de dados")
def step_nenhum_gravado(context):
    assert count_in_db() == 0


@then("os dados retornados correspondem ao agendamento gravado")
def step_dados_correspondem(context):
    body = context.response.json()
    with SessionLocal() as db:
        appointment = db.get(Appointment, context.appointment_id)
    assert body["id"] == appointment.id
    assert body["client_name"] == appointment.client_name
    assert body["start_at"] == appointment.start_at.isoformat()
    assert body["status"] == appointment.status


@then('o agendamento aparece na lista de agendamentos com status "{status}"')
def step_aparece_na_lista(context, status):
    listed = context.client.get("/appointments", params={"status": status}).json()
    assert context.appointment_id in [a["id"] for a in listed]
