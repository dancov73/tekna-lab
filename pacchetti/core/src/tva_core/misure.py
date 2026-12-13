"""Misure calcolate dai punti: ricette ricalcolabili (§6 della sessione 01, sessione 02 §8).

Si salvano gli ingredienti e l'operazione, mai il risultato: se un punto viene corretto, la
misura si ricalcola. Una misura esiste solo nei frame in cui ci sono tutti gli ingredienti,
ed eredita campione per campione la provenienza più debole.

Due famiglie di angoli, con nomi distinti:
- angoli articolari: angolo interno a tre punti (0-180°), angolo tra due segmenti (0-180°),
  angolo con segno tra due segmenti (positivo ruotando dal primo verso l'avanti);
- inclinazioni: un segmento rispetto alla verticale, positivo se il secondo punto è più avanti
  del primo.

Angoli con segno e inclinazioni richiedono l'orientamento del video. Per ora tutto è nel piano
dell'immagine; metri e angoli sul piano calibrato arriveranno con la calibrazione (entità 9).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from functools import reduce
from typing import Any

import numpy as np

from tva_core.derivate import RiferimentoTraccia, TracciaPunti
from tva_core.orientamento import Orientamento
from tva_core.provenienza import ORDINE_DI_FORZA, Provenienza
from tva_core.tracce import Famiglia


class Operazione(StrEnum):
    DISTANZA = "distanza"
    """Distanza tra due punti, in pixel."""
    ANGOLO = "angolo"
    """Angolo interno in B tra B→A e B→C, da 0 a 180 gradi."""
    ANGOLO_TRA_SEGMENTI = "angolo tra segmenti"
    """Angolo tra i segmenti P1→P2 e P3→P4, da 0 a 180 gradi."""
    ANGOLO_CON_SEGNO = "angolo con segno"
    """Da P1→P2 a P3→P4, positivo ruotando verso l'avanti (flessione), da -180 a 180 gradi."""
    INCLINAZIONE = "inclinazione"
    """Segmento P1→P2 rispetto alla verticale ("su" o "giu"), positivo se P2 è più avanti di P1."""
    DISTANZA_IN_AVANTI = "distanza in avanti"
    """Di quanto P2 è più avanti di P1 lungo l'orizzontale, in pixel (per esempio il piede rispetto
    al centro di massa all'appoggio)."""
    DISTANZA_IN_ALTO = "distanza in alto"
    """Di quanto P2 è più in alto di P1 lungo la verticale, in pixel."""
    DISTANZA_PUNTO_RETTA = "distanza punto-retta"
    """Distanza di P dalla retta per A e B, in pixel (ingredienti: P, A, B)."""


INGREDIENTI = {
    Operazione.DISTANZA: 2,
    Operazione.ANGOLO: 3,
    Operazione.ANGOLO_TRA_SEGMENTI: 4,
    Operazione.ANGOLO_CON_SEGNO: 4,
    Operazione.INCLINAZIONE: 2,
    Operazione.DISTANZA_IN_AVANTI: 2,
    Operazione.DISTANZA_IN_ALTO: 2,
    Operazione.DISTANZA_PUNTO_RETTA: 3,
}
ORIENTATE = {
    Operazione.ANGOLO_CON_SEGNO,
    Operazione.INCLINAZIONE,
    Operazione.DISTANZA_IN_AVANTI,
    Operazione.DISTANZA_IN_ALTO,
}
RIFERIMENTI_VERTICALI = ("su", "giu", "avanti")
"""Riferimento dell'inclinazione: verticale in su, verticale in giù, oppure orizzontale in avanti
(angolo sopra l'orizzontale, positivo verso l'alto)."""
PROVENIENZA_FISSO = "punto fisso: camera ferma"


class ErroreOrientamento(ValueError):
    """La misura richiede il verso di corsa e la verticale del video."""


@dataclass(frozen=True)
class RiferimentoPiano:
    """Misure su un piano calibrato: punti in metri, assi del piano come orizzontale e verticale."""

    nome: str
    provenienza: Provenienza
    """Della calibrazione: entra in tutte le misure fatte sul piano."""
    avanti: np.ndarray = field(default_factory=lambda: np.array([1.0, 0.0]))
    su: np.ndarray = field(default_factory=lambda: np.array([0.0, 1.0]))


@dataclass(frozen=True)
class Ricetta:
    operazione: Operazione
    ingredienti: tuple[str, ...]
    """Nomi delle tracce di punti, nell'ordine richiesto dall'operazione (anche ripetuti)."""
    parametri: dict[str, Any] = field(default_factory=dict)
    """Per l'inclinazione: "riferimento" = "su" oppure "giu". Riservato anche ai filtri."""

    def __post_init__(self) -> None:
        atteso = INGREDIENTI[self.operazione]
        if len(self.ingredienti) != atteso:
            raise ValueError(f"{self.operazione} richiede {atteso} punti, non {len(self.ingredienti)}")
        if (
            self.operazione is Operazione.INCLINAZIONE
            and self.parametri.get("riferimento") not in RIFERIMENTI_VERTICALI
        ):
            raise ValueError('l\'inclinazione richiede il parametro "riferimento": "su", "giu" o "avanti"')

    @property
    def orientata(self) -> bool:
        return self.operazione in ORIENTATE


@dataclass(frozen=True, eq=False)
class TracciaMisura:
    nome: str
    ricetta: Ricetta
    madre: RiferimentoTraccia
    pts: np.ndarray
    valori: np.ndarray
    unita: str
    piano: str
    """"immagine" finché non c'è una calibrazione."""
    provenienze: tuple[Provenienza, ...]

    famiglia = Famiglia.DERIVATA


def _angolo(u: np.ndarray, v: np.ndarray) -> np.ndarray:
    vettoriale = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    return np.degrees(np.arctan2(np.abs(vettoriale), (u * v).sum(axis=1)))


def _lunghezza_positiva(*vettori: np.ndarray) -> np.ndarray:
    return np.logical_and.reduce([np.hypot(*v.T) > 0 for v in vettori])


def calcola(
    nome: str,
    ricetta: Ricetta,
    tracce: list[TracciaPunti],
    orientamento: Orientamento | None = None,
    rotazione_gradi: int = 0,
    frame_madre: np.ndarray | None = None,
    piano: RiferimentoPiano | None = None,
) -> TracciaMisura:
    """`frame_madre`: i PTS di tutti i frame del video, per estendere i punti fissi.

    `piano`: se c'è, i punti delle tracce sono già in metri su quel piano.
    """
    madri = {t.madre for t in tracce}
    if len(madri) != 1:
        raise ValueError("gli ingredienti di una misura devono venire dallo stesso video")
    if ricetta.orientata and orientamento is None and piano is None:
        raise ErroreOrientamento(f"{nome}: servono verso di corsa e verticale del video")

    # Un punto fisso vale in tutti i frame; fuori dal frame in cui è stato toccato la sua posizione
    # dipende dalla camera ferma, che è una dichiarazione.
    mobili = [t.pts for t in tracce if not t.fisso]
    if mobili:
        # I PTS di una traccia sono crescenti, senza doppioni: l'intersezione non deve ricontrollarlo.
        comuni = reduce(lambda a, b: np.intersect1d(a, b, assume_unique=True), mobili)
    else:
        comuni = np.asarray(frame_madre if frame_madre is not None else tracce[0].pts, dtype=np.int64)
    if any(t.fisso and len(t) == 0 for t in tracce):
        comuni = comuni[:0]
    indici = [
        np.zeros(len(comuni), dtype=np.int64) if t.fisso else np.searchsorted(t.pts, comuni) for t in tracce
    ]
    punti = [t.xy[i] for t, i in zip(tracce, indici, strict=True)]
    operazione = ricetta.operazione
    extra: list[Provenienza] = [] if piano is None else [piano.provenienza]
    lunghezza = "px" if piano is None else "m"

    if operazione is Operazione.DISTANZA:
        a, b = punti
        valori, validi = np.hypot(*(a - b).T), np.ones(len(comuni), dtype=bool)
        unita = lunghezza
    elif operazione is Operazione.ANGOLO:
        a, b, c = punti
        u, v = a - b, c - b
        # Con un punto sovrapposto al vertice l'angolo non esiste: dato assente, non zero.
        valori, validi, unita = _angolo(u, v), _lunghezza_positiva(u, v), "gradi"
    elif operazione is Operazione.ANGOLO_TRA_SEGMENTI:
        p1, p2, p3, p4 = punti
        u, v = p2 - p1, p4 - p3
        valori, validi, unita = _angolo(u, v), _lunghezza_positiva(u, v), "gradi"
    elif operazione is Operazione.DISTANZA_PUNTO_RETTA:
        p, a, b = punti
        retta, verso_p = b - a, p - a
        lunghezza_retta = np.hypot(*retta.T)
        # Senza retta (A e B coincidenti) la distanza non esiste: dato assente.
        validi = lunghezza_retta > 0
        vettoriale = retta[:, 0] * verso_p[:, 1] - retta[:, 1] * verso_p[:, 0]
        valori = np.abs(vettoriale) / np.where(validi, lunghezza_retta, 1.0)
        unita = lunghezza
    else:
        avanti, su = (piano.avanti, piano.su) if piano is not None else orientamento.assi(rotazione_gradi)
        verticale = piano.provenienza if piano is not None else orientamento.verticale_gradi.provenienza

        def componenti(w: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
            return w @ avanti, w @ su

        unita = "gradi"
        if operazione is Operazione.ANGOLO_CON_SEGNO:
            p1, p2, p3, p4 = punti
            (a1, s1), (a2, s2) = componenti(p2 - p1), componenti(p4 - p3)
            # Nel piano (avanti, su) la rotazione antioraria porta da "giù" verso "avanti".
            valori = np.degrees(np.arctan2(a1 * s2 - s1 * a2, a1 * a2 + s1 * s2))
            validi = _lunghezza_positiva(p2 - p1, p4 - p3)
        elif operazione is Operazione.INCLINAZIONE:
            p1, p2 = punti
            a, s = componenti(p2 - p1)
            riferimento = ricetta.parametri["riferimento"]
            if riferimento == "avanti":
                valori = np.degrees(np.arctan2(s, a))  # sopra l'orizzontale in avanti
            else:
                valori = np.degrees(np.arctan2(a, -s if riferimento == "giu" else s))
            validi = _lunghezza_positiva(p2 - p1)
            extra.append(verticale)
        else:
            p1, p2 = punti
            avanti_, alto = componenti(p2 - p1)
            valori = avanti_ if operazione is Operazione.DISTANZA_IN_AVANTI else alto
            validi, unita = np.ones(len(comuni), dtype=bool), lunghezza
            extra.append(verticale)  # l'orizzontale dipende dalla verticale

    # La provenienza di ogni valore: la più debole dei suoi punti (e del piano, della verticale).
    # Per tutti i frame insieme, come posto nell'ordine di forza.
    dichiarato = ORDINE_DI_FORZA.index(Provenienza.DICHIARATO)
    forza = np.full(len(comuni), max((ORDINE_DI_FORZA.index(p) for p in extra), default=0))
    for traccia, i in zip(tracce, indici, strict=True):
        if not len(traccia):
            continue
        proprie = traccia.forze[i]
        if traccia.fisso:  # fuori dal frame in cui è stato toccato vale per la camera ferma: dichiarato
            proprie = np.where(comuni != traccia.pts[0], np.maximum(proprie, dichiarato), proprie)
        forza = np.maximum(forza, proprie)
    provenienze = tuple(ORDINE_DI_FORZA[k] for k in forza[validi].tolist())
    return TracciaMisura(
        nome=nome,
        ricetta=ricetta,
        madre=madri.pop(),
        pts=comuni[validi],
        valori=valori[validi],
        unita=unita,
        piano="immagine" if piano is None else piano.nome,
        provenienze=provenienze,
    )
