"""La pagina senza una prova aperta: prima il tipo di analisi, poi che cosa aprire.

Le tessere vengono da `tva_core.tipi`: un tipo non ancora pronto si vede spento, con scritto «più avanti».
L'ultimo tipo scelto resta nelle impostazioni del programma ed è quello delle sessioni nuove, anche quando
si aprono dal menu o dalla riga di comando senza passare da qui. Una sessione salvata ha già il suo.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import QSettings, QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from tva_app.tema import ARANCIONE, icona, logo, ridisegna
from tva_core import ANALISI_LIBERA, GRUPPI_DI_ANALISI, TIPI_DI_ANALISI, TipoAnalisi, tipo_di_analisi
from tva_core.libreria_scene import ScenaDellaLibreria

ULTIMO_TIPO = "tipo/ultimo"
"""Nelle impostazioni del programma: la chiave dell'ultimo tipo scelto."""
COLONNE = 4
LATO_FIGURA = 30
NON_ANCORA = "più avanti"

type Apertura = tuple[str, str, Callable[[], object]]
"""Un modo di aprire: testo, tasti, azione."""


def tipo_per_le_nuove() -> str:
    """Il tipo delle sessioni nuove: l'ultimo scelto, se si può ancora scegliere; se no l'analisi libera."""
    chiave = QSettings().value(ULTIMO_TIPO, ANALISI_LIBERA, type=str)
    tipo = tipo_di_analisi(chiave)
    return chiave if tipo is not None and tipo.pronto else ANALISI_LIBERA


def ricorda_tipo(chiave: str) -> None:
    QSettings().setValue(ULTIMO_TIPO, chiave)


def _etichetta(testo: str = "", ruolo: str | None = None, a_capo: bool = False) -> QLabel:
    etichetta = QLabel(testo)
    if ruolo is not None:
        etichetta.setProperty("ruolo", ruolo)
    etichetta.setWordWrap(a_capo)
    return etichetta


class Tessera(QPushButton):
    """Un tipo di analisi da scegliere: la figura, il nome, che cosa guarda."""

    def __init__(self, tipo: TipoAnalisi) -> None:
        super().__init__()
        self.tipo = tipo
        self.setProperty("tessera", "tipo")
        self.setCheckable(True)
        self.setEnabled(tipo.pronto)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMinimumWidth(185)
        self.setFixedHeight(74)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(tipo.nome)
        self.setToolTip(tipo.guarda if tipo.pronto else f"{tipo.guarda}: non si può ancora scegliere")
        self.figura = QLabel()
        self.figura.setFixedSize(LATO_FIGURA, LATO_FIGURA)
        self.nome = _etichetta(tipo.nome, "nome_tipo", a_capo=True)
        self.sotto = _etichetta(tipo.guarda if tipo.pronto else NON_ANCORA, "tenue", a_capo=True)
        testi = QVBoxLayout()
        testi.setSpacing(2)
        testi.addStretch(1)
        testi.addWidget(self.nome)
        testi.addWidget(self.sotto)
        testi.addStretch(1)
        riga = QHBoxLayout(self)
        riga.setContentsMargins(14, 6, 12, 6)
        riga.setSpacing(12)
        riga.addWidget(self.figura)
        riga.addLayout(testi, 1)
        for etichetta in (self.figura, self.nome, self.sotto):  # il clic è della tessera
            etichetta.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.toggled.connect(self._colora)
        self._colora(False)

    def _colora(self, scelta: bool) -> None:
        figura = icona(f"tipo_{self.tipo.chiave}", ARANCIONE if scelta else "#CFCFCF", LATO_FIGURA)
        modo = QIcon.Mode.Normal if self.tipo.pronto else QIcon.Mode.Disabled
        self.figura.setPixmap(figura.pixmap(QSize(LATO_FIGURA, LATO_FIGURA), modo))
        self.nome.setProperty("scelta", "si" if scelta else "no")
        ridisegna(self.nome)


class Benvenuto(QWidget):
    """«Che analisi fai?»: le tessere dei tipi a gruppi, e accanto che cosa serve e che cosa aprire. Sotto, se
    c'è, una riga che resta ferma mentre il resto scorre."""

    def __init__(
        self,
        apri: Sequence[Apertura],
        riprendi: Apertura,
        scene: Callable[[str], Sequence[ScenaDellaLibreria]] | None = None,
        in_fondo: QWidget | None = None,
    ) -> None:
        super().__init__()
        self._scene_del_tipo = scene
        """Le scene della libreria di un tipo: quelle da proporre per la prova."""
        self.in_fondo = in_fondo
        scorre = QScrollArea()
        scorre.setWidgetResizable(True)
        scorre.setFrameShape(QFrame.Shape.NoFrame)
        pagina = QWidget()
        pagina.setObjectName("benvenuto")
        riga = QHBoxLayout(pagina)
        riga.setContentsMargins(24, 14, 24, 10)
        riga.setSpacing(28)
        riga.addStretch(1)
        riga.addWidget(self._tipi(), 100)
        riga.addWidget(self._aperture(apri, riprendi))
        riga.addStretch(1)
        scorre.setWidget(pagina)
        tutto = QVBoxLayout(self)
        tutto.setContentsMargins(0, 0, 0, 0)
        tutto.setSpacing(0)
        tutto.addWidget(scorre, 1)
        if in_fondo is not None:
            tutto.addWidget(in_fondo)
        self.scegli(tipo_per_le_nuove(), ricorda=False)

    # ----------------------------------------------------------------------- costruzione

    def _tipi(self) -> QWidget:
        blocco = QWidget()
        blocco.setMaximumWidth(1180)
        colonna = QVBoxLayout(blocco)
        colonna.setContentsMargins(0, 0, 0, 0)
        colonna.setSpacing(6)
        marchio = QLabel()
        marchio.setPixmap(logo(40))
        testi = QVBoxLayout()
        testi.setSpacing(0)
        testi.addWidget(_etichetta("Che analisi fai?", "benvenuto"))
        testi.addWidget(
            _etichetta(
                "Scegli il tipo, poi apri la prova: il programma propone gli eventi da segnare e le "
                "misure di quel tipo. Si cambia quando vuoi, in alto accanto al nome della sessione.",
                "tenue",
                a_capo=True,
            )
        )
        testa = QHBoxLayout()
        testa.setSpacing(14)
        testa.addWidget(marchio, 0, Qt.AlignmentFlag.AlignVCenter)
        testa.addLayout(testi, 1)
        colonna.addLayout(testa)
        griglia = QGridLayout()
        griglia.setHorizontalSpacing(12)
        griglia.setVerticalSpacing(6)
        for colonna_ in range(COLONNE):
            griglia.setColumnStretch(colonna_, 1)
        self.gruppo = QButtonGroup(self)
        self.tessere: dict[str, Tessera] = {}
        # I gruppi a fasce: uno corto va accanto a quello prima, se nella riga c'è posto (scelta AY1
        # dell'utente del 18/12/2026: così la pagina sta tutta in 1280 × 640 punti, Windows al 150%).
        fascia, accanto, righe_di_tessere = 0, 0, 0
        for gruppo in GRUPPI_DI_ANALISI:
            tipi = [tipo for tipo in TIPI_DI_ANALISI if tipo.gruppo == gruppo]
            if accanto and accanto + len(tipi) > COLONNE:  # accanto non ci sta: una fascia nuova, sotto
                fascia, accanto, righe_di_tessere = fascia + 1 + righe_di_tessere, 0, 0
            occhiello = _etichetta(gruppo.upper(), "occhiello")
            occhiello.setContentsMargins(0, 6, 0, 0)
            griglia.addWidget(occhiello, fascia, accanto, 1, min(len(tipi), COLONNE))
            for n, tipo in enumerate(tipi):
                tessera = Tessera(tipo)
                self.gruppo.addButton(tessera)
                self.tessere[tipo.chiave] = tessera
                griglia.addWidget(tessera, fascia + 1 + n // COLONNE, accanto + n % COLONNE)
            righe_di_tessere = max(righe_di_tessere, -(-len(tipi) // COLONNE))
            accanto += len(tipi)
        self.gruppo.buttonClicked.connect(lambda tessera: self.scegli(tessera.tipo.chiave))
        colonna.addLayout(griglia)
        colonna.addStretch(1)
        return blocco

    def _aperture(self, apri: Sequence[Apertura], riprendi: Apertura) -> QWidget:
        blocco = QWidget()
        blocco.setFixedWidth(320)
        colonna = QVBoxLayout(blocco)
        colonna.setContentsMargins(0, 66, 0, 0)  # all'altezza del primo gruppo di tessere
        colonna.setSpacing(10)
        scelto = self._riquadro("HAI SCELTO")
        scelto.setProperty("scelto", "si")
        self.nome_scelto = _etichetta(ruolo="titolo", a_capo=True)
        self.serve = _etichetta(a_capo=True)
        for widget in (self.nome_scelto, self.serve):
            scelto.layout().addWidget(widget)
        scelto.layout().addWidget(self._scena_della_prova())
        self.pulsanti_apri = [self._pulsante(voce, primario=n == 0) for n, voce in enumerate(apri)]
        for pulsante in self.pulsanti_apri:
            scelto.layout().addWidget(pulsante)
        colonna.addWidget(scelto)
        ripresa = self._riquadro("RIPRENDI UN LAVORO")
        self.pulsante_riprendi = self._pulsante(riprendi)
        ripresa.layout().addWidget(self.pulsante_riprendi)
        ripresa.layout().addWidget(
            _etichetta(
                "Il tipo è già nella sessione. Le sessioni fatte prima dei tipi sono analisi libere.",
                "tenue",
                a_capo=True,
            )
        )
        colonna.addWidget(ripresa)
        colonna.addStretch(1)
        return blocco

    def _scena_della_prova(self) -> QWidget:
        """Le scene della libreria del tipo scelto: quella usata l'ultima volta è già scelta."""
        self.riquadro_scena = QWidget()
        dentro = QVBoxLayout(self.riquadro_scena)
        dentro.setContentsMargins(0, 6, 0, 0)
        dentro.setSpacing(6)
        dentro.addWidget(_etichetta("SCENA DELLA PROVA", "occhiello"))
        dentro.addWidget(
            _etichetta(
                "Pista, oggetti e camere come l'ultima volta, con la calibrazione: cambia solo chi corre.",
                "tenue",
                a_capo=True,
            )
        )
        self.colonna_scene = QVBoxLayout()
        self.colonna_scene.setSpacing(4)
        dentro.addLayout(self.colonna_scene)
        self.gruppo_scene = QButtonGroup(self)
        self.scelte_scena: dict[str | None, QRadioButton] = {}
        self.riquadro_scena.hide()
        return self.riquadro_scena

    def _riempi_scene(self, chiave: str) -> None:
        for bottone in self.scelte_scena.values():
            self.gruppo_scene.removeButton(bottone)
            self.colonna_scene.removeWidget(bottone)
            bottone.deleteLater()
        self.scelte_scena = {}
        scene = list(self._scene_del_tipo(chiave)) if self._scene_del_tipo is not None else []
        self.riquadro_scena.setVisible(bool(scene))
        if not scene:
            return
        ultima = max((s for s in scene if s.usata_il), key=lambda s: s.usata_il or "", default=None)
        for scena in [*scene, None]:
            if scena is None:
                testo = "Nessuna: la calibri tu"
            else:
                camere = "1 camera" if len(scena.camere) == 1 else f"{len(scena.camere)} camere"
                clic = " · ✓ clic" if scena.con_i_clic else " · da fare" if scena.da_fare else ""
                ultima_volta = " · l'ultima usata" if scena is ultima else ""
                testo = f"{scena.nome}\n{camere}{clic}{ultima_volta}"
            bottone = QRadioButton(testo)
            bottone.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.gruppo_scene.addButton(bottone)
            self.colonna_scene.addWidget(bottone)
            self.scelte_scena[None if scena is None else scena.id] = bottone
        self.scelte_scena[None if ultima is None else ultima.id].setChecked(True)

    def scena(self) -> str | None:
        """L'identificativo della scena scelta per la prova; None: nessuna."""
        if not self.riquadro_scena.isVisibleTo(self):
            return None
        return next((chiave for chiave, b in self.scelte_scena.items() if b.isChecked()), None)

    @staticmethod
    def _riquadro(occhiello: str) -> QFrame:
        riquadro = QFrame()
        riquadro.setProperty("ruolo", "riquadro")
        dentro = QVBoxLayout(riquadro)
        dentro.setContentsMargins(16, 14, 16, 16)
        dentro.setSpacing(10)
        dentro.addWidget(_etichetta(occhiello, "occhiello"))
        return riquadro

    @staticmethod
    def _pulsante(voce: Apertura, primario: bool = False) -> QPushButton:
        testo, tasti, azione = voce
        pulsante = QPushButton(f"{testo}    {tasti}")
        pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        pulsante.setMinimumHeight(38)
        if primario:
            pulsante.setProperty("tipo", "primario")
        pulsante.clicked.connect(azione)
        return pulsante

    # ----------------------------------------------------------------------- la scelta

    def tipo(self) -> str:
        """La chiave del tipo scelto."""
        return self.gruppo.checkedButton().tipo.chiave

    def scegli(self, chiave: str, ricorda: bool = True) -> None:
        """Sceglie un tipo pronto; con `ricorda` diventa quello delle sessioni nuove."""
        tipo = tipo_di_analisi(chiave)
        if tipo is None or not tipo.pronto:
            return
        self.tessere[chiave].setChecked(True)
        self.nome_scelto.setText(tipo.nome)
        self.serve.setText("Per questo tipo servono:<br>" + "<br>".join(f"• {voce}" for voce in tipo.serve))
        self._riempi_scene(chiave)
        if ricorda:
            ricorda_tipo(chiave)
