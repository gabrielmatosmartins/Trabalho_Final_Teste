"""Rotas HTTP. Apenas traduzem HTTP <-> camada de negócio; não contêm regras."""
import datetime as dt
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app import business
from app.database import get_db
from app.schemas import AppointmentCreate, AppointmentOut, AvailabilityOut, ErrorOut, ServiceCreate, ServiceOut

router = APIRouter()
DB = Annotated[Session, Depends(get_db)]


def errors(*codes: int) -> dict:
    """Documenta no Swagger as respostas de erro padronizadas de cada rota."""
    return {code: {"model": ErrorOut} for code in codes}


@router.get("/services", response_model=list[ServiceOut], tags=["Serviços"],
            summary="RF01 – Consultar serviços disponíveis", responses=errors(503))
def list_services(db: DB):
    return business.list_services(db)


@router.post("/services", response_model=ServiceOut, status_code=201, tags=["Serviços"],
             summary="Cadastrar serviço", responses=errors(409, 422, 503))
def create_service(data: ServiceCreate, db: DB):
    return business.create_service(db, data)


@router.post("/appointments", response_model=AppointmentOut, status_code=201, tags=["Agendamentos"],
             summary="RF02 – Realizar agendamento", responses=errors(409, 422, 503))
def create_appointment(data: AppointmentCreate, db: DB):
    return business.create_appointment(db, data)


@router.get("/appointments", response_model=list[AppointmentOut], tags=["Agendamentos"],
            summary="RF03 – Consultar agendamentos", responses=errors(422, 503))
def list_appointments(
    db: DB,
    status: Literal["active", "canceled"] | None = None,
    date: Annotated[dt.date | None, Query(description="Filtra pelo dia de início (AAAA-MM-DD).")] = None,
):
    return business.list_appointments(db, status, date)


# Declarada antes de /appointments/{appointment_id} para "availability" não ser lido como id.
@router.get("/appointments/availability", response_model=AvailabilityOut, tags=["Agendamentos"],
            summary="RF05 – Consultar horários disponíveis", responses=errors(422, 503))
def get_availability(service_id: int, date: dt.date, db: DB):
    return business.get_availability(db, service_id, date)


@router.get("/appointments/{appointment_id}", response_model=AppointmentOut, tags=["Agendamentos"],
            summary="RF03 – Consultar um agendamento", responses=errors(404, 422, 503))
def get_appointment(appointment_id: int, db: DB):
    return business.get_appointment(db, appointment_id)


@router.patch("/appointments/{appointment_id}/cancel", response_model=AppointmentOut, tags=["Agendamentos"],
              summary="RF04 – Cancelar agendamento", responses=errors(404, 409, 422, 503))
def cancel_appointment(appointment_id: int, db: DB):
    return business.cancel_appointment(db, appointment_id)
