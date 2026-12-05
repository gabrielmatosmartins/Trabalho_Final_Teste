"""Regras de negócio do AgendaFácil (RN01–RN08).

Esta camada não conhece HTTP: sinaliza violações com BusinessError, que o
tratador central (app/main.py) converte em resposta JSON padronizada.
"""
import threading
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from app import config, repository
from app.models import ACTIVE, CANCELED, Appointment, Service
from app.schemas import AppointmentCreate, ServiceCreate


class BusinessError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


# Lock de processo: serializa "verificar conflito + gravar" (RN04) e evita que duas
# requisições simultâneas reservem o mesmo horário. Vale para 1 processo (uvicorn com 1 worker);
# com vários workers/instâncias, trocar por BEGIN IMMEDIATE (SQLite) ou constraint EXCLUDE (PostgreSQL).
_write_lock = threading.Lock()


def overlaps(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    """Intervalos semiabertos [início, fim): sobrepõem-se se cada um começa antes do outro terminar."""
    return a_start < b_end and b_start < a_end


def within_business_hours(start: datetime, end: datetime) -> bool:
    return (
        start.date() == end.date()
        and start.time() >= config.OPENING_TIME
        and end.time() <= config.CLOSING_TIME
    )


def free_slots(day: date, duration_minutes: int, busy: list[tuple[datetime, datetime]], now: datetime) -> list[tuple[datetime, datetime]]:
    """Horários de início (grade de SLOT_MINUTES) em que o serviço cabe inteiro no expediente,
    no futuro e sem sobrepor nenhum intervalo ocupado."""
    duration = timedelta(minutes=duration_minutes)
    step = timedelta(minutes=config.SLOT_MINUTES)
    start = datetime.combine(day, config.OPENING_TIME)
    closing = datetime.combine(day, config.CLOSING_TIME)
    slots = []
    while start + duration <= closing:
        end = start + duration
        if start > now and not any(overlaps(start, end, b_start, b_end) for b_start, b_end in busy):
            slots.append((start, end))
        start += step
    return slots


def _require_service(db: Session, service_id: int) -> Service:
    service = repository.get_service(db, service_id)
    if service is None:  # RN02
        raise BusinessError(422, "SERVICE_NOT_FOUND", f"Serviço {service_id} não encontrado: só é possível agendar serviços cadastrados.")
    return service


def list_services(db: Session) -> list[Service]:
    return repository.list_services(db)


def create_service(db: Session, data: ServiceCreate) -> Service:
    if repository.get_service_by_name(db, data.name):
        raise BusinessError(409, "SERVICE_ALREADY_EXISTS", f"Já existe um serviço chamado '{data.name}'.")
    service = Service(
        name=data.name,
        description=data.description,
        price_cents=int(data.price * 100),
        duration_minutes=data.duration_minutes,
    )
    db.add(service)
    db.commit()
    return service


def create_appointment(db: Session, data: AppointmentCreate) -> Appointment:
    # RN01 (nome e contato obrigatórios) já foi garantida pelo schema AppointmentCreate.
    service = _require_service(db, data.service_id)  # RN02
    start = data.start_at
    end = start + timedelta(minutes=service.duration_minutes)

    if start <= config.now():  # RN03
        raise BusinessError(422, "PAST_DATE", "Não é permitido agendar para uma data/horário que já passou.")
    if not within_business_hours(start, end):  # RN08
        raise BusinessError(
            422, "OUTSIDE_BUSINESS_HOURS",
            f"O atendimento precisa começar e terminar entre {config.OPENING_TIME:%H:%M} e {config.CLOSING_TIME:%H:%M}.",
        )

    with _write_lock:
        if repository.find_active_overlapping(db, start, end):  # RN04
            raise BusinessError(409, "SLOT_UNAVAILABLE", "Horário indisponível: conflita com outro agendamento ativo.")
        appointment = Appointment(
            client_name=data.client_name,
            client_contact=data.client_contact,
            service_id=service.id,
            start_at=start,
            end_at=end,
            status=ACTIVE,
            created_at=config.now(),
        )
        db.add(appointment)
        # RN07: o agendamento só passa a existir (confirmado) neste commit, depois de todas as
        # validações. Se o commit falhar, a sessão faz rollback e nada fica gravado pela metade.
        db.commit()
    return appointment


def list_appointments(db: Session, status: str | None = None, day: date | None = None) -> list[Appointment]:
    return repository.list_appointments(db, status, day)


def get_appointment(db: Session, appointment_id: int) -> Appointment:
    appointment = repository.get_appointment(db, appointment_id)
    if appointment is None:
        raise BusinessError(404, "APPOINTMENT_NOT_FOUND", f"Agendamento {appointment_id} não encontrado.")
    return appointment


def cancel_appointment(db: Session, appointment_id: int) -> Appointment:
    with _write_lock:
        appointment = get_appointment(db, appointment_id)  # RN05: precisa existir
        if appointment.status == CANCELED:  # RN05: e não pode estar cancelado
            raise BusinessError(409, "ALREADY_CANCELED", f"O agendamento {appointment_id} já está cancelado.")
        appointment.status = CANCELED
        appointment.canceled_at = config.now()
        # RN06: a verificação de conflito só considera agendamentos ativos,
        # então o horário fica livre assim que este commit é concluído.
        db.commit()
    return appointment


def get_availability(db: Session, service_id: int, day: date) -> dict:
    service = _require_service(db, service_id)
    busy = repository.find_active_overlapping(
        db,
        datetime.combine(day, config.OPENING_TIME),
        datetime.combine(day, config.CLOSING_TIME),
    )
    slots = free_slots(day, service.duration_minutes, [(a.start_at, a.end_at) for a in busy], config.now())
    return {
        "service_id": service.id,
        "date": day,
        "duration_minutes": service.duration_minutes,
        "available_slots": [{"start_at": s, "end_at": e} for s, e in slots],
    }
