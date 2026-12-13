"""Frecce sui punti e sensori sul corpo: i pezzi dell'interfaccia.

- `RiquadroPunto`: sul video, accanto al punto su cui si è fatto clic (o al centro di massa, o a un
  sensore): le frecce che gli si possono accendere, con il valore nel fotogramma. Per un sensore anche
  dove sta, il pulsante per spostarlo e l'asse che punta in avanti.
- `VassoioSensori`: sul video, a sinistra: i sensori della sessione. Un clic su uno lo prende in mano
  (il clic dopo, sul video, lo mette sul corpo); lo si può anche trascinare fin lì.
- `SchedaVettori`: nel passo Analizza, il riepilogo: dove sta ogni sensore, quali frecce sono accese,
  quanto sono lunghe e come si liscia il movimento.

Le frecce si accendono una per una: velocità e accelerazione di un punto vengono dal suo movimento nel
video (`tva_core.cinematica`), la forza sul centro di massa dalla massa dell'atleta, l'accelerazione
di un sensore dal sensore stesso.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from tva_app.colori import COLORE_DA_CONTROLLARE, COLORE_SENSORE, COLORI_FRECCE
from tva_app.controllo import (
    ASSI_SENSORE,
    CENTRO_DI_MASSA,
    FRECCE,
    LUNGHEZZE_FRECCE,
    PREFISSO_IMU,
    STATO_A_MANO,
    STATO_ALLINEATO,
    STATO_INCERTO,
    STATO_MANCA,
    AllineamentoDelSensore,
    Analisi,
    SensoreSulCorpo,
    testo_inclinazione,
)
from tva_core import Piano

TAGLI_HZ = (6.0, 8.0, 10.0, 12.0, 15.0, 20.0, 30.0)
"""I tagli che si possono scegliere a mano per lisciare il movimento, oltre a quello automatico."""
NOMI_FRECCE = {
    "v": "Velocità",
    "a": "Accelerazione",
    "imu": "Accelerazione del sensore",
    "F": "Forza",
    "inc": "Inclinazione",
    "rot": "Rotazione, nel piano del video",
    "fr": "Frenata del piede",
}
SOGLIA_TRASCINAMENTO_PX = 6
TITOLI_DEL_RESET = {
    STATO_ALLINEATO: "✓ Allineato da solo",
    STATO_INCERTO: "? Allineato, ma da controllare",
    STATO_A_MANO: "Allineato a mano",
    STATO_MANCA: "Senza reset",
}
SEGNI_DEL_RESET = {STATO_ALLINEATO: " ✓", STATO_INCERTO: " ?", STATO_A_MANO: "", STATO_MANCA: ""}
ARTICOLI = {"gamba": "la", "coscia": "la", "testa": "la", "avambraccio": "l'"}
SPIEGAZIONE_AZZERA = (
    "Porta il video dove l'atleta è fermo in piedi e premi: da quel momento i sensori si contano dritti. "
    "Serve se il fermo trovato da solo non è quello giusto."
)


def con_articolo(pezzo: str) -> str:
    """ "il tronco", "la gamba dx", "l'avambraccio sx"."""
    articolo = ARTICOLI.get(pezzo.split(" ")[0], "il")
    return f"{articolo}{'' if articolo.endswith(chr(39)) else ' '}{pezzo}"


def testo_del_reset(stato: AllineamentoDelSensore) -> str:
    """Lo stato del reset di un sensore in due o tre righe: il titolo, da che cosa viene, che cosa non
    torna."""
    titolo = TITOLI_DEL_RESET[stato.stato]
    if stato.stato == STATO_ALLINEATO and stato.scelto:
        titolo = "✓ Allineato sul tuo reset"
    righe = [f"<b>{titolo}</b>", f"<small>{stato.descrizione}</small>"]
    if stato.stato != STATO_MANCA:
        righe += [f"<small>· {motivo}</small>" for motivo in stato.motivi]
    return "<br>".join(righe)


def _pulsante(testo: str, azione: Callable[[], None], spiegazione: str = "") -> QPushButton:
    pulsante = QPushButton(testo)
    pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    pulsante.setToolTip(spiegazione)
    pulsante.clicked.connect(lambda: azione())
    return pulsante


class Tratto(QWidget):
    """Un trattino del colore di una freccia, o il quadratino di un sensore: per le legende."""

    def __init__(self, tipo: str, genitore: QWidget | None = None):
        super().__init__(genitore)
        self.tipo = tipo
        self.setFixedSize(20, 14)

    def paintEvent(self, _evento) -> None:
        pittore = QPainter(self)
        pittore.setRenderHint(QPainter.RenderHint.Antialiasing)
        mezzo = self.height() / 2
        if self.tipo in ("sensore", "da mettere"):
            colore = COLORE_SENSORE if self.tipo == "sensore" else COLORE_DA_CONTROLLARE
            stile = Qt.PenStyle.SolidLine if self.tipo == "sensore" else Qt.PenStyle.DashLine
            pittore.setPen(QPen(colore, 2, stile))
            pittore.drawRoundedRect(5, 2, 10, 10, 3, 3)
            return
        pittore.setPen(QPen(COLORI_FRECCE[self.tipo], 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        pittore.drawLine(QPointF(2, mezzo), QPointF(self.width() - 2, mezzo))


# --------------------------------------------------------------------------- sul video


class RiquadroPunto(QFrame):
    """Accanto al punto: le sue frecce, da accendere una per una."""

    def __init__(self, analisi: Analisi, genitore: QWidget):
        super().__init__(genitore)
        self.analisi = analisi
        self.chi = ""
        self.al_cambia: Callable[[str, str, bool], None] | None = None
        self.al_sposta: Callable[[str], None] | None = None
        self.al_asse: Callable[[str, str | None], None] | None = None
        """L'asse in avanti scelto a mano; None: torna a trovarlo il reset."""
        self.al_azzera: Callable[[], None] | None = None
        self.al_inverti: Callable[[str], None] | None = None
        self.al_chiudi: Callable[[], None] | None = None
        self._riempiendo = False
        self.setObjectName("riquadro_punto")
        self.setStyleSheet(
            "QFrame#riquadro_punto { background: rgba(24,24,24,0.96); border: 1px solid #3A3A3A;"
            " border-radius: 10px; }"
            "QFrame#riquadro_punto QLabel { background: transparent; }"
            "QFrame#riquadro_punto QLabel#reset_del_sensore { background: #222; border: 1px solid #3A3A3A;"
            " border-radius: 7px; padding: 5px 8px; }"
            "QFrame#riquadro_punto QLabel#reset_del_sensore[stato='allineato'] { background: #17251A;"
            " border: 1px solid #2C5A38; }"
            "QFrame#riquadro_punto QLabel#reset_del_sensore[stato='incerto'] { background: #2A2410;"
            " border: 1px solid #6A5A1C; }"
        )
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedWidth(310)
        colonna = QVBoxLayout(self)
        colonna.setContentsMargins(12, 9, 10, 10)
        colonna.setSpacing(6)
        testa = QHBoxLayout()
        self.titolo = QLabel()
        self.titolo.setStyleSheet("font-weight: 600")
        chiudi = QToolButton()
        chiudi.setText("×")
        chiudi.setToolTip("Chiudi (Esc)")
        chiudi.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        chiudi.setStyleSheet(
            "QToolButton { background: transparent; border: 0; padding: 0 6px; font-size: 16px }"
        )
        chiudi.clicked.connect(lambda: self.al_chiudi and self.al_chiudi())
        testa.addWidget(self.titolo, 1)
        testa.addWidget(chiudi)
        colonna.addLayout(testa)
        self.dove = QLabel()
        self.dove.setWordWrap(True)
        self.dove.setProperty("ruolo", "tenue")
        colonna.addWidget(self.dove)
        self.reset = QLabel()
        self.reset.setObjectName("reset_del_sensore")
        self.reset.setWordWrap(True)
        colonna.addWidget(self.reset)
        self.caselle: dict[str, QCheckBox] = {}
        self.valori: dict[str, QLabel] = {}
        self.righe: dict[str, QWidget] = {}
        for tipo in FRECCE:
            riga = QWidget()
            in_riga = QHBoxLayout(riga)
            in_riga.setContentsMargins(0, 0, 0, 0)
            in_riga.setSpacing(7)
            casella = QCheckBox(NOMI_FRECCE[tipo])
            casella.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            casella.toggled.connect(lambda accesa, t=tipo: self._cambiata(t, accesa))
            valore = QLabel()
            valore.setProperty("ruolo", "tenue")
            in_riga.addWidget(Tratto(tipo))
            in_riga.addWidget(casella, 1)
            in_riga.addWidget(valore)
            colonna.addWidget(riga)
            self.caselle[tipo], self.valori[tipo], self.righe[tipo] = casella, valore, riga
            if tipo == "inc":  # sotto l'inclinazione: quella dello stesso pezzo di corpo dal video
                self.confronto = QLabel()
                self.confronto.setWordWrap(True)
                self.confronto.setProperty("ruolo", "tenue")
                self.confronto.setContentsMargins(27, 0, 0, 0)
                colonna.addWidget(self.confronto)
        self.sensore = QWidget()
        nel_sensore = QGridLayout(self.sensore)
        nel_sensore.setContentsMargins(0, 2, 0, 0)
        nel_sensore.setSpacing(6)
        nel_sensore.addWidget(
            _pulsante(
                "Sposta",
                lambda: self.al_sposta and self.al_sposta(self.chi.removeprefix(PREFISSO_IMU)),
                "Un clic sul video dove si vede il sensore: si lega al segmento più vicino",
            ),
            0,
            0,
        )
        self.azzera = _pulsante("Azzera qui", lambda: self.al_azzera and self.al_azzera(), SPIEGAZIONE_AZZERA)
        nel_sensore.addWidget(self.azzera, 0, 1)
        self.inverti = _pulsante(
            "Inverti",
            lambda: self.al_inverti and self.al_inverti(self.chi.removeprefix(PREFISSO_IMU)),
            "Scambia avanti e dietro di questo sensore, se il reset li ha presi al contrario",
        )
        nel_sensore.addWidget(self.inverti, 0, 2)
        nel_sensore.addWidget(QLabel("in avanti"), 1, 0)
        self.asse = QComboBox()
        self.asse.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.asse.setToolTip(
            "L'asse del sensore che, montato, punta nel verso di corsa. Di solito lo trova il reset: "
            "scegline uno solo se il reset non c'è o non convince"
        )
        self.asse.addItem("lo trova il reset", None)
        for asse in ASSI_SENSORE:
            self.asse.addItem(asse, asse)
        self.asse.activated.connect(
            lambda _: (
                self.al_asse and self.al_asse(self.chi.removeprefix(PREFISSO_IMU), self.asse.currentData())
            )
        )
        nel_sensore.addWidget(self.asse, 1, 1, 1, 2)
        colonna.addWidget(self.sensore)
        self.nota = QLabel()
        self.nota.setWordWrap(True)
        self.nota.setProperty("ruolo", "tenue")
        colonna.addWidget(self.nota)
        self.hide()

    def _cambiata(self, tipo: str, accesa: bool) -> None:
        if not self._riempiendo and self.al_cambia is not None:
            self.al_cambia(self.chi, tipo, accesa)

    def apri(self, chi: str) -> None:
        self.chi = chi
        self.aggiorna()
        self.show()
        self.raise_()

    def aggiorna(self) -> None:
        """Dopo ogni modifica e a ogni frame: quali frecce sono accese e quanto valgono adesso."""
        analisi, chi = self.analisi, self.chi
        if not chi:
            return
        self._riempiendo = True
        self.titolo.setText(analisi.nome_di(chi))
        sensore = (
            analisi.sensore_sul_corpo(chi.removeprefix(PREFISSO_IMU))
            if chi.startswith(PREFISSO_IMU)
            else None
        )
        self.sensore.setVisible(sensore is not None)
        self.dove.setVisible(sensore is not None)
        stato = None if sensore is None else analisi.allineamento_del_sensore(sensore.id_sorgente)
        self.reset.setVisible(stato is not None)
        confronto = []
        if sensore is not None:
            self.dove.setText(f"<small>{sensore.dove()}</small>")
            da_allineare = analisi.si_puo_allineare(sensore.id_sorgente)
            a_mano = analisi.asse_scelto_a_mano(sensore.id_sorgente)
            self.asse.view().setRowHidden(0, not da_allineare)
            scelto = sensore.avanti if a_mano or not da_allineare else None
            self.asse.setCurrentIndex(max(self.asse.findData(scelto), 0 if da_allineare else 1))
            self.azzera.setVisible(da_allineare)
            self.inverti.setVisible(da_allineare)
            self.inverti.setEnabled(stato.allineamento is not None and stato.stato != STATO_A_MANO)
            self.reset.setText(testo_del_reset(stato))
            if self.reset.property("stato") != stato.stato:
                self.reset.setProperty("stato", stato.stato)
                self.reset.style().unpolish(self.reset)
                self.reset.style().polish(self.reset)
            inclinazione = analisi.inclinazione_del_sensore(sensore.id_sorgente)
            if inclinazione is not None:
                if inclinazione.dal_video is not None:
                    pezzo = con_articolo(inclinazione.segmento)
                    confronto.append(f"dal video, {pezzo}: {testo_inclinazione(inclinazione.dal_video)}")
                verso = " a destra" if inclinazione.di_lato >= 0 else " a sinistra"
                if round(abs(inclinazione.di_lato)) == 0:
                    verso = ""
                confronto.append(f"di lato {abs(inclinazione.di_lato):.0f}°{verso}")
        possibili = analisi.frecce_possibili(chi)
        self.confronto.setText("<small>" + " · ".join(confronto) + "</small>")
        self.confronto.setVisible(bool(confronto) and "inc" in possibili)
        accese = analisi.frecce_accese().get(chi, ())
        testi = analisi.valori_delle_frecce(chi)
        for tipo in FRECCE:
            self.righe[tipo].setVisible(tipo in possibili)
            self.caselle[tipo].setChecked(tipo in accese)
            self.caselle[tipo].setText(
                "Accelerazione dal video" if tipo == "a" and sensore is not None else NOMI_FRECCE[tipo]
            )
            self.valori[tipo].setText(testi.get(tipo, ""))
        self.nota.setText(f"<small>{self._nota(chi)}</small>")
        self.nota.setVisible(bool(self._nota(chi)))
        self._riempiendo = False
        self.adjustSize()

    def _nota(self, chi: str) -> str:
        analisi = self.analisi
        if analisi.calibrazione(Piano.MOTO) is None:
            return "Senza il piano di moto calibrato le frecce ci sono, i numeri no."
        if chi == CENTRO_DI_MASSA and analisi.massa_in_movimento() is None:
            return "Per la forza serve la massa dell'atleta (passo Prova)."
        movimento = analisi.moto_di(chi)
        if movimento is not None and movimento.moto.taglio_hz is not None:
            return f"Dal movimento nel video, lisciato a {movimento.moto.taglio_hz:g} Hz."
        return ""


class _Gettone(QPushButton):
    """Un sensore nel vassoio: un clic lo prende in mano, trascinandolo lo si porta sul corpo."""

    def __init__(self, vassoio: VassoioSensori, sensore: SensoreSulCorpo):
        super().__init__(vassoio)
        self.vassoio, self.id_sorgente = vassoio, sensore.id_sorgente
        self._premuto_a: QPointF | None = None
        self._trascinato = False
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mousePressEvent(self, evento: QMouseEvent) -> None:
        if evento.button() == Qt.MouseButton.LeftButton:
            self._premuto_a, self._trascinato = evento.globalPosition(), False
            self.vassoio.prendi(self.id_sorgente)

    def mouseMoveEvent(self, evento: QMouseEvent) -> None:
        if self._premuto_a is None:
            return
        spostamento = evento.globalPosition() - self._premuto_a
        if self._trascinato or abs(spostamento.x()) + abs(spostamento.y()) > SOGLIA_TRASCINAMENTO_PX:
            self._trascinato = True
            self.vassoio.trascina(evento.globalPosition())

    def mouseReleaseEvent(self, evento: QMouseEvent) -> None:
        if evento.button() == Qt.MouseButton.LeftButton and self._premuto_a is not None:
            trascinato, self._premuto_a = self._trascinato, None
            if trascinato:
                self.vassoio.lascia(evento.globalPosition())


class VassoioSensori(QFrame):
    """I sensori della sessione, a sinistra sul video."""

    def __init__(self, analisi: Analisi, vista: QWidget):
        super().__init__(vista)
        self.analisi, self.vista = analisi, vista
        self.al_prendi: Callable[[str], None] | None = None
        """Un sensore preso in mano: il clic dopo, sul video, lo mette."""
        self.al_apri: Callable[[str], None] | None = None
        self.al_azzera: Callable[[], None] | None = None
        """Il reset dato dal coach: nel fotogramma corrente l'atleta è fermo in piedi."""
        self.setObjectName("vassoio_sensori")
        self.setStyleSheet(
            "QFrame#vassoio_sensori { background: rgba(23,23,23,0.90); border: 1px solid #333;"
            " border-radius: 10px; }"
            "QFrame#vassoio_sensori QLabel { background: transparent; }"
            "QFrame#vassoio_sensori QPushButton { text-align: left; padding: 4px 9px; border-radius: 7px; }"
            "QFrame#vassoio_sensori QPushButton[stato='da mettere'] { background: #2E2810;"
            " border: 1px dashed #F2C94C; color: #F7E3A1; }"
            "QFrame#vassoio_sensori QPushButton[stato='in mano'] { background: #3A2A10;"
            " border: 1px solid #FF9900; color: #FFD9A0; }"
        )
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.colonna = QVBoxLayout(self)
        self.colonna.setContentsMargins(8, 7, 8, 8)
        self.colonna.setSpacing(4)
        titolo = QLabel("<small>Sensori</small>")
        titolo.setProperty("ruolo", "tenue")
        self.colonna.addWidget(titolo)
        self.gettoni: dict[str, _Gettone] = {}
        self.azzera = _pulsante("Azzera qui", lambda: self.al_azzera and self.al_azzera(), SPIEGAZIONE_AZZERA)
        self.colonna.addWidget(self.azzera)
        self.hide()

    def prendi(self, id_sorgente: str) -> None:
        if self.al_prendi is not None:
            self.al_prendi(id_sorgente)

    def trascina(self, globale: QPointF) -> None:
        self.vista.muovi_posa(QPointF(self.vista.mapFromGlobal(globale.toPoint())))

    def lascia(self, globale: QPointF) -> None:
        self.vista.lascia_posa(QPointF(self.vista.mapFromGlobal(globale.toPoint())))

    def aggiorna(self, visibile: bool) -> None:
        """I gettoni dei sensori: pieni quelli sul corpo, tratteggiati quelli ancora da mettere."""
        sensori = self.analisi.sensori_sul_corpo()
        if [s.id_sorgente for s in sensori] != list(self.gettoni):
            for gettone in self.gettoni.values():
                gettone.setParent(None)
                gettone.deleteLater()
            self.gettoni = {}
            for sensore in sensori:
                gettone = _Gettone(self, sensore)
                self.colonna.insertWidget(self.colonna.count() - 1, gettone)  # «Azzera qui» resta in fondo
                self.gettoni[sensore.id_sorgente] = gettone
        for sensore in sensori:
            gettone = self.gettoni[sensore.id_sorgente]
            in_mano = self.vista.posa == sensore.id_sorgente
            stato = "in mano" if in_mano else "sul corpo" if sensore.messo else "da mettere"
            segno = "■" if sensore.messo else "▢"
            reset = self.analisi.allineamento_del_sensore(sensore.id_sorgente)
            testo = f"{segno} {sensore.nome}"
            if in_mano:
                testo += ": clic sul corpo"
            elif not sensore.messo:
                testo += ": mettilo"
            else:
                testo += SEGNI_DEL_RESET[reset.stato]
            gettone.setText(testo)
            gettone.setToolTip(
                f"IMU {sensore.nome} · {sensore.dove()}\n"
                f"{TITOLI_DEL_RESET[reset.stato]}: {reset.descrizione}\n"
                "clic: prendilo, poi clic sul video dove si vede · oppure trascinalo fin lì"
            )
            if gettone.property("stato") != stato:
                gettone.setProperty("stato", stato)
                gettone.style().unpolish(gettone)
                gettone.style().polish(gettone)
        self.azzera.setVisible(any(self.analisi.si_puo_allineare(s.id_sorgente) for s in sensori))
        self.setVisible(visibile and bool(sensori))
        if self.isVisible():
            self.sistema()

    def sistema(self) -> None:
        """Al suo posto: a sinistra, a metà altezza del video."""
        self.adjustSize()
        self.move(10, max((self.vista.height() - self.height()) // 2, 8))
        self.raise_()


# --------------------------------------------------------------------------- la scheda Vettori


class SchedaVettori(QWidget):
    """Nel passo Analizza: dove sta ogni sensore, quali frecce sono accese, come si disegnano."""

    def __init__(self, analisi: Analisi, genitore: QWidget | None = None):
        super().__init__(genitore)
        self.analisi = analisi
        self.al_prendi: Callable[[str], None] | None = None
        self.al_cambia: Callable[[str, str, bool], None] | None = None
        self.al_cambiata: Callable[[], None] | None = None
        """Dopo un cambio di lunghezza, numeri o lisciatura: la finestra si aggiorna."""
        self.al_mostra: Callable[[bool], None] | None = None
        self.al_azzera: Callable[[], None] | None = None
        self.al_da_solo: Callable[[], None] | None = None
        """Toglie il reset dato dal coach: il fermo torna quello trovato dal programma."""
        self.al_vai_al_fermo: Callable[[], None] | None = None
        self.al_inverti: Callable[[str], None] | None = None
        self._riempiendo = False
        self._righe_sensori: list[str] = []
        self._reset: dict[str, QLabel] = {}
        self._inverti: dict[str, QPushButton] = {}
        self.in_mano: str | None = None
        """Il sensore che si sta mettendo sul video, per dirlo nella sua riga."""
        self._righe_frecce: list[str] | None = None
        self._dove: dict[str, QLabel] = {}
        self._pulsanti: dict[str, QPushButton] = {}
        self._segni: dict[str, Tratto] = {}
        self._caselle: dict[tuple[str, str], QCheckBox] = {}
        self._aggiunti: list[str] = []
        """I punti messi in elenco con «aggiungi un punto», anche se ancora senza frecce accese."""
        colonna = QVBoxLayout(self)
        colonna.setSpacing(8)

        riquadro, self.griglia_sensori = self._riquadro("Sensori sul corpo")
        self.riga_fermo = QWidget()
        nel_fermo = QHBoxLayout(self.riga_fermo)
        nel_fermo.setContentsMargins(0, 2, 0, 0)
        nel_fermo.setSpacing(6)
        self.testo_fermo = QLabel()
        self.testo_fermo.setWordWrap(True)
        nel_fermo.addWidget(self.testo_fermo, 1)
        self.vai_al_fermo = _pulsante(
            "Vai",
            lambda: self.al_vai_al_fermo and self.al_vai_al_fermo(),
            "Porta il video al momento del fermo: controlla che lì l'atleta sia in piedi",
        )
        self.azzera = _pulsante("Azzera qui", lambda: self.al_azzera and self.al_azzera(), SPIEGAZIONE_AZZERA)
        self.da_solo = _pulsante(
            "Da solo",
            lambda: self.al_da_solo and self.al_da_solo(),
            "Toglie il tuo reset: il fermo torna il primo in cui tutti i sensori stanno fermi",
        )
        for pulsante in (self.vai_al_fermo, self.azzera, self.da_solo):
            nel_fermo.addWidget(pulsante)
        riquadro.layout().addWidget(self.riga_fermo)
        self.nota_sensori = QLabel()
        self.nota_sensori.setWordWrap(True)
        self.nota_sensori.setProperty("ruolo", "tenue")
        riquadro.layout().addWidget(self.nota_sensori)
        self.riquadro_sensori = riquadro
        colonna.addWidget(riquadro)

        riquadro, self.griglia_frecce = self._riquadro("Frecce sul video", "solo i punti che accendi")
        self.aggiungi = QPushButton("+ aggiungi un punto")
        self.aggiungi.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.aggiungi.clicked.connect(self._scegli_punto)
        riquadro.layout().addWidget(self.aggiungi, 0, Qt.AlignmentFlag.AlignLeft)
        colonna.addWidget(riquadro)

        riquadro, griglia = self._riquadro("Come si disegnano")
        self.lunghezza = QSlider(Qt.Orientation.Horizontal)
        self.lunghezza.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.lunghezza.setRange(round(LUNGHEZZE_FRECCE[0] * 100), round(LUNGHEZZE_FRECCE[1] * 100))
        self.lunghezza.setToolTip("Allunga o accorcia tutte le frecce insieme")
        self.lunghezza.valueChanged.connect(self._lunghezza_cambiata)
        griglia.addWidget(QLabel("Lunghezza"), 0, 0)
        griglia.addWidget(self.lunghezza, 0, 1)
        self.lisciatura = QComboBox()
        self.lisciatura.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.lisciatura.setToolTip(
            "Prima di ricavare velocità e accelerazione il movimento si liscia (Butterworth a fase zero). "
            "Automatica: il taglio si sceglie sui dati di ogni punto, con l'analisi dei residui."
        )
        self.lisciatura.addItem("automatica", None)
        for taglio in TAGLI_HZ:
            self.lisciatura.addItem(f"{taglio:g} Hz", taglio)
        self.lisciatura.activated.connect(self._lisciatura_cambiata)
        griglia.addWidget(QLabel("Lisciatura"), 1, 0)
        griglia.addWidget(self.lisciatura, 1, 1)
        self.numeri = QCheckBox("numeri accanto alle frecce")
        self.numeri.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.numeri.toggled.connect(self._numeri_cambiati)
        riquadro.layout().addWidget(self.numeri)
        self.mostra = QCheckBox("mostra frecce e sensori sul video")
        self.mostra.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mostra.toggled.connect(lambda attivo: self.al_mostra and self.al_mostra(attivo))
        riquadro.layout().addWidget(self.mostra)
        self.nota = QLabel()
        self.nota.setWordWrap(True)
        self.nota.setProperty("ruolo", "tenue")
        riquadro.layout().addWidget(self.nota)
        colonna.addWidget(riquadro)
        colonna.addStretch(1)
        self.aggiorna()

    @staticmethod
    def _riquadro(titolo: str, accanto: str = "") -> tuple[QFrame, QGridLayout]:
        riquadro = QFrame()
        riquadro.setProperty("ruolo", "riquadro")
        colonna = QVBoxLayout(riquadro)
        colonna.setContentsMargins(12, 10, 12, 10)
        colonna.setSpacing(7)
        testa = QHBoxLayout()
        etichetta = QLabel(titolo)
        etichetta.setStyleSheet("font-weight: 600")
        testa.addWidget(etichetta, 1)
        if accanto:
            nota = QLabel(f"<small>{accanto}</small>")
            nota.setProperty("ruolo", "tenue")
            testa.addWidget(nota)
        colonna.addLayout(testa)
        griglia = QGridLayout()
        griglia.setHorizontalSpacing(8)
        griglia.setVerticalSpacing(5)
        colonna.addLayout(griglia)
        return riquadro, griglia

    # ------------------------------------------------------------------- scelte

    def _lunghezza_cambiata(self, valore: int) -> None:
        if not self._riempiendo:
            self.analisi.imposta_lunghezza_frecce(valore / 100)
            self._avvisa()

    def _numeri_cambiati(self, attivi: bool) -> None:
        if not self._riempiendo:
            self.analisi.imposta_numeri_sulle_frecce(attivi)
            self._avvisa()

    def _lisciatura_cambiata(self, indice: int) -> None:
        self.analisi.imposta_taglio_dei_vettori(self.lisciatura.itemData(indice))
        self._avvisa()

    def _avvisa(self) -> None:
        if self.al_cambiata is not None:
            self.al_cambiata()

    def _scegli_punto(self) -> None:
        """Il menu dei punti che si possono aggiungere all'elenco: quelli che nel video ci sono."""
        menu = QMenu(self)
        in_elenco = set(self._chi_in_elenco())
        for punto in self.analisi.tutti_i_punti:
            if punto in in_elenco or self.analisi.moto_di(punto) is None:
                continue
            menu.addAction(punto, lambda p=punto: self.aggiungi_punto(p))
        if menu.isEmpty():
            menu.addAction("non ci sono altri punti segnati in questa camera").setEnabled(False)
        menu.exec(self.aggiungi.mapToGlobal(self.aggiungi.rect().bottomLeft()))

    def aggiungi_punto(self, punto: str) -> None:
        """Mette un punto in elenco con la velocità accesa."""
        self._aggiunti.append(punto)
        if self.al_cambia is not None:
            self.al_cambia(punto, "v", True)

    # ------------------------------------------------------------------- contenuto

    def _chi_in_elenco(self) -> list[str]:
        """Le righe delle frecce: il centro di massa, i punti con una freccia accesa o aggiunti a mano,
        i sensori che hanno un posto."""
        analisi = self.analisi
        accese = analisi.frecce_accese()
        righe = [CENTRO_DI_MASSA] if analisi.modello is not None else []
        righe += [p for p in analisi.tutti_i_punti if p in accese or p in self._aggiunti]
        righe += [s.chi for s in analisi.sensori_sul_corpo() if s.messo]
        return righe

    @staticmethod
    def _svuota(griglia: QGridLayout) -> None:
        while griglia.count():
            widget = griglia.takeAt(0).widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def _riempi_sensori(self, sensori: list[SensoreSulCorpo]) -> None:
        self._svuota(self.griglia_sensori)
        self._dove, self._pulsanti, self._segni, self._reset, self._inverti = {}, {}, {}, {}, {}
        for numero, sensore in enumerate(sensori):
            riga = 2 * numero  # sotto ogni sensore, la riga del suo reset
            segno = Tratto("sensore")
            dove = QLabel()
            dove.setWordWrap(True)
            dove.setProperty("ruolo", "tenue")
            pulsante = _pulsante("", lambda s=sensore.id_sorgente: self.al_prendi and self.al_prendi(s))
            reset = QLabel()
            reset.setWordWrap(True)
            inverti = _pulsante(
                "Inverti",
                lambda s=sensore.id_sorgente: self.al_inverti and self.al_inverti(s),
                "Scambia avanti e dietro di questo sensore",
            )
            self.griglia_sensori.addWidget(segno, riga, 0)
            self.griglia_sensori.addWidget(QLabel(sensore.nome), riga, 1)
            self.griglia_sensori.addWidget(dove, riga, 2)
            self.griglia_sensori.addWidget(pulsante, riga, 3)
            self.griglia_sensori.addWidget(reset, riga + 1, 1, 1, 2)
            self.griglia_sensori.addWidget(inverti, riga + 1, 3)
            self._segni[sensore.id_sorgente], self._dove[sensore.id_sorgente] = segno, dove
            self._pulsanti[sensore.id_sorgente] = pulsante
            self._reset[sensore.id_sorgente], self._inverti[sensore.id_sorgente] = reset, inverti
        self.griglia_sensori.setColumnStretch(2, 1)

    def _riempi_frecce(self, righe: list[str]) -> None:
        """Per ogni punto in elenco: il nome, e sotto le sue frecce, ognuna con il suo colore e il
        valore di adesso. In cima, che cosa vuol dire ogni colore."""
        self._svuota(self.griglia_frecce)
        self._caselle = {}
        legenda = QWidget()
        in_legenda = QGridLayout(legenda)
        in_legenda.setContentsMargins(0, 0, 0, 2)
        in_legenda.setHorizontalSpacing(3)
        in_legenda.setVerticalSpacing(1)
        parole = [("v", "velocità"), ("a", "accel. dal video"), ("imu", "accel. del sensore"), ("F", "forza")]
        if any(self.analisi.si_puo_allineare(s.id_sorgente) for s in self.analisi.sensori_sul_corpo()):
            parole += [("inc", "inclinazione"), ("rot", "rotazione")]
        if any("fr" in self.analisi.frecce_possibili(s.chi) for s in self.analisi.sensori_sul_corpo()):
            parole.append(("fr", "frenata"))
        for numero, (tipo, parola) in enumerate(parole):
            nome = QLabel(f"<small>{parola}</small>")
            nome.setProperty("ruolo", "tenue")
            in_legenda.addWidget(Tratto(tipo), numero // 3, 2 * (numero % 3))
            in_legenda.addWidget(nome, numero // 3, 2 * (numero % 3) + 1)
        for colonna in (1, 3, 5):
            in_legenda.setColumnStretch(colonna, 1)
        self.griglia_frecce.addWidget(legenda, 0, 0)
        for riga, chi in enumerate(righe, start=1):
            blocco = QWidget()
            nel_blocco = QVBoxLayout(blocco)
            nel_blocco.setContentsMargins(0, 3, 0, 0)
            nel_blocco.setSpacing(2)
            nel_blocco.addWidget(QLabel(self.analisi.nome_di(chi)))
            frecce = QGridLayout()  # tre per riga: un sensore allineato ne ha cinque
            frecce.setContentsMargins(8, 0, 0, 0)
            frecce.setHorizontalSpacing(2)
            frecce.setVerticalSpacing(1)
            for numero, tipo in enumerate(self.analisi.frecce_possibili(chi)):
                casella = QCheckBox()
                casella.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                casella.setToolTip(f"{NOMI_FRECCE[tipo]} di «{self.analisi.nome_di(chi)}»")
                casella.toggled.connect(lambda accesa, c=chi, t=tipo: self._casella_cambiata(c, t, accesa))
                frecce.addWidget(Tratto(tipo), numero // 3, 2 * (numero % 3))
                frecce.addWidget(casella, numero // 3, 2 * (numero % 3) + 1)
                self._caselle[(chi, tipo)] = casella
            for colonna in (1, 3, 5):
                frecce.setColumnStretch(colonna, 1)
            nel_blocco.addLayout(frecce)
            self.griglia_frecce.addWidget(blocco, riga, 0)

    @staticmethod
    def _riga_del_reset(reset: AllineamentoDelSensore) -> str:
        """Sotto il nome del sensore: una parola se è allineato, la riga di controllo se non lo è."""
        if reset.stato == STATO_ALLINEATO:
            return "<small><span style='color: #9FE0B0'>✓ allineato</span></small>"
        if reset.stato == STATO_INCERTO:
            motivi = "; ".join(reset.motivi)
            return (
                f"<small><span style='color: #F2C94C'>? da controllare:</span> {motivi}<br>"
                f"<span style='color: #A8A8A8'>{reset.descrizione}</span></small>"
            )
        if reset.stato == STATO_A_MANO:
            return f"<small><span style='color: #A8A8A8'>a mano · {reset.descrizione}</span></small>"
        return f"<small><span style='color: #A8A8A8'>senza reset: {reset.descrizione}</span></small>"

    def _casella_cambiata(self, chi: str, tipo: str, accesa: bool) -> None:
        if not self._riempiendo and self.al_cambia is not None:
            if chi not in self._aggiunti and not chi.startswith(PREFISSO_IMU) and chi != CENTRO_DI_MASSA:
                self._aggiunti.append(chi)  # spenta l'ultima freccia, il punto resta in elenco
            self.al_cambia(chi, tipo, accesa)

    def aggiorna(self, mostrati: bool | None = None) -> None:
        """Dopo ogni modifica e a ogni frame: sensori, frecce accese con il valore di adesso, scelte."""
        analisi = self.analisi
        self._riempiendo = True
        sensori = analisi.sensori_sul_corpo()
        if [s.id_sorgente for s in sensori] != self._righe_sensori:
            self._righe_sensori = [s.id_sorgente for s in sensori]
            self._riempi_sensori(sensori)
        for sensore in sensori:
            in_mano = self.in_mano == sensore.id_sorgente
            self._segni[sensore.id_sorgente].tipo = "sensore" if sensore.messo else "da mettere"
            self._segni[sensore.id_sorgente].update()
            self._dove[sensore.id_sorgente].setText(
                "<small>lo stai mettendo: un clic sul video</small>"
                if in_mano
                else f"<small>{sensore.dove()}</small>"
            )
            pulsante = self._pulsanti[sensore.id_sorgente]
            pulsante.setText("Sposta" if sensore.messo and not sensore.proposto else "Metti sul video")
            pulsante.setProperty("tipo", "" if sensore.messo else "primario")
            pulsante.style().unpolish(pulsante)
            pulsante.style().polish(pulsante)
            reset = analisi.allineamento_del_sensore(sensore.id_sorgente)
            self._reset[sensore.id_sorgente].setText(self._riga_del_reset(reset))
            self._inverti[sensore.id_sorgente].setVisible(
                reset.stato == STATO_INCERTO and reset.allineamento is not None
            )
        self.riquadro_sensori.setVisible(bool(sensori))
        da_allineare = any(analisi.si_puo_allineare(s.id_sorgente) for s in sensori)
        self.riga_fermo.setVisible(da_allineare)
        fermo = analisi.fermo_dei_sensori() if da_allineare else None
        if fermo is None:
            self.testo_fermo.setText(
                "<small>Non c'è un momento in cui tutti i sensori stanno fermi: porta il video dove "
                "l'atleta è fermo in piedi e premi Azzera qui.</small>"
            )
        else:
            da, a = analisi.secondi_dal_primo_frame(fermo)
            chi = "scelto da te" if analisi.reset_scelto is not None else "trovato da solo"
            self.testo_fermo.setText(f"<small>Fermo in piedi da {da:.1f} a {a:.1f} s, {chi}</small>")
        self.vai_al_fermo.setEnabled(fermo is not None)
        self.da_solo.setVisible(analisi.reset_scelto is not None)
        nota = (
            "Il sensore si lega al segmento del corpo più vicino al clic e lo segue in tutti i "
            "fotogrammi e in tutte le camere."
        )
        if da_allineare:
            nota += (
                " I sensori si allineano da soli: nella registrazione serve un secondo da fermo, in piedi, "
                "prima di mettersi in posizione."
            )
        self.nota_sensori.setText(f"<small>{nota}</small>")
        righe = self._chi_in_elenco()
        if righe != self._righe_frecce:
            self._righe_frecce = righe
            self._riempi_frecce(righe)
        accese = analisi.frecce_accese()
        for chi in righe:
            testi = analisi.valori_delle_frecce(chi)
            for tipo in analisi.frecce_possibili(chi):
                casella = self._caselle[(chi, tipo)]
                casella.setChecked(tipo in accese.get(chi, ()))
                casella.setText(testi.get(tipo, ""))
        self.lunghezza.setValue(round(analisi.lunghezza_frecce * 100))
        self.numeri.setChecked(analisi.numeri_sulle_frecce)
        self.lisciatura.setCurrentIndex(max(self.lisciatura.findData(analisi.taglio_dei_vettori), 0))
        if mostrati is not None:
            self.mostra.setChecked(mostrati)
        note = ["Velocità e accelerazione vengono dal movimento dei punti nel video, lisciato."]
        if analisi.calibrazione(Piano.MOTO) is None:
            note.append("Senza il piano di moto calibrato le frecce ci sono, i numeri no.")
        elif analisi.massa_in_movimento() is None:
            note.append("Per la forza sul centro di massa serve la massa dell'atleta (passo Prova).")
        note.append("Gli impatti durano pochi millesimi e la lisciatura li cancella: lì vale il sensore.")
        self.nota.setText("<small>" + " ".join(note) + "</small>")
        self._riempiendo = False
