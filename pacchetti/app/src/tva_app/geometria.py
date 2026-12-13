"""Coordinate: frame codificato ↔ immagine a schermo ↔ widget.

I punti si salvano nel frame così come è codificato (§11 della sessione 01); la rotazione del
video si applica solo a schermo. Convenzione dei pixel come OpenCV: il centro del primo pixel
in alto a sinistra è (0, 0), così la calibrazione stimata con OpenCV si applica senza scarti.

La rotazione è quella di FFmpeg: gradi in senso antiorario da applicare per la visualizzazione.
"""

from __future__ import annotations

import ctypes
from dataclasses import dataclass

import numpy as np
import shiboken6
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QPen, QPolygonF

from tva_core import quarti_di_giro

__all__ = [
    "Adattamento",
    "a_schermo",
    "da_schermo",
    "dimensioni_a_schermo",
    "penna_sottile",
    "quarti_di_giro",
    "ruota_immagine",
    "spezzata",
]

_spezzata_diretta: bool | None = None
"""Se si può scrivere nella memoria di un QPolygonF: None finché non si è provato."""


def _spezzata_in_memoria(x: np.ndarray, y: np.ndarray) -> QPolygonF:
    poligono = QPolygonF()
    poligono.resize(len(x))
    indirizzo = shiboken6.getCppPointer(poligono.data())[0]
    memoria = np.frombuffer((ctypes.c_double * (2 * len(x))).from_address(indirizzo), np.float64)
    memoria[0::2], memoria[1::2] = x, y
    return poligono


def penna_sottile(colore: QColor | str) -> QPen:
    """La penna per le curve fitte di punti (i segnali dei sensori): un pixel dello schermo, qualunque
    sia lo zoom. Con una penna anche poco più larga Qt costruisce il contorno di ogni tratto, e una
    curva rumorosa di qualche migliaio di punti costa cento volte di più."""
    penna = QPen(QColor(colore), 1)
    penna.setCosmetic(True)
    return penna


def spezzata(x: np.ndarray, y: np.ndarray) -> QPolygonF:
    """I punti (x, y) come spezzata da disegnare. Le curve dei sensori hanno centinaia di punti e si
    ridisegnano a ogni fotogramma: le coordinate si scrivono direttamente nella memoria del poligono
    (cento volte più veloce che creare un punto alla volta). Se questa versione di Qt non lo permette,
    lo si scopre alla prima spezzata e si torna a un punto alla volta."""
    global _spezzata_diretta
    x, y = np.asarray(x, dtype=np.float64), np.asarray(y, dtype=np.float64)
    if _spezzata_diretta is not False and len(x):
        try:
            poligono = _spezzata_in_memoria(x, y)
            if _spezzata_diretta is None:  # la prima volta si controlla il risultato
                ultimo = poligono[len(x) - 1]
                _spezzata_diretta = (
                    poligono.size() == len(x)
                    and (poligono[0].x(), poligono[0].y()) == (x[0], y[0])
                    and (ultimo.x(), ultimo.y()) == (x[-1], y[-1])
                )
            if _spezzata_diretta:
                return poligono
        except (AttributeError, TypeError, ValueError, RuntimeError):
            _spezzata_diretta = False
    return QPolygonF([QPointF(a, b) for a, b in zip(x.tolist(), y.tolist(), strict=True)])


def dimensioni_a_schermo(larghezza: int, altezza: int, quarti: int) -> tuple[int, int]:
    return (altezza, larghezza) if quarti % 2 else (larghezza, altezza)


def ruota_immagine(immagine: np.ndarray, quarti: int) -> np.ndarray:
    """np.rot90 ruota in senso antiorario come si vede a schermo."""
    return np.ascontiguousarray(np.rot90(immagine, k=quarti)) if quarti else immagine


def a_schermo(x: float, y: float, larghezza: int, altezza: int, quarti: int) -> tuple[float, float]:
    """Dal frame codificato (larghezza × altezza) all'immagine ruotata."""
    if quarti == 1:
        return y, larghezza - 1 - x
    if quarti == 2:
        return larghezza - 1 - x, altezza - 1 - y
    if quarti == 3:
        return altezza - 1 - y, x
    return x, y


def da_schermo(u: float, v: float, larghezza: int, altezza: int, quarti: int) -> tuple[float, float]:
    """Inversa di `a_schermo`: dall'immagine ruotata al frame codificato."""
    if quarti == 1:
        return larghezza - 1 - v, u
    if quarti == 2:
        return larghezza - 1 - u, altezza - 1 - v
    if quarti == 3:
        return v, altezza - 1 - u
    return u, v


@dataclass(frozen=True)
class Adattamento:
    """Immagine scalata per stare nel widget mantenendo le proporzioni, centrata."""

    scala: float
    scostamento_x: float
    scostamento_y: float

    @classmethod
    def calcola(cls, larghezza_img: int, altezza_img: int, larghezza_w: int, altezza_w: int) -> Adattamento:
        scala = min(larghezza_w / larghezza_img, altezza_w / altezza_img)
        return cls(scala, (larghezza_w - larghezza_img * scala) / 2, (altezza_w - altezza_img * scala) / 2)

    def a_widget(self, u: float, v: float) -> tuple[float, float]:
        return (u + 0.5) * self.scala + self.scostamento_x, (v + 0.5) * self.scala + self.scostamento_y

    def da_widget(self, wx: float, wy: float) -> tuple[float, float]:
        return (wx - self.scostamento_x) / self.scala - 0.5, (wy - self.scostamento_y) / self.scala - 0.5


class Inquadratura:
    """Zoom e spostamento sull'immagine a schermo.

    Si conserva il punto dell'immagine che sta al centro del widget e il fattore di zoom rispetto
    all'adattamento. A zoom 1 l'immagine è intera e centrata; lo stato resta tra un frame e l'altro.
    """

    ZOOM_MASSIMO = 16.0

    def __init__(self) -> None:
        self.zoom = 1.0
        self.centro: tuple[float, float] | None = None
        """Punto dell'immagine a schermo mostrato al centro del widget; None = centro dell'immagine."""

    def azzera(self) -> None:
        self.zoom, self.centro = 1.0, None

    def adattamento(
        self, larghezza_img: int, altezza_img: int, larghezza_w: int, altezza_w: int
    ) -> Adattamento:
        base = Adattamento.calcola(larghezza_img, altezza_img, larghezza_w, altezza_w)
        if self.zoom == 1.0 or self.centro is None:
            return base
        scala = base.scala * self.zoom
        u, v = self.centro
        return Adattamento(scala, larghezza_w / 2 - (u + 0.5) * scala, altezza_w / 2 - (v + 0.5) * scala)

    def imposta_zoom(self, zoom: float, dimensioni_img: tuple[int, int]) -> None:
        """Lo zoom (1: immagine intera) attorno al centro attuale o, se non c'è, al centro dell'immagine."""
        larghezza, altezza = dimensioni_img
        self.zoom = min(max(zoom, 1.0), self.ZOOM_MASSIMO)
        if self.centro is None:
            self.centro = (larghezza / 2 - 0.5, altezza / 2 - 0.5)
        self._limita(larghezza, altezza)

    def _limita(self, larghezza_img: int, altezza_img: int) -> None:
        if self.zoom <= 1.0:
            self.azzera()
            return
        u, v = self.centro
        self.centro = (min(max(u, -0.5), larghezza_img - 0.5), min(max(v, -0.5), altezza_img - 0.5))

    def zooma(
        self,
        fattore: float,
        wx: float,
        wy: float,
        dimensioni_img: tuple[int, int],
        dimensioni_w: tuple[int, int],
    ) -> None:
        """Ingrandisce di `fattore` tenendo fermo il punto dell'immagine sotto (wx, wy)."""
        prima = self.adattamento(*dimensioni_img, *dimensioni_w)
        u, v = prima.da_widget(wx, wy)
        self.zoom = min(max(self.zoom * fattore, 1.0), self.ZOOM_MASSIMO)
        nuova = Adattamento.calcola(*dimensioni_img, *dimensioni_w).scala * self.zoom
        larghezza_w, altezza_w = dimensioni_w
        self.centro = (u - (wx - larghezza_w / 2) / nuova, v - (wy - altezza_w / 2) / nuova)
        self._limita(*dimensioni_img)

    def sposta(
        self, dx: float, dy: float, dimensioni_img: tuple[int, int], dimensioni_w: tuple[int, int]
    ) -> None:
        """Trascina l'immagine di (dx, dy) pixel del widget."""
        if self.zoom <= 1.0:
            return
        scala = self.adattamento(*dimensioni_img, *dimensioni_w).scala
        u, v = self.centro or (dimensioni_img[0] / 2 - 0.5, dimensioni_img[1] / 2 - 0.5)
        self.centro = (u - dx / scala, v - dy / scala)
        self._limita(*dimensioni_img)
