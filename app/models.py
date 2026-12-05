"""Modelos persistidos (tabelas). Restrições no banco reforçam as validações da aplicação."""
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

ACTIVE = "active"
CANCELED = "canceled"


class Service(Base):
    __tablename__ = "services"
    __table_args__ = (
        CheckConstraint("price_cents >= 0", name="ck_service_price"),
        CheckConstraint("duration_minutes > 0", name="ck_service_duration"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str] = mapped_column(String(255))
    price_cents: Mapped[int]  # dinheiro em centavos: evita erro de arredondamento de float
    duration_minutes: Mapped[int]

    @property
    def price(self) -> float:
        return self.price_cents / 100


class Appointment(Base):
    __tablename__ = "appointments"
    __table_args__ = (
        CheckConstraint("end_at > start_at", name="ck_appointment_interval"),
        CheckConstraint(f"status IN ('{ACTIVE}', '{CANCELED}')", name="ck_appointment_status"),
        Index("ix_appointment_status_start", "status", "start_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    client_name: Mapped[str] = mapped_column(String(100))
    client_contact: Mapped[str] = mapped_column(String(100))
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id"))
    start_at: Mapped[datetime]
    # Fim calculado na criação (início + duração do serviço). Gravar o fim torna a
    # verificação de conflito (RN04) uma única consulta por intervalo.
    end_at: Mapped[datetime]
    status: Mapped[str] = mapped_column(String(10), default=ACTIVE)
    created_at: Mapped[datetime]
    canceled_at: Mapped[datetime | None]
