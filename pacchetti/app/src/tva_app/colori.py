"""Colori comuni a linea del tempo, grafici e video: gli appoggi del piede destro e sinistro e il volo,
e di chi è un punto.

Come nell'analisi del cammino e della corsa: destro verde, sinistro rosso.
"""

from __future__ import annotations

from PySide6.QtGui import QColor

COLORE_LATO = {"dx": QColor(70, 190, 100), "sx": QColor(230, 80, 80)}
COLORE_VOLO = QColor(150, 150, 160)
FONTI_APPOGGI = {
    "nessuna": "non mostrare",
    "eventi": "dagli eventi segnati",
    "imu": "dagli IMU dei piedi",
    "entrambi": "eventi e IMU, a confronto",
}
"""Da dove vengono gli appoggi da mostrare: la scelta della scheda Eventi."""


def colore_lato(lato: str | None) -> QColor:
    return COLORE_LATO.get(lato or "", COLORE_VOLO)


COLORE_TUO = QColor(255, 153, 0)
COLORE_AUTOMATICO = QColor(79, 179, 240)
COLORE_STIMATO = QColor(175, 175, 175)
COLORE_DA_CONTROLLARE = QColor(255, 221, 0)
"""I punti sul video, nell'elenco e sulla linea del tempo: arancione quelli segnati dal coach, azzurro
quelli trovati in automatico, grigio quelli stimati perché nascosti o incerti, giallo quelli che stanno
in un tratto da controllare."""

COLORI_FRECCE = {
    "v": QColor(255, 255, 255),
    "a": QColor(183, 156, 255),
    "imu": QColor(255, 120, 200),
    "F": QColor(255, 70, 70),
    "inc": QColor(255, 120, 200),
    "rot": QColor(255, 190, 110),
    "inc_video": QColor(235, 235, 235),
    "rot_video": QColor(235, 235, 235),
    "fr": QColor(255, 138, 61),
    "fr_imu": QColor(235, 235, 235),
}
"""Le frecce sui punti: bianca la velocità, viola l'accelerazione ricavata dal video, rosa quella del
sensore, rossa la forza sul centro di massa. Gli stessi colori nelle curve sotto il video. Di un sensore
allineato: rosa la barretta dell'inclinazione, arancio chiaro la rotazione; bianche le curve dello
stesso pezzo di corpo dal video. Arancione la frenata del piede a ogni appoggio: la freccia sul video
e, sotto, la punta dell'impatto colorata nella curva (bianca) della sua accelerazione in avanti."""
COLORI_MUSCOLI = tuple(
    QColor(esadecimale) for esadecimale in ("#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#9085e9")
)
"""Le curve dei muscoli del modello, sotto il video: sei colori, uno per muscolo scelto, che resta suo
finché è scelto. Sono stati scelti perché si distinguano fra loro sul fondo scuro delle corsie anche per
chi non vede bene i colori, e lasciano fuori il verde e il rosso, che sono gli appoggi destro e sinistro."""
COLORI_FRECCE.update({f"m{posto}": colore for posto, colore in enumerate(COLORI_MUSCOLI)})
COLORI_FRECCE.update(
    {f"g{posto}": colore for posto, colore in enumerate((*COLORI_MUSCOLI[3:], *COLORI_MUSCOLI[:3]))}
)
"""Le curve degli angoli del modello (anca, ginocchio, caviglia, spalla, gomito), nella loro corsia: la
stessa serie, cominciando dagli ultimi tre colori."""
COLORE_FERMO = QColor(120, 220, 160)
"""Il fermo in piedi, sulla linea del tempo e nei grafici: lì l'inclinazione dei sensori vale zero."""
COLORE_SENSORE = QColor(255, 120, 200)
"""Il quadratino di un sensore sul corpo: rosa come la sua freccia."""
