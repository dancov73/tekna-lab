"""Cronometri sovrapposti al video (sessione 02, §14).

Un cronometro parte da un fotogramma o da un evento e si ferma, se si vuole, a un fotogramma o
al primo evento dopo la partenza. Con "da ogni evento" riparte a ogni occorrenza: per esempio
da ogni "contatto dx" a "stacco dx" mostra il tempo di contatto di ogni appoggio.

Il tempo si legge dai PTS, come tutto il resto: è la differenza tra i timestamp di due frame, sul
tempo della sessione. Con più camere sincronizzate un cronometro partito dallo sparo nella prima
continua nelle altre.
Partenza e arrivo cadono su frame interi, quindi ogni estremo ha un'incertezza fino a un
periodo di frame. È solo visualizzazione: i cronometri non creano dati.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, fields, replace
from enum import StrEnum
from typing import Any


class Partenza(StrEnum):
    FRAME = "da un fotogramma"
    EVENTO = "dal primo evento"
    OGNI_EVENTO = "da ogni evento (riparte ogni volta)"


class Arrivo(StrEnum):
    MAI = "non si ferma"
    FRAME = "a un fotogramma"
    EVENTO = "al primo evento dopo la partenza"


class Prima(StrEnum):
    NASCOSTO = "nascosto"
    ZERO = "fermo a zero"
    NEGATIVO = "tempo negativo (quanto manca)"


class Dopo(StrEnum):
    FERMO = "fermo sul tempo finale"
    NASCOSTO = "nascosto"


class Formato(StrEnum):
    MILLESIMI = "millesimi (0.000 s)"
    CENTESIMI = "centesimi per eccesso (0.00 s, come in pista)"


class Angolo(StrEnum):
    ALTO_DESTRA = "in alto a destra"
    ALTO_SINISTRA = "in alto a sinistra"
    BASSO_DESTRA = "in basso a destra"
    BASSO_SINISTRA = "in basso a sinistra"


COLORI = {
    "bianco": "#ffffff",
    "giallo": "#ffd400",
    "verde": "#78ff78",
    "azzurro": "#00dcff",
    "arancione": "#ff8c3c",
}

_ENUM = {
    "partenza": Partenza,
    "arrivo": Arrivo,
    "prima": Prima,
    "dopo": Dopo,
    "formato": Formato,
    "angolo": Angolo,
}


@dataclass(frozen=True)
class Cronometro:
    nome: str
    partenza: Partenza = Partenza.FRAME
    pts_partenza: int | None = None
    evento_partenza: str | None = None
    arrivo: Arrivo = Arrivo.MAI
    pts_arrivo: int | None = None
    evento_arrivo: str | None = None
    prima: Prima = Prima.NASCOSTO
    dopo: Dopo = Dopo.FERMO
    formato: Formato = Formato.MILLESIMI
    mostra_frame: bool = False
    """Scrive anche quanti frame sono passati dalla partenza."""
    angolo: Angolo = Angolo.ALTO_DESTRA
    colore: str = "bianco"
    video_partenza: str | None = None
    video_arrivo: str | None = None
    """La camera dei fotogrammi di partenza e di arrivo; None: la camera di riferimento."""

    def in_dict(self) -> dict[str, Any]:
        return {
            f.name: str(v) if isinstance(v := getattr(self, f.name), StrEnum) else v for f in fields(self)
        }

    @classmethod
    def da_dict(cls, dati: dict[str, Any]) -> Cronometro:
        noti = {f.name for f in fields(cls)}
        valori = {k: _ENUM[k](v) if k in _ENUM else v for k, v in dati.items() if k in noti}
        return replace(cls(dati["nome"]), **valori)


class Stato(StrEnum):
    PRIMA = "prima della partenza"
    IN_CORSA = "in corsa"
    FERMO = "fermo"


SIMBOLI = {Stato.PRIMA: "…", Stato.IN_CORSA: "▶", Stato.FERMO: "■"}


@dataclass(frozen=True)
class Lettura:
    secondi: float
    frame: int
    stato: Stato
    testo: str
    """Il tempo già formattato, senza nome."""


def formatta(secondi: float, formato: Formato) -> str:
    if formato is Formato.CENTESIMI:
        # Per eccesso al centesimo, come il cronometraggio elettrico in pista. Si parte dal
        # microsecondo per non far salire di un centesimo un tempo esatto come 1.230000001.
        return f"{math.ceil(round(secondi * 1e6) / 1e4) / 100:.2f} s"
    return f"{secondi:.3f} s"


TOLLERANZA_S = 1e-9
"""Due istanti a meno di un nanosecondo sono lo stesso frame (arrotondamenti in virgola mobile)."""


def partenze(
    cronometro: Cronometro, eventi: Sequence[tuple[float, str]], t_partenza_frame: float | None = None
) -> list[float]:
    """Gli istanti (s) da cui il cronometro parte, in ordine.

    `eventi`: (istante del frame dell'evento, etichetta), da tutte le camere sincronizzate.
    `t_partenza_frame`: l'istante del fotogramma di partenza, se il cronometro parte da un fotogramma.
    """
    if cronometro.partenza is Partenza.FRAME:
        return [] if t_partenza_frame is None else [t_partenza_frame]
    suoi = sorted({t for t, etichetta in eventi if etichetta == cronometro.evento_partenza})
    return suoi[:1] if cronometro.partenza is Partenza.EVENTO else suoi


def arrivo(
    cronometro: Cronometro,
    partenza: float,
    eventi: Sequence[tuple[float, str]],
    t_arrivo_frame: float | None = None,
) -> float | None:
    """L'istante in cui si ferma, partito da `partenza`; None se non si ferma."""
    if cronometro.arrivo is Arrivo.FRAME:
        return (
            t_arrivo_frame
            if t_arrivo_frame is not None and t_arrivo_frame > partenza + TOLLERANZA_S
            else None
        )
    if cronometro.arrivo is Arrivo.EVENTO:
        dopo = [
            t for t, etichetta in eventi
            if etichetta == cronometro.evento_arrivo and t > partenza + TOLLERANZA_S
        ]  # fmt: skip
        return min(dopo) if dopo else None
    return None


def leggi(
    cronometro: Cronometro,
    t_s: float,
    eventi: Sequence[tuple[float, str]] = (),
    *,
    periodo_s: float,
    t_partenza_frame: float | None = None,
    t_arrivo_frame: float | None = None,
) -> Lettura | None:
    """Che cosa mostra il cronometro all'istante `t_s` (il frame corrente); None se non si vede.

    I frame trascorsi si contano con il periodo della camera corrente.
    """
    tutte = partenze(cronometro, eventi, t_partenza_frame)
    if not tutte:
        return None

    def frame(secondi: float) -> int:
        return round(secondi / periodo_s) if periodo_s > 0 else 0

    passate = [p for p in tutte if p <= t_s + TOLLERANZA_S]
    if not passate:
        if cronometro.prima is Prima.NASCOSTO:
            return None
        if cronometro.prima is Prima.ZERO:
            return Lettura(0.0, 0, Stato.PRIMA, formatta(0.0, cronometro.formato))
        secondi = t_s - tutte[0]
        return Lettura(secondi, frame(secondi), Stato.PRIMA, formatta(secondi, cronometro.formato))
    inizio = passate[-1]
    fine = arrivo(cronometro, inizio, eventi, t_arrivo_frame)
    if fine is not None and t_s >= fine - TOLLERANZA_S:
        if cronometro.dopo is Dopo.NASCOSTO:
            return None
        ultimo, stato = fine, Stato.FERMO
    else:
        ultimo, stato = t_s, Stato.IN_CORSA
    secondi = ultimo - inizio
    return Lettura(secondi, frame(secondi), stato, formatta(secondi, cronometro.formato))


def riga_a_schermo(cronometro: Cronometro, lettura: Lettura) -> str:
    """La riga a schermo: stato, nome, tempo e, se richiesto, i frame."""
    riga = f"{SIMBOLI[lettura.stato]} {cronometro.nome}  {lettura.testo}"
    return riga + (f"  ({lettura.frame:+d} fr)" if cronometro.mostra_frame else "")
