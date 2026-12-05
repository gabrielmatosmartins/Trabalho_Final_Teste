"""Contratos de entrada e saída da API (validação com Pydantic)."""
import datetime as dt
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.config import to_local

# RN01: textos obrigatórios não podem ser vazios nem conter apenas espaços.
RequiredText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class FieldError(BaseModel):
    field: str
    message: str


class ErrorOut(BaseModel):
    """Formato único de erro devolvido pelo tratador central (app/main.py)."""
    code: str = Field(examples=["SLOT_UNAVAILABLE"])
    detail: str = Field(examples=["Horário indisponível: conflita com outro agendamento ativo."])
    errors: list[FieldError] | None = Field(None, description="Presente apenas quando code = VALIDATION_ERROR.")


class ServiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    price: float = Field(description="Preço em reais.", examples=[50.0])
    duration_minutes: int


class ServiceCreate(BaseModel):
    name: RequiredText = Field(examples=["Hidratação"])
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)] = Field("", examples=["Hidratação capilar profunda."])
    price: Decimal = Field(ge=0, max_digits=8, decimal_places=2, examples=[80.0])
    duration_minutes: int = Field(gt=0, le=600, examples=[40])


class AppointmentCreate(BaseModel):
    client_name: RequiredText = Field(examples=["Ana Souza"])
    client_contact: RequiredText = Field(description="Telefone ou e-mail.", examples=["(11) 98888-7777"])
    service_id: int = Field(examples=[1])
    start_at: dt.datetime = Field(
        description="Início do atendimento. Sem offset = horário de Brasília; com offset é convertido.",
        examples=["2030-01-15T14:00:00"],
    )

    @field_validator("start_at")
    @classmethod
    def _normalize_timezone(cls, value: dt.datetime) -> dt.datetime:
        return to_local(value)


class AppointmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    client_name: str
    client_contact: str
    service_id: int
    start_at: dt.datetime
    end_at: dt.datetime
    status: Literal["active", "canceled"]
    created_at: dt.datetime
    canceled_at: dt.datetime | None


class Slot(BaseModel):
    start_at: dt.datetime
    end_at: dt.datetime


class AvailabilityOut(BaseModel):
    service_id: int
    date: dt.date
    duration_minutes: int
    available_slots: list[Slot]
