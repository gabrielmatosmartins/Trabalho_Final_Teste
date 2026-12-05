"""Testes unitários das regras de horário (funções puras, sem HTTP e sem banco)."""
from datetime import date, datetime, time, timezone

import pytest

from app import business, config

DAY = date(2030, 1, 15)
LONG_AGO = datetime(2000, 1, 1)


def t(hour: int, minute: int = 0) -> datetime:
    return datetime.combine(DAY, time(hour, minute))


@pytest.mark.parametrize("a, b, expected", [
    ((t(14), t(15)), (t(14), t(15)), True),           # mesmo intervalo
    ((t(14), t(15)), (t(14, 30), t(15, 30)), True),   # começa no meio (exemplo 14:00 + 60min x 14:30)
    ((t(14), t(15)), (t(13, 30), t(14, 30)), True),   # termina no meio
    ((t(14), t(16)), (t(14, 30), t(15)), True),       # totalmente contido
    ((t(14), t(15)), (t(15), t(16)), False),          # encosta no fim: não conflita
    ((t(14), t(15)), (t(13), t(14)), False),          # encosta no início: não conflita
    ((t(9), t(10)), (t(14), t(15)), False),           # distantes
])
def test_overlaps_considera_intervalo_completo(a, b, expected):
    assert business.overlaps(*a, *b) is expected
    assert business.overlaps(*b, *a) is expected  # a relação é simétrica


@pytest.mark.parametrize("start, end, expected", [
    (t(8), t(8, 30), True),
    (t(17), t(18), True),
    (t(7, 30), t(8, 30), False),                       # começa antes de abrir
    (t(17, 30), t(18, 30), False),                     # termina depois de fechar
    (t(23, 30), datetime(2030, 1, 16, 0, 30), False),  # atravessa a meia-noite
])
def test_within_business_hours(start, end, expected):
    assert business.within_business_hours(start, end) is expected


def test_free_slots_exclui_horarios_que_sobrepoem_considerando_a_duracao():
    busy = [(t(10), t(11))]
    starts = [s for s, _ in business.free_slots(DAY, 60, busy, now=LONG_AGO)]
    assert t(9) in starts and t(11) in starts            # 09:00–10:00 e 11:00–12:00 encostam, mas não conflitam
    assert t(9, 30) not in starts                        # 09:30–10:30 invade o ocupado
    assert t(10) not in starts and t(10, 30) not in starts


def test_free_slots_servico_precisa_caber_inteiro_no_expediente():
    slots = business.free_slots(DAY, 90, [], now=LONG_AGO)
    assert slots[0] == (t(8), t(9, 30))
    assert slots[-1] == (t(16, 30), t(18))  # 17:00 + 90 min passaria das 18:00


def test_free_slots_ignora_horarios_que_ja_passaram():
    slots = business.free_slots(DAY, 30, [], now=t(12, 10))
    assert slots[0][0] == t(12, 30)


def test_to_local_converte_offset_para_o_fuso_do_estabelecimento():
    assert config.to_local(datetime(2030, 1, 15, 17, 0, tzinfo=timezone.utc)) == t(14)  # UTC-3
    assert config.to_local(t(14)) == t(14)  # sem offset: já é horário local
