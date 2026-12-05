"""Configuração e convenção de data/hora do AgendaFácil.

Estratégia de data/hora (usada em toda a aplicação):
- Todo horário é interpretado no fuso do estabelecimento (America/Sao_Paulo).
- No banco, os horários são gravados SEM offset (naive), já no horário local.
- Entradas sem offset ("2026-12-10T14:00:00") já são consideradas horário local.
- Entradas com offset ("...Z" ou "...-03:00") são convertidas para o horário local
  antes de qualquer validação.
"""
import os
from datetime import datetime, time
from zoneinfo import ZoneInfo

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./agendafacil.db")

TIMEZONE = ZoneInfo("America/Sao_Paulo")
OPENING_TIME = time(8, 0)  # RN08: horário de funcionamento
CLOSING_TIME = time(18, 0)
SLOT_MINUTES = 30  # granularidade da grade exibida em /appointments/availability


def to_local(value: datetime) -> datetime:
    """Normaliza um datetime para o horário local do estabelecimento, sem offset."""
    if value.tzinfo is not None:
        value = value.astimezone(TIMEZONE).replace(tzinfo=None)
    return value


def now() -> datetime:
    """Horário atual no fuso do estabelecimento, sem offset."""
    return datetime.now(TIMEZONE).replace(tzinfo=None)
