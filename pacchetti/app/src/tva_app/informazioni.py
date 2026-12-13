"""La versione, la lingua e la finestra «Informazioni» (tavola AX: la riga della 2, la finestra della 1).

In fondo alla prima pagina c'è una riga sempre in vista: la versione, «Informazioni» e «Guida» a sinistra, la
lingua a destra. Con un lavoro aperto le stesse cose stanno nel menu ≡. La finestra dice che versione è, che
cosa fare se qualcosa non va, la licenza, le parti fatte da altri e dove sta il codice.
"""

from __future__ import annotations

import platform
from collections.abc import Callable
from typing import NamedTuple

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from tva_app.documenti import LICENZA, FinestraDocumento, documento
from tva_app.lingua import LINGUE, Dato
from tva_app.lingua_qt import lingua_in_uso
from tva_app.schermo import misura
from tva_app.tema import logo
from tva_app.versione import DI_PROVA, NOME, NOME_E_VERSIONE, VERSIONE
from tva_io.registro import percorso_registro

TITOLO_DELLA_LINGUA = Dato("Lingua · Language")
"""Nelle due lingue, sempre uguale: lo trova anche chi non legge quella in cui è partito il programma."""
COLORE_VERSIONE = "#FFB84D"
DIRITTI = "Copyright © 2026 Daniele Covino (K3IRON)."
DOVE_IL_CODICE = Dato('<a href="https://github.com/dancov73/tekna-lab">github.com/dancov73/tekna-lab</a>')
LARGHEZZA_DELLA_PAGINA = 1616
"""Quanto è larga al massimo la prima pagina: la riga in fondo comincia e finisce dove comincia e finisce
lei."""


class Parte(NamedTuple):
    """Una parte del programma fatta da altri."""

    nome: str
    serve_a: str
    licenza: str
    pacchetti: tuple[str, ...]
    """I pacchetti che la portano: una prova controlla che non ne manchi nessuno."""


PARTI = (
    Parte("Python", "il linguaggio del programma", "PSF", ()),
    Parte(
        "Qt 6, PySide6",
        "le finestre e i disegni",
        "LGPL 3",
        ("pyside6-essentials", "shiboken6"),
    ),
    Parte("PyAV", "leggere e scrivere i video", "BSD 3", ("av",)),
    Parte("FFmpeg", "i formati dei video, dentro PyAV", "LGPL 3 o successive", ()),
    Parte("x264, x265", "scrivere i video, dentro FFmpeg", "GPL 2 o successive", ()),
    Parte(
        "OpenCV",
        "immagini, marker, calibrazione",
        "Apache 2.0 (dentro, FFmpeg LGPL 2.1)",
        ("opencv-python-headless",),
    ),
    Parte(
        "ONNX Runtime",
        "la rete che riconosce il corpo",
        "MIT",
        ("onnxruntime",),
    ),
    Parte("FlatBuffers", "i file della rete", "Apache 2.0", ("flatbuffers",)),
    Parte("Protocol Buffers", "i file della rete", "BSD 3", ("protobuf",)),
    Parte("NumPy", "i calcoli", "BSD 3", ("numpy",)),
    Parte("OpenSim, Simbody", "scheletro e muscoli, in un programma a parte", "Apache 2.0", ("opensim",)),
    Parte("platformdirs", "le cartelle dei dati", "MIT", ("platformdirs",)),
    Parte(
        "keyring",
        "l'accesso a Dok nel portachiavi del computer",
        "MIT",
        ("keyring", "jaraco-classes", "jaraco-context", "jaraco-functools", "more-itertools", "jeepney"),
    ),
    Parte("cffi", "il portachiavi del computer", "MIT-0", ("cffi",)),
    Parte("cryptography", "il portachiavi del computer", "Apache 2.0 o BSD 3", ("cryptography",)),
    Parte("packaging", "i numeri di versione delle parti", "Apache 2.0 o BSD 2", ("packaging",)),
    Parte(
        "pycparser, SecretStorage, pywin32-ctypes",
        "il portachiavi del computer",
        "BSD 3",
        ("pycparser", "secretstorage", "pywin32-ctypes"),
    ),
    Parte("Rubik", "il carattere delle scritte", "SIL Open Font License 1.1", ()),
)


def dettagli() -> str:
    """Quello che serve a chi segue il programma, da incollare in un messaggio: la versione, il tipo di
    computer, la lingua. Nessun nome, nessun percorso."""
    return f"{NOME_E_VERSIONE}\n{platform.platform()} · {platform.machine()}\n{lingua_in_uso()}"


def _etichetta(testo: str, ruolo: str | None = None) -> QLabel:
    etichetta = QLabel(testo)
    if ruolo is not None:
        etichetta.setProperty("ruolo", ruolo)
    etichetta.setWordWrap(ruolo != "occhiello")
    return etichetta


def _pulsante(testo: str, azione: Callable[[], object]) -> QPushButton:
    pulsante = QPushButton(testo)
    pulsante.setAutoDefault(False)
    pulsante.clicked.connect(lambda: azione())
    return pulsante


class SceltaLingua(QWidget):
    """Le lingue del programma, una accanto all'altra: accesa quella in uso."""

    def __init__(self, scegli: Callable[[str], object]) -> None:
        super().__init__()
        riga = QHBoxLayout(self)
        riga.setContentsMargins(0, 0, 0, 0)
        riga.setSpacing(8)
        gruppo = QButtonGroup(self)
        self.pulsanti: dict[str, QPushButton] = {}
        for lingua, nome in LINGUE.items():
            pulsante = QPushButton(Dato(nome))
            pulsante.setCheckable(True)
            pulsante.setChecked(lingua == lingua_in_uso())
            pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            pulsante.setMinimumSize(84, 30)
            pulsante.clicked.connect(lambda _acceso, scelta=lingua: scegli(scelta))
            gruppo.addButton(pulsante)
            riga.addWidget(pulsante)
            self.pulsanti[lingua] = pulsante


class RigaInFondo(QWidget):
    """In fondo alla prima pagina, ferma mentre il resto scorre: versione, Informazioni, Guida, lingua."""

    def __init__(
        self,
        informazioni: Callable[[], object],
        guida: Callable[[], object],
        scegli_lingua: Callable[[str], object],
    ) -> None:
        super().__init__()
        self.setObjectName("riga_in_fondo")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(48)
        dentro = QWidget()
        dentro.setMaximumWidth(LARGHEZZA_DELLA_PAGINA)
        fuori = QHBoxLayout(self)
        fuori.setContentsMargins(24, 0, 24, 0)
        fuori.addStretch(1)
        fuori.addWidget(dentro, 100)
        fuori.addStretch(1)
        riga = QHBoxLayout(dentro)
        riga.setContentsMargins(0, 0, 0, 0)
        riga.setSpacing(12)
        self.versione = QLabel(Dato(f'{NOME} <b style="color:{COLORE_VERSIONE}">{VERSIONE}</b>'))
        riga.addWidget(self.versione)
        if DI_PROVA:
            di_prova = _etichetta("versione di prova", "tenue")
            di_prova.setWordWrap(False)
            riga.addWidget(di_prova)
        riga.addSpacing(6)
        self.informazioni = self._collegamento("Informazioni", informazioni)
        self.guida = self._collegamento("Guida", guida)
        riga.addWidget(self.informazioni)
        riga.addWidget(self.guida)
        riga.addStretch(1)
        lingua = QLabel(TITOLO_DELLA_LINGUA)
        lingua.setProperty("ruolo", "tenue")
        riga.addWidget(lingua)
        self.lingua = SceltaLingua(scegli_lingua)
        riga.addWidget(self.lingua)

    @staticmethod
    def _collegamento(testo: str, azione: Callable[[], object]) -> QPushButton:
        pulsante = QPushButton(testo)
        pulsante.setProperty("tipo", "collegamento")
        pulsante.setCursor(Qt.CursorShape.PointingHandCursor)
        pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        pulsante.clicked.connect(lambda: azione())
        return pulsante


class DialogoInformazioni(QDialog):
    """Che versione è, che cosa fare se qualcosa non va, la licenza."""

    def __init__(self, guida: Callable[[], object], genitore: QWidget | None = None) -> None:
        super().__init__(genitore)
        self.setWindowTitle("Informazioni su Tekna Lab")
        self.setFixedWidth(620)
        colonna = QVBoxLayout(self)
        colonna.setContentsMargins(22, 20, 22, 20)
        colonna.setSpacing(14)
        colonna.addLayout(self._testa())
        colonna.addWidget(self._se_qualcosa_non_va())
        colonna.addWidget(self._licenza())
        fondo = QHBoxLayout()
        self.pulsante_guida = _pulsante("Apri la guida", lambda: (self.accept(), guida()))
        chiudi = QPushButton("Chiudi")
        chiudi.setProperty("tipo", "primario")
        chiudi.setDefault(True)
        chiudi.clicked.connect(self.accept)
        fondo.addWidget(self.pulsante_guida)
        fondo.addStretch(1)
        fondo.addWidget(chiudi)
        colonna.addLayout(fondo)
        self.timer_copiati = QTimer(self)
        self.timer_copiati.setSingleShot(True)
        self.timer_copiati.setInterval(2500)
        self.timer_copiati.timeout.connect(lambda: self.copia.setText("Copia i dettagli"))

    def _testa(self) -> QHBoxLayout:
        marchio = QLabel()
        marchio.setPixmap(logo(60))
        versione = QLabel(f'Versione <span style="color:{COLORE_VERSIONE}">{VERSIONE}</span>')
        versione.setProperty("ruolo", "versione")
        testi = QVBoxLayout()
        testi.setSpacing(3)
        testi.addStretch(1)
        testi.addWidget(versione)
        if DI_PROVA:
            testi.addWidget(
                _etichetta("Versione di prova: se un numero non ti torna, fidati dei tuoi occhi e diccelo.")
            )
        testi.addStretch(1)
        testa = QHBoxLayout()
        testa.setSpacing(18)
        testa.addWidget(marchio, 0, Qt.AlignmentFlag.AlignVCenter)
        testa.addLayout(testi, 1)
        return testa

    @staticmethod
    def _riquadro(occhiello: str, *testi: str) -> tuple[QFrame, QHBoxLayout]:
        """Un riquadro con il suo titolo e i suoi testi, e la riga dei pulsanti da riempire."""
        riquadro = QFrame()
        riquadro.setProperty("ruolo", "riquadro")
        dentro = QVBoxLayout(riquadro)
        dentro.setContentsMargins(14, 12, 14, 14)
        dentro.setSpacing(8)
        dentro.addWidget(_etichetta(occhiello, "occhiello"))
        for testo in testi:
            dentro.addWidget(_etichetta(testo))
        pulsanti = QHBoxLayout()
        pulsanti.setSpacing(8)
        dentro.addLayout(pulsanti)
        return riquadro, pulsanti

    def _se_qualcosa_non_va(self) -> QFrame:
        riquadro, pulsanti = self._riquadro(
            "SE QUALCOSA NON VA",
            "«Copia i dettagli» prende la versione, il tipo di computer e la lingua, da incollare in un "
            "messaggio. Niente nomi e niente video.",
        )
        self.copia = _pulsante("Copia i dettagli", self._copia)
        self.cartella = _pulsante("Apri la cartella degli errori", self._apri_la_cartella)
        self.cartella.setToolTip(
            "Il file «tva.log» è quello da mandare: può contenere nomi di cartelle e di file, guardalo prima"
        )
        for pulsante in (self.copia, self.cartella):
            pulsanti.addWidget(pulsante)
        pulsanti.addStretch(1)
        return riquadro

    def _licenza(self) -> QFrame:
        riquadro, pulsanti = self._riquadro(
            "LICENZA",
            Dato(DIRITTI),
            "Programma libero, licenza GNU GPL versione 3 o successive: puoi usarlo, studiarlo, cambiarlo e "
            "passarlo ad altri. È senza garanzia.",
        )
        self.testo_licenza = _pulsante("Testo della licenza", self._apri_la_licenza)
        self.parti = _pulsante("Le parti fatte da altri…", lambda: DialogoParti(self).exec())
        self.codice = _pulsante("Dov'è il codice", self._dove_e_il_codice)
        for pulsante in (self.testo_licenza, self.parti, self.codice):
            pulsanti.addWidget(pulsante)
        pulsanti.addStretch(1)
        return riquadro

    def _copia(self) -> None:
        QGuiApplication.clipboard().setText(dettagli())
        self.copia.setText("Copiati ✓")
        self.timer_copiati.start()

    def _apri_la_cartella(self) -> None:
        cartella = percorso_registro().parent
        if not cartella.is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(cartella))):
            QMessageBox.information(
                self, "Cartella degli errori", f"Non sono riuscito ad aprirla. È qui:\n{cartella}"
            )

    def _apri_la_licenza(self) -> None:
        percorso = documento(LICENZA)
        if percorso is None:
            manca(self)
            return
        FinestraDocumento("Testo della licenza", percorso, self).exec()

    def _dove_e_il_codice(self) -> None:
        QMessageBox.information(
            self,
            "Dov'è il codice",
            f"Il codice di {NOME_E_VERSIONE} è pubblico, su GitHub: {DOVE_IL_CODICE}<br><br>"
            "Puoi leggerlo, cambiarlo e passarlo ad altri: la licenza te ne dà il diritto.",
        )


class DialogoParti(QDialog):
    """Che cosa Tekna Lab usa e non è suo, con le licenze."""

    def __init__(self, genitore: QWidget | None = None) -> None:
        super().__init__(genitore)
        self.setWindowTitle("Le parti fatte da altri")
        colonna = QVBoxLayout(self)
        colonna.setContentsMargins(18, 16, 18, 16)
        colonna.setSpacing(12)
        colonna.addWidget(_etichetta("Tekna Lab è fatto anche con il lavoro di altri. Grazie a tutti."))
        self.tabella = QTableWidget(len(PARTI), 3)
        self.tabella.setHorizontalHeaderLabels(["Che cosa", "A che cosa serve", "Licenza"])
        self.tabella.verticalHeader().hide()
        self.tabella.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabella.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.tabella.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tabella.setShowGrid(False)
        for riga, parte in enumerate(PARTI):
            for colonna_, testo in enumerate((Dato(parte.nome), parte.serve_a, parte.licenza)):
                self.tabella.setItem(riga, colonna_, QTableWidgetItem(testo))
        testata = self.tabella.horizontalHeader()
        testata.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        testata.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        testata.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        testata.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        colonna.addWidget(self.tabella, 1)
        colonna.addWidget(
            _etichetta(
                "Non fanno parte del programma, e li scarichi tu se ti servono: i pesi della rete RTMPose, "
                "il modello di Pose2Sim (BSD 3) e le braccia MoBL-ARMS. I pesi e le braccia usali solo per "
                "scopi non commerciali.",
                "tenue",
            )
        )
        chiudi = QPushButton("Chiudi")
        chiudi.setDefault(True)
        chiudi.clicked.connect(self.accept)
        fondo = QHBoxLayout()
        fondo.addStretch(1)
        fondo.addWidget(chiudi)
        colonna.addLayout(fondo)
        misura(self, 860, 700)


def manca(genitore: QWidget | None) -> None:
    QMessageBox.information(genitore, NOME, "In questa copia del programma quel documento non c'è.")
