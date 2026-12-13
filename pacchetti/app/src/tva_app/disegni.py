"""Strumenti di disegno sul video: l'elenco, come si disegna ogni tipo, il riquadro delle opzioni.

I vertici arrivano già sullo schermo (QPointF del widget, o pixel dell'immagine esportata): qui si
disegna e basta. Lo spessore è in pixel del video, moltiplicato per la scala a schermo: così
l'immagine esportata a piena risoluzione è uguale a quella vista.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from tva_app.controllo import Analisi, DisegnoNelFrame
from tva_app.lingua import Dato
from tva_app.quando import SEMPRE, cosa_disegno
from tva_app.tema import icona
from tva_core.disegni import MISURE, Stile, TipoDisegno, Tratto, formatta


@dataclass(frozen=True)
class Strumento:
    chiave: str
    nome: str
    icona: str
    tasto: str | None
    tipo: TipoDisegno | None
    famiglia: str
    spiegazione: str


STRUMENTI = (
    Strumento("seleziona", "Seleziona", "seleziona", "V", None, "seleziona",
              "Sceglie un disegno: si sposta, si cambia accanto, Canc lo toglie"),
    Strumento("mano", "Mano", "mano", "H", None, "mano", "Trascina l'immagine ingrandita"),
    Strumento("punti", "Punti del corpo", "punto", "B", None, "punti",
              "Il clic tocca il punto scelto nell'elenco dei punti"),
    Strumento("linea", "Linea", "linea", "L", TipoDisegno.LINEA, "linee", "Trascina da un capo all'altro"),
    Strumento("polilinea", "Polilinea", "polilinea", "P", TipoDisegno.POLILINEA, "linee",
              "Un clic per vertice; doppio clic o Invio per finire"),
    Strumento("matita", "Matita", "matita", None, TipoDisegno.MATITA, "linee", "A mano libera, trascinando"),
    Strumento("freccia", "Freccia", "freccia", "F", TipoDisegno.FRECCIA, "frecce",
              "Trascina dalla coda alla punta"),
    Strumento("freccia curva", "Freccia curva", "freccia_curva", None, TipoDisegno.FRECCIA_CURVA, "frecce",
              "Un clic per vertice, la curva passa da tutti; doppio clic o Invio per finire"),
    Strumento("cerchio", "Cerchio", "cerchio", "C", TipoDisegno.CERCHIO, "figure",
              "Trascina dal centro al bordo"),
    Strumento("rettangolo", "Rettangolo", "rettangolo", "R", TipoDisegno.RETTANGOLO, "figure",
              "Trascina da un angolo all'opposto"),
    Strumento("etichetta", "Etichetta", "etichetta", "T", TipoDisegno.ETICHETTA, "testo",
              "Un clic dove va il testo"),
    Strumento("numero", "Numeri", "numero", None, TipoDisegno.NUMERO, "testo",
              "Un clic per numero: 1, 2, 3…"),
    Strumento("angolo", "Angolo", "angolo", "A", TipoDisegno.ANGOLO, "misure",
              "Tre clic: estremo, vertice, estremo. Sui punti del corpo diventa una misura con la tabella"),
    Strumento("inclinazione", "Angolo con la verticale", "inclinazione", None, TipoDisegno.INCLINAZIONE,
              "misure", "Trascina dal basso verso l'alto"),
    Strumento("distanza", "Distanza", "distanza", None, TipoDisegno.DISTANZA, "misure",
              "Trascina da un capo all'altro: metri se il piano di moto è calibrato"),
    Strumento("riflettore", "Riflettore", "riflettore", "S", TipoDisegno.RIFLETTORE, "guarda",
              "Trascina dal centro al bordo: fuori dal cerchio l'immagine si scurisce; sul corpo lo segue"),
    Strumento("lente", "Lente", "lente", "Q", TipoDisegno.LENTE, "guarda",
              "Trascina dal centro al bordo: dentro il cerchio l'immagine ingrandita due volte"),
)  # fmt: skip
"""Nell'ordine della barra a sinistra. La famiglia raccoglie in un pulsante gli strumenti simili."""
PER_CHIAVE = {s.chiave: s for s in STRUMENTI}
PER_TIPO = {s.tipo: s for s in STRUMENTI if s.tipo is not None}

COLORI = ("#FF9900", "#4FB3F0", "#FFFFFF", "#F2C94C", "#46BE64", "#E65050")
"""Arancione e blu del marchio, poi bianco, giallo, verde e rosso (i colori dei lati)."""
SPESSORI = (("sottile", 0.5), ("medio", 1.0), ("spesso", 1.75))
"""Rispetto allo spessore predefinito del video."""
STILE_TRATTO = {
    Tratto.PIENO: Qt.PenStyle.SolidLine,
    Tratto.TRATTEGGIATO: Qt.PenStyle.DashLine,
    Tratto.PUNTINI: Qt.PenStyle.DotLine,
}
TOLLERANZA_PX = 8.0
"""Un clic entro questa distanza (sullo schermo) da un disegno lo sceglie."""


# --------------------------------------------------------------------------- disegnare


def _penna(stile: Stile, scala: float) -> QPen:
    penna = QPen(QColor(stile.colore), max(1.0, stile.spessore * scala), STILE_TRATTO[stile.tratto])
    penna.setCapStyle(Qt.PenCapStyle.RoundCap)
    penna.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return penna


def _testo_su(colore: str) -> QColor:
    """Nero sui colori chiari, bianco sugli scuri."""
    c = QColor(colore)
    return (
        QColor("#171717") if 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue() > 140 else QColor("white")
    )


def curva_per(punti: Sequence[QPointF]) -> QPainterPath:
    """Curva liscia che passa per tutti i punti (Catmull-Rom tradotta in tratti di Bézier)."""
    percorso = QPainterPath(punti[0])
    if len(punti) == 2:
        percorso.lineTo(punti[1])
        return percorso
    estesi = [punti[0], *punti, punti[-1]]
    for i in range(1, len(estesi) - 2):
        p0, p1, p2, p3 = estesi[i - 1], estesi[i], estesi[i + 1], estesi[i + 2]
        percorso.cubicTo(p1 + (p2 - p0) / 6, p2 - (p3 - p1) / 6, p2)
    return percorso


def _punta(pittore: QPainter, da: QPointF, a: QPointF, larghezza: float, colore: QColor) -> None:
    """La punta della freccia in `a`, nella direzione da `da`."""
    dx, dy = a.x() - da.x(), a.y() - da.y()
    lunghezza = math.hypot(dx, dy)
    if lunghezza < 1e-6:
        return
    ux, uy = dx / lunghezza, dy / lunghezza
    lato = max(9.0, 3.6 * larghezza)
    base = QPointF(a.x() - ux * lato, a.y() - uy * lato)
    normale = QPointF(-uy, ux) * (lato * 0.5)
    pittore.save()
    pittore.setPen(Qt.PenStyle.NoPen)
    pittore.setBrush(colore)
    pittore.drawPolygon(QPolygonF([a, base + normale, base - normale]))
    pittore.restore()


def _pillola(pittore: QPainter, ancora: QPointF, testo: str, colore: str, altezza: float) -> QRectF:
    """Un'etichetta con il fondo del colore del disegno; `ancora` è il suo bordo sinistro, a metà."""
    carattere = QFont(pittore.font())
    carattere.setPixelSize(max(10, round(altezza * 0.62)))
    carattere.setWeight(QFont.Weight.DemiBold)
    larghezza = QFontMetricsF(carattere).horizontalAdvance(testo) + altezza * 0.7
    riquadro = QRectF(ancora.x(), ancora.y() - altezza / 2, larghezza, altezza)
    pittore.save()
    pittore.setPen(Qt.PenStyle.NoPen)
    pittore.setBrush(QColor(colore))
    pittore.drawRoundedRect(riquadro, altezza * 0.25, altezza * 0.25)
    pittore.setPen(_testo_su(colore))
    pittore.setFont(carattere)
    pittore.drawText(riquadro, Qt.AlignmentFlag.AlignCenter, testo)
    pittore.restore()
    return riquadro


def altezza_testo(stile: Stile, scala: float) -> float:
    return max(22.0, 6.5 * stile.spessore * scala)


def disegna(
    pittore: QPainter,
    tipo: TipoDisegno,
    punti: Sequence[QPointF],
    stile: Stile,
    scala: float,
    testo: str = "",
    valore: str | None = None,
    riferimento: QPointF | None = None,
) -> None:
    """Un disegno con i vertici già a schermo. `riferimento`: per l'angolo con la verticale, la cima
    della verticale (stessa lunghezza del segmento) da tratteggiare."""
    penna = _penna(stile, scala)
    colore = QColor(stile.colore)
    pittore.save()
    pittore.setPen(penna)
    pittore.setBrush(Qt.BrushStyle.NoBrush)
    if tipo in (TipoDisegno.LINEA, TipoDisegno.FRECCIA):
        pittore.drawLine(punti[0], punti[1])
        if tipo is TipoDisegno.FRECCIA:
            _punta(pittore, punti[0], punti[1], penna.widthF(), colore)
    elif tipo is TipoDisegno.POLILINEA:
        pittore.drawPolyline(QPolygonF(list(punti)))
    elif tipo in (TipoDisegno.MATITA, TipoDisegno.FRECCIA_CURVA):
        pittore.drawPath(curva_per(punti))
        if tipo is TipoDisegno.FRECCIA_CURVA:
            curva = curva_per(punti)
            _punta(pittore, curva.pointAtPercent(0.97), punti[-1], penna.widthF(), colore)
    elif tipo in (TipoDisegno.CERCHIO, TipoDisegno.RIFLETTORE, TipoDisegno.LENTE):
        # Del riflettore e della lente qui si disegna il bordo: il velo e l'ingrandimento li fa la vista.
        raggio = math.hypot(punti[1].x() - punti[0].x(), punti[1].y() - punti[0].y())
        if tipo is not TipoDisegno.CERCHIO:
            sottile = QPen(penna)
            sottile.setWidthF(max(1.0, penna.widthF() * 0.5))
            pittore.setPen(sottile)
        pittore.drawEllipse(punti[0], raggio, raggio)
    elif tipo is TipoDisegno.RETTANGOLO:
        pittore.drawRect(QRectF(punti[0], punti[1]).normalized())
    elif tipo is TipoDisegno.ETICHETTA:
        _pillola(pittore, punti[0], Dato(testo or "…"), stile.colore, altezza_testo(stile, scala))
    elif tipo is TipoDisegno.NUMERO:
        raggio = altezza_testo(stile, scala) * 0.62
        pittore.setPen(Qt.PenStyle.NoPen)
        pittore.setBrush(colore)
        pittore.drawEllipse(punti[0], raggio, raggio)
        carattere = QFont(pittore.font())
        carattere.setPixelSize(max(10, round(raggio * 1.1)))
        carattere.setWeight(QFont.Weight.Bold)
        pittore.setFont(carattere)
        pittore.setPen(_testo_su(stile.colore))
        riquadro = QRectF(punti[0].x() - raggio, punti[0].y() - raggio, 2 * raggio, 2 * raggio)
        pittore.drawText(riquadro, Qt.AlignmentFlag.AlignCenter, Dato(testo))
    elif tipo is TipoDisegno.ANGOLO:
        a, vertice, c = punti
        pittore.drawLine(vertice, a)
        pittore.drawLine(vertice, c)
        _arco(pittore, a, vertice, c, penna)
    elif tipo is TipoDisegno.INCLINAZIONE:
        pittore.drawLine(punti[0], punti[1])
        if riferimento is not None:
            tratteggio = QPen(penna)
            tratteggio.setStyle(Qt.PenStyle.DashLine)
            tratteggio.setWidthF(max(1.0, penna.widthF() * 0.6))
            pittore.setPen(tratteggio)
            pittore.drawLine(punti[0], riferimento)
            _arco(pittore, riferimento, punti[0], punti[1], tratteggio)
    elif tipo is TipoDisegno.DISTANZA:
        a, b = punti
        pittore.drawLine(a, b)
        lunghezza = max(math.hypot(b.x() - a.x(), b.y() - a.y()), 1e-6)
        normale = QPointF(-(b.y() - a.y()) / lunghezza, (b.x() - a.x()) / lunghezza) * max(
            6.0, penna.widthF() * 2
        )
        for estremo in (a, b):
            pittore.drawLine(estremo - normale, estremo + normale)
    if valore is not None:
        _pillola(pittore, _dove_va_il_valore(tipo, punti) + QPointF(10, 0), valore, stile.colore,
                 altezza_testo(stile, scala))  # fmt: skip
    pittore.restore()


def _arco(pittore: QPainter, a: QPointF, vertice: QPointF, c: QPointF, penna: QPen) -> None:
    """L'arco dell'angolo nel vertice, dalla parte interna."""
    bracci = [math.hypot(p.x() - vertice.x(), p.y() - vertice.y()) for p in (a, c)]
    raggio = min(min(bracci) * 0.35, 60.0)
    if raggio < 4:
        return
    inizio = math.degrees(math.atan2(-(a.y() - vertice.y()), a.x() - vertice.x()))
    fine = math.degrees(math.atan2(-(c.y() - vertice.y()), c.x() - vertice.x()))
    ampiezza = (fine - inizio + 180) % 360 - 180
    pittore.save()
    pittore.setPen(penna)
    riquadro = QRectF(vertice.x() - raggio, vertice.y() - raggio, 2 * raggio, 2 * raggio)
    pittore.drawArc(riquadro, round(inizio * 16), round(ampiezza * 16))
    pittore.restore()


def _dove_va_il_valore(tipo: TipoDisegno, punti: Sequence[QPointF]) -> QPointF:
    if tipo is TipoDisegno.ANGOLO:
        return punti[1]
    if tipo is TipoDisegno.INCLINAZIONE:
        return punti[1]
    return (punti[0] + punti[1]) / 2


def disegna_nel_frame(
    pittore: QPainter,
    nel_frame: DisegnoNelFrame,
    a_widget: Callable[[float, float], QPointF],
    scala: float,
    riferimento: QPointF | None = None,
) -> list[QPointF]:
    """Il disegno del frame, con il suo valore se è di misura. Restituisce i vertici a schermo."""
    disegno = nel_frame.disegno
    punti = [a_widget(x, y) for x, y in nel_frame.punti]
    valore = formatta(nel_frame.valore, disegno.stile.decimali) if nel_frame.valore is not None else None
    disegna(pittore, disegno.tipo, punti, disegno.stile, scala, disegno.testo, valore, riferimento)
    return punti


def disegna_maniglie(pittore: QPainter, punti: Sequence[QPointF], ancore: Sequence[str | None]) -> None:
    """Il disegno scelto: un quadratino per vertice; tondo e blu se segue un punto del corpo."""
    pittore.save()
    pittore.setOpacity(1.0)
    for k, punto in enumerate(punti):
        agganciato = k < len(ancore) and ancore[k] is not None
        pittore.setPen(QPen(QColor("#4FB3F0" if agganciato else "#FF9900"), 2))
        pittore.setBrush(QColor("#171717") if agganciato else QColor("white"))
        if agganciato:
            pittore.drawEllipse(punto, 6, 6)
        else:
            pittore.drawRect(QRectF(punto.x() - 5, punto.y() - 5, 10, 10))
    pittore.restore()


# --------------------------------------------------------------------------- scegliere


def _distanza_dal_segmento(p: QPointF, a: QPointF, b: QPointF) -> float:
    dx, dy = b.x() - a.x(), b.y() - a.y()
    lunghezza2 = dx * dx + dy * dy
    t = (
        0.0
        if lunghezza2 < 1e-9
        else max(0.0, min(1.0, ((p.x() - a.x()) * dx + (p.y() - a.y()) * dy) / lunghezza2))
    )
    return math.hypot(p.x() - (a.x() + t * dx), p.y() - (a.y() + t * dy))


def distanza_dal_disegno(
    tipo: TipoDisegno, punti: Sequence[QPointF], posizione: QPointF, stile: Stile, scala: float
) -> float:
    """Quanto dista (sullo schermo) il puntatore dal disegno; 0 se ci sta dentro."""
    if tipo in (TipoDisegno.CERCHIO, TipoDisegno.RIFLETTORE, TipoDisegno.LENTE):
        raggio = math.hypot(punti[1].x() - punti[0].x(), punti[1].y() - punti[0].y())
        dal_centro = math.hypot(posizione.x() - punti[0].x(), posizione.y() - punti[0].y())
        if tipo is not TipoDisegno.CERCHIO and dal_centro <= raggio:
            return 0.0  # riflettore e lente si prendono anche da dentro
        return abs(dal_centro - raggio)
    if tipo is TipoDisegno.RETTANGOLO:
        r = QRectF(punti[0], punti[1]).normalized()
        angoli = [r.topLeft(), r.topRight(), r.bottomRight(), r.bottomLeft()]
        return min(_distanza_dal_segmento(posizione, angoli[i], angoli[(i + 1) % 4]) for i in range(4))
    if tipo in (TipoDisegno.ETICHETTA, TipoDisegno.NUMERO):
        altezza = altezza_testo(stile, scala)
        centro = punti[0] + (QPointF(altezza, 0) if tipo is TipoDisegno.ETICHETTA else QPointF(0, 0))
        return max(0.0, math.hypot(posizione.x() - centro.x(), posizione.y() - centro.y()) - altezza)
    if tipo in (TipoDisegno.MATITA, TipoDisegno.FRECCIA_CURVA):
        poligono = curva_per(punti).toFillPolygon()
        punti = [poligono.at(i) for i in range(poligono.count())] or list(punti)
    if tipo is TipoDisegno.ANGOLO:
        a, vertice, c = punti
        return min(
            _distanza_dal_segmento(posizione, vertice, a), _distanza_dal_segmento(posizione, vertice, c)
        )
    return min(_distanza_dal_segmento(posizione, a, b) for a, b in itertools.pairwise(punti))


# --------------------------------------------------------------------------- opzioni accanto al disegno


class OpzioniDisegno(QFrame):
    """Il riquadro accanto al disegno scelto: colore, spessore, tratto, quando si vede, testo, togli.

    Ogni scelta chiama `al_cambia(id, **modifiche)`; il cestino chiama `al_togli(id)`."""

    def __init__(self, analisi: Analisi, genitore: QWidget):
        super().__init__(genitore)
        self.analisi = analisi
        self.id_disegno: str | None = None
        self.al_cambia: Callable[..., None] | None = None
        self.al_togli: Callable[[str], None] | None = None
        self._riempiendo = False
        self.setObjectName("opzioni_disegno")
        self.setStyleSheet(
            "QFrame#opzioni_disegno { background: rgba(24,24,24,0.96); border: 1px solid #3A3A3A;"
            " border-radius: 10px; }"
            "QPushButton[ruolo='colore'] { min-width: 20px; max-width: 20px; min-height: 20px;"
            " max-height: 20px; border-radius: 11px; padding: 0; border: 2px solid #3A3A3A; }"
            "QPushButton[ruolo='colore']:checked { border: 2px solid #FFFFFF; }"
            "QPushButton[ruolo='scelta'] { padding: 3px 8px; }"
        )
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        colonna = QVBoxLayout(self)
        colonna.setContentsMargins(12, 10, 12, 10)
        colonna.setSpacing(7)
        testa = QHBoxLayout()
        self.titolo = QLabel()
        self.titolo.setStyleSheet("font-weight: 600")
        togli = QToolButton()
        togli.setIcon(icona("cestino", lato=18))
        togli.setToolTip("Togli il disegno (Canc)")
        togli.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        togli.clicked.connect(lambda: self.id_disegno and self.al_togli and self.al_togli(self.id_disegno))
        testa.addWidget(self.titolo, 1)
        testa.addWidget(togli)
        colonna.addLayout(testa)
        self.ancore = QLabel()
        self.ancore.setWordWrap(True)
        self.ancore.setStyleSheet("color: #8CCDF5; font-size: 12px")
        colonna.addWidget(self.ancore)

        riga = QHBoxLayout()
        riga.setSpacing(6)
        self.colori = QButtonGroup(self)
        for colore in COLORI:
            pulsante = self._pulsante("", "colore")
            pulsante.setStyleSheet(f"background: {colore}")
            pulsante.setToolTip(colore)
            self.colori.addButton(pulsante)
            pulsante.clicked.connect(lambda _=False, c=colore: self._stile(colore=c))
            riga.addWidget(pulsante)
        riga.addStretch(1)
        colonna.addLayout(riga)
        self.spessori = self._gruppo(colonna, [n for n, _ in SPESSORI], self._spessore_scelto)
        self.tratti = self._gruppo(
            colonna, [str(t) for t in Tratto], lambda i: self._stile(tratto=list(Tratto)[i])
        )
        self.riga_decimali = QWidget()
        self.decimali = self._gruppo(
            self.riga_decimali, ["0 decimali", "1", "2"], lambda i: self._stile(decimali=i), annidato=True
        )
        colonna.addWidget(self.riga_decimali)
        self.testo = QLineEdit()
        self.testo.setPlaceholderText("testo")
        self.testo.editingFinished.connect(self._testo_cambiato)
        colonna.addWidget(self.testo)

        colonna.addWidget(QLabel("Si vede"))
        self.quando = QComboBox()
        self.quando.setToolTip(
            "Intorno a un evento o a tratti: sulla riga del disegno, nella linea del tempo"
        )
        self.quando.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.quando.activated.connect(self._quando_scelto)
        colonna.addWidget(self.quando)
        riga = QHBoxLayout()
        for testo, inizio in (("Comincia qui", True), ("Finisce qui", False)):
            pulsante = self._pulsante(testo, "scelta")
            pulsante.setCheckable(False)
            pulsante.setToolTip(
                "Da questo fotogramma in poi" if inizio else "Fino a questo fotogramma compreso"
            )
            pulsante.clicked.connect(lambda _=False, i=inizio: self._estremo(i))
            riga.addWidget(pulsante)
        colonna.addLayout(riga)
        self.setFixedWidth(270)
        self.hide()

    @staticmethod
    def _pulsante(testo: str, ruolo: str) -> QPushButton:
        pulsante = QPushButton(testo)
        pulsante.setProperty("ruolo", ruolo)
        pulsante.setCheckable(True)
        pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return pulsante

    def _gruppo(self, dove, voci: list[str], scelta: Callable[[int], None], annidato: bool = False):
        gruppo = QButtonGroup(self)
        riga = QHBoxLayout(dove) if annidato else QHBoxLayout()
        if annidato:
            riga.setContentsMargins(0, 0, 0, 0)
        riga.setSpacing(4)
        for i, voce in enumerate(voci):
            pulsante = self._pulsante(voce, "scelta")
            gruppo.addButton(pulsante, i)
            riga.addWidget(pulsante)
        gruppo.idClicked.connect(scelta)
        if not annidato:
            dove.addLayout(riga)
        return gruppo

    # ----------------------------------------------------------------------- riempire

    def mostra_per(self, nel_frame: DisegnoNelFrame) -> None:
        disegno = nel_frame.disegno
        self.id_disegno = disegno.id
        self._riempiendo = True
        strumento = PER_TIPO[disegno.tipo]
        valore = ""
        if nel_frame.valore is not None:
            valore = f" · {formatta(nel_frame.valore, disegno.stile.decimali)}"
        self.titolo.setText(f"{strumento.nome}{valore}")
        seguiti = [a for a in disegno.ancore if a]
        self.ancore.setText(f"Segue {', '.join(seguiti)} in ogni frame" if seguiti else "")
        self.ancore.setVisible(bool(seguiti))
        for pulsante in self.colori.buttons():
            pulsante.setChecked(pulsante.toolTip().lower() == disegno.stile.colore.lower())
        base = self.analisi.spessore_predefinito()
        vicino = min(range(len(SPESSORI)), key=lambda i: abs(SPESSORI[i][1] * base - disegno.stile.spessore))
        self.spessori.button(vicino).setChecked(True)
        self.tratti.button(list(Tratto).index(disegno.stile.tratto)).setChecked(True)
        self.riga_decimali.setVisible(disegno.tipo in MISURE)
        self.decimali.button(min(disegno.stile.decimali, 2)).setChecked(True)
        con_testo = disegno.tipo in (TipoDisegno.ETICHETTA, TipoDisegno.NUMERO)
        self.testo.setVisible(con_testo)
        if con_testo:
            self.testo.setText(disegno.testo)
        self._riempi_quando(disegno)
        self._riempiendo = False
        self.adjustSize()

    def _scelte_quando(self) -> list[tuple[str, int | None, int | None]]:
        indice = self.analisi.indice
        scelte = [
            ("solo in questo fotogramma", indice, indice),
            ("da qui in poi", indice, None),
            ("fino a qui", None, indice),
        ]
        appoggio = self.analisi.appoggio_attorno(indice)
        if appoggio is not None:
            scelte.append(("in questo appoggio, dal contatto allo stacco", *appoggio))
        scelte.append(("sempre", None, None))
        return scelte

    def _riempi_quando(self, disegno) -> None:
        self.quando.clear()
        scelte = self._scelte_quando()
        attuale = (disegno.da, disegno.a)
        for testo, da, a in scelte:
            self.quando.addItem(testo, (da, a))
        trovata = next((i for i, (_, da, a) in enumerate(scelte) if (da, a) == attuale), None)
        chiave = cosa_disegno(disegno.id)
        if attuale == (None, None) and self.analisi.quando(chiave).modo != SEMPRE:
            self.quando.addItem(self.analisi.testo_del_quando(chiave))  # intorno a un evento, a tratti…
            trovata = self.quando.count() - 1
        elif trovata is None:
            da = "inizio" if disegno.da is None else f"fotogramma {disegno.da + 1}"
            a = "fine" if disegno.a is None else f"fotogramma {disegno.a + 1}"
            self.quando.addItem(f"da {da} a {a}", attuale)
            trovata = self.quando.count() - 1
        self.quando.setCurrentIndex(trovata)

    # ----------------------------------------------------------------------- scelte

    def _cambia(self, **modifiche) -> None:
        if not self._riempiendo and self.id_disegno is not None and self.al_cambia is not None:
            self.al_cambia(self.id_disegno, **modifiche)

    def _stile(self, **modifiche) -> None:
        if self.id_disegno is None:
            return
        disegno = self.analisi.sessione.disegni[self.id_disegno]
        self._cambia(stile=replace(disegno.stile, **modifiche))

    def _spessore_scelto(self, indice: int) -> None:
        self._stile(spessore=round(SPESSORI[indice][1] * self.analisi.spessore_predefinito(), 1))

    def _testo_cambiato(self) -> None:
        self._cambia(testo=self.testo.text().strip())

    def _quando_scelto(self, indice: int) -> None:
        dato = self.quando.itemData(indice)
        if dato is not None:  # la regola scelta nella linea del tempo: è già così
            self._cambia(da=dato[0], a=dato[1])

    def _estremo(self, inizio: bool) -> None:
        if self.id_disegno is None:
            return
        disegno = self.analisi.sessione.disegni[self.id_disegno]
        indice = self.analisi.indice
        if inizio:
            self._cambia(da=indice, a=None if disegno.a is not None and disegno.a < indice else disegno.a)
        else:
            self._cambia(a=indice, da=None if disegno.da is not None and disegno.da > indice else disegno.da)


def semplifica(punti: list[tuple[float, float]], tolleranza: float) -> list[tuple[float, float]]:
    """Toglie i punti della matita che non cambiano la forma (Ramer-Douglas-Peucker)."""
    if len(punti) < 3:
        return punti
    (x0, y0), (x1, y1) = punti[0], punti[-1]
    lunghezza = math.hypot(x1 - x0, y1 - y0)
    distanze = [
        abs((x1 - x0) * (y0 - y) - (x0 - x) * (y1 - y0)) / lunghezza
        if lunghezza > 1e-9
        else math.hypot(x - x0, y - y0)
        for x, y in punti[1:-1]
    ]
    peggiore = max(range(len(distanze)), key=distanze.__getitem__)
    if distanze[peggiore] <= tolleranza:
        return [punti[0], punti[-1]]
    taglio = peggiore + 1
    return semplifica(punti[: taglio + 1], tolleranza)[:-1] + semplifica(punti[taglio:], tolleranza)
