"""I documenti che stanno con il programma, da leggere senza uscirne: la guida e il testo della licenza.

La guida è il manuale in italiano; in inglese è la guida breve, con il manuale a un clic. La finestra resta
aperta accanto al lavoro: a sinistra l'indice, in alto la ricerca.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QTextCursor, QTextDocument, QTextFormat
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from tva_app.lingua import DI_PARTENZA, Dato
from tva_app.schermo import misura
from tva_app.tema import BORDO_CONTROLLO, RISORSE

MANUALE = "tekna-lab-manuale.md"
GUIDA_BREVE = "tekna-lab-quick-guide.md"
LICENZA = "LICENSE"
LIVELLI_DELL_INDICE = (2, 3)
"""I titoli che vanno nell'indice: i capitoli e i loro paragrafi."""


def documento(nome: str) -> Path | None:
    """Dove sta un documento: fra le risorse del programma installato, o nella cartella del progetto."""
    progetto = Path(__file__).resolve().parents[4]
    for cartella in (RISORSE / "documenti", *([progetto] if (progetto / "pacchetti").is_dir() else [])):
        if (cartella / nome).is_file():
            return cartella / nome
    return None


def guida_della_lingua(lingua: str) -> str:
    return MANUALE if lingua == DI_PARTENZA else GUIDA_BREVE


class FinestraDocumento(QDialog):
    """Un documento da leggere, con l'indice dei titoli e la ricerca. Il suo testo non si traduce."""

    def __init__(self, titolo: str, percorso: Path, genitore: QWidget | None = None) -> None:
        super().__init__(genitore)
        self.setWindowTitle(titolo)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.percorso = percorso
        self.indice = QListWidget()
        self.indice.setFixedWidth(270)
        self.indice.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.indice.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.indice.itemClicked.connect(self._vai_al_titolo)
        self.testo = QTextBrowser()
        self.testo.setOpenExternalLinks(True)
        self.cerca = QLineEdit()
        self.cerca.setPlaceholderText("Cerca…")
        self.cerca.setClearButtonEnabled(True)
        self.cerca.setFixedWidth(270)
        self.cerca.returnPressed.connect(self.cerca_ancora)
        self.cerca.textEdited.connect(lambda _testo: self._cerca_da_capo())
        self.esito = QLabel()
        self.esito.setProperty("ruolo", "tenue")
        self.in_testa = QHBoxLayout()
        self.in_testa.addWidget(self.cerca)
        self.in_testa.addWidget(self.esito)
        self.in_testa.addStretch(1)
        corpo = QHBoxLayout()
        corpo.setSpacing(12)
        corpo.addWidget(self.indice)
        corpo.addWidget(self.testo, 1)
        colonna = QVBoxLayout(self)
        colonna.setContentsMargins(16, 14, 16, 16)
        colonna.setSpacing(10)
        colonna.addLayout(self.in_testa)
        colonna.addLayout(corpo, 1)
        self.leggi(percorso)
        misura(self, 1120 if self.indice.count() > 1 else 660, 820)

    def leggi(self, percorso: Path) -> None:
        """Un altro documento nella stessa finestra."""
        self.percorso = percorso
        scritto = percorso.read_text(encoding="utf-8")
        self.testo.document().setDefaultStyleSheet("a { color: #4FB3F0; }")
        if percorso.suffix == ".md":
            self.testo.setMarkdown(scritto)
        else:
            self.testo.setPlainText(scritto)
        self._allarga_le_righe()
        self._riempi_indice()
        self.esito.clear()
        self.testo.moveCursor(QTextCursor.MoveOperation.Start)

    def _allarga_le_righe(self) -> None:
        """Le tabelle larghe quanto la pagina, con un po' d'aria nelle celle."""
        for riquadro in self.testo.document().rootFrame().childFrames():
            formato = riquadro.frameFormat().toTableFormat()
            if formato.isValid():
                formato.setCellPadding(5)
                formato.setCellSpacing(0)
                formato.setBorderCollapse(True)
                formato.setBorderBrush(QColor(BORDO_CONTROLLO))
                formato.setProperty(QTextFormat.Property.FrameTopMargin, 6)
                formato.setProperty(QTextFormat.Property.FrameBottomMargin, 10)
                riquadro.setFrameFormat(formato)

    def _riempi_indice(self) -> None:
        self.indice.clear()
        blocco = self.testo.document().begin()
        while blocco.isValid():
            livello = blocco.blockFormat().headingLevel()
            if livello in LIVELLI_DELL_INDICE:
                rientro = "    " * (livello - LIVELLI_DELL_INDICE[0])
                voce = QListWidgetItem(Dato(rientro + blocco.text()))
                voce.setData(Qt.ItemDataRole.UserRole, blocco.position())
                self.indice.addItem(voce)
            blocco = blocco.next()
        self.indice.setVisible(self.indice.count() > 1)

    def _vai_al_titolo(self, voce: QListWidgetItem) -> None:
        cursore = QTextCursor(self.testo.document())
        cursore.setPosition(voce.data(Qt.ItemDataRole.UserRole))
        self.testo.setTextCursor(cursore)
        barra = self.testo.verticalScrollBar()
        barra.setValue(barra.value() + self.testo.cursorRect(cursore).top() - 6)

    def _cerca_da_capo(self) -> None:
        """Mentre si scrive si riparte da dove si è, non dal posto trovato con mezza parola."""
        cursore = self.testo.textCursor()
        cursore.setPosition(cursore.selectionStart())
        self.testo.setTextCursor(cursore)
        self.esito.clear()
        if len(self.cerca.text().strip()) >= 3:
            self.cerca_ancora()

    def cerca_ancora(self) -> bool:
        """Il prossimo posto in cui c'è quella parola; arrivati in fondo si riparte dall'inizio."""
        parola = self.cerca.text().strip()
        if not parola:
            return False
        if self.testo.find(parola, QTextDocument.FindFlag(0)):
            self.esito.clear()
            return True
        com_era = self.testo.textCursor()
        self.testo.moveCursor(QTextCursor.MoveOperation.Start)
        trovata = self.testo.find(parola, QTextDocument.FindFlag(0))
        if not trovata:
            self.testo.setTextCursor(com_era)
        self.esito.setText("Ricomincia dall'inizio" if trovata else "Non c'è")
        return trovata


class FinestraGuida(FinestraDocumento):
    """La guida nella lingua dello schermo; dalla guida breve si passa al manuale e si torna."""

    def __init__(self, percorso: Path, genitore: QWidget | None = None) -> None:
        super().__init__("Guida di Tekna Lab", percorso, genitore)
        manuale = documento(MANUALE)
        self.altra = QPushButton("Il manuale completo, in italiano")
        self.altra.setVisible(percorso.name == GUIDA_BREVE and manuale is not None)
        self.altra.clicked.connect(self._cambia)
        self.in_testa.addWidget(self.altra)

    def _cambia(self) -> None:
        al_manuale = self.percorso.name == GUIDA_BREVE
        altro = documento(MANUALE if al_manuale else GUIDA_BREVE)
        if altro is not None:
            self.leggi(altro)
            self.altra.setText("Torna alla guida breve" if al_manuale else "Il manuale completo, in italiano")
