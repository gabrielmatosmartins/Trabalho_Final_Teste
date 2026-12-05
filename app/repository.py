"""Acesso a dados: a única camada que monta consultas ao banco."""
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ACTIVE, Appointment, Service


def list_services(db: Session) -> list[Service]:
    return list(db.scalars(select(Service).order_by(Service.id)))


def get_service(db: Session, service_id: int) -> Service | None:
    return db.get(Service, service_id)


def get_service_by_name(db: Session, name: str) -> Service | None:
    return db.scalar(select(Service).where(Service.name == name))


def get_appointment(db: Session, appointment_id: int) -> Appointment | None:
    return db.get(Appointment, appointment_id)


def list_appointments(db: Session, status: str | None = None, day: date | None = None) -> list[Appointment]:
    query = select(Appointment).order_by(Appointment.start_at, Appointment.id)
    if status:
        query = query.where(Appointment.status == status)
    if day:
        start = datetime.combine(day, time.min)
        query = query.where(Appointment.start_at >= start, Appointment.start_at < start + timedelta(days=1))
    return list(db.scalars(query))


def find_active_overlapping(db: Session, start: datetime, end: datetime) -> list[Appointment]:
    """Agendamentos ativos cujo intervalo [start_at, end_at) se sobrepõe a [start, end).

    Dois intervalos semiabertos se sobrepõem quando cada um começa antes do outro terminar.
    Assim, 14:00–15:00 e 15:00–16:00 NÃO conflitam (um termina quando o outro começa).
    """
    return list(db.scalars(
        select(Appointment)
        .where(Appointment.status == ACTIVE, Appointment.start_at < end, Appointment.end_at > start)
        .order_by(Appointment.start_at)
    ))
