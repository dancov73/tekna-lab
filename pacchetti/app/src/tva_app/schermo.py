"""Le finestre e lo schermo: nessuna finestra si apre più grande dello spazio che c'è.

Le misure delle finestre sono pensate per uno schermo grande. Un portatile da 1920 × 1080 con le scritte di
Windows al 125 o al 150% ha, per i programmi, 1536 × 824 o 1280 × 672 punti: una finestra più grande si
aprirebbe con i pulsanti in basso fuori dallo schermo o sotto la barra delle applicazioni. Su Linux il
gestore delle finestre la riporta dentro da solo, su Windows no.
"""

from __future__ import annotations

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication, QWidget

LARGHEZZA, ALTEZZA = 1600, 960
"""La misura della finestra principale quando lo schermo la contiene."""
BORDI_L, BORDI_A = 40, 80
"""Quanto si lascia intorno a una finestra: la barra del titolo, i bordi e un po' d'aria."""


def spazio_libero(finestra: QWidget) -> QRect | None:
    """Lo spazio dello schermo della finestra, tolta la barra delle applicazioni; None se non si sa."""
    schermo = finestra.screen() or QApplication.primaryScreen()
    return schermo.availableGeometry() if schermo is not None else None


def entra_nello_schermo(larghezza_libera: int, altezza_libera: int) -> bool:
    """La finestra principale, alla sua misura, sta nello spazio libero dello schermo?"""
    return larghezza_libera >= LARGHEZZA and altezza_libera >= ALTEZZA + BORDI_A // 2


def schermo_piccolo(finestra: QWidget) -> bool:
    """La finestra principale è più stretta della sua misura, o lo è lo schermo: un portatile, o le scritte
    di Windows al 125 o al 150%. Lì il pannello di destra parte stretto e il resto va al video."""
    libero = spazio_libero(finestra)
    larghezza = finestra.width() if libero is None else min(finestra.width(), libero.width())
    return larghezza < LARGHEZZA


def mostra(finestra: QWidget) -> None:
    """La finestra principale alla sua misura, o a tutto schermo se lo schermo è più piccolo."""
    libero = spazio_libero(finestra)
    if libero is not None and not entra_nello_schermo(libero.width(), libero.height()):
        finestra.showMaximized()
        return
    finestra.resize(LARGHEZZA, ALTEZZA)
    finestra.show()


def misura_che_entra(larghezza: int, altezza: int, libero: QRect | None) -> tuple[int, int]:
    if libero is None:
        return larghezza, altezza
    return (
        max(1, min(larghezza, libero.width() - BORDI_L)),
        max(1, min(altezza, libero.height() - BORDI_A)),
    )


def misura(finestra: QWidget, larghezza: int, altezza: int) -> None:
    """Al posto di `resize` per una finestra che si apre: la sua misura, o quella che entra nello schermo."""
    finestra.resize(*misura_che_entra(larghezza, altezza, spazio_libero(finestra)))
