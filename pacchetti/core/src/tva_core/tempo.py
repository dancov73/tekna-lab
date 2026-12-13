"""Tempo del motore: nanosecondi interi (§3 della sessione 01)."""

from __future__ import annotations

from enum import StrEnum
from fractions import Fraction

import numpy as np

NS_PER_S = 1_000_000_000


class OrigineTimestamp(StrEnum):
    """Da dove viene il timestamp di un campione (§9 della sessione 01)."""

    DISPOSITIVO = "dispositivo"
    """Marcato dal dispositivo quando misura. È il caso migliore."""

    RICEZIONE = "ricezione"
    """Marcato da chi riceve i dati (es. via BLE): include il ritardo variabile della trasmissione."""

    RICOSTRUITO = "ricostruito"
    """Calcolato: indice × frequenza nominale, oppure tempi riscalati. Accumula errore."""


def tick_in_ns(tick: np.ndarray | int, time_base: Fraction) -> np.ndarray:
    """Converte tick interi di un time base razionale in nanosecondi interi.

    Arrotonda al nanosecondo più vicino (errore ≤ 0,5 ns) senza passare dai float, e
    senza traboccare in int64 anche per file lunghi.
    """
    tick = np.asarray(tick, dtype=np.int64)
    numeratore = time_base.numerator * NS_PER_S
    denominatore = time_base.denominator
    quoziente, resto = np.divmod(tick, denominatore)
    return quoziente * numeratore + (resto * numeratore + denominatore // 2) // denominatore


def ns_in_secondi(ns: np.ndarray | int) -> np.ndarray | float:
    return np.asarray(ns, dtype=np.float64) / NS_PER_S
