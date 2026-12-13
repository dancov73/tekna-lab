"""Provenienza del dato (§16 della sessione 01): ogni valore dichiara da dove viene."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum


class Provenienza(StrEnum):
    MISURATO_AUTOMATICO = "misurato-automatico"
    """Misurato da un algoritmo su un dato realmente presente: si registra il nome dell'algoritmo."""

    MISURATO_MANUALE = "misurato-manuale"
    """Misurato dal coach, per esempio con un tap."""

    DICHIARATO = "dichiarato"
    """Inserito dal coach: posizioni misurate, frequenze di cattura, dispositivo."""

    DEDOTTO = "dedotto"
    """Stima che copre un dato mancante; va sempre etichettata."""


ORDINE_DI_FORZA = (
    Provenienza.MISURATO_AUTOMATICO,
    Provenienza.MISURATO_MANUALE,
    Provenienza.DICHIARATO,
    Provenienza.DEDOTTO,
)
"""Dalla più forte alla più debole (sessione 02, §8)."""


def piu_debole(provenienze: Iterable[Provenienza]) -> Provenienza:
    """La provenienza che una misura eredita dai suoi ingredienti (§6 della sessione 01)."""
    elenco = list(provenienze)
    if not elenco:
        raise ValueError("nessuna provenienza")
    return max(elenco, key=ORDINE_DI_FORZA.index)


@dataclass(frozen=True)
class Valore[T]:
    """Un valore con la sua provenienza. `metodo` nomina l'algoritmo o la fonte."""

    valore: T
    provenienza: Provenienza
    metodo: str | None = None
