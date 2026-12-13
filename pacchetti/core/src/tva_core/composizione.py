"""Quali camere si vedono in un istante del montaggio, e come stanno nel fotogramma.

Due modi di usare più camere:

- **in fila lungo la pista**: ognuna riprende un tratto, una dopo l'altra. In ogni istante se ne vede
  una sola; si passa alla successiva nel suo cambio (automatico o scelto a mano).
- **stessa scena da un altro angolo**: riprendono lo stesso momento. Si vedono insieme a quella in fila.

Con la vista automatica: una camera a tutto schermo, due affiancate, da tre in su in griglia (al
massimo quattro). Un pezzo può chiedere una sola camera, le camere affiancate, una grande e le altre
piccole nell'angolo, o la griglia.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property

import numpy as np

from tva_core.montaggio import Disposizione, Vista

MASSIMO_CAMERE = 4


class Ruolo(StrEnum):
    IN_FILA = "in fila lungo la pista"
    ANGOLO = "stessa scena, altro angolo"


@dataclass(frozen=True)
class CameraNelTempo:
    id: str
    tempi_s: np.ndarray
    """Il tempo della sessione di ogni fotogramma, crescente."""
    ruolo: Ruolo = Ruolo.IN_FILA
    ordine: float = 0.0
    """Per le camere in fila: dove sta lungo la pista (metri, o il numero della camera)."""

    # Calcolati una volta: si chiedono per ogni pixel del montaggio e per ogni fotogramma esportato.
    @cached_property
    def periodo_s(self) -> float:
        return float(np.median(np.diff(self.tempi_s))) if len(self.tempi_s) > 1 else 1 / 30

    @cached_property
    def inizio_s(self) -> float:
        return float(self.tempi_s[0]) - self.periodo_s / 2

    @cached_property
    def fine_s(self) -> float:
        return float(self.tempi_s[-1]) + self.periodo_s / 2

    def copre(self, t: float) -> bool:
        return self.inizio_s <= t <= self.fine_s

    def frame_al(self, t: float) -> int:
        """Il fotogramma che si vede nell'istante: l'ultimo cominciato (ai bordi, il primo o l'ultimo)."""
        indice = int(np.searchsorted(self.tempi_s, t + 1e-9, side="right")) - 1
        return min(max(indice, 0), len(self.tempi_s) - 1)


@dataclass(frozen=True)
class Inquadratura:
    disposizione: Disposizione
    """Mai automatica: una camera, affiancate, una grande e una piccola, griglia."""
    camere: tuple[str, ...]


def camera_in_fila(t: float, camere: Sequence[CameraNelTempo], cambi: Mapping[str, float]) -> str | None:
    """Quale camera in fila si vede nell'istante: l'ultima, lungo la pista, il cui cambio è passato.

    `cambi`: da quando si vede ogni camera (la prima della fila si vede da subito). Se la camera
    scelta così non riprende quell'istante, vale la più vicina che lo riprende."""
    fila = sorted((c for c in camere if c.ruolo is Ruolo.IN_FILA), key=lambda c: c.ordine)
    if not fila:
        return None
    scelta = fila[0]
    for camera in fila[1:]:
        if t >= cambi.get(camera.id, camera.inizio_s):
            scelta = camera
    if scelta.copre(t):
        return scelta.id
    vicine = [c for c in fila if c.copre(t)]
    if not vicine:
        return scelta.id
    return min(vicine, key=lambda c: abs(c.ordine - scelta.ordine)).id


def inquadratura(
    t: float, camere: Sequence[CameraNelTempo], cambi: Mapping[str, float], vista: Vista | None = None
) -> Inquadratura:
    """Le camere da mostrare nell'istante e come disporle."""
    vista = vista or Vista()
    per_id = {c.id: c for c in camere}
    fila = camera_in_fila(t, camere, cambi)
    angoli = [c.id for c in camere if c.ruolo is Ruolo.ANGOLO and c.copre(t)]
    automatiche = [*([fila] if fila is not None else []), *angoli] or [camere[0].id]
    automatiche = automatiche[:MASSIMO_CAMERE]
    scelte = [c for c in vista.camere if c in per_id]
    if vista.disposizione is Disposizione.UNA and scelte:
        return Inquadratura(Disposizione.UNA, (scelte[0],))
    if vista.disposizione is Disposizione.RIQUADRO:
        grande = scelte[0] if scelte else automatiche[0]
        piccole = [c for c in automatiche if c != grande] or [c for c in per_id if c != grande][:1]
        return Inquadratura(Disposizione.RIQUADRO, (grande, *piccole[: MASSIMO_CAMERE - 1]))
    if vista.disposizione in (Disposizione.AFFIANCATE, Disposizione.GRIGLIA):
        tutte = [c.id for c in camere if c.copre(t)] or automatiche
        return Inquadratura(vista.disposizione, tuple(tutte[:MASSIMO_CAMERE]))
    if len(automatiche) == 1:
        return Inquadratura(Disposizione.UNA, tuple(automatiche))
    disposizione = Disposizione.AFFIANCATE if len(automatiche) == 2 else Disposizione.GRIGLIA
    return Inquadratura(disposizione, tuple(automatiche))


def riquadri(
    disposizione: Disposizione, n: int, larghezza: float, altezza: float
) -> list[tuple[float, float, float, float]]:
    """Dove va ogni camera nell'area del video (x, y, larghezza, altezza); l'immagine ci sta dentro
    con le sue proporzioni."""
    if disposizione is Disposizione.UNA or n == 1:
        return [(0.0, 0.0, larghezza, altezza)]
    if disposizione is Disposizione.AFFIANCATE and n == 2:
        return [(0.0, 0.0, larghezza / 2, altezza), (larghezza / 2, 0.0, larghezza / 2, altezza)]
    if disposizione is Disposizione.RIQUADRO:
        terzo_w, terzo_h = larghezza / 3, altezza / 3
        margine = altezza / 30
        piccoli = [
            (larghezza - terzo_w - margine, altezza - (k + 1) * (terzo_h + margine), terzo_w, terzo_h)
            for k in range(n - 1)
        ]
        return [(0.0, 0.0, larghezza, altezza), *piccoli]
    mezza_w, mezza_h = larghezza / 2, altezza / 2
    griglia = [(0.0, 0.0), (mezza_w, 0.0), (0.0, mezza_h), (mezza_w, mezza_h)]
    return [(x, y, mezza_w, mezza_h) for x, y in griglia[:n]]
