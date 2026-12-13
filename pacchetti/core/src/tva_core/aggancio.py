"""Aggancio di una sorgente al riferimento (§3 e §4 della sessione 01).

Ogni metodo di sincronizzazione produce coppie di tempi (t_locale ↔ t_riferimento) con la
loro incertezza. Un unico calcolo, i minimi quadrati pesati, ricava l'offset e, quando serve,
la deriva.

Il modello è centrato sul baricentro dei tempi locali, così offset e deriva sono indipendenti:

    t_riferimento = t_locale + offset + deriva · (t_locale − t_centro)
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from tva_core.provenienza import Provenienza

DERIVA_ATTESA_PPM = 30.0
"""Ordine di grandezza della deriva tra due orologi al quarzo (qualche decina di ppm)."""


@dataclass(frozen=True)
class CoppiaTempi:
    t_locale_ns: int
    t_riferimento_ns: int
    incertezza_ns: float
    """Deviazione standard della coppia, per esempio circa periodo di frame / √12 per un tap."""
    provenienza: Provenienza
    metodo: str


@dataclass(frozen=True)
class Aggancio:
    riferimento: str
    """Id della sorgente a cui questa è agganciata."""
    offset_ns: int
    deriva_ppm: float
    deriva_stimata: bool
    """False quando la deriva non è stimata: vale 0 e l'aggancio è solo un offset."""
    t_centro_ns: int
    incertezza_offset_ns: float
    incertezza_deriva_ppm: float | None
    coppie: tuple[CoppiaTempi, ...]
    deriva_attesa_ppm: float = DERIVA_ATTESA_PPM
    """La soglia usata nella stima: con le coppie basta a ricalcolare l'aggancio."""

    @property
    def provenienze(self) -> frozenset[Provenienza]:
        return frozenset(c.provenienza for c in self.coppie)

    @property
    def metodi(self) -> frozenset[str]:
        return frozenset(c.metodo for c in self.coppie)

    def applica(self, t_locale_ns: np.ndarray | int) -> np.ndarray:
        t = np.asarray(t_locale_ns, dtype=np.int64)
        correzione = np.rint((t - self.t_centro_ns) * (self.deriva_ppm * 1e-6)).astype(np.int64)
        return t + self.offset_ns + correzione

    def inversa(self, t_riferimento_ns: np.ndarray | int) -> np.ndarray:
        """Dal tempo del riferimento al tempo locale (per esempio per un clic su un grafico)."""
        t = np.asarray(t_riferimento_ns, dtype=np.int64)
        fattore = self.deriva_ppm * 1e-6
        # t_rif = t + offset + f·(t − c)  →  t − c = (t_rif − offset − c) / (1 + f)
        relativo = (t - self.offset_ns - self.t_centro_ns).astype(np.float64) / (1 + fattore)
        return self.t_centro_ns + np.rint(relativo).astype(np.int64)

    def incertezza_ns(self, t_locale_ns: np.ndarray | int) -> np.ndarray:
        t = np.asarray(t_locale_ns, dtype=np.float64)
        varianza = self.incertezza_offset_ns**2
        if self.deriva_stimata and self.incertezza_deriva_ppm is not None:
            varianza = varianza + ((t - self.t_centro_ns) * self.incertezza_deriva_ppm * 1e-6) ** 2
        return np.sqrt(varianza)


def stima_aggancio(
    coppie: list[CoppiaTempi] | tuple[CoppiaTempi, ...],
    riferimento: str,
    deriva_attesa_ppm: float = DERIVA_ATTESA_PPM,
) -> Aggancio:
    """Stima offset e deriva con i minimi quadrati pesati.

    La deriva si stima solo se la sua incertezza è inferiore alla deriva attesa (§4):
    altrimenti vale 0 e l'aggancio è dichiarato "deriva non stimata".
    """
    if not coppie:
        raise ValueError("servono almeno una coppia di tempi")
    if any(c.incertezza_ns <= 0 for c in coppie):
        raise ValueError("ogni coppia deve avere un'incertezza positiva")

    t_locale = np.array([c.t_locale_ns for c in coppie], dtype=np.int64)
    scarto = np.array([c.t_riferimento_ns - c.t_locale_ns for c in coppie], dtype=np.float64)
    pesi = 1.0 / np.array([c.incertezza_ns for c in coppie], dtype=np.float64) ** 2

    somma_pesi = float(pesi.sum())
    # Baricentro calcolato in interi rispetto al primo tempo, per non perdere precisione.
    relativi = (t_locale - t_locale[0]).astype(np.float64)
    t_centro_ns = int(t_locale[0] + round(float((pesi * relativi).sum()) / somma_pesi))
    distanze = (t_locale - t_centro_ns).astype(np.float64)

    offset = float((pesi * scarto).sum()) / somma_pesi
    incertezza_offset = 1.0 / math.sqrt(somma_pesi)

    deriva_ppm, incertezza_deriva_ppm, stimata = 0.0, None, False
    momento = float((pesi * distanze**2).sum())
    if momento > 0:
        deriva = float((pesi * distanze * scarto).sum()) / momento
        incertezza_deriva_ppm = 1e6 / math.sqrt(momento)
        if incertezza_deriva_ppm < deriva_attesa_ppm:
            deriva_ppm, stimata = deriva * 1e6, True

    return Aggancio(
        riferimento=riferimento,
        offset_ns=round(offset),
        deriva_ppm=deriva_ppm,
        deriva_stimata=stimata,
        t_centro_ns=t_centro_ns,
        incertezza_offset_ns=incertezza_offset,
        incertezza_deriva_ppm=incertezza_deriva_ppm if stimata else None,
        coppie=tuple(coppie),
        deriva_attesa_ppm=deriva_attesa_ppm,
    )
