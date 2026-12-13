"""Mette in ordine i punti prima di darli al modello: solo NumPy, si prova senza OpenSim.

La rete non vede sempre tutto, e i suoi punti tremano. Qui:
- collo e centro del bacino, se non ci sono, si ricavano a metà fra le spalle e fra le anche;
- un marker che c'è in meno di metà dei fotogrammi si lascia fuori;
- i buchi brevi si riempiono in linea retta;
- si tiene il tratto continuo più lungo in cui anche, ginocchia, caviglie e spalle ci sono tutte;
- un marker non essenziale che in quel tratto ha ancora buchi si lascia fuori;
- i punti si lisciano con una media mobile, avanti e indietro.

Di tutto quello che è stato sistemato resta una nota, che torna a Tekna Lab con la risposta.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise

import numpy as np

from tva_modello.scambio import MARKER, ErroreScambio, Richiesta

ESSENZIALI = ("LHip", "RHip", "LKnee", "RKnee", "LAnkle", "RAnkle", "LShoulder", "RShoulder")
"""Senza questi il modello non si può né scalare né muovere."""
A_META = {"Neck": ("LShoulder", "RShoulder"), "Hip": ("LHip", "RHip")}
"""Marker che lo schema Halpe26 mette a metà fra altri due: si possono ricavare."""
PRESENZA_MINIMA = 0.5
BUCO_MASSIMO_S = 0.1
FINESTRA_S = 0.04
"""Quanto è larga la media mobile: a 240 fotogrammi al secondo sono 9 fotogrammi."""
FOTOGRAMMI_MINIMI = 10


@dataclass(frozen=True)
class Preparati:
    fotogrammi: np.ndarray
    """Gli indici, nella richiesta, dei fotogrammi tenuti: un tratto continuo."""
    tempi_s: np.ndarray
    marker: tuple[str, ...]
    punti_m: np.ndarray
    """Fotogrammi × marker × 2, senza buchi, lisciati."""
    note: tuple[str, ...]


def _riempi(serie: np.ndarray, tempi_s: np.ndarray, buco_massimo_s: float) -> tuple[np.ndarray, int]:
    """Riempie in linea retta i buchi (NaN) più brevi di `buco_massimo_s` che hanno un valore prima e uno
    dopo; restituisce la serie e quanti valori ha ricostruito."""
    piena, buoni = serie.copy(), np.isfinite(serie)
    if buoni.all() or not buoni.any():
        return piena, 0
    indici = np.flatnonzero(buoni)
    ricostruiti = 0
    for prima, dopo in pairwise(indici):
        if dopo - prima > 1 and tempi_s[dopo] - tempi_s[prima] <= buco_massimo_s:
            dentro = slice(prima + 1, dopo)
            piena[dentro] = np.interp(tempi_s[dentro], tempi_s[[prima, dopo]], serie[[prima, dopo]])
            ricostruiti += dopo - prima - 1
    return piena, ricostruiti


def _tratto_piu_lungo(buoni: np.ndarray) -> tuple[int, int]:
    """Inizio e fine (esclusa) del tratto più lungo di veri."""
    migliore, inizio = (0, 0), None
    for i, buono in enumerate([*buoni, False]):
        if buono and inizio is None:
            inizio = i
        elif not buono and inizio is not None:
            if i - inizio > migliore[1] - migliore[0]:
                migliore = (inizio, i)
            inizio = None
    return migliore


def liscia(serie: np.ndarray, finestra: int) -> np.ndarray:
    """Media mobile lungo il tempo (il primo asse): non sposta i picchi. Ai bordi la serie si prolunga
    con la sua pendenza: un atleta che avanza non viene tirato indietro nei primi e negli ultimi
    fotogrammi."""
    if finestra < 3 or len(serie) <= finestra // 2:
        return serie.copy()
    nucleo, bordo = np.ones(finestra) / finestra, finestra // 2
    lisciata = np.empty_like(serie)
    for indice in np.ndindex(serie.shape[1:]):
        colonna = np.pad(serie[(slice(None), *indice)], bordo, mode="reflect", reflect_type="odd")
        lisciata[(slice(None), *indice)] = np.convolve(colonna, nucleo, mode="valid")
    return lisciata


def prepara(richiesta: Richiesta) -> Preparati:
    """I punti della richiesta pronti per il modello; ErroreScambio se non ce n'è abbastanza."""
    tempi, note = np.asarray(richiesta.tempi_s, dtype=np.float64), []
    punti = {nome: richiesta.punti_m[:, i, :].astype(np.float64) for i, nome in enumerate(richiesta.marker)}
    for nome, (a, b) in A_META.items():
        if nome not in punti and a in punti and b in punti:
            punti[nome] = (punti[a] + punti[b]) / 2

    mancano = [nome for nome in ESSENZIALI if nome not in punti]
    if mancano:
        raise ErroreScambio(f"mancano marker che servono: {', '.join(mancano)}")
    for nome in [n for n in punti if np.isfinite(punti[n][:, 0]).mean() < PRESENZA_MINIMA]:
        if nome in ESSENZIALI:
            raise ErroreScambio(f"{nome} c'è in meno di metà dei fotogrammi")
        del punti[nome]
        note.append(f"{nome} lasciato fuori: c'è in meno di metà dei fotogrammi")

    ricostruiti = 0
    for nome, xy in punti.items():
        for asse in range(2):
            xy[:, asse], quanti = _riempi(xy[:, asse], tempi, BUCO_MASSIMO_S)
            ricostruiti += quanti
        punti[nome] = xy
    if ricostruiti:
        note.append(f"{ricostruiti // 2} punti ricostruiti nei buchi brevi")

    tutti = np.all([np.isfinite(punti[nome]).all(axis=1) for nome in ESSENZIALI], axis=0)
    inizio, fine = _tratto_piu_lungo(tutti)
    if fine - inizio < FOTOGRAMMI_MINIMI:
        raise ErroreScambio(
            "non c'è un tratto di almeno "
            f"{FOTOGRAMMI_MINIMI} fotogrammi di fila con anche, ginocchia, caviglie e spalle"
        )
    if (inizio, fine) != (0, len(tempi)):
        note.append(
            f"tenuti i fotogrammi da {inizio + 1} a {fine} di {len(tempi)}: negli altri manca un punto"
        )
    for nome in [n for n in punti if not np.isfinite(punti[n][inizio:fine]).all()]:
        del punti[nome]
        note.append(f"{nome} lasciato fuori: nel tratto tenuto ha dei buchi")

    marker = tuple(nome for nome in MARKER if nome in punti)
    tratto = np.stack([punti[nome][inizio:fine] for nome in marker], axis=1)
    passo = float(np.median(np.diff(tempi[inizio:fine])))
    finestra = round(FINESTRA_S / passo) | 1  # dispari
    return Preparati(
        np.arange(inizio, fine), tempi[inizio:fine], marker, liscia(tratto, finestra), tuple(note)
    )
