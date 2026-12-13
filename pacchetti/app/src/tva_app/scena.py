"""La scena su un'altra finestra: il video (e il 3D) staccati dai comandi.

Con due schermi, il video e la vista 3D possono stare grandi su uno, con gli strumenti per segnare, e
sull'altro restano i passi, il pannello, i grafici e la linea del tempo. La scena è la stessa area del
video di sempre, spostata qui: non una copia. Chiudere questa finestra la riporta al suo posto.

La finestra principale ci mette dentro la barra degli strumenti e le viste, e le riprende
(`tva_app.finestra`); qui ci sono solo il contenitore e una riga in fondo, con riproduzione, fotogramma
e il pulsante per tornare.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from tva_app.schermo import misura


class FinestraScena(QWidget):
    """Il video, il 3D e gli strumenti in una finestra a parte, da mettere su un secondo schermo."""

    def __init__(self, genitore: QWidget, al_riporta: Callable[[], None], al_riproduci: Callable[[], None]):
        super().__init__(genitore, Qt.WindowType.Window)
        self.setWindowTitle("Tekna Lab — scena")
        self.setObjectName("centro")
        self.al_riporta = al_riporta
        self._contenuto: list[QWidget] = []
        colonna = QVBoxLayout(self)
        colonna.setContentsMargins(0, 0, 0, 0)
        colonna.setSpacing(0)
        self.riga = QHBoxLayout()
        self.riga.setContentsMargins(0, 0, 0, 0)
        self.riga.setSpacing(0)
        colonna.addLayout(self.riga, 1)
        barra = QFrame()
        barra.setObjectName("barra_scena")
        in_fondo = QHBoxLayout(barra)
        in_fondo.setContentsMargins(12, 6, 12, 6)
        self.play = QPushButton("▶")
        self.play.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.play.setProperty("tipo", "primario")
        self.play.setFixedWidth(44)
        self.play.setToolTip("Riproduci / pausa (barra spaziatrice)")
        self.play.clicked.connect(lambda: al_riproduci())
        self.posizione = QLabel()
        self.riporta = QPushButton("Riporta la scena nella finestra dei comandi")
        self.riporta.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.riporta.setToolTip(
            "Il video e il 3D tornano al loro posto, nella finestra con i passi e i grafici"
        )
        self.riporta.clicked.connect(lambda: al_riporta())
        in_fondo.addWidget(self.play)
        in_fondo.addSpacing(8)
        in_fondo.addWidget(self.posizione, 1)
        in_fondo.addWidget(self.riporta)
        colonna.addWidget(barra)
        misura(self, 1280, 760)

    def metti(self, strumenti: QWidget, viste: QWidget) -> None:
        """Gli strumenti a sinistra e le viste accanto, a tutta finestra. Se dentro c'era la scena di
        prima (un'altra prova, un'altra camera), quella si butta."""
        for vecchio in self._contenuto:
            if vecchio not in (strumenti, viste):
                vecchio.setParent(None)
                vecchio.deleteLater()
        self.riga.addWidget(strumenti)
        self.riga.addWidget(viste, 1)
        self._contenuto = [strumenti, viste]
        strumenti.show()
        viste.show()

    def lascia(self) -> None:
        """La finestra principale si riprende quello che c'era dentro: qui non resta niente."""
        self._contenuto = []

    def closeEvent(self, evento: QCloseEvent) -> None:
        """Chiuderla non butta via il video: lo riporta nella finestra dei comandi."""
        evento.ignore()
        self.al_riporta()
