"""Riconoscere i punti del corpo in automatico: i pezzi dell'interfaccia e il lavoro in sottofondo.

- `SchedaCorpo`: nella scheda Punti, il riquadro «Riconosci i punti del corpo» (quale camera, quale
  tratto, se agganciare i punti ai marker) e il riquadro «Da controllare», con i tratti in cui la rete
  ha forse sbagliato.
- `BarraCorpo`: sopra il video. Su un tratto da controllare dice che cosa non torna e offre le tre
  risposte: scambia destra e sinistra, va bene così, è nascosto. Altrimenti è la legenda dei punti.
- `DelegatoPunti`: nell'elenco dei punti, sotto il nome, dove il punto c'è lungo il video e di chi è.
- `LavoroCorpo`: fa passare la rete su una camera dopo l'altra, in un thread, senza fermare il resto.
- `ScaricaModelli`: la prima volta, porta sul PC i due file della rete, dopo la conferma del coach.

La rete (`tva_vision.StimatorePosa`) si carica la prima volta che serve, dentro il thread del lavoro,
e resta in memoria finché il programma è aperto. Di reti che trovano i punti ce n'è più d'una
(`tva_io.modelli.RETI_DEI_PUNTI`): quella in uso la sceglie il coach dalla pagella della rete
(`tva_app.pagella`), e vale per chi usa il programma su questo PC, non per la sessione.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QModelIndex, QObject, QPointF, QRectF, QSettings, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)

from tva_app.colori import (
    COLORE_AUTOMATICO,
    COLORE_DA_CONTROLLARE,
    COLORE_STIMATO,
    COLORE_TUO,
    colore_lato,
)
from tva_app.controllo import Analisi, DubbioDelCorpo, RiepilogoCorpo, RiepilogoPunto
from tva_app.decodifica import LavoroSulVideo
from tva_app.impostazioni import decimale
from tva_app.tema import ridisegna
from tva_app.tracciamento import riconosci_nel_tratto
from tva_core import RiferimentoTraccia
from tva_io.modelli import (
    MODELLO_PERSONE,
    MODELLO_PUNTI,
    RETI_DEI_PUNTI,
    ErroreModello,
    ModelloDaScaricare,
    cartella_modelli,
    installato,
    modello_della_rete,
    percorso_modello,
    rete_del_modello,
    scarica_modello,
)
from tva_vision import StimatorePosa

SECONDI_A_FRAME = 0.045
"""Quanto ci vuole per un fotogramma finché non lo si è misurato su questo PC: i 30 ms della rete
(modello medio, quattro core del 2018) più la lettura del video."""
CHIAVE_SCHELETRO = "corpo/scheletro"
"""Nelle impostazioni di chi usa il programma: lo scheletro si adatta da solo, dopo «Riconosci» e a ogni tua
correzione."""
CHIAVE_MODO_SCHELETRO = "vista/scheletro_modo"
"""Nelle impostazioni: che cosa si vede sul video dove c'è lo scheletro («scheletro», «rete», «tutti»)."""
CHIAVE_RETE = "corpo/rete"
"""Nelle impostazioni di chi usa il programma: la rete che trova i punti («rtmpose-l 384×288»)."""
CALCOLI_G = {
    "rtmpose-m": 1.95,
    "rtmpose-m 384×288": 4.37,
    "rtmpose-l 384×288": 9.40,
    "rtmpose-x 384×288": 17.29,
}
"""Miliardi di operazioni per fotogramma di ogni rete, dalla tabella dei modelli Halpe26 di RTMPose
(https://github.com/open-mmlab/mmpose/tree/main/projects/rtmpose): servono a stimare quanto ci mette una
rete mai usata su questo PC. Provate qui il 3/12/2026: la x 384×288 7 volte più lenta della m 256×192."""
RUOLO_RIEPILOGO = Qt.ItemDataRole.UserRole + 1
"""Nell'elenco dei punti: (riepilogo del punto, numero di frame del video)."""
COLORI_COPERTURA = (COLORE_TUO, COLORE_AUTOMATICO, COLORE_AUTOMATICO, COLORE_STIMATO)
"""Per tipo di tratto: tuo, automatico, della rete, della rete e stimato."""
LEGENDA = (
    ("tuo", "tuo", "L'hai segnato tu: non viene mai sovrascritto"),
    ("automatico", "automatico", "Trovato da un algoritmo: la rete, l'inseguimento, un codice ArUco"),
    ("stimato", "nascosto, stimato", "Coperto o incerto: c'è, ma è una stima"),
    ("dubbio", "da controllare", "In un tratto dove qualcosa non torna"),
    (
        "rete",
        "rete",
        "Dove la rete mette il punto, accanto allo scheletro: azzurra se è sicura, grigia se no",
    ),
    ("dedotto", "dedotto", "Lo scheletro dove la rete non lo vede: va dal prima al dopo"),
    ("dx", "destra", "Lo scheletro del lato destro dell'atleta"),
    ("sx", "sinistra", "Lo scheletro del lato sinistro dell'atleta"),
)
"""Come si legge un punto sul video: (campione disegnato, parola, spiegazione)."""


def migliaia(numero: int) -> str:
    """4000 → «4 000», come si scrive in italiano (con uno spazio che non va a capo)."""
    return f"{numero:,}".replace(",", "\N{NARROW NO-BREAK SPACE}")


def in_parole(valore: float | None, unita: str) -> str:
    """0,0213 m → «2,1 cm»; 4,26 px → «4,3 px»; None → «—»."""
    if valore is None:
        return "—"
    if unita == "m":
        return f"{valore * 100:.1f} cm".replace(".", ",")
    return f"{valore:.1f} px".replace(".", ",")


def durata_a_parole(secondi: float) -> str:
    if secondi < 50:
        return "meno di un minuto"
    minuti = round(secondi / 60)
    return "circa un minuto" if minuti <= 1 else f"circa {minuti} minuti"


def _pulsante(testo: str, azione: Callable[[], None], spiegazione: str = "") -> QPushButton:
    pulsante = QPushButton(testo)
    pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    pulsante.setToolTip(spiegazione)
    pulsante.clicked.connect(lambda: azione())
    return pulsante


# --------------------------------------------------------------------------- sopra il video


class Campione(QWidget):
    """Un punto o un tratto di scheletro disegnato come sul video, per la legenda."""

    def __init__(self, tipo: str, genitore: QWidget | None = None):
        super().__init__(genitore)
        self.tipo = tipo
        self.setFixedSize(18, 16)

    def paintEvent(self, _evento) -> None:
        pittore = QPainter(self)
        pittore.setRenderHint(QPainter.RenderHint.Antialiasing)
        centro = QPointF(self.width() / 2, self.height() / 2)
        if self.tipo in ("dx", "sx", "dedotto"):
            stile = Qt.PenStyle.DashLine if self.tipo == "dedotto" else Qt.PenStyle.SolidLine
            pittore.setPen(
                QPen(colore_lato(self.tipo) if self.tipo != "dedotto" else COLORE_STIMATO, 2, stile)
            )
            pittore.drawLine(QPointF(1, centro.y()), QPointF(self.width() - 1, centro.y()))
            return
        if self.tipo == "rete":
            pittore.setPen(QPen(COLORE_AUTOMATICO, 1.8))
            pittore.drawLine(centro + QPointF(-4, -4), centro + QPointF(4, 4))
            pittore.drawLine(centro + QPointF(-4, 4), centro + QPointF(4, -4))
            return
        colore = {
            "tuo": COLORE_TUO, "automatico": COLORE_AUTOMATICO, "stimato": COLORE_STIMATO,
            "dubbio": COLORE_DA_CONTROLLARE,
        }[self.tipo]  # fmt: skip
        if self.tipo == "tuo":
            pieno = QColor(colore)
            pieno.setAlpha(120)
            pittore.setBrush(pieno)
        stile = Qt.PenStyle.DotLine if self.tipo == "stimato" else Qt.PenStyle.SolidLine
        pittore.setPen(QPen(colore, 2, stile))
        pittore.drawEllipse(centro, 5, 5)


class BarraCorpo(QFrame):
    """In alto al centro sul video: il dubbio del frame con le tre risposte, oppure la legenda; e,
    quando nel video le persone sono più di una, la domanda su chi è l'atleta."""

    def __init__(self, genitore: QWidget):
        super().__init__(genitore)
        self.al_annulla_scelta: Callable[[], None] | None = None
        self.al_vai_alla_scelta: Callable[[], None] | None = None
        self.al_scambia: Callable[[], None] | None = None
        self.al_va_bene: Callable[[], None] | None = None
        self.al_nascosto: Callable[[], None] | None = None
        self.al_prossimo: Callable[[], None] | None = None
        self.al_prova: Callable[[int], None] | None = None
        self.al_mostra_rete: Callable[[bool], None] | None = None
        self.al_fine_prova: Callable[[], None] | None = None
        self.al_a_terra: Callable[[bool], None] | None = None
        """La risposta alla domanda dopo una correzione: vale per tutto l'appoggio (True) o solo qui."""
        self.al_appoggio_va_bene: Callable[[], None] | None = None
        self.al_appoggio: Callable[[int], None] | None = None
        self.al_fine_appoggi: Callable[[], None] | None = None
        self.setObjectName("barra_corpo")
        self.setStyleSheet(
            "QFrame#barra_corpo { background: rgba(23,23,23,0.90); border: 1px solid #333;"
            " border-radius: 10px; }"
            "QFrame#barra_corpo QLabel { background: transparent; }"
            "QFrame#barra_corpo QPushButton { padding: 4px 10px; }"
        )
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        colonna = QVBoxLayout(self)
        colonna.setContentsMargins(12, 7, 12, 7)
        colonna.setSpacing(6)

        self.dubbio = QWidget()
        nel_dubbio = QVBoxLayout(self.dubbio)
        nel_dubbio.setContentsMargins(0, 0, 0, 0)
        nel_dubbio.setSpacing(6)
        self.testo = QLabel()
        self.testo.setWordWrap(True)
        self.testo.setMinimumWidth(440)
        nel_dubbio.addWidget(self.testo)
        riga = QHBoxLayout()
        riga.setSpacing(6)
        self.scambia = _pulsante(
            "Scambia dx e sx  (D)",
            lambda: self.al_scambia and self.al_scambia(),
            "In questo tratto i punti di destra passano a sinistra e viceversa. I tuoi restano dove sono.",
        )
        self.va_bene = _pulsante(
            "Va bene così  (Invio)",
            lambda: self.al_va_bene and self.al_va_bene(),
            "I punti sono giusti: il tratto è controllato, si passa al prossimo",
        )
        self.va_bene.setProperty("tipo", "primario")
        self.nascosto = _pulsante(
            "È nascosto  (N)",
            lambda: self.al_nascosto and self.al_nascosto(),
            "In questo tratto il punto non si vede: resta, ma come stimato",
        )
        self.prossimo = _pulsante(
            "dubbio ▶", lambda: self.al_prossimo and self.al_prossimo(), "Al prossimo tratto da controllare"
        )
        for pulsante in (self.scambia, self.va_bene, self.nascosto):
            riga.addWidget(pulsante)
        riga.addStretch(1)
        riga.addWidget(self.prossimo)
        nel_dubbio.addLayout(riga)
        aiuto = QLabel("<small>oppure trascina il punto dove dev'essere: diventa tuo</small>")
        aiuto.setStyleSheet("color: #A8A8A8")
        nel_dubbio.addWidget(aiuto)
        colonna.addWidget(self.dubbio)

        self.legenda = QWidget()
        nella_legenda = QHBoxLayout(self.legenda)
        nella_legenda.setContentsMargins(0, 0, 0, 0)
        nella_legenda.setSpacing(3)
        for tipo, parola, spiegazione in LEGENDA:
            if tipo == "dx":
                nella_legenda.addSpacing(10)
            etichetta = QLabel(f"<small>{parola}</small>")
            for widget in (Campione(tipo), etichetta):
                widget.setToolTip(spiegazione)
                nella_legenda.addWidget(widget)
            nella_legenda.addSpacing(7)
        colonna.addWidget(self.legenda)

        self.scelta = QWidget()
        nella_scelta = QHBoxLayout(self.scelta)
        nella_scelta.setContentsMargins(0, 0, 0, 0)
        nella_scelta.setSpacing(10)
        self.testo_scelta = QLabel()
        self.testo_scelta.setWordWrap(True)
        self.testo_scelta.setMinimumWidth(440)
        nella_scelta.addWidget(self.testo_scelta, 1)
        self.vai_alla_scelta = _pulsante(
            "Vai lì",
            lambda: self.al_vai_alla_scelta and self.al_vai_alla_scelta(),
            "Al fotogramma della scelta",
        )
        self.annulla_scelta = _pulsante(
            "Annulla  (Esc)", lambda: self.al_annulla_scelta and self.al_annulla_scelta(), "Lascia perdere"
        )
        nella_scelta.addWidget(self.vai_alla_scelta)
        nella_scelta.addWidget(self.annulla_scelta)
        colonna.addWidget(self.scelta)
        self.scelta.hide()

        self.prova = QWidget()
        nella_prova = QVBoxLayout(self.prova)
        nella_prova.setContentsMargins(0, 0, 0, 0)
        nella_prova.setSpacing(6)
        self.testo_prova = QLabel()
        self.testo_prova.setWordWrap(True)
        self.testo_prova.setMinimumWidth(440)
        nella_prova.addWidget(self.testo_prova)
        riga = QHBoxLayout()
        riga.setSpacing(6)
        self.prova_prima = _pulsante(
            "◀ prova", lambda: self.al_prova and self.al_prova(-1), "Al fotogramma di prova prima di questo"
        )
        self.prova_dopo = _pulsante(
            "prova ▶", lambda: self.al_prova and self.al_prova(1), "Al prossimo fotogramma di prova"
        )
        self.mostra_rete = QCheckBox("mostra i punti della rete")
        self.mostra_rete.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mostra_rete.setToolTip(
            "Nei fotogrammi di prova i punti della rete sono nascosti, perché non ti guidino mentre segni"
        )
        self.mostra_rete.toggled.connect(lambda acceso: self.al_mostra_rete and self.al_mostra_rete(acceso))
        self.fine_prova = _pulsante(
            "Fine",
            lambda: self.al_fine_prova and self.al_fine_prova(),
            "Smetti di segnare i fotogrammi di prova",
        )
        for widget in (self.prova_prima, self.prova_dopo, self.mostra_rete):
            riga.addWidget(widget)
        riga.addStretch(1)
        riga.addWidget(self.fine_prova)
        nella_prova.addLayout(riga)
        colonna.addWidget(self.prova)
        self.prova.hide()

        self.piede = QWidget()
        nel_piede = QVBoxLayout(self.piede)
        nel_piede.setContentsMargins(0, 0, 0, 0)
        nel_piede.setSpacing(6)
        self.testo_piede = QLabel()
        self.testo_piede.setWordWrap(True)
        self.testo_piede.setMinimumWidth(480)
        nel_piede.addWidget(self.testo_piede)
        riga = QHBoxLayout()
        riga.setSpacing(6)
        self.a_terra_si = _pulsante(
            "Sì, in tutto l'appoggio  (Invio)",
            lambda: self.al_a_terra and self.al_a_terra(True),
            "Dal contatto allo stacco il punto sta dove l'hai messo: fermo a terra",
        )
        self.a_terra_si.setProperty("tipo", "primario")
        self.a_terra_no = _pulsante(
            "Solo qui",
            lambda: self.al_a_terra and self.al_a_terra(False),
            "Il punto resta solo in questo fotogramma",
        )
        self.appoggio_va_bene = _pulsante(
            "Va bene  (Invio)",
            lambda: self.al_appoggio_va_bene and self.al_appoggio_va_bene(),
            "Metatarso e punta vanno bene: si passa al prossimo appoggio",
        )
        self.appoggio_va_bene.setProperty("tipo", "primario")
        self.appoggio_prima = _pulsante(
            "◀ appoggio", lambda: self.al_appoggio and self.al_appoggio(-1), "All'appoggio prima di questo"
        )
        self.appoggio_dopo = _pulsante(
            "appoggio ▶", lambda: self.al_appoggio and self.al_appoggio(1), "Al prossimo appoggio"
        )
        self.fine_appoggi = _pulsante(
            "Fine",
            lambda: self.al_fine_appoggi and self.al_fine_appoggi(),
            "Smetti di correggere gli appoggi",
        )
        for widget in (
            self.a_terra_si,
            self.a_terra_no,
            self.appoggio_va_bene,
            self.appoggio_prima,
            self.appoggio_dopo,
        ):
            riga.addWidget(widget)
        riga.addStretch(1)
        riga.addWidget(self.fine_appoggi)
        nel_piede.addLayout(riga)
        colonna.addWidget(self.piede)
        self.piede.hide()
        self.hide()

    def mostra_scelta(self, persone: int, qui: bool, dove: str) -> None:
        """La domanda su chi è l'atleta. `persone`: quante ne vede il programma nel fotogramma della
        scelta (0: lo indica il coach, a mano); `qui`: se a schermo c'è quel fotogramma; `dove`: dove
        si fa la scelta, a parole («al fotogramma 12»)."""
        if not qui:
            testo = f"<b>Chi è l'atleta?</b> La scelta si fa {dove}."
        elif persone > 1:
            testo = (
                f"<b>Vedo {persone} persone in questo fotogramma: clicca sull'atleta.</b><br>"
                "<small>Seguo solo lui. Se non è fra queste, trascina un riquadro attorno a lui.</small>"
            )
        else:
            testo = (
                "<b>Trascina un riquadro attorno all'atleta.</b><br>"
                "<small>Da qui lo seguo in avanti e all'indietro, per tutto il tratto da riconoscere.</small>"
            )
        self.testo_scelta.setText(testo)
        self.vai_alla_scelta.setVisible(not qui)
        self.dubbio.hide()
        self.legenda.hide()
        self.prova.hide()
        self.scelta.show()
        self.piede.hide()
        self._sistema()

    def mostra_dubbio(self, dubbio: DubbioDelCorpo, aperti: int, altri: bool) -> None:
        """`aperti`: quanti tratti restano da controllare; `altri`: se ce n'è uno dopo questo."""
        quanti = "è l'ultimo" if aperti == 1 else f"ne restano {aperti}"
        self.testo.setText(
            f'<span style="color:{COLORE_DA_CONTROLLARE.name()}">●</span> '
            f"<b>Da controllare</b> ({quanti}) · {dubbio.descrizione()}"
        )
        self.scambia.setEnabled(bool(dubbio.coppie))
        self.prossimo.setEnabled(altri)
        self.legenda.hide()
        self.scelta.hide()
        self.prova.hide()
        self.dubbio.show()
        self.piede.hide()
        self._sistema()

    def mostra_legenda(self) -> None:
        self.dubbio.hide()
        self.scelta.hide()
        self.prova.hide()
        self.legenda.show()
        self.piede.hide()
        self._sistema()

    def mostra_prova(
        self, numero: int | None, quanti: int, segnati: int, prima: bool, dopo: bool, rete_visibile: bool
    ) -> None:
        """I fotogrammi di prova. `numero`: quale di loro è a schermo (da 1), None se non è uno di loro;
        `segnati`: in quanti il coach ha segnato almeno un punto."""
        conto = f"segnati {segnati} di {quanti}"
        if numero is None:
            testo = f"<b>Fotogrammi di prova</b> · {conto} · vai a uno con ◀ ▶"
        else:
            nascosti = (
                "" if rete_visibile else " I punti della rete qui non si vedono, perché non ti guidino."
            )
            testo = (
                f"<b>Fotogramma di prova {numero} di {quanti}</b> · segna tu i punti che vuoi controllare, "
                f"anche quelli che ti sembrano giusti.<br><small>{conto}.{nascosti}</small>"
            )
        self.testo_prova.setText(testo)
        self.prova_prima.setEnabled(prima)
        self.prova_dopo.setEnabled(dopo)
        self.mostra_rete.blockSignals(True)
        self.mostra_rete.setChecked(rete_visibile)
        self.mostra_rete.blockSignals(False)
        self.dubbio.hide()
        self.scelta.hide()
        self.legenda.hide()
        self.prova.show()
        self.piede.hide()
        self._sistema()

    def mostra_domanda_a_terra(self, punto: str, primo: int, ultimo: int) -> None:
        """Dopo una correzione del metatarso o della punta in un appoggio: vale per tutto l'appoggio?"""
        self.testo_piede.setText(
            f"<b>«{punto}»</b> corretto. Nell'appoggio (fotogrammi {primo + 1}-{ultimo + 1}) sta fermo a "
            "terra: lo metto qui in tutto l'appoggio?"
        )
        for widget, visibile in (
            (self.a_terra_si, True), (self.a_terra_no, True), (self.appoggio_va_bene, False),
            (self.appoggio_prima, False), (self.appoggio_dopo, False), (self.fine_appoggi, False),
        ):  # fmt: skip
            widget.setVisible(visibile)
        self._solo_il_piede()

    def mostra_giro_appoggi(
        self,
        numero: int,
        quanti: int,
        lato: str,
        primo: int,
        ultimo: int,
        stato: str,
        prima: bool,
        dopo: bool,
    ) -> None:
        """Il giro degli appoggi. `stato`: "fatto", "proposta" (metatarso e punta proposti dagli appoggi di
        prima) o "da fare"."""
        testa = f"<b>Appoggio {numero + 1} di {quanti} · {lato} · fotogrammi {primo + 1}-{ultimo + 1}.</b> "
        if stato == "fatto":
            spiega = "Metatarso e punta sono fermi a terra in tutto l'appoggio. Per cambiarli, trascinali."
        elif stato == "proposta":
            spiega = (
                "Metatarso e punta li ho proposti dagli appoggi di prima (i cerchi tratteggiati): se vanno "
                "bene, Invio; se no mettili tu."
            )
        else:
            spiega = (
                f"Metti tu il metatarso {lato} (la cerniera) e la punta {lato}: valgono per tutto l'appoggio."
            )
        self.testo_piede.setText(testa + spiega)
        self.appoggio_va_bene.setEnabled(stato in ("fatto", "proposta"))
        self.appoggio_prima.setEnabled(prima)
        self.appoggio_dopo.setEnabled(dopo)
        for widget, visibile in (
            (self.a_terra_si, False), (self.a_terra_no, False), (self.appoggio_va_bene, True),
            (self.appoggio_prima, True), (self.appoggio_dopo, True), (self.fine_appoggi, True),
        ):  # fmt: skip
            widget.setVisible(visibile)
        self._solo_il_piede()

    def _solo_il_piede(self) -> None:
        self.dubbio.hide()
        self.scelta.hide()
        self.legenda.hide()
        self.prova.hide()
        self.piede.show()
        self._sistema()

    def _sistema(self) -> None:
        self.show()
        self.sistema()
        self.raise_()

    def sistema(self) -> None:
        """Al suo posto: in alto, al centro del video."""
        self.setMaximumWidth(max(self.parentWidget().width() - 24, 200))
        self.adjustSize()
        self.move(max((self.parentWidget().width() - self.width()) // 2, 8), 10)


# --------------------------------------------------------------------------- l'elenco dei punti


class DelegatoPunti(QStyledItemDelegate):
    """Una riga dell'elenco dei punti con, sotto il nome, una striscia lunga come il video: arancione
    dove il punto è del coach, azzurra dove è automatico, grigia dove è stimato."""

    ALTEZZA_STRISCIA = 3

    def sizeHint(self, opzione: QStyleOptionViewItem, indice: QModelIndex) -> QSize:
        misura = super().sizeHint(opzione, indice)
        return QSize(misura.width(), misura.height() + self.ALTEZZA_STRISCIA + 1)

    def paint(self, pittore: QPainter, opzione: QStyleOptionViewItem, indice: QModelIndex) -> None:
        super().paint(pittore, opzione, indice)
        dati = indice.data(RUOLO_RIEPILOGO)
        if not dati:
            return
        riepilogo, n_frame = dati
        if not riepilogo.copertura or n_frame < 1:
            return
        sinistra, larghezza = opzione.rect.left() + 6, opzione.rect.width() - 12
        y = opzione.rect.bottom() - self.ALTEZZA_STRISCIA
        pittore.save()
        pittore.setPen(Qt.PenStyle.NoPen)
        pittore.setBrush(QColor(255, 255, 255, 22))
        pittore.drawRect(QRectF(sinistra, y, larghezza, self.ALTEZZA_STRISCIA))
        # Prima i tratti automatici, sopra quelli del coach: pochi frame suoi non devono sparire.
        for primo, ultimo, tipo in sorted(riepilogo.copertura, key=lambda tratto: tratto[2] == 0):
            x0 = sinistra + larghezza * primo / n_frame
            x1 = sinistra + larghezza * (ultimo + 1) / n_frame
            pittore.setBrush(COLORI_COPERTURA[tipo])
            pittore.drawRect(QRectF(x0, y, max(x1 - x0, 2.0 if tipo == 0 else 1.0), self.ALTEZZA_STRISCIA))
        pittore.restore()


def testo_del_punto(punto: str, riepilogo: RiepilogoPunto, nel_frame: bool, dubbi: int) -> str:
    """La riga dell'elenco: «● ginocchio sx   4 000 · 2 tuoi · nascosto 412 · 3 dubbi»."""
    testo = f"{'●' if nel_frame else '  '} {punto}"
    if not riepilogo.campioni:
        return testo
    if not riepilogo.della_rete:
        return f"{testo}   ({riepilogo.campioni})"  # come sempre, senza la rete
    parti = [migliaia(riepilogo.campioni)]
    if riepilogo.tuoi:
        parti.append(f"{migliaia(riepilogo.tuoi)} {'tuo' if riepilogo.tuoi == 1 else 'tuoi'}")
    if riepilogo.stimati:
        parti.append(f"nascosto {migliaia(riepilogo.stimati)}")
    if dubbi:
        parti.append(f"{dubbi} {'dubbio' if dubbi == 1 else 'dubbi'}")
    return f"{testo}   " + " · ".join(parti)


# --------------------------------------------------------------------------- la scheda Punti


@dataclass(frozen=True)
class SceltaCorpo:
    """Che cosa riconoscere: le camere, in ordine, ognuna con i suoi frame; e se agganciare ai marker."""

    camere: tuple[tuple[str, tuple[int, ...]], ...]
    aggancia_ai_marker: bool

    @property
    def fotogrammi(self) -> int:
        return sum(len(indici) for _, indici in self.camere)


RETI_DEL_CORPO = tuple(rete_del_modello(m) for m in RETI_DEI_PUNTI)
"""Le reti che trovano i punti del corpo, dalla più leggera."""
RUOLO_NOME = Qt.ItemDataRole.UserRole + 1
RUOLO_SOTTO = Qt.ItemDataRole.UserRole + 2
RUOLO_STATO = Qt.ItemDataRole.UserRole + 3
RUOLO_NOTA = Qt.ItemDataRole.UserRole + 4
COLORI_DELLO_STATO = {"in uso": QColor("#9FE0B0"), "sul PC": QColor("#A8A8A8")}


def tempo_misurato(rete: str) -> bool:
    """Il tempo a fotogramma della rete è misurato su questo PC (altrimenti è stimato dai suoi calcoli)."""
    return QSettings().contains(_chiave_dei_secondi(rete))


class DelegatoRete(QStyledItemDelegate):
    """Nella tendina delle reti: il nome e, a destra, se è in uso, sul PC o da scaricare; sotto, quanto ci
    mette e quanto sbaglia sui piedi. L'ultima voce è la nota, in piccolo."""

    def sizeHint(self, opzione: QStyleOptionViewItem, indice: QModelIndex) -> QSize:
        return QSize(420, 40 if indice.data(RUOLO_NOTA) else 44)

    def paint(self, pittore: QPainter, opzione: QStyleOptionViewItem, indice: QModelIndex) -> None:
        pittore.save()
        riquadro = opzione.rect
        piccolo = QFont(opzione.font)
        piccolo.setPixelSize(11)
        nota = indice.data(RUOLO_NOTA)
        if nota:
            pittore.setPen(QPen(QColor(60, 60, 60)))
            pittore.drawLine(riquadro.topLeft(), riquadro.topRight())
            pittore.setFont(piccolo)
            pittore.setPen(QColor(150, 150, 150))
            pittore.drawText(riquadro.adjusted(10, 3, -10, -3), Qt.TextFlag.TextWordWrap, nota)
            pittore.restore()
            return
        if opzione.state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver):
            pittore.fillRect(riquadro, QColor(42, 33, 18))
        stato = indice.data(RUOLO_STATO) or ""
        if stato == "in uso":
            pittore.fillRect(riquadro.x(), riquadro.y(), 3, riquadro.height(), QColor("#FF9900"))
        grassetto = QFont(opzione.font)
        grassetto.setBold(True)
        sopra = riquadro.adjusted(12, 4, -10, -riquadro.height() // 2)
        pittore.setFont(grassetto)
        pittore.setPen(QColor(237, 237, 237))
        pittore.drawText(
            sopra, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, indice.data(RUOLO_NOME)
        )
        pittore.setFont(piccolo)
        pittore.setPen(COLORI_DELLO_STATO.get(stato, QColor("#FFB84D")))
        pittore.drawText(sopra, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, stato)
        pittore.setPen(QColor(168, 168, 168))
        sotto = riquadro.adjusted(12, riquadro.height() // 2, -10, -4)
        pittore.drawText(
            sotto, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, indice.data(RUOLO_SOTTO)
        )
        pittore.restore()


class TendinaReti(QComboBox):
    """La tendina della riga «Rete»: aprendola si rileggono i tempi e la pagella (non a ogni fotogramma)."""

    def __init__(self, al_apri: Callable[[], None]):
        super().__init__()
        self.al_apri = al_apri
        self.setItemDelegate(DelegatoRete(self))
        self.view().setMinimumWidth(440)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(14)  # chiusa, nel pannello stretto il nome si accorcia

    def showPopup(self) -> None:
        self.al_apri()
        super().showPopup()


class SchedaCorpo(QWidget):
    """I due riquadri in cima alla scheda Punti."""

    def __init__(self, analisi: Analisi, genitore: QWidget | None = None):
        super().__init__(genitore)
        self.analisi = analisi
        self.al_riconosci: Callable[[SceltaCorpo], None] | None = None
        self.al_ferma: Callable[[], None] | None = None
        self.al_dubbio: Callable[[int], None] | None = None
        self.al_va_bene: Callable[[], None] | None = None
        self.al_indica: Callable[[], None] | None = None
        self.al_togli_atleta: Callable[[], None] | None = None
        self.al_prova: Callable[[], None] | None = None
        self.al_pagella: Callable[[], None] | None = None
        self.al_rifai_scheletro: Callable[[], None] | None = None
        self.al_modo_scheletro: Callable[[str], None] | None = None
        """Che cosa si vede sul video dove c'è lo scheletro: «scheletro», «rete», «tutti»."""
        self.al_giro_appoggi: Callable[[], None] | None = None
        self.al_vai_appoggio: Callable[[int], None] | None = None
        self.al_rete: Callable[[str], None] | None = None
        """Il coach ha scelto un'altra rete nella riga «Rete» (è già quella in uso)."""
        self.cartella_modelli: Path | None = None
        """Dove sono i modelli delle reti (None: la cartella del programma)."""
        self._firma_reti: tuple | None = None
        self.in_corso = False
        self._pronta = False
        """Finché i riquadri si costruiscono i controlli cambiano valore: non è ancora una scelta."""
        colonna = QVBoxLayout(self)
        colonna.setContentsMargins(0, 0, 0, 4)
        colonna.setSpacing(8)
        colonna.addWidget(self._riquadro_riconosci())
        colonna.addWidget(self._riquadro_dubbi())
        colonna.addWidget(self._riquadro_scheletro())
        colonna.addWidget(self._riquadro_piede())
        colonna.addWidget(self._riquadro_pagella())
        self._pronta = True
        self.aggiorna()

    @staticmethod
    def _riquadro(titolo: str) -> tuple[QFrame, QVBoxLayout, QHBoxLayout]:
        riquadro = QFrame()
        riquadro.setProperty("ruolo", "riquadro")
        colonna = QVBoxLayout(riquadro)
        colonna.setContentsMargins(12, 10, 12, 10)
        colonna.setSpacing(7)
        testa = QHBoxLayout()
        etichetta = QLabel(titolo)
        etichetta.setStyleSheet("font-weight: 600")
        testa.addWidget(etichetta, 1)
        colonna.addLayout(testa)
        return riquadro, colonna, testa

    def _riquadro_riconosci(self) -> QFrame:
        riquadro, colonna, _ = self._riquadro("Riconosci i punti del corpo")
        # Camera: quale, e se anche le altre.
        self.riga_camera = QWidget()
        riga = QHBoxLayout(self.riga_camera)
        riga.setContentsMargins(0, 0, 0, 0)
        riga.addWidget(QLabel("Camera"))
        self.scelta_camera = QComboBox()
        self.scelta_camera.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scelta_camera.currentIndexChanged.connect(lambda _: self._aggiorna_stima())
        riga.addWidget(self.scelta_camera, 1)
        self.anche_le_altre = QCheckBox("anche le altre")
        self.anche_le_altre.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.anche_le_altre.setToolTip("Una camera dopo l'altra, ognuna con i suoi punti")
        self.anche_le_altre.toggled.connect(lambda _: self._aggiorna_stima())
        riga.addWidget(self.anche_le_altre)
        colonna.addWidget(self.riga_camera)
        # Rete: quale trova i punti (tavola AS1), per tutte le prove.
        riga = QHBoxLayout()
        riga.addWidget(QLabel("Rete"))
        self.scelta_rete = TendinaReti(lambda: self._riempi_reti(con_la_pagella=True))
        self.scelta_rete.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scelta_rete.setToolTip(
            "La rete che trova i punti del corpo con «Riconosci», per tutte le prove. Più fitta la griglia "
            "(384×288), più pixel vede del piede, ma più ci mette"
        )
        self.scelta_rete.currentIndexChanged.connect(self._rete_scelta)
        riga.addWidget(self.scelta_rete, 1)
        colonna.addLayout(riga)
        # Tratto: tutto, fra due fotogrammi, i pezzi del montaggio.
        riga = QHBoxLayout()
        riga.setSpacing(4)
        riga.addWidget(QLabel("Tratto"))
        self.tratti = QButtonGroup(self)
        for chiave, testo, spiegazione in (
            ("tutto", "tutto", "Tutto il video della camera"),
            ("fra", "fra due fotogrammi", "Solo da un fotogramma a un altro"),
            ("montaggio", "montaggio", "Solo i pezzi tenuti nel montaggio"),
        ):
            pulsante = QPushButton(testo)
            pulsante.setCheckable(True)
            pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            pulsante.setToolTip(spiegazione)
            pulsante.setProperty("tratto", chiave)
            pulsante.setStyleSheet("padding: 4px 8px")
            self.tratti.addButton(pulsante)
            riga.addWidget(pulsante)
        riga.addStretch(1)
        self.tratti.buttons()[0].setChecked(True)
        self.tratti.buttonToggled.connect(lambda *_: self._tratto_cambiato())
        colonna.addLayout(riga)
        self.riga_fra = QWidget()
        riga = QHBoxLayout(self.riga_fra)
        riga.setContentsMargins(0, 0, 0, 0)
        riga.setSpacing(4)
        self.dal, self.al = QSpinBox(), QSpinBox()
        for testo, casella, qui in (("dal", self.dal, "da qui"), ("al", self.al, "a qui")):
            casella.setRange(1, self.analisi.n_frame)
            casella.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
            casella.valueChanged.connect(lambda _: self._aggiorna_stima())
            riga.addWidget(QLabel(testo))
            riga.addWidget(casella, 1)
            riga.addWidget(
                _pulsante(
                    qui, lambda c=casella: c.setValue(self.analisi.indice + 1), "Il fotogramma corrente"
                )
            )
        self.al.setValue(self.analisi.n_frame)
        self.riga_fra.hide()
        colonna.addWidget(self.riga_fra)
        # Atleta: chi seguire, se nel video c'è più di una persona.
        riga = QHBoxLayout()
        riga.setSpacing(4)
        riga.addWidget(QLabel("Atleta"))
        self.testo_atleta = QLabel()
        self.testo_atleta.setProperty("ruolo", "tenue")
        self.testo_atleta.setWordWrap(True)
        riga.addWidget(self.testo_atleta, 1)
        self.indica = _pulsante(
            "Indica sul video…",
            lambda: self.al_indica and self.al_indica(),
            "In questo fotogramma trascini un riquadro attorno all'atleta: la rete segue lui, in avanti e "
            "all'indietro. Serve se nel video c'è qualcun altro, o se ha seguito la persona sbagliata",
        )
        self.togli_atleta = _pulsante(
            "Togli",
            lambda: self.al_togli_atleta and self.al_togli_atleta(),
            "Toglie le indicazioni: l'atleta torna a sceglierlo il programma",
        )
        riga.addWidget(self.indica)
        riga.addWidget(self.togli_atleta)
        colonna.addLayout(riga)
        self.aggancia = QCheckBox("aggancia ai marker, dove ci sono")
        self.aggancia.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.aggancia.setToolTip(
            "Un punto trovato vicino a un marker prende il centro del marker, che è più preciso"
        )
        self.aggancia.setChecked(QSettings().value("corpo/aggancia", True, type=bool))
        self.aggancia.toggled.connect(lambda attivo: QSettings().setValue("corpo/aggancia", attivo))
        colonna.addWidget(self.aggancia)
        riga = QHBoxLayout()
        self.pulsante = _pulsante("Riconosci", self._premuto)
        self.pulsante.setProperty("tipo", "primario")
        riga.addWidget(self.pulsante)
        riga.addStretch(1)
        colonna.addLayout(riga)
        self.stima = QLabel()
        self.stima.setProperty("ruolo", "tenue")
        self.stima.setWordWrap(True)
        colonna.addWidget(self.stima)
        self.stato = QLabel()
        self.stato.setWordWrap(True)
        self.stato.setProperty("ruolo", "tenue")
        colonna.addWidget(self.stato)
        return riquadro

    def _riquadro_dubbi(self) -> QFrame:
        self.riquadro_dubbi, colonna, testa = self._riquadro("Da controllare")
        self.conto_dubbi = QLabel()
        self.conto_dubbi.setProperty("ruolo", "tenue")
        testa.addWidget(self.conto_dubbi)
        self.testo_dubbio = QLabel()
        self.testo_dubbio.setWordWrap(True)
        self.testo_dubbio.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        # Tre righe sempre: passando su un dubbio il riquadro non si allunga a ogni frame.
        self.testo_dubbio.setMinimumHeight(3 * self.testo_dubbio.fontMetrics().lineSpacing())
        colonna.addWidget(self.testo_dubbio)
        riga = QHBoxLayout()
        riga.setSpacing(4)
        self.dubbio_prima = _pulsante("◀ dubbio", lambda: self.al_dubbio and self.al_dubbio(-1))
        self.dubbio_dopo = _pulsante("dubbio ▶", lambda: self.al_dubbio and self.al_dubbio(1))
        self.va_bene = _pulsante(
            "va bene così",
            lambda: self.al_va_bene and self.al_va_bene(),
            "I punti di questo tratto sono giusti",
        )
        for pulsante in (self.dubbio_prima, self.dubbio_dopo, self.va_bene):
            riga.addWidget(pulsante)
        riga.addStretch(1)
        colonna.addLayout(riga)
        return self.riquadro_dubbi

    def _riquadro_scheletro(self) -> QFrame:
        """Lo scheletro che si adatta al video (tavola AT1): da solo o no, che cosa si vede, le lunghezze,
        che cosa succede in questo fotogramma, «Rifai lo scheletro»."""
        riquadro, colonna, testa = self._riquadro("Scheletro")
        self.conto_scheletro = QLabel()
        self.conto_scheletro.setProperty("ruolo", "tenue")
        testa.addWidget(self.conto_scheletro)
        self.scheletro_da_solo = QCheckBox("adatta lo scheletro da solo, dopo «Riconosci»")
        self.scheletro_da_solo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scheletro_da_solo.setToolTip(
            "Lo scheletro a pezzi rigidi, con le lunghezze della ripresa, si mette sui punti della rete "
            "(non su quelli con il voto basso, né sui picchi) e passa per i tuoi. Dove un arto è coperto va "
            "dal prima al dopo. Si rifà da solo dopo «Riconosci» e a ogni tua correzione; misure, angoli e "
            "modello lo usano"
        )
        self.scheletro_da_solo.setChecked(QSettings().value(CHIAVE_SCHELETRO, True, type=bool))
        self.scheletro_da_solo.toggled.connect(
            lambda acceso: QSettings().setValue(CHIAVE_SCHELETRO, bool(acceso))
        )
        colonna.addWidget(self.scheletro_da_solo)
        riga = QHBoxLayout()
        riga.setSpacing(4)
        riga.addWidget(QLabel("Sul video"))
        self.modi_scheletro = QButtonGroup(self)
        modo = QSettings().value(CHIAVE_MODO_SCHELETRO, "tutti", type=str)
        for chiave, testo, spiegazione in (
            ("scheletro", "scheletro", "Solo lo scheletro (e i tuoi punti)"),
            ("rete", "rete", "Solo i punti della rete, come li trova lei"),
            ("tutti", "tutti e due", "Lo scheletro e, come croci, i punti della rete"),
        ):
            pulsante = QPushButton(testo)
            pulsante.setCheckable(True)
            pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            pulsante.setToolTip(spiegazione)
            pulsante.setProperty("modo", chiave)
            pulsante.setStyleSheet("padding: 4px 8px")
            pulsante.setChecked(chiave == modo)
            self.modi_scheletro.addButton(pulsante)
            riga.addWidget(pulsante)
        riga.addStretch(1)
        self.modi_scheletro.buttonToggled.connect(
            lambda pulsante, acceso: acceso and self._modo_scelto(pulsante)
        )
        colonna.addLayout(riga)
        self.testo_scheletro = QLabel()
        self.testo_scheletro.setWordWrap(True)
        self.testo_scheletro.setProperty("ruolo", "tenue")
        colonna.addWidget(self.testo_scheletro)
        self.qui_scheletro = QLabel()
        self.qui_scheletro.setWordWrap(True)
        colonna.addWidget(self.qui_scheletro)
        riga = QHBoxLayout()
        self.rifai_scheletro = _pulsante(
            "Rifai lo scheletro",
            lambda: self.al_rifai_scheletro and self.al_rifai_scheletro(),
            "Lo adatta di nuovo adesso, su tutti i punti di questa camera",
        )
        riga.addWidget(self.rifai_scheletro)
        riga.addStretch(1)
        colonna.addLayout(riga)
        return riquadro

    def _modo_scelto(self, pulsante: QPushButton) -> None:
        modo = pulsante.property("modo")
        QSettings().setValue(CHIAVE_MODO_SCHELETRO, modo)
        if self.al_modo_scheletro is not None:
            self.al_modo_scheletro(modo)

    def aggiorna_scheletro(self, stato: str, lunghezze: str, qui: str, si_rifa: bool) -> None:
        """Già scritti: lo stato («adattato», «sto adattando…»), le lunghezze dei pezzi, che cosa succede in
        questo fotogramma; e se «Rifai lo scheletro» ha senso (c'è un riconoscimento)."""
        self.conto_scheletro.setText(stato)
        self.testo_scheletro.setText(f"<small>{lunghezze}</small>" if lunghezze else "")
        self.testo_scheletro.setVisible(bool(lunghezze))
        self.qui_scheletro.setText(qui)
        self.qui_scheletro.setVisible(bool(qui))
        self.rifai_scheletro.setEnabled(si_rifa)

    def _riquadro_piede(self) -> QFrame:
        riquadro, colonna, testa = self._riquadro("Piede a due pezzi")
        self.conto_appoggi = QLabel()
        self.conto_appoggi.setProperty("ruolo", "tenue")
        testa.addWidget(self.conto_appoggi)
        self.testo_piede = QLabel()
        self.testo_piede.setWordWrap(True)
        self.testo_piede.setProperty("ruolo", "tenue")
        colonna.addWidget(self.testo_piede)
        self.elenco_appoggi = QListWidget()
        self.elenco_appoggi.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.elenco_appoggi.setMaximumHeight(112)
        self.elenco_appoggi.itemClicked.connect(
            lambda voce: (
                self.al_vai_appoggio and self.al_vai_appoggio(int(voce.data(Qt.ItemDataRole.UserRole)))
            )
        )
        colonna.addWidget(self.elenco_appoggi)
        riga = QHBoxLayout()
        self.pulsante_appoggi = _pulsante(
            "Un appoggio dopo l'altro",
            lambda: self.al_giro_appoggi and self.al_giro_appoggi(),
            "Ti porta in ogni appoggio: metti metatarso e punta una volta, valgono per tutto l'appoggio",
        )
        riga.addWidget(self.pulsante_appoggi)
        riga.addStretch(1)
        colonna.addLayout(riga)
        return riquadro

    def aggiorna_piede(self, righe: list[tuple[int, str, int, int, str]], lunghezze: str) -> None:
        """Gli appoggi (numero, lato, primo, ultimo, stato) e le lunghezze del piede, già scritte."""
        corretti = sum(stato == "fatto" for *_, stato in righe)
        self.conto_appoggi.setText(f"{corretti} di {len(righe)} corretti" if righe else "")
        if not righe:
            self.testo_piede.setText(
                "<small>Servono gli appoggi: contatti e stacchi segnati (scheda Eventi) o gli IMU dei piedi. "
                "Poi una correzione del metatarso e della punta vale per tutto l'appoggio.</small>"
            )
        else:
            self.testo_piede.setText(f"<small>{lunghezze}</small>")
        self.elenco_appoggi.setVisible(bool(righe))
        self.pulsante_appoggi.setEnabled(bool(righe))
        voci = [
            f"{numero + 1} · {lato} · {primo + 1}-{ultimo + 1} · {stato}"
            for numero, lato, primo, ultimo, stato in righe
        ]
        if [self.elenco_appoggi.item(i).text() for i in range(self.elenco_appoggi.count())] != voci:
            self.elenco_appoggi.clear()
            for (numero, *_), testo in zip(righe, voci, strict=True):
                voce = QListWidgetItem(testo)
                voce.setData(Qt.ItemDataRole.UserRole, numero)
                self.elenco_appoggi.addItem(voce)

    def _riquadro_pagella(self) -> QFrame:
        riquadro, colonna, testa = self._riquadro("Pagella della rete")
        self.conto_prova = QLabel()
        self.conto_prova.setProperty("ruolo", "tenue")
        testa.addWidget(self.conto_prova)
        self.testo_pagella = QLabel()
        self.testo_pagella.setWordWrap(True)
        self.testo_pagella.setProperty("ruolo", "tenue")
        colonna.addWidget(self.testo_pagella)
        riga = QHBoxLayout()
        riga.setSpacing(4)
        self.pulsante_prova = _pulsante(
            "Fotogrammi di prova",
            lambda: self.al_prova and self.al_prova(),
            "Ti porta, uno dopo l'altro, in fotogrammi scelti a caso: lì segni a mano i punti da controllare",
        )
        self.pulsante_pagella = _pulsante(
            "Pagella…",
            lambda: self.al_pagella and self.al_pagella(),
            "Di quanto sbaglia la rete, punto per punto, e le reti più grandi a confronto",
        )
        riga.addWidget(self.pulsante_prova)
        riga.addWidget(self.pulsante_pagella)
        riga.addStretch(1)
        colonna.addLayout(riga)
        return riquadro

    # ------------------------------------------------------------------- scelte

    def _tratto(self) -> str:
        return self.tratti.checkedButton().property("tratto")

    def _tratto_cambiato(self) -> None:
        self.riga_fra.setVisible(self._tratto() == "fra")
        self._aggiorna_stima()

    def scelta(self) -> SceltaCorpo:
        """Le camere scelte e i loro frame, come stanno adesso i controlli."""
        analisi = self.analisi
        tutte = analisi.video_della_sessione
        prima = self.scelta_camera.currentData() or analisi.id_video
        camere = [prima] if prima in tutte else [analisi.id_video]
        if self.anche_le_altre.isChecked():
            camere += [v for v in tutte if v not in camere]
        scelte = []
        for id_video in camere:
            indici = analisi.frame_del_tratto(
                id_video, self._tratto(), self.dal.value() - 1, self.al.value() - 1
            )
            if indici:
                scelte.append((id_video, tuple(indici)))
        return SceltaCorpo(tuple(scelte), self.aggancia.isEnabled() and self.aggancia.isChecked())

    def _premuto(self) -> None:
        if self.in_corso:
            if self.al_ferma is not None:
                self.al_ferma()
        elif self.al_riconosci is not None:
            self.al_riconosci(self.scelta())

    # ------------------------------------------------------------------- la rete

    def _firma(self) -> tuple:
        """Quello che si legge nella riga «Rete» chiusa: quale è in uso, i tempi, che cosa c'è sul PC."""
        return (
            rete_in_uso(),
            tuple(round(secondi_a_frame(rete), 5) for rete in RETI_DEL_CORPO),
            tuple(self._sul_pc(rete) for rete in RETI_DEL_CORPO),
        )

    def _sul_pc(self, rete: str) -> bool:
        modello = modello_della_rete(rete)
        return modello is not None and installato(modello, self.cartella_modelli)

    def _riempi_reti(self, con_la_pagella: bool = False) -> None:
        """La tendina delle reti: per ognuna, se è in uso, sul PC o da scaricare; quanto ci mette a
        fotogramma (misurato su questo PC, o stimato) e per il tratto scelto; aprendola, anche l'errore sui
        piedi nella pagella di questa prova, se c'è."""
        tendina = self.scelta_rete
        in_uso = rete_in_uso()
        fotogrammi = self.scelta().fotogrammi if self._pronta else 0
        piedi, unita = (self.analisi.errori_sui_piedi() if con_la_pagella else None) or ({}, "")
        self._firma_reti = self._firma()
        tendina.blockSignals(True)
        tendina.clear()
        for rete in RETI_DEL_CORPO:
            modello = modello_della_rete(rete)
            secondi = secondi_a_frame(rete)
            stato = (
                "in uso"
                if rete == in_uso
                else "sul PC"
                if self._sul_pc(rete)
                else f"da scaricare · {modello.byte / 1e6:.0f} MB"
                if modello is not None
                else ""
            )
            sotto = f"{secondi * 1000:.0f} ms a fotogramma" + ("" if tempo_misurato(rete) else " (stima)")
            if fotogrammi:
                sotto += f" · {durata_a_parole(fotogrammi * secondi)} per {migliaia(fotogrammi)} fotogrammi"
            if rete in piedi:
                sotto += f" · piedi {in_parole(piedi[rete], unita)}"
            tendina.addItem(f"{nome_da_mostrare(rete)} · {secondi * 1000:.0f} ms a fotogramma", rete)
            posto = tendina.count() - 1
            tendina.setItemData(posto, nome_da_mostrare(rete), RUOLO_NOME)
            tendina.setItemData(posto, sotto, RUOLO_SOTTO)
            tendina.setItemData(posto, stato, RUOLO_STATO)
        tendina.addItem("")
        voce = tendina.model().item(tendina.count() - 1)
        voce.setFlags(Qt.ItemFlag.NoItemFlags)
        voce.setData(
            "«piedi»: l'errore medio sui piedi nella pagella di questa prova. I tempi sono misurati su "
            "questo PC; «stima» per una rete che qui non ha ancora lavorato.",
            RUOLO_NOTA,
        )
        tendina.setCurrentIndex(max(tendina.findData(in_uso), 0))
        tendina.blockSignals(False)

    def _rete_scelta(self, posto: int) -> None:
        rete = self.scelta_rete.itemData(posto)
        if not rete or rete == rete_in_uso():
            return
        usa_la_rete(rete)
        self._riempi_reti()
        self._aggiorna_stima()
        if self.al_rete is not None:
            self.al_rete(rete)

    def _aggiorna_stima(self) -> None:
        if self.in_corso or not self._pronta:
            return
        fotogrammi = self.scelta().fotogrammi
        a_frame = secondi_a_frame()
        self.pulsante.setEnabled(fotogrammi > 0)
        if not fotogrammi:
            self.stima.setText("nessun fotogramma in questo tratto")
            return
        self.stima.setText(
            f"{migliaia(fotogrammi)} fotogrammi: {durata_a_parole(fotogrammi * a_frame)}, in sottofondo"
        )

    # ------------------------------------------------------------------- stato

    def imposta_in_corso(self, in_corso: bool, testo: str | None = None) -> None:
        """Mentre la rete lavora il pulsante ferma, e sotto si legge a che punto è."""
        self.in_corso = in_corso
        self.pulsante.setText("Ferma" if in_corso else "Riconosci")
        self.pulsante.setProperty("tipo", "" if in_corso else "primario")
        ridisegna(self.pulsante)
        self.pulsante.setEnabled(True)
        if in_corso:
            self.stima.setText(testo or "comincio…")
        else:
            self._aggiorna_stima()

    def aggiorna(self) -> None:
        """Dopo ogni modifica e a ogni frame: le camere, l'ultimo riconoscimento, il dubbio del frame."""
        analisi = self.analisi
        tutte = analisi.video_della_sessione
        elenco = [self.scelta_camera.itemData(i) for i in range(self.scelta_camera.count())]
        if elenco != tutte:
            self.scelta_camera.blockSignals(True)
            self.scelta_camera.clear()
            for id_video in tutte:
                self.scelta_camera.addItem(analisi.nome_camera(id_video).split(" · ")[0], id_video)
            self.scelta_camera.setCurrentIndex(max(self.scelta_camera.findData(analisi.id_video), 0))
            self.scelta_camera.blockSignals(False)
        self.riga_camera.setVisible(len(tutte) > 1)
        if self._firma() != self._firma_reti and not self.scelta_rete.view().isVisible():
            self._riempi_reti()
        ci_sono_marker = bool(analisi.definizioni_marker)
        self.aggancia.setEnabled(ci_sono_marker)
        self.aggancia.setVisible(ci_sono_marker)
        for casella in (self.dal, self.al):
            casella.setMaximum(analisi.n_frame)
        if not self.in_corso:
            self._aggiorna_stima()
        indicati = [indice + 1 for indice in sorted(analisi.atleta_indicato())]
        if not indicati:
            self.testo_atleta.setText("se vede più persone, te lo chiede")
        elif len(indicati) <= 2:
            dove = " e ".join(str(n) for n in indicati)
            self.testo_atleta.setText(
                f"indicato al fotogramma {dove}" if len(indicati) == 1 else f"indicato ai fotogrammi {dove}"
            )
        else:
            self.testo_atleta.setText(f"indicato in {len(indicati)} fotogrammi, dal {indicati[0]}")
        self.togli_atleta.setVisible(bool(indicati))
        self.indica.setEnabled(not self.in_corso)
        self.togli_atleta.setEnabled(not self.in_corso)

        prova = analisi.fotogrammi_di_prova()
        segnati = len(analisi.punti_tuoi_di_prova())
        if not prova:
            self.conto_prova.setText("")
            self.testo_pagella.setText(
                "<small>Di quanto sbaglia la rete sui tuoi video: segni a mano i punti in fotogrammi scelti "
                "a caso, e la pagella li confronta con i suoi.</small>"
            )
        else:
            self.conto_prova.setText(f"{segnati} di {len(prova)} segnati")
            self.testo_pagella.setText(
                f"<small>{len(prova)} fotogrammi di prova, scelti a caso. "
                + ("Segna lì i punti da controllare." if segnati < len(prova) else "Tutti segnati.")
                + "</small>"
            )
        self.pulsante_prova.setEnabled(analisi.n_frame > 0)

        registro = analisi.corpo_riconosciuto()
        if registro is None:
            self.stato.setText(
                "<small>La rete propone 21 punti per fotogramma: quelli che non tornano li correggi tu. "
                "I tuoi punti non vengono mai sovrascritti.</small>"
            )
        else:
            quando = datetime.fromisoformat(registro["quando"])
            self.stato.setText(
                f"<small>Fatto il {quando:%d/%m} alle {quando:%H:%M} · "
                f"{migliaia(registro['fotogrammi'])} fotogrammi · {registro['modello']}</small>"
            )
        dubbi = analisi.dubbi()
        self.riquadro_dubbi.setVisible(bool(dubbi))
        if not dubbi:
            return
        aperti = [d for d in dubbi if d.aperto]
        qui = analisi.dubbio_nel_frame()
        self.conto_dubbi.setText(
            f"{len(dubbi) - len(aperti)} di {len(dubbi)} controllati" if aperti else "tutti controllati"
        )
        if qui is not None:
            self.testo_dubbio.setText(qui.descrizione())
        elif aperti:
            quanti = "Resta un tratto" if len(aperti) == 1 else f"Restano {len(aperti)} tratti"
            self.testo_dubbio.setText(
                f"{quanti} da guardare: vai con ◀ ▶, o segui il giallo sulla linea del tempo."
            )
        else:
            self.testo_dubbio.setText("Hai guardato tutti i tratti che non tornavano.")
        self.dubbio_prima.setEnabled(analisi.dubbio_accanto(-1) is not None)
        self.dubbio_dopo.setEnabled(analisi.dubbio_accanto(1) is not None)
        self.va_bene.setEnabled(qui is not None)


# --------------------------------------------------------------------------- la rete

RETE_DI_PARTENZA = rete_del_modello(MODELLO_PUNTI)


def rete_in_uso() -> str:
    """La rete che trova i punti quando si preme «Riconosci»: quella scelta dalla pagella, o quella di
    partenza."""
    rete = QSettings().value(CHIAVE_RETE, RETE_DI_PARTENZA, type=str)
    return rete if modello_della_rete(rete) is not None else RETE_DI_PARTENZA


def modello_in_uso() -> ModelloDaScaricare:
    return modello_della_rete(rete_in_uso()) or MODELLO_PUNTI


def usa_la_rete(rete: str) -> None:
    if modello_della_rete(rete) is None:
        raise ValueError(f"rete sconosciuta: {rete!r}")
    QSettings().setValue(CHIAVE_RETE, rete)


def nome_da_mostrare(rete: str) -> str:
    """«rtmpose-m» → «RTMPose-m 256×192», «rtmpose-l 384×288» → «RTMPose-l 384×288»."""
    if not rete.startswith("rtmpose-"):
        return rete
    base, _, misura = rete.partition(" ")
    return f"RTMPose-{base.removeprefix('rtmpose-')} {misura or '256×192'}"


def _chiave_dei_secondi(rete: str) -> str:
    return "corpo/secondi_a_frame" if rete == RETE_DI_PARTENZA else f"corpo/secondi_a_frame/{rete}"


def secondi_a_frame(rete: str | None = None) -> float:
    """Quanto ci mette la rete per un fotogramma su questo PC: misurato l'ultima volta che ha lavorato a
    lungo, oppure stimato da quanto è più pesante di quella di partenza."""
    rete = rete or rete_in_uso()
    stima = SECONDI_A_FRAME * CALCOLI_G.get(rete, CALCOLI_G[RETE_DI_PARTENZA]) / CALCOLI_G[RETE_DI_PARTENZA]
    return decimale(_chiave_dei_secondi(rete), stima)


def ricorda_secondi_a_frame(rete: str, secondi: float) -> None:
    QSettings().setValue(_chiave_dei_secondi(rete), float(secondi))


_STIMATORI: dict[tuple[Path, str], StimatorePosa] = {}


def stimatore_della_rete(rete: str, cartella: Path | None = None) -> StimatorePosa:
    """Una rete pronta all'uso, dai modelli installati: caricarla costa un secondo, lo si fa una volta. Resta
    in memoria una rete sola, quella che si usa: cambiandola, quella di prima si lascia andare."""
    cartella = cartella or cartella_modelli()
    if (cartella, rete) not in _STIMATORI:
        for chiave in [k for k in _STIMATORI if k[0] == cartella]:
            del _STIMATORI[chiave]
        _STIMATORI[(cartella, rete)] = stimatore_per_la_pagella(rete, cartella, con_le_persone=True)
    return _STIMATORI[(cartella, rete)]


def stimatore_per_la_pagella(
    rete: str, cartella: Path | None = None, con_le_persone: bool = False
) -> StimatorePosa:
    """Una rete caricata per una volta sola, senza tenerla in memoria (la pagella ne prova fino a quattro,
    e le più grandi pesano centinaia di MB). La rete che trova le persone serve solo a una di loro."""
    cartella = cartella or cartella_modelli()
    modello = modello_della_rete(rete)
    if modello is None:
        raise ValueError(f"rete sconosciuta: {rete!r}")
    persone = percorso_modello(MODELLO_PERSONE, cartella) if con_le_persone else None
    return StimatorePosa(percorso_modello(modello, cartella), persone)


def descrivi_modelli(modelli: list[ModelloDaScaricare], cartella: Path | None = None) -> str:
    """Che cosa si sta per scaricare, da dove, quanto pesa e dove finisce: per la domanda al coach."""
    righe = "".join(
        f"<li><b>{m.nome}.zip</b> · {m.byte / 1e6:.0f} MB · {m.a_cosa_serve}</li>" for m in modelli
    )
    quanti = "serve un file" if len(modelli) == 1 else f"servono {len(modelli)} file"
    return (
        f"Per riconoscere i punti del corpo {quanti} che non fa parte del programma:"
        f"<ul>{righe}</ul>"
        "Si scaricano una volta sola da <b>download.openmmlab.com</b> (OpenMMLab, il gruppo che ha "
        f"fatto la rete) e restano in <i>{cartella or cartella_modelli()}</i>. "
        "Il video non esce dal PC: la rete lavora qui.<br><br>Li scarico adesso?"
    )


class ScaricaModelli(QObject):
    """Scarica e installa i modelli che mancano, uno dopo l'altro, in un thread."""

    avanzamento = Signal(int, int)
    """Byte arrivati e byte in tutto, sommando i file."""
    finito = Signal(str)
    """Vuoto se è andata bene; altrimenti che cosa non ha funzionato ("fermato" se l'ha fermato il coach)."""

    def __init__(
        self, modelli: list[ModelloDaScaricare], cartella: Path | None = None, parent: QObject | None = None
    ):
        super().__init__(parent)
        self._modelli, self._cartella = list(modelli), cartella
        self._fermato = False
        self._thread = threading.Thread(target=self._esegui, name="modelli del corpo", daemon=True)

    def avvia(self) -> None:
        self._thread.start()

    def ferma(self) -> None:
        self._fermato = True

    def attendi(self, secondi: float = 10) -> None:
        self._thread.join(timeout=secondi)

    def _esegui(self) -> None:
        in_tutto = sum(m.byte for m in self._modelli)
        prima = 0
        try:
            for modello in self._modelli:
                percorso = scarica_modello(
                    modello,
                    self._cartella,
                    avanzamento=lambda fatti, _tutti, prima=prima: self.avanzamento.emit(
                        prima + fatti, in_tutto
                    ),
                    annulla=lambda: self._fermato,
                )
                if percorso is None:
                    self.finito.emit("fermato")
                    return
                prima += modello.byte
        except ErroreModello as errore:
            self.finito.emit(str(errore))
            return
        self.finito.emit("")


# --------------------------------------------------------------------------- il lavoro


class LavoroCorpo(QObject):
    """La rete su una camera dopo l'altra, in sottofondo. Alla fine di ogni camera i punti entrano
    nella sessione in un colpo solo: è un solo passo da annullare, e nel frattempo si può lavorare."""

    stato = Signal(str)
    """A che punto è, da mostrare nella scheda."""
    camera_finita = Signal(str, object)
    """La camera e com'è andata: un `RiepilogoCorpo`, oppure il messaggio d'errore."""
    da_scegliere = Signal(str, int, object)
    """La camera, il frame e le persone trovate lì (righe x1, y1, x2, y2, frame codificato): sono più
    di una e serve il coach. Il lavoro aspetta: indicato l'atleta in quel frame, `riprendi`."""
    finito = Signal()

    def __init__(
        self,
        analisi: Analisi,
        scelta: SceltaCorpo,
        crea_stimatore: Callable[[], object],
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self.analisi, self.scelta, self._crea_stimatore = analisi, scelta, crea_stimatore
        self._coda = list(scelta.camere)
        self._lavoro: LavoroSulVideo | None = None
        self._camera: tuple[str, str, tuple[int, ...]] | None = None
        """La camera in lavorazione: id, nome e i suoi frame da fare."""
        self.in_attesa: tuple[str, tuple[int, ...]] | None = None
        """La camera ferma ad aspettare che il coach indichi l'atleta, con i frame che le restano."""
        self._attesa_da = 0.0
        self._guardati_prima: dict[str, int] = {}
        """Per camera, i frame guardati prima di fermarsi a chiedere: contano nel riepilogo."""
        self.fermato = False
        self.abbandonato = False
        """La sessione è stata chiusa: quello che la rete ha trovato non serve più a nessuno."""
        self._inizio = 0.0
        self._fatti_prima = 0
        """I frame delle camere già finite, per dire quanto manca."""
        self.riepiloghi: dict[str, RiepilogoCorpo | str] = {}

    @property
    def in_corso(self) -> bool:
        return self._lavoro is not None

    def avvia(self) -> None:
        self._inizio = time.monotonic()
        self._prossima()

    def ferma(self, abbandona: bool = False) -> None:
        """Ferma la rete. I frame già fatti entrano nella sessione, a meno che la si abbandoni."""
        self.fermato = True
        self.abbandonato = self.abbandonato or abbandona
        if self._lavoro is not None:
            self._lavoro.ferma()
        elif self.in_attesa is not None:  # fermo ad aspettare la scelta: non c'è niente da finire
            self.in_attesa = None
            if not self.abbandonato:
                self._prossima()

    def riprendi(self) -> None:
        """Il coach ha indicato l'atleta: la camera che aspettava riparte da quel frame."""
        if self.in_attesa is None:
            return
        self._coda.insert(0, self.in_attesa)
        self.in_attesa = None
        self._inizio += time.monotonic() - self._attesa_da  # l'attesa non è tempo della rete
        self._prossima()

    def attendi(self) -> None:
        if self._lavoro is not None:
            self._lavoro.attendi()

    def _prossima(self) -> None:
        analisi = self.analisi
        while self._coda and self._coda[0][0] not in analisi.video_della_sessione:
            self._coda.pop(0)  # la camera nel frattempo è stata tolta
        if not self._coda or self.fermato:
            self._lavoro = self._camera = None
            self.finito.emit()
            return
        id_video, indici = self._coda.pop(0)
        video = analisi.sessione.traccia(RiferimentoTraccia(id_video, "video"))
        nome = analisi.nome_camera(id_video).split(" · ")[0]
        quarti = analisi.quarti_vista(id_video)
        semi = analisi.semi_del_corpo(id_video)
        indicazioni = analisi.atleta_indicato(id_video)
        definizioni = analisi.definizioni_marker if self.scelta.aggancia_ai_marker else None
        crea = self._crea_stimatore

        def lavoro(lettore, annulla, avanzamento):
            return riconosci_nel_tratto(
                lettore, crea(), list(indici),
                quarti=quarti, semi=semi, indicazioni=indicazioni, definizioni=definizioni,
                annulla=annulla, avanzamento=avanzamento,
            )  # fmt: skip

        self._camera = (id_video, nome, tuple(indici))
        self._lavoro = LavoroSulVideo(analisi.sessione.sorgenti[id_video].percorso, video, lavoro, self)
        # Metodi di questo oggetto, non funzioni al volo: così arrivano nel thread dell'interfaccia.
        self._lavoro.avanzamento.connect(self._a_che_punto)
        self._lavoro.finito.connect(self._camera_finita)
        self.stato.emit(f"{nome} · carico la rete…")
        self._lavoro.avvia()

    def _a_che_punto(self, fatti_qui: int) -> None:
        """`fatti_qui`: quanti frame di questa camera sono fatti, non quale: la rete va anche all'indietro."""
        if self._camera is None:
            return
        _, nome, indici = self._camera
        fatti = self._fatti_prima + fatti_qui
        testo = f"{nome} · {migliaia(fatti_qui)} di {migliaia(len(indici))} fotogrammi"
        if fatti_qui > 40:
            trascorsi = time.monotonic() - self._inizio
            mancano = max(self.scelta.fotogrammi - fatti, 0)
            testo += f" · ancora {durata_a_parole(trascorsi / fatti * mancano)}"
        self.stato.emit(testo)

    def _camera_finita(self, esito) -> None:
        analisi = self.analisi
        if self.abbandonato or self._camera is None:
            self._lavoro = self._camera = None
            return
        id_video, _, indici = self._camera
        if isinstance(esito, str):
            self.riepiloghi[id_video] = esito
        elif esito.motivo_fine == "da scegliere" and id_video in analisi.video_della_sessione:
            # Più persone, e nessuno ha detto chi è l'atleta: ci si ferma lì e lo si chiede.
            restano = tuple(i for i in indici if i >= esito.da_scegliere)
            self._fatti_prima += len(indici) - len(restano)
            self._guardati_prima[id_video] = self._guardati_prima.get(id_video, 0) + len(esito.visti)
            self._lavoro = self._camera = None
            if self.fermato:
                self._prossima()
                return
            self.in_attesa, self._attesa_da = (id_video, restano), time.monotonic()
            self.da_scegliere.emit(id_video, esito.da_scegliere, esito.persone)
            return
        elif id_video in analisi.video_della_sessione:
            if len(esito.visti) > 100:  # quanto ci vuole su questo PC, per la stima della prossima volta
                trascorsi = time.monotonic() - self._inizio
                ricorda_secondi_a_frame(esito.modello, trascorsi / (self._fatti_prima + len(esito.visti)))
            riepilogo = analisi.applica_corpo(esito, id_video)
            prima = self._guardati_prima.pop(id_video, 0)
            self.riepiloghi[id_video] = replace(riepilogo, guardati=riepilogo.guardati + prima)
        self._fatti_prima += len(indici)
        if id_video in self.riepiloghi:
            self.camera_finita.emit(id_video, self.riepiloghi[id_video])
        self._prossima()
