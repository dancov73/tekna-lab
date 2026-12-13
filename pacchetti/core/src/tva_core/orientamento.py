"""Orientamento di un video: verso di corsa e verticale vera (sessione 02, §8).

Servono agli angoli con segno e alle inclinazioni. Si dichiarano come si vedono a schermo e
si convertono nel frame codificato, dove stanno i punti (x a destra, y in basso).

- Il verso di corsa è una convenzione: fissa il segno, non entra nella provenienza delle misure.
- La verticale è un riferimento fisico: le inclinazioni ereditano la sua provenienza. Finché non
  c'è la calibrazione di scena (entità 9) è quella dello schermo, dichiarando la camera in bolla.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from tva_core.provenienza import Provenienza, Valore

CAMERA_IN_BOLLA = "camera in bolla: verticale dello schermo"


class Verso(StrEnum):
    DESTRA = "destra"
    """L'atleta corre verso destra dello schermo."""
    SINISTRA = "sinistra"


def quarti_di_giro(rotazione_gradi: int) -> int:
    """Rotazione antioraria di visualizzazione in quarti di giro (0-3); le altre si ignorano."""
    gradi = rotazione_gradi % 360
    return gradi // 90 if gradi % 90 == 0 else 0


def vettore_da_schermo(u: float, v: float, quarti: int) -> tuple[float, float]:
    """Una direzione vista a schermo, riportata nel frame codificato."""
    if quarti == 1:
        return -v, u
    if quarti == 2:
        return -u, -v
    if quarti == 3:
        return v, -u
    return u, v


@dataclass(frozen=True)
class Orientamento:
    verso: Valore[Verso]
    verticale_gradi: Valore[float]
    """Di quanto la verticale vera è ruotata in senso orario rispetto a quella dello schermo."""

    @classmethod
    def dichiarato(cls, verso: Verso) -> Orientamento:
        """Verso dichiarato dal coach, camera in bolla."""
        return cls(
            Valore(verso, Provenienza.DICHIARATO), Valore(0.0, Provenienza.DICHIARATO, CAMERA_IN_BOLLA)
        )

    def assi(self, rotazione_gradi: int) -> tuple[np.ndarray, np.ndarray]:
        """Versori "avanti" e "su" nel frame codificato."""
        teta = math.radians(self.verticale_gradi.valore)
        su = (math.sin(teta), -math.cos(teta))  # a schermo, con y in basso
        destra = (math.cos(teta), math.sin(teta))
        avanti = destra if self.verso.valore is Verso.DESTRA else (-destra[0], -destra[1])
        quarti = quarti_di_giro(rotazione_gradi)
        return np.array(vettore_da_schermo(*avanti, quarti)), np.array(vettore_da_schermo(*su, quarti))
