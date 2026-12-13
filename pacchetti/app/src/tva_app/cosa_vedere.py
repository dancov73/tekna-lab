"""I due riquadri della linea del tempo (tavola AU1, scelta dell'utente del 13/12/2026).

«Cosa vedere» sceglie le righe della barra sotto il video: appoggi, immagini chiave, punti riconosciuti, arti
coperti, sensori, camere, fotocellule, le cose sul video. «Quando si vede» dà la regola a una cosa sul video:
sempre, nell'appoggio, intorno a un evento o a un fotogramma (quanti fotogrammi prima comincia e quanti ne
dura), a tratti. Si aprono sopra la barra e si chiudono con un clic fuori; ogni scelta vale subito.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from tva_app.quando import (
    A_TRATTI,
    APPOGGIO,
    DURA_DI_PARTENZA,
    INTORNO,
    PRIMA_DI_PARTENZA,
    SEMPRE,
    Quando,
    disegno_della_cosa,
)

if TYPE_CHECKING:
    from tva_app.timeline import Timeline

CHIAVE_INTORNO = "vista/intorno"
"""Gli ultimi due numeri scritti in «intorno a»: si ripropongono per la cosa dopo."""
FRAME_MASSIMI = 9999


def intorno_ricordato() -> tuple[int, int]:
    """Quanti fotogrammi prima e quanti ne dura, come l'ultima volta."""
    testo = QSettings().value(CHIAVE_INTORNO, "", type=str)
    try:
        prima, dura = (int(n) for n in testo.split(","))
    except ValueError:
        return PRIMA_DI_PARTENZA, DURA_DI_PARTENZA
    return min(max(prima, 0), FRAME_MASSIMI), min(max(dura, 1), FRAME_MASSIMI)


def mostra_sopra(riquadro: QWidget, sotto: QWidget, x: int) -> None:
    """Apre un riquadro appena sopra un widget, a `x` dal suo bordo, senza uscire dallo schermo."""
    riquadro.adjustSize()
    schermo = sotto.screen().availableGeometry()
    angolo = sotto.mapToGlobal(QPoint(x, 0)) - QPoint(0, riquadro.height() + 4)
    riquadro.move(
        max(schermo.left(), min(angolo.x(), schermo.right() - riquadro.width())),
        max(schermo.top(), min(angolo.y(), schermo.bottom() - riquadro.height())),
    )
    riquadro.show()


@dataclass(frozen=True)
class VoceBarra:
    """Una riga di «Cosa vedere»."""

    chiave: str
    nome: str
    accesa: bool
    c_e: bool
    """C'è qualcosa da vedere: se no è grigia, e la nota dice perché."""
    nota: str = ""


class _Riquadro(QFrame):
    """Un riquadro che si chiude con un clic fuori e lo dice alla linea del tempo."""

    chiave = ""

    def __init__(self, linea: Timeline):
        super().__init__(linea, Qt.WindowType.Popup)
        self.linea = linea
        self.setObjectName("riquadro_barra")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.colonna = QVBoxLayout(self)
        self.colonna.setContentsMargins(14, 12, 14, 12)
        self.colonna.setSpacing(5)

    def _titolo(self, testo: str) -> None:
        titolo = QLabel(testo)
        titolo.setProperty("ruolo", "nome_tipo")
        self.colonna.addWidget(titolo)

    def _riga(self) -> None:
        riga = QFrame()
        riga.setFrameShape(QFrame.Shape.HLine)
        riga.setStyleSheet("color: #333333")
        self.colonna.addWidget(riga)

    @staticmethod
    def _pulsante(testo: str, azione: Callable[[], None]) -> QPushButton:
        pulsante = QPushButton(testo)
        pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        pulsante.clicked.connect(lambda: azione())
        return pulsante

    def closeEvent(self, evento) -> None:
        self.linea.chiuso_il_riquadro(self)
        super().closeEvent(evento)


class CosaVedere(_Riquadro):
    def __init__(self, linea: Timeline):
        super().__init__(linea)
        self._titolo("Cosa vedere nella barra")
        griglia = QGridLayout()
        griglia.setVerticalSpacing(5)
        griglia.setHorizontalSpacing(18)
        self.caselle: dict[str, QCheckBox] = {}
        self.note: dict[str, QLabel] = {}
        posto = 0
        for voce in linea.voci_da_vedere():
            if voce.chiave == "video":
                separa = QFrame()
                separa.setFrameShape(QFrame.Shape.HLine)
                separa.setStyleSheet("color: #333333")
                griglia.addWidget(separa, posto, 0, 1, 2)
                posto += 1
            casella = QCheckBox(voce.nome)
            casella.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            casella.clicked.connect(lambda si, c=voce.chiave: self._scambia(c, si))
            nota = QLabel()
            nota.setProperty("ruolo", "tenue")
            nota.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            griglia.addWidget(casella, posto, 0)
            griglia.addWidget(nota, posto, 1)
            self.caselle[voce.chiave], self.note[voce.chiave] = casella, nota
            posto += 1
        self.colonna.addLayout(griglia)
        riga = QHBoxLayout()
        self.tutte = self._pulsante("Tutte", lambda: self._fai(linea.tutte_le_righe))
        self.solo_appoggi = self._pulsante("Solo gli appoggi", lambda: self._fai(linea.solo_gli_appoggi))
        self.com_era = self._pulsante("Com'era", lambda: self._fai(linea.com_era))
        self.com_era.setToolTip("Com'era prima di «Tutte» o «Solo gli appoggi»")
        for pulsante in (self.tutte, self.solo_appoggi, self.com_era):
            riga.addWidget(pulsante)
        self.colonna.addSpacing(5)
        self.colonna.addLayout(riga)
        self._riempi()

    def _scambia(self, chiave: str, si: bool) -> None:
        self.linea.mostra_nella_barra(chiave, si)
        self._riempi()

    def _fai(self, azione: Callable[[], None]) -> None:
        azione()
        self._riempi()

    def _riempi(self) -> None:
        for voce in self.linea.voci_da_vedere():
            casella = self.caselle[voce.chiave]
            casella.setChecked(voce.accesa)
            casella.setEnabled(voce.c_e)
            self.note[voce.chiave].setText(voce.nota)
        self.com_era.setEnabled(self.linea.si_puo_com_era())


class RiquadroQuando(_Riquadro):
    """Quando si vede una cosa sul video. Le scelte passano dalla linea del tempo, che le dice alla finestra;
    poi il riquadro si rilegge dalla sessione."""

    def __init__(self, linea: Timeline, chiave: str, nome: str):
        super().__init__(linea)
        self.analisi, self.chiave = linea.analisi, chiave
        self._riempiendo = False
        self._titolo(f"{nome} · quando si vede")
        self.modi = QButtonGroup(self)
        self.scelte: dict[str, QRadioButton] = {}
        appoggio = {"dx": "nell'appoggio destro", "sx": "nell'appoggio sinistro"}
        for modo, testo in (
            (SEMPRE, "sempre"),
            (APPOGGIO, appoggio.get(self.analisi.lato_della_cosa(chiave), "negli appoggi, di tutti e due")),
            (INTORNO, "intorno a"),
            (A_TRATTI, "a tratti, disegnati sulla corsia"),
        ):
            scelta = QRadioButton(testo)
            scelta.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            scelta.clicked.connect(lambda _si, m=modo: self._scegli(m))
            self.modi.addButton(scelta)
            self.scelte[modo] = scelta
        self.scelte[APPOGGIO].setToolTip("Dal contatto all'ultimo fotogramma a terra")
        self.colonna.addWidget(self.scelte[SEMPRE])
        self.colonna.addWidget(self.scelte[APPOGGIO])
        riga = QHBoxLayout()
        riga.addWidget(self.scelte[INTORNO])
        self.evento = QComboBox()
        self.evento.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.evento.setToolTip("Un evento vale ogni volta che torna nella prova")
        self.evento.activated.connect(lambda _i: self._intorno())
        riga.addWidget(self.evento, 1)
        self.colonna.addLayout(riga)
        riga = QHBoxLayout()
        riga.setContentsMargins(24, 0, 0, 0)
        self.prima = self._numero(0, "Quanti fotogrammi prima comincia")
        self.dura = self._numero(1, "Quanti fotogrammi dura in tutto")
        for pezzo in ("comincia", self.prima, "prima · dura", self.dura, "fotogrammi"):
            riga.addWidget(QLabel(pezzo) if isinstance(pezzo, str) else pezzo)
        riga.addStretch(1)
        self.colonna.addLayout(riga)
        self.spiega = QLabel()
        self.spiega.setProperty("ruolo", "tenue")
        self.spiega.setWordWrap(True)
        self.spiega.setContentsMargins(24, 0, 0, 2)
        self.colonna.addWidget(self.spiega)
        self.colonna.addWidget(self.scelte[A_TRATTI])
        self._riga()
        riga = QHBoxLayout()
        self.per_tutte = self._pulsante("Lo stesso per tutte le misure", self._per_tutte)
        self.per_tutte.setToolTip("Questa regola a tutte le misure accese sul video")
        e_un_disegno = disegno_della_cosa(chiave) is not None
        self.togli = self._pulsante("Cancella il disegno" if e_un_disegno else "Togli dal video", self._togli)
        riga.addWidget(self.per_tutte)
        riga.addWidget(self.togli)
        self.colonna.addLayout(riga)
        self._riempi()
        self.setMinimumWidth(370)

    def _numero(self, minimo: int, spiega: str) -> QSpinBox:
        numero = QSpinBox()
        numero.setRange(minimo, FRAME_MASSIMI)
        numero.setKeyboardTracking(False)  # scrivendo «12» non vale prima «1»
        numero.setToolTip(spiega)
        numero.valueChanged.connect(lambda _n: self._intorno())
        return numero

    # ------------------------------------------------------------------- riempire

    def _riempi(self) -> None:
        self._riempiendo = True
        quando = self.analisi.quando(self.chiave)
        self.scelte[quando.modo].setChecked(True)
        appoggi = bool(self.analisi.fasi_di_appoggio("eventi") or self.analisi.fasi_di_appoggio("imu"))
        self.scelte[APPOGGIO].setEnabled(appoggi or quando.modo == APPOGGIO)
        prima, dura = (quando.prima, quando.dura) if quando.modo == INTORNO else intorno_ricordato()
        self.prima.setValue(prima)
        self.dura.setValue(dura)
        self._riempi_gli_eventi(quando)
        intorno = quando.modo == INTORNO
        for widget in (self.prima, self.dura):
            widget.setEnabled(intorno)
        self.spiega.setText(self._spiegazione(quando) if intorno else "")
        self.spiega.setVisible(intorno)
        self._riempiendo = False
        if self.isVisible():  # la spiegazione comparsa o sparita: il bordo di sotto resta dov'è
            sotto = self.y() + self.height()
            self.adjustSize()
            self.move(self.x(), sotto - self.height())

    def _riempi_gli_eventi(self, quando: Quando) -> None:
        self.evento.clear()
        scelta = None
        for etichetta, nome, volte in self.analisi.eventi_per_intorno():
            self.evento.addItem(nome if volte == 1 else f"{nome} · {volte} volte", etichetta)
            if quando.modo == INTORNO and quando.evento == etichetta:
                scelta = self.evento.count() - 1
        if quando.modo == INTORNO and quando.evento and scelta is None:
            # «Ogni contatto» vale anche quando ne restano di un piede solo.
            volte = self.analisi.volte_dell_evento(quando.evento)
            ogni = f"ogni {quando.evento} · {'una volta' if volte == 1 else f'{volte} volte'}"
            self.evento.addItem(ogni if volte else f"{quando.evento} · non c'è più", quando.evento)
            scelta = self.evento.count() - 1
        qui = (self.analisi.id_video, int(self.analisi.video.pts[self.analisi.indice]))
        della_regola = (quando.video, quando.pts)
        if quando.modo == INTORNO and not quando.evento and della_regola != qui:
            testo = self.analisi.testo_del_quando(self.chiave).partition("fotogramma")[2]
            self.evento.addItem(f"fotogramma{testo}", della_regola)
            scelta = self.evento.count() - 1
        self.evento.addItem(f"questo fotogramma ({self.analisi.indice + 1})", qui)
        if scelta is None and quando.modo == INTORNO:
            scelta = self.evento.count() - 1
        if scelta is None:  # quello che si avrà scegliendo «intorno a»
            partenza = self.analisi.intorno_di_partenza(self.chiave, 0, 1)
            scelta = max(self.evento.findData(partenza.evento), 0) if partenza.evento else 0
        self.evento.setCurrentIndex(scelta)

    def _spiegazione(self, quando: Quando) -> str:
        millisecondi = quando.dura * self.analisi.passo_della_regola(quando) * 1000
        qui = len(self.analisi.intervalli_intorno(quando))
        durata = f"{millisecondi:.0f} ms" if millisecondi < 1000 else f"{millisecondi / 1000:.1f} s"
        if not quando.evento:
            return durata if qui else f"{durata} · il fotogramma è fuori dal pezzo su cui lavori"
        volte = self.analisi.volte_dell_evento(quando.evento)
        if not volte:
            return f"{durata} · nessun «{quando.evento}» segnato: non si vede mai"
        tutte = f"{durata} ogni volta · {'una volta' if volte == 1 else f'{volte} volte'} nella prova"
        return tutte if qui == volte else f"{tutte}, {qui or 'nessuna'} in questo video"

    # ------------------------------------------------------------------- scelte

    def _manda(self, quando: Quando) -> None:
        if self.linea.al_regola is not None:
            self.linea.al_regola(self.chiave, quando)
        self._riempi()

    def _scegli(self, modo: str) -> None:
        if modo == self.analisi.quando(self.chiave).modo:
            return
        if modo == INTORNO:
            self._intorno()
        else:
            self._manda(self.analisi.a_tratti_da(self.chiave) if modo == A_TRATTI else Quando(modo))

    def _intorno(self) -> None:
        """La regola com'è scritta nei tre campi: l'evento, quanti prima, quanti dura."""
        if self._riempiendo:
            return
        self._leggi_i_numeri()
        dato = self.evento.currentData()
        adesso = self.analisi.quando(self.chiave)
        quando = Quando(INTORNO, prima=self.prima.value(), dura=self.dura.value())
        if isinstance(dato, str):
            # La camera resta quella di prima: i fotogrammi scritti sono i suoi.
            camera = adesso.video if adesso.modo == INTORNO else self.analisi.id_video
            quando = replace(quando, evento=dato, video=camera)
        else:
            quando = replace(quando, video=dato[0], pts=dato[1])
        QSettings().setValue(CHIAVE_INTORNO, f"{quando.prima},{quando.dura}")
        self._manda(quando)

    def _leggi_i_numeri(self) -> None:
        """Un numero scritto senza Invio vale come gli altri: i pulsanti non tolgono il fuoco ai campi."""
        self._riempiendo = True
        for numero in (self.prima, self.dura):
            numero.interpretText()
        self._riempiendo = False

    def _per_tutte(self) -> None:
        if self.analisi.quando(self.chiave).modo == INTORNO:
            self._leggi_i_numeri()
            adesso = self.analisi.quando(self.chiave)
            if (adesso.prima, adesso.dura) != (self.prima.value(), self.dura.value()):
                self._intorno()
        if self.linea.al_stessa_regola is not None:
            self.linea.al_stessa_regola(self.chiave)

    def _togli(self) -> None:
        self.close()
        if self.linea.al_togli_dal_video is not None:
            self.linea.al_togli_dal_video(self.chiave)
