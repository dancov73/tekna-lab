"""Tracce: canali estratti da una sorgente (§3 della sessione 01).

Tutte le tracce di una sorgente condividono il suo orologio: i tempi locali sono quelli
del file, non riferiti al primo frame, così video e audio dello stesso file restano allineati.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum
from fractions import Fraction
from functools import cached_property

import numpy as np

from tva_core.provenienza import Provenienza, Valore
from tva_core.tempo import OrigineTimestamp, tick_in_ns


class Famiglia(StrEnum):
    VIDEO = "video"
    SEGNALE = "segnale"
    EVENTI = "eventi"
    DERIVATA = "derivata"


@dataclass(frozen=True, eq=False)
class TracciaVideo:
    """Frame con il loro PTS. La posizione nel tempo si legge sempre dal PTS, mai da
    indice × 1/fps nominale: i video ad alto fps dei telefoni sono spesso a frame rate variabile.
    """

    nome: str
    pts: np.ndarray
    """Tick int64 in ordine di presentazione."""
    time_base: Fraction
    chiave: np.ndarray
    """True per i keyframe."""
    larghezza: int
    altezza: int
    rotazione_gradi: int
    """Rotazione di visualizzazione secondo FFmpeg. Le coordinate dei punti restano nel frame
    così come è codificato (§11): la rotazione si applica solo a schermo."""
    origine_timestamp: OrigineTimestamp
    fattore_scala: Valore[Fraction] | None = None
    """Per i rallentatori salvati con tempi stirati: tempo reale = tempo del file × fattore."""

    famiglia = Famiglia.VIDEO

    def __post_init__(self) -> None:
        if len(self.pts) != len(self.chiave):
            raise ValueError("pts e chiave devono avere la stessa lunghezza")
        if len(self.pts) > 1 and np.any(np.diff(self.pts) <= 0):
            raise ValueError("i pts devono essere strettamente crescenti")

    def __len__(self) -> int:
        return len(self.pts)

    @cached_property
    def tempi_ns(self) -> np.ndarray:
        """Tempo locale di ogni frame in ns interi, sull'orologio della sorgente.

        Calcolato una volta (la traccia non cambia) e di sola lettura: lo chiedono ogni disegno e
        ogni spostamento."""
        ns = tick_in_ns(self.pts, self.time_base)
        if self.fattore_scala is not None:
            fattore = self.fattore_scala.valore
            ns = (ns * fattore.numerator + fattore.denominator // 2) // fattore.denominator
        ns.setflags(write=False)
        return ns

    def riscalata(self, fps_file: Fraction, fps_reali: Fraction) -> TracciaVideo:
        """Tempi riscalati per un rallentatore con tempi stirati (§11): la frequenza reale di
        cattura è dichiarata dal coach e i tempi diventano ricostruiti."""
        fattore = Valore(Fraction(fps_file) / Fraction(fps_reali), Provenienza.DICHIARATO, "fps di cattura")
        return replace(self, fattore_scala=fattore, origine_timestamp=OrigineTimestamp.RICOSTRUITO)


@dataclass(frozen=True)
class TracciaAudio:
    """Audio del file originale: descritto qui, letto su richiesta dal file, mai duplicato (§11)."""

    nome: str
    indice_stream: int
    frequenza_hz: int
    canali: int
    inizio_ns: int
    """Istante del primo campione, sullo stesso orologio del video."""
    origine_timestamp: OrigineTimestamp

    famiglia = Famiglia.SEGNALE


@dataclass(frozen=True)
class Canale:
    """Un canale di un segnale, sempre in unità del Sistema Internazionale (§9 della sessione 01)."""

    nome: str
    grandezza: str
    """"accelerazione", "velocità angolare", "angolo", "posizione", "velocità", "forza"…"""
    unita: str
    asse: str | None = None
    """Asse nel sistema del sensore ("x", "y", "z"), se il canale ne ha uno."""

    @property
    def etichetta(self) -> str:
        return f"{self.nome} ({self.unita})" if self.unita else self.nome


@dataclass(frozen=True, eq=False)
class TracciaSegnale:
    """Campioni di un sensore (IMU, encoder, forza…) con il loro tempo e unità di misura.

    I valori non si salvano nella sessione: si rileggono dal file con la stessa importazione,
    come i PTS del video. Un valore mancante nel file resta NaN: l'assenza di dato è un segnale
    valido, niente interpolazioni.
    """

    nome: str
    tempi_ns: np.ndarray
    """Tempo locale int64 di ogni campione, sull'orologio della sorgente; mai decrescente."""
    valori: np.ndarray
    """Matrice campioni × canali, float64, in unità SI."""
    canali: tuple[Canale, ...]
    origine_timestamp: OrigineTimestamp
    frequenza_nominale_hz: float | None = None

    famiglia = Famiglia.SEGNALE

    def __post_init__(self) -> None:
        if self.valori.ndim != 2 or self.valori.shape != (len(self.tempi_ns), len(self.canali)):
            raise ValueError("valori: servono campioni × canali, come i tempi e i canali")
        if len(self.tempi_ns) > 1 and np.any(np.diff(self.tempi_ns) < 0):
            raise ValueError("i tempi di un segnale non possono tornare indietro")

    def __len__(self) -> int:
        return len(self.tempi_ns)

    @property
    def frequenza_misurata_hz(self) -> float | None:
        """Con il tempo del dispositivo, dalla mediana degli intervalli (robusta ai buchi).

        Con il tempo di ricezione i campioni arrivano a gruppi (via BLE: 2-6 pacchetti a ogni
        evento di connessione, a 0-1 ms l'uno dall'altro), e la mediana vedrebbe gli intervalli
        dentro i gruppi, o i gruppi. Vale allora la pendenza della retta indice-tempo, con
        un'intercetta per ogni tratto tra due buchi: i gruppi si compensano, i buchi non contano.
        """
        intervalli = np.diff(self.tempi_ns)
        if self.origine_timestamp is OrigineTimestamp.RICEZIONE:
            if len(intervalli) < 2 or intervalli.sum() <= 0:
                return None
            tratto = np.concatenate([[0], np.cumsum(intervalli > self._soglia_buchi_ns(intervalli))])
            t = (self.tempi_ns - self.tempi_ns[0]) / 1e9
            indice = np.arange(len(t), dtype=np.float64)
            numeratore = denominatore = 0.0
            for k in np.unique(tratto):
                dentro = tratto == k
                tc, ic = t[dentro] - t[dentro].mean(), indice[dentro] - indice[dentro].mean()
                numeratore += float(tc @ ic)
                denominatore += float(tc @ tc)
            return numeratore / denominatore if denominatore > 0 else None
        intervalli = intervalli[intervalli > 0]
        return float(1e9 / np.median(intervalli)) if len(intervalli) else None

    @staticmethod
    def _soglia_buchi_ns(intervalli: np.ndarray) -> float:
        """Un intervallo tre volte più lungo di quelli normali (90° percentile) è un buco."""
        positivi = intervalli[intervalli > 0]
        return 3 * float(np.percentile(positivi, 90)) if len(positivi) else float("inf")

    def buchi_ns(self) -> np.ndarray:
        """Gli intervalli in cui mancano campioni: più di tre periodi, e più di tre volte gli
        intervalli normali (con il tempo di ricezione, quelli tra un gruppo e l'altro)."""
        intervalli = np.diff(self.tempi_ns)
        frequenza = self.frequenza_misurata_hz
        if frequenza is None:
            return np.empty(0, dtype=np.int64)
        soglia = max(3e9 / frequenza, self._soglia_buchi_ns(intervalli))
        return intervalli[intervalli > soglia]

    def canale(self, nome: str) -> int:
        return next(i for i, c in enumerate(self.canali) if c.nome == nome)


type Traccia = TracciaVideo | TracciaAudio | TracciaSegnale
