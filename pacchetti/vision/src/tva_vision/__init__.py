"""Algoritmi sulle immagini: inseguimento, rilevamento LED, calibrazione. Lavorano su array NumPy."""

from tva_vision.inseguimento import Inseguitore, ParametriInseguimento, Passo, in_grigio
from tva_vision.marker import (
    DIZIONARI_ARUCO,
    TINTE,
    DefinizioneMarker,
    InseguitoreMarker,
    ParametriMarker,
    PassoMarker,
    Rilevamento,
    TipoMarker,
    foglio_aruco,
    rileva,
    vicino,
)
from tva_vision.ottica import (
    Bersaglio,
    RisultatoProfilo,
    TipoBersaglio,
    Vista,
    immagine_bersaglio,
    rileva_bersaglio,
    scegli_viste,
    stima_profilo,
)
from tva_vision.posa import PUNTI_HALPE26, StimatorePosa

__all__ = [
    "DIZIONARI_ARUCO",
    "PUNTI_HALPE26",
    "TINTE",
    "Bersaglio",
    "DefinizioneMarker",
    "Inseguitore",
    "InseguitoreMarker",
    "ParametriInseguimento",
    "ParametriMarker",
    "Passo",
    "PassoMarker",
    "Rilevamento",
    "RisultatoProfilo",
    "StimatorePosa",
    "TipoBersaglio",
    "TipoMarker",
    "Vista",
    "foglio_aruco",
    "immagine_bersaglio",
    "in_grigio",
    "rileva",
    "rileva_bersaglio",
    "scegli_viste",
    "stima_profilo",
    "vicino",
]
