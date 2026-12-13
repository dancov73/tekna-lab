"""Il ritaglio delle tracce, nel passo Sincronizza: tutta la registrazione sull'orologio della sessione.

Una corsia per camera e una per sensore, per intero: anche le parti tagliate, che si vedono velate.
Si porta il video dove il lavoro deve cominciare e si preme «Comincia qui» (o «Finisci qui»): vale
per tutte le tracce, per il video o per i sensori, secondo la scelta accanto. Le maniglie arancioni
all'inizio e alla fine di ogni corsia si trascinano, anche più in fuori per riprendere una parte
tagliata. Le fotocellule si vedono per orientarsi (il via, le porte) ma non si ritagliano.

Il pannello non cambia nulla da solo: consegna la richiesta alla finestra (`al_comincia`,
`al_finisci`, `al_bordo`, `al_rimetti`), che ferma i lavori in corso, ritaglia e si ricostruisce.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSettings, QSize, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QMouseEvent, QPainter, QPaintEvent, QPen, QPixmap
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from tva_app.controllo import SENSORI, TUTTE, VIDEO, Analisi, TracciaIntera
from tva_app.geometria import spezzata
from tva_app.montaggio import ARANCIONE, COLORI_CAMERE, SPENTO, TESTO

ETICHETTE = 150.0
"""La colonna dei nomi delle corsie, a sinistra."""
MARGINE = 10.0
PRESA_PX = 7.0
"""Un clic entro questa distanza da una maniglia la prende."""
RIGHELLO, CORSIA, FOTOCELLULE = 18.0, 22.0, 16.0
MARGINE_TENUTA = 0.04
"""Con «solo la parte tenuta»: quanto spazio resta ai lati, per trascinare le maniglie in fuori."""
COLORE_SENSORE = QColor(79, 179, 240)
COLORE_FOTOCELLULE = QColor(199, 139, 255)
SCELTE = ((TUTTE, "tutte le tracce"), (VIDEO, "video"), (SENSORI, "sensori"))
PASSI_RIGHELLO = (0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 30, 60, 120, 300, 600)


def orario(secondi: float, lungo: bool, decimi: bool = False) -> str:
    """Un istante o una durata: minuti e secondi se la registrazione passa il minuto, con i decimi
    dove servono (un righello fitto, una maniglia che si trascina)."""
    if not lungo:
        return f"{secondi:.1f} s"
    if decimi:
        minuti, resto = divmod(round(secondi * 10) / 10, 60)
        return f"{int(minuti)}:{resto:04.1f}"
    intero = round(secondi)
    return f"{intero // 60}:{intero % 60:02d}"


class CorsieRitaglio(QWidget):
    def __init__(self, pannello: PannelloRitaglio):
        super().__init__()
        self.pannello = pannello
        self.setMouseTracking(True)
        self._presa: tuple[str, str] | None = None
        """La maniglia che si sta trascinando: (sorgente, "inizio" | "fine")."""
        self._x_presa = 0.0
        self._fondo: tuple[tuple, QPixmap] | None = None
        """Le corsie già disegnate, finché non cambia nulla: a ogni fotogramma si muove solo il cursore."""

    @property
    def analisi(self) -> Analisi:
        return self.pannello.analisi

    # ----------------------------------------------------------------------- corsie, tempo e x

    def corsie(self) -> list[tuple[TracciaIntera | None, float]]:
        """Dall'alto, sotto il righello: una traccia per corsia; None, la corsia delle fotocellule."""
        corsie: list[tuple[TracciaIntera | None, float]] = []
        corsie += [(traccia, CORSIA) for traccia in self.analisi.tracce_intere()]
        if self.analisi.tracce_fotocellule():
            corsie.append((None, FOTOCELLULE))
        return corsie

    def _posti(self) -> list[tuple[TracciaIntera | None, float, float]]:
        y, posti = RIGHELLO + 4, []
        for traccia, altezza in self.corsie():
            posti.append((traccia, y, altezza))
            y += altezza + 4
        return posti

    def altezza_necessaria(self) -> int:
        return round(RIGHELLO + 8 + sum(altezza + 4 for _, altezza in self.corsie()))

    def sizeHint(self) -> QSize:
        return QSize(800, self.altezza_necessaria())

    def tratto(self) -> tuple[int, int]:
        """Da quando a quando si vede (ns master): tutta la registrazione, o la parte tenuta con un
        po' di spazio ai lati."""
        tracce = self.analisi.tracce_intere()
        if self.pannello.solo_tenuta.isChecked():
            inizio, fine = min(t.tenuta_ns[0] for t in tracce), max(t.tenuta_ns[1] for t in tracce)
            spazio = round((fine - inizio) * MARGINE_TENUTA)
            return inizio - spazio, fine + spazio
        return min(t.inizio_ns for t in tracce), max(t.fine_ns for t in tracce)

    def zero_ns(self) -> int:
        """L'istante da cui si contano i tempi scritti: l'inizio di tutta la registrazione."""
        return min(t.inizio_ns for t in self.analisi.tracce_intere())

    def _lungo(self) -> bool:
        tracce = self.analisi.tracce_intere()
        return max(t.fine_ns for t in tracce) - self.zero_ns() >= 60e9

    def _estremi_x(self) -> tuple[float, float]:
        return ETICHETTE + MARGINE, max(self.width() - MARGINE, ETICHETTE + MARGINE + 10)

    def x(self, t_ns: float) -> float:
        (inizio, fine), (x0, x1) = self.tratto(), self._estremi_x()
        return x0 + (t_ns - inizio) / max(fine - inizio, 1) * (x1 - x0)

    def t(self, x: float) -> int:
        (inizio, fine), (x0, x1) = self.tratto(), self._estremi_x()
        frazione = min(max((x - x0) / (x1 - x0), 0.0), 1.0)
        return round(inizio + frazione * (fine - inizio))

    # ----------------------------------------------------------------------- disegno

    def _stato(self) -> tuple:
        return (
            self.analisi.revisione, self.analisi.id_video, self.width(), self.height(),
            self.devicePixelRatioF(), self.pannello.solo_tenuta.isChecked(),
        )  # fmt: skip

    def paintEvent(self, _evento: QPaintEvent) -> None:
        stato = self._stato()
        if self._fondo is None or self._fondo[0] != stato:
            self._fondo = (stato, self._disegna_fondo())
        pittore = QPainter(self)
        pittore.drawPixmap(0, 0, self._fondo[1])
        x0, x1 = self._estremi_x()
        qui = self.x(self.pannello.qui_ns())
        if x0 - 1 <= qui <= x1 + 1:
            pittore.setPen(QPen(TESTO, 2))
            pittore.drawLine(QPointF(qui, 0), QPointF(qui, self.height()))
        if self._presa is not None:
            self._disegna_presa(pittore)

    def _disegna_fondo(self) -> QPixmap:
        scala = self.devicePixelRatioF()
        fondo = QPixmap(round(self.width() * scala), round(self.height() * scala))
        fondo.setDevicePixelRatio(scala)
        pittore = QPainter(fondo)
        pittore.setRenderHint(QPainter.RenderHint.Antialiasing)
        pittore.fillRect(self.rect(), QColor(22, 22, 22))
        pittore.fillRect(QRectF(0, 0, ETICHETTE, self.height()), QColor(26, 26, 26))
        carattere = QFont(self.font())
        carattere.setPixelSize(11)
        pittore.setFont(carattere)
        self._disegna_righello(pittore)
        camere = 0
        for traccia, y, altezza in self._posti():
            nome = "Fotocellule" if traccia is None else traccia.nome
            pittore.setPen(SPENTO)
            pittore.drawText(QRectF(8, y, ETICHETTE - 12, altezza), Qt.AlignmentFlag.AlignVCenter, nome)
            pittore.setClipRect(QRectF(ETICHETTE, 0, self.width() - ETICHETTE, self.height()))
            if traccia is None:
                self._disegna_fotocellule(pittore, y, altezza)
            elif traccia.tipo == "camera":
                self._disegna_camera(pittore, traccia, COLORI_CAMERE[camere % len(COLORI_CAMERE)], y, altezza)
                camere += 1
            else:
                self._disegna_sensore(pittore, traccia, y, altezza)
            if traccia is not None:
                self._disegna_tagli(pittore, traccia, y, altezza)
            pittore.setClipping(False)
        pittore.end()
        return fondo

    def _disegna_righello(self, pittore: QPainter) -> None:
        (inizio, fine), (x0, x1) = self.tratto(), self._estremi_x()
        zero, lungo = self.zero_ns(), self._lungo()
        durata = max((fine - inizio) / 1e9, 1e-6)
        passo = next((p for p in PASSI_RIGHELLO if p / durata * (x1 - x0) >= 70), PASSI_RIGHELLO[-1])
        pittore.setPen(SPENTO)
        k = max(int(np.ceil((inizio - zero) / 1e9 / passo - 1e-9)), 0)
        while zero + k * passo * 1e9 <= fine:
            x = self.x(zero + k * passo * 1e9)
            pittore.drawLine(QPointF(x, RIGHELLO - 5), QPointF(x, RIGHELLO))
            testo = orario(k * passo, True, decimi=passo < 1) if lungo else f"{k * passo:g} s"
            pittore.drawText(QPointF(x + 3, 12), testo)
            k += 1

    def _disegna_camera(
        self, pittore: QPainter, traccia: TracciaIntera, colore: QColor, y: float, altezza: float
    ) -> None:
        tenue = QColor(colore)
        tenue.setAlpha(90)
        pittore.setPen(Qt.PenStyle.NoPen)
        xa, xb = self.x(traccia.inizio_ns), self.x(traccia.fine_ns)
        pittore.setBrush(tenue)
        pittore.drawRoundedRect(QRectF(xa, y, max(xb - xa, 1.0), altezza), 3, 3)
        ta, tb = self.x(traccia.tenuta_ns[0]), self.x(traccia.tenuta_ns[1])
        pittore.setBrush(colore)
        pittore.drawRect(QRectF(ta, y + 3, max(tb - ta, 1.0), altezza - 6))

    def _disegna_sensore(self, pittore: QPainter, traccia: TracciaIntera, y: float, altezza: float) -> None:
        tenue = QColor(COLORE_SENSORE)
        tenue.setAlpha(40)
        pittore.setPen(Qt.PenStyle.NoPen)
        pittore.setBrush(tenue)
        xa, xb = self.x(traccia.inizio_ns), self.x(traccia.fine_ns)
        pittore.drawRoundedRect(QRectF(xa, y, max(xb - xa, 1.0), altezza), 3, 3)
        profilo = self.analisi.profilo_intero(traccia.id, max(int(self.width() - ETICHETTE), 16))
        if profilo is None:
            return
        istanti, basso, alto = profilo
        finiti = np.isfinite(basso) & np.isfinite(alto)
        if not finiti.any():
            return
        minimo, massimo = float(np.min(basso[finiti])), float(np.percentile(alto[finiti], 99.5))
        scala = (altezza - 4) / max(massimo - minimo, 1e-9)
        x = np.array([self.x(t) for t in istanti[finiti].tolist()])
        su = y + altezza - 2 - np.clip(alto[finiti] - minimo, 0, massimo - minimo) * scala
        giu = y + altezza - 2 - np.clip(basso[finiti] - minimo, 0, massimo - minimo) * scala
        pieno = QColor(COLORE_SENSORE)
        pieno.setAlpha(190)
        pittore.setBrush(pieno)
        # La fascia fra il minimo e il massimo di ogni colonna: all'andata i massimi, al ritorno i minimi.
        pittore.drawPolygon(spezzata(np.concatenate([x, x[::-1]]), np.concatenate([su, giu[::-1] + 1])))

    def _disegna_fotocellule(self, pittore: QPainter, y: float, altezza: float) -> None:
        origine = self.analisi.origine_ns()
        pittore.setPen(QPen(COLORE_FOTOCELLULE, 2))
        for traccia in self.analisi.tracce_fotocellule():
            for secondi, nome in traccia.porte:
                x = self.x(origine + secondi * 1e9)
                pittore.drawLine(QPointF(x, y), QPointF(x, y + altezza))
                pittore.drawText(QPointF(x + 4, y + altezza - 3), nome)

    def _disegna_tagli(self, pittore: QPainter, traccia: TracciaIntera, y: float, altezza: float) -> None:
        """Le parti tagliate, velate, con scritto quanto manca; le maniglie ai bordi della parte tenuta."""
        lungo = self._lungo()
        velo = QBrush(QColor(125, 125, 125, 170), Qt.BrushStyle.BDiagPattern)
        tagli = ((traccia.inizio_ns, traccia.tenuta_ns[0]), (traccia.tenuta_ns[1], traccia.fine_ns))
        for da, a in tagli:
            if a <= da:
                continue
            xa, xb = self.x(da), self.x(a)
            parte = QRectF(xa, y, xb - xa, altezza)
            pittore.fillRect(parte, QColor(0, 0, 0, 140))
            pittore.fillRect(parte, velo)
            testo = f"tagliato {orario((a - da) / 1e9, lungo)}"
            if parte.width() > pittore.fontMetrics().horizontalAdvance(testo) + 12:
                pittore.setPen(QColor(215, 215, 215))
                pittore.drawText(parte, Qt.AlignmentFlag.AlignCenter, testo)
        pittore.setPen(Qt.PenStyle.NoPen)
        pittore.setBrush(ARANCIONE)
        for bordo in traccia.tenuta_ns:
            pittore.drawRoundedRect(QRectF(self.x(bordo) - 3, y, 6, altezza), 2, 2)

    def _disegna_presa(self, pittore: QPainter) -> None:
        """Mentre si trascina una maniglia: dove cadrà il bordo e quanto resta della traccia."""
        id_sorgente, lato = self._presa
        posto = next(((t, y, h) for t, y, h in self._posti() if t is not None and t.id == id_sorgente), None)
        if posto is None:
            return
        traccia, y, altezza = posto
        t = min(max(self.t(self._x_presa), traccia.inizio_ns), traccia.fine_ns)
        x = self.x(t)
        pittore.setPen(QPen(ARANCIONE, 2))
        pittore.drawLine(QPointF(x, y - 3), QPointF(x, y + altezza + 3))
        resta = (traccia.tenuta_ns[1] - t if lato == "inizio" else t - traccia.tenuta_ns[0]) / 1e9
        lungo = self._lungo()
        quando = orario((t - self.zero_ns()) / 1e9, lungo, decimi=True)
        testo = f"{quando} · restano {max(resta, 0):.1f} s"
        larghezza = pittore.fontMetrics().horizontalAdvance(testo) + 12
        a_sinistra = x + 8 + larghezza > self.width()
        cartello = QRectF(x - 8 - larghezza if a_sinistra else x + 8, y + 2, larghezza, altezza - 4)
        pittore.setPen(Qt.PenStyle.NoPen)
        pittore.setBrush(QColor(58, 42, 16))
        pittore.drawRoundedRect(cartello, 4, 4)
        pittore.setPen(QColor(255, 217, 160))
        pittore.drawText(cartello, Qt.AlignmentFlag.AlignCenter, testo)

    # ----------------------------------------------------------------------- mouse

    def _maniglia_vicina(self, x: float, y: float) -> tuple[str, str] | None:
        for traccia, alto, altezza in self._posti():
            if traccia is None or not alto - 2 <= y <= alto + altezza + 2:
                continue
            # Con la parte tenuta molto stretta le due maniglie si toccano: vale la più vicina.
            lati = zip(("inizio", "fine"), traccia.tenuta_ns, strict=True)
            distanza, lato = min((abs(x - self.x(t)), lato) for lato, t in lati)
            if distanza <= PRESA_PX:
                return traccia.id, lato
        return None

    def mousePressEvent(self, evento: QMouseEvent) -> None:
        if evento.button() != Qt.MouseButton.LeftButton or evento.position().x() < ETICHETTE:
            return
        x, y = evento.position().x(), evento.position().y()
        self._presa = self._maniglia_vicina(x, y)
        if self._presa is not None:
            self._x_presa = x
            self.update()
            return
        self.pannello.vai(self.t(x))

    def mouseMoveEvent(self, evento: QMouseEvent) -> None:
        x, y = evento.position().x(), evento.position().y()
        if self._presa is None:
            vicina = self._maniglia_vicina(x, y) is not None
            self.setCursor(Qt.CursorShape.SizeHorCursor if vicina else Qt.CursorShape.ArrowCursor)
            return
        self._x_presa = x
        self.update()

    def mouseReleaseEvent(self, evento: QMouseEvent) -> None:
        if evento.button() != Qt.MouseButton.LeftButton or self._presa is None:
            return
        (id_sorgente, lato), self._presa = self._presa, None
        self.update()
        self.pannello.bordo(id_sorgente, lato, self.t(self._x_presa))


class PannelloRitaglio(QWidget):
    """I comandi del ritaglio e le corsie di tutta la registrazione."""

    def __init__(self, analisi: Analisi):
        super().__init__()
        self.setObjectName("ritaglio")
        self.analisi = analisi
        self.al_comincia: Callable[[int, str], None] | None = None
        self.al_finisci: Callable[[int, str], None] | None = None
        self.al_bordo: Callable[[str, str, int], None] | None = None
        self.al_rimetti: Callable[[], None] | None = None
        self.al_vai: Callable[[int], None] | None = None
        self.al_chiudi: Callable[[], None] | None = None
        self._qui: tuple[int, int, str] | None = None
        """Un istante scelto con un clic dove il video non arriva (una parte tagliata, i sensori prima
        del video), con il frame e la camera di quel momento: vale finché il video non si muove."""
        colonna = QVBoxLayout(self)
        colonna.setContentsMargins(12, 6, 12, 6)
        colonna.setSpacing(4)
        riga = QHBoxLayout()
        riga.setSpacing(6)
        titolo = QLabel("<b>Ritaglia</b>")
        titolo.setToolTip(
            "Quello che tagli esce dal lavoro: non si vede, non entra nei calcoli, non va nel video. "
            "I file restano interi e «Rimetti tutto» riporta ogni cosa"
        )
        riga.addWidget(titolo)
        self.scelta = QButtonGroup(self)
        scelta = QSettings().value("ritaglio/cosa", TUTTE, type=str)
        for n, (chiave, testo) in enumerate(SCELTE):
            pulsante = self._pulsante(testo, f"«Comincia qui» e «Finisci qui» valgono per: {testo}", True)
            pulsante.setChecked(chiave == scelta)
            self.scelta.addButton(pulsante, n)
            riga.addWidget(pulsante)
        if self.scelta.checkedButton() is None:
            self.scelta.button(0).setChecked(True)
        self.scelta.idClicked.connect(lambda n: QSettings().setValue("ritaglio/cosa", SCELTE[n][0]))
        riga.addSpacing(6)
        self.comincia = self._pulsante("Comincia qui", "Il lavoro comincia dall'istante corrente")
        self.comincia.setProperty("tipo", "primario")
        self.comincia.clicked.connect(
            lambda: self.al_comincia and self.al_comincia(self.qui_ns(), self.cosa())
        )
        riga.addWidget(self.comincia)
        self.finisci = self._pulsante("Finisci qui", "Il lavoro finisce all'istante corrente")
        self.finisci.setProperty("tipo", "primario")
        self.finisci.clicked.connect(lambda: self.al_finisci and self.al_finisci(self.qui_ns(), self.cosa()))
        riga.addWidget(self.finisci)
        self.rimetti = self._pulsante("Rimetti tutto", "Toglie i ritagli: le registrazioni tornano intere")
        self.rimetti.clicked.connect(lambda: self.al_rimetti and self.al_rimetti())
        riga.addWidget(self.rimetti)
        riga.addStretch(1)
        self.riassunto = QLabel()
        riga.addWidget(self.riassunto)
        self.solo_tenuta = self._pulsante(
            "Solo la parte tenuta", "Ingrandisce la parte su cui lavori; spento, tutta la registrazione", True
        )
        self.solo_tenuta.setChecked(QSettings().value("ritaglio/solo_tenuta", False, type=bool))
        riga.addWidget(self.solo_tenuta)
        chiudi = self._pulsante("Chiudi", "Chiude il pannello: i ritagli restano")
        chiudi.clicked.connect(lambda: self.al_chiudi and self.al_chiudi())
        riga.addWidget(chiudi)
        colonna.addLayout(riga)
        self.corsie = CorsieRitaglio(self)
        self.solo_tenuta.toggled.connect(self._solo_tenuta_cambiato)
        colonna.addWidget(self.corsie)
        self.aggiorna()

    @staticmethod
    def _pulsante(testo: str, spiegazione: str, scelta: bool = False) -> QPushButton:
        pulsante = QPushButton(testo)
        pulsante.setToolTip(spiegazione)
        pulsante.setCheckable(scelta)
        pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return pulsante

    def _solo_tenuta_cambiato(self, attivo: bool) -> None:
        QSettings().setValue("ritaglio/solo_tenuta", bool(attivo))
        self.corsie.update()

    def cosa(self) -> str:
        """Che cosa ritagliano «Comincia qui» e «Finisci qui»: tutte le tracce, il video, i sensori."""
        return SCELTE[max(self.scelta.checkedId(), 0)][0]

    def qui_ns(self) -> int:
        """L'istante corrente (ns master): quello del video, o quello scelto con un clic dove il video
        non arriva."""
        if self._qui is not None and self._qui[1:] == (self.analisi.indice, self.analisi.id_video):
            return self._qui[0]
        self._qui = None
        return self.analisi.tempo_master_ns()

    def vai(self, t_ns: int) -> None:
        """Un clic sulle corsie: il video va lì, se una camera lo riprende; altrimenti resta scelto
        l'istante, per «Comincia qui» e «Finisci qui»."""
        if self.al_vai is not None:
            self.al_vai(t_ns)
        analisi = self.analisi
        if abs(analisi.tempo_master_ns() - t_ns) > analisi.periodo_frame_ms * 1e6:
            self._qui = (int(t_ns), analisi.indice, analisi.id_video)
        else:
            self._qui = None
        self.corsie.update()

    def bordo(self, id_sorgente: str, lato: str, t_ns: int) -> None:
        if self.al_bordo is not None:
            self.al_bordo(id_sorgente, lato, t_ns)

    def aggiorna(self) -> None:
        """Dopo ogni cambio della sessione o del fotogramma corrente."""
        sensori = bool(self.analisi.tracce_da_ritagliare(SENSORI))
        self.scelta.button(2).setEnabled(sensori)
        if not sensori and self.scelta.checkedId() == 2:
            self.scelta.button(0).setChecked(True)
        self.rimetti.setEnabled(any(t.ritagliata for t in self.analisi.tracce_intere()))
        self.riassunto.setText(self.analisi.riassunto_del_ritaglio())
        self.corsie.setFixedHeight(self.corsie.altezza_necessaria())
        self.corsie.update()
