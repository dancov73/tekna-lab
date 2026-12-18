"""Gli angoli sul video (decisione del 02/12/2026, `tekna-lab-angoli.md` §6.4: la tavola AL1 con il
riquadro dei numeri di AL2).

Nella scheda Misure le misure stanno per zona del corpo (busto e braccia, gamba destra, gamba sinistra, fra
le due gambe, le misure tue), ognuna con il suo valore nel fotogramma e un occhio che la mette sul video o la
toglie. Sul video un angolo si disegna con i suoi segmenti, l'arco fra loro e il numero in una pastiglia
scura, nello stesso colore della sua riga; un riquadro in un angolo del video ripete i numeri, grandi. Il
colore segue la misura, non l'ordine in cui la si accende: il ginocchio è sempre arancione, il busto sempre
azzurro.

L'occhio è la regola di visibilità della misura (sessione 02, §11): spento vuol dire «mai», acceso la regola
di partenza («solo nel suo fotogramma») o quella scelta con «Visibilità…».
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem

from tva_app.tema import TESTO_SPENTO, icona

COLORI = {
    "angolo interno ginocchio": "#FF9900",
    "inclinazione busto": "#4FB3F0",
    "inclinazione tibia": "#7FD39A",
    "inclinazione piede": "#F28AD2",
    "inclinazione del corpo": "#F2D45C",
    "inclinazione coscia": "#B9A6FF",
    "angolo interno gomito": "#FF7A6B",
    "flessione anca": "#4DD6C9",
    "flessione spalla": "#FFB38A",
    "inclinazione braccio": "#D9C38F",
    "inclinazione gamba": "#8FC4FF",
    "angolo interno caviglia": "#E0A0FF",
    "angolo tibia-piede": "#C58CFF",
    "separazione cosce": "#E6E6E6",
    "piede davanti al centro di massa": "#FF7FE6",
}
"""Il colore di ogni misura standard, uguale a destra e a sinistra: si riconoscono dal posto sul corpo."""
COLORE_LIBERA = "#FF8C3C"
COLORE_ALTRA = "#CFCFCF"

BUSTO_E_BRACCIA = "Busto e braccia"
GAMBA_DESTRA = "Gamba destra"
GAMBA_SINISTRA = "Gamba sinistra"
FRA_LE_GAMBE = "Fra le due gambe"
MISURE_TUE = "Misure tue"
GRUPPI = (BUSTO_E_BRACCIA, GAMBA_DESTRA, GAMBA_SINISTRA, FRA_LE_GAMBE, MISURE_TUE)
"""Le zone dell'elenco, nell'ordine in cui si vedono."""
_DEL_BUSTO = ("inclinazione busto", "flessione spalla", "angolo interno gomito", "inclinazione braccio")


def lato(nome: str) -> str | None:
    """«dx» o «sx» dal nome di una misura standard; None se non ha un lato."""
    finale = nome.rsplit(" ", 1)[-1]
    return finale if finale in ("dx", "sx") else None


def base(nome: str) -> str:
    """Il nome senza il lato: «angolo interno ginocchio dx» → «angolo interno ginocchio»."""
    return nome[:-3] if lato(nome) else nome


def colore(nome: str, libera: bool = False) -> QColor:
    if libera:
        return QColor(COLORE_LIBERA)
    return QColor(COLORI.get(base(nome), COLORE_ALTRA))


def gruppo(nome: str, libera: bool = False) -> str:
    if libera:
        return MISURE_TUE
    if base(nome) in _DEL_BUSTO:
        return BUSTO_E_BRACCIA
    return {"dx": GAMBA_DESTRA, "sx": GAMBA_SINISTRA}.get(lato(nome) or "", FRA_LE_GAMBE)


def valore_breve(valore: float, unita: str, con_segno: bool) -> str:
    """Il numero sul video: gli angoli al grado, le distanze al centimetro."""
    segno = "+" if con_segno else ""
    if unita == "gradi":
        return f"{valore:{segno}.0f}°".replace("-", "−")
    if unita == "m":
        return f"{valore:{segno}.2f} m".replace(".", ",").replace("-", "−")
    return f"{valore:{segno}.0f} {unita}".replace("-", "−")


# --------------------------------------------------------------------------- il disegno sul video


def arco(pittore: QPainter, centro: QPointF, da: QPointF, a: QPointF, raggio: float) -> QPointF:
    """L'arco di raggio `raggio` attorno a `centro`, dalla direzione `da` alla direzione `a` (versori in pixel
    dello schermo), per il giro più corto. Restituisce il versore a metà dell'arco."""
    inizio = math.atan2(da.y(), da.x())
    fine = math.atan2(a.y(), a.x())
    giro = (fine - inizio + math.pi) % (2 * math.pi) - math.pi
    rettangolo = QRectF(centro.x() - raggio, centro.y() - raggio, 2 * raggio, 2 * raggio)
    # Qt: gli angoli in sedicesimi di grado, in senso antiorario con la y in su; sullo schermo la y va giù.
    percorso = QPainterPath()
    percorso.arcMoveTo(rettangolo, -math.degrees(inizio))
    percorso.arcTo(rettangolo, -math.degrees(inizio), -math.degrees(giro))
    pittore.drawPath(percorso)
    mezzo = inizio + giro / 2
    return QPointF(math.cos(mezzo), math.sin(mezzo))


def pastiglia(
    pittore: QPainter, posto: QPointF, testo: str, tinta: QColor, scelta: bool = False, pixel: int = 12
) -> QRectF:
    """Il numero in una pastiglia scura, centrata in `posto`, nel colore della misura."""
    font = QFont(pittore.font())
    font.setPixelSize(pixel)
    font.setBold(True)
    misure = QFontMetricsF(font)
    larga, alta = misure.horizontalAdvance(testo) + 12, misure.height() + 4
    rettangolo = QRectF(posto.x() - larga / 2, posto.y() - alta / 2, larga, alta)
    pittore.save()
    pittore.setFont(font)
    pittore.setPen(QPen(tinta, 1.5) if scelta else Qt.PenStyle.NoPen)
    pittore.setBrush(QBrush(QColor(12, 12, 12, 220)))
    pittore.drawRoundedRect(rettangolo, alta / 2, alta / 2)
    pittore.setPen(QPen(tinta))
    pittore.drawText(rettangolo, Qt.AlignmentFlag.AlignCenter, testo)
    pittore.restore()
    return rettangolo


@dataclass(frozen=True)
class RigaDelRiquadro:
    nome: str
    valore: str
    tinta: QColor
    tenuta: bool = False


RIGHE_DEL_RIQUADRO = 12
"""Oltre, il riquadro coprirebbe il video: le altre si contano in una riga."""
PIXEL_DEL_NOME, PIXEL_DEL_NUMERO = 12, 17
"""Le scritte del riquadro, a scala 1: un decimo più piccole di prima (scelta del 15/12/2026)."""
ANGOLI_DEL_RIQUADRO = ("alto_sinistra", "alto_destra", "basso_sinistra", "basso_destra")
"""I quattro angoli del video, nell'ordine in cui il posto «dove l'atleta non c'è» li prova."""


def nome_breve(nome: str) -> str:
    """Il nome di una misura nel riquadro: «ginocchio dx» per «angolo interno ginocchio dx», «tibia-piede dx»
    per «angolo tibia-piede dx»; le altre come sono. Nella scheda Misure resta il nome intero."""
    if nome.startswith("angolo interno "):
        return nome.removeprefix("angolo interno ")
    return nome.removeprefix("angolo ")


@dataclass(frozen=True)
class _Impaginato:
    righe: list[RigaDelRiquadro]
    nome_font: QFont
    numero_font: QFont
    riga_alta: float
    larga_nome: float
    larga_numero: float
    margine: float
    larga: float
    alta: float


def _impagina(pittore: QPainter, righe: Sequence[RigaDelRiquadro], scala: float) -> _Impaginato:
    if len(righe) > RIGHE_DEL_RIQUADRO:
        altre = len(righe) - RIGHE_DEL_RIQUADRO + 1
        righe = [
            *righe[: RIGHE_DEL_RIQUADRO - 1],
            RigaDelRiquadro(f"e altre {altre}", "", QColor(0, 0, 0, 0)),
        ]
    nome_font, numero_font = QFont(pittore.font()), QFont(pittore.font())
    nome_font.setPixelSize(round(PIXEL_DEL_NOME * scala))
    numero_font.setPixelSize(round(PIXEL_DEL_NUMERO * scala))
    numero_font.setBold(True)
    nomi, numeri = QFontMetricsF(nome_font), QFontMetricsF(numero_font)
    riga_alta = max(numeri.height(), nomi.height()) + 2
    larga_nome = max(nomi.horizontalAdvance(r.nome) for r in righe)
    larga_numero = max(numeri.horizontalAdvance(r.valore) for r in righe)
    m = 11 * scala
    larga = m + 20 * scala + larga_nome + 13 * scala + larga_numero + m
    alta = 9 * scala + riga_alta * len(righe) + 7 * scala
    return _Impaginato(
        list(righe), nome_font, numero_font, riga_alta, larga_nome, larga_numero, m, larga, alta
    )


def rettangolo_del_riquadro(
    pittore: QPainter,
    visibile: QRectF,
    righe: Sequence[RigaDelRiquadro],
    posto: str,
    scala: float = 1.0,
    sotto: float = 0.0,
) -> QRectF:
    """Dove starebbe il riquadro in quell'angolo (`posto`, uno di ANGOLI_DEL_RIQUADRO)."""
    pagina = _impagina(pittore, righe, scala)
    return _rettangolo(visibile, posto, pagina, sotto)


def _rettangolo(visibile: QRectF, posto: str, pagina: _Impaginato, sotto: float) -> QRectF:
    m = pagina.margine
    x = visibile.left() + m if posto.endswith("sinistra") else visibile.right() - m - pagina.larga
    y = visibile.top() + m if posto.startswith("alto") else visibile.bottom() - m - pagina.alta - sotto
    return QRectF(x, y, pagina.larga, pagina.alta)


def disegna_riquadro(
    pittore: QPainter,
    visibile: QRectF,
    righe: Sequence[RigaDelRiquadro],
    posto: str,
    scala: float = 1.0,
    sotto: float = 0.0,
) -> None:
    """Il riquadro con i numeri grandi degli angoli accesi, in un angolo della parte visibile del video; in
    basso, `sotto` pixel più su (per non coprire quello che c'è sul fondo). `posto` è uno dei quattro angoli:
    il posto «dove l'atleta non c'è» lo sceglie la vista."""
    if not righe or posto not in ANGOLI_DEL_RIQUADRO:
        return
    pagina = _impagina(pittore, righe, scala)
    s, m, riga_alta = scala, pagina.margine, pagina.riga_alta
    rettangolo = _rettangolo(visibile, posto, pagina, sotto)
    x, y, larga = rettangolo.x(), rettangolo.y(), rettangolo.width()
    pittore.save()
    pittore.setPen(Qt.PenStyle.NoPen)
    pittore.setBrush(QBrush(QColor(12, 12, 12, 215)))
    pittore.drawRoundedRect(rettangolo, 8 * s, 8 * s)
    for n, riga in enumerate(pagina.righe):
        alto = y + 9 * s + n * riga_alta
        pittore.setOpacity(0.55 if riga.tenuta else 1.0)
        pittore.fillRect(QRectF(x + m, alto + riga_alta / 2 - 2 * s, 13 * s, 4 * s), riga.tinta)
        pittore.setFont(pagina.nome_font)
        pittore.setPen(QPen(QColor(228, 222, 210)))
        pittore.drawText(
            QRectF(x + m + 20 * s, alto, pagina.larga_nome, riga_alta),
            Qt.AlignmentFlag.AlignVCenter,
            riga.nome,
        )
        pittore.setFont(pagina.numero_font)
        pittore.setPen(QPen(riga.tinta))
        pittore.drawText(
            QRectF(x + larga - m - pagina.larga_numero, alto, pagina.larga_numero, riga_alta),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, riga.valore,
        )  # fmt: skip
    pittore.restore()


# --------------------------------------------------------------------------- l'elenco nella scheda Misure


@dataclass(frozen=True)
class RigaMisura:
    chiave: str
    nome: str
    """Come si legge: le misure tue con ✎ davanti."""
    valore: str
    """Il valore nel fotogramma, con l'unità; «—» se nel fotogramma non c'è."""
    acceso: bool
    libera: bool = False
    suggerimento: str = ""

    @property
    def testo(self) -> str:
        return f"{self.nome}: {self.valore}"


_ICONE: dict[tuple[str, bool], QIcon] = {}
"""Le icone già disegnate: l'elenco si rifà a ogni fotogramma."""


def _occhio(tinta: str, acceso: bool) -> QIcon:
    if (tinta, acceso) not in _ICONE:
        _ICONE[(tinta, acceso)] = icona(
            "occhio" if acceso else "occhio_chiuso", tinta if acceso else TESTO_SPENTO, 18
        )
    return _ICONE[(tinta, acceso)]


def _striscia(tinta: QColor) -> QIcon:
    if (tinta.name(), None) not in _ICONE:
        _ICONE[(tinta.name(), None)] = _disegna_striscia(tinta)
    return _ICONE[(tinta.name(), None)]


def _disegna_striscia(tinta: QColor) -> QIcon:
    pixmap = QPixmap(28, 12)
    pixmap.fill(Qt.GlobalColor.transparent)
    pittore = QPainter(pixmap)
    pittore.setRenderHint(QPainter.RenderHint.Antialiasing)
    pittore.setPen(Qt.PenStyle.NoPen)
    pittore.setBrush(tinta)
    pittore.drawRoundedRect(QRectF(2, 4, 18, 4), 2, 2)
    pittore.end()
    return QIcon(pixmap)


class ElencoMisure(QTreeWidget):
    """Le misure del video per zona del corpo: l'occhio, il nome con il suo colore, il valore nel fotogramma.
    Un clic sull'occhio accende o spegne la misura sul video; un clic sul nome la sceglie."""

    def __init__(self) -> None:
        super().__init__()
        self.setColumnCount(3)
        self.setHeaderHidden(True)
        self.setRootIsDecorated(True)
        self.setUniformRowHeights(True)
        self.setIndentation(12)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.righe: list[RigaMisura] = []
        self.al_occhio: Callable[[str, bool], None] | None = None
        self.al_scelta: Callable[[str | None], None] | None = None
        self._chiusi: set[str] = set()
        """Le zone che il coach ha chiuso: restano chiuse quando l'elenco si rifà."""
        self._riempiendo = False
        self.itemClicked.connect(self._cliccato)
        self.currentItemChanged.connect(self._cambiata)
        self.itemCollapsed.connect(self._chiusa)
        self.itemExpanded.connect(self._aperta)

    def mostra(self, righe: Sequence[RigaMisura], scelta: str | None = None) -> None:
        self._riempiendo = True
        self.righe = list(righe)
        self.clear()
        zone: dict[str, QTreeWidgetItem] = {}
        for nome in GRUPPI:
            del_gruppo = [r for r in righe if gruppo(r.nome.removeprefix("✎ "), r.libera) == nome]
            if not del_gruppo:
                continue
            accese = sum(r.acceso for r in del_gruppo)
            zona = QTreeWidgetItem(self, ["", nome, f"{accese} sul video" if accese else ""])
            font = zona.font(1)
            font.setBold(True)
            zona.setFont(1, font)
            zona.setForeground(2, QColor(TESTO_SPENTO))
            zona.setFirstColumnSpanned(False)
            zona.setFlags(Qt.ItemFlag.ItemIsEnabled)
            zone[nome] = zona
            for riga in del_gruppo:
                tinta = colore(riga.nome.removeprefix("✎ "), riga.libera)
                voce = QTreeWidgetItem(zona, ["", riga.nome, riga.valore])
                voce.setData(0, Qt.ItemDataRole.UserRole, riga.chiave)
                voce.setIcon(0, _occhio(tinta.name(), riga.acceso))
                voce.setToolTip(0, "togli dal video" if riga.acceso else "metti sul video")
                if riga.acceso:
                    voce.setIcon(1, _striscia(tinta))
                voce.setToolTip(1, riga.suggerimento)
                voce.setTextAlignment(2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if riga.chiave == scelta:
                    self.setCurrentItem(voce)
            zona.setExpanded(nome not in self._chiusi)
        self.resizeColumnToContents(0)
        self.setColumnWidth(0, max(self.columnWidth(0), 34))
        self.resizeColumnToContents(2)
        self.header().setStretchLastSection(False)
        self.header().setSectionResizeMode(1, self.header().ResizeMode.Stretch)
        self._riempiendo = False

    def chiave_scelta(self) -> str | None:
        voce = self.currentItem()
        return None if voce is None else voce.data(0, Qt.ItemDataRole.UserRole)

    def riga(self, chiave: str) -> RigaMisura | None:
        return next((r for r in self.righe if r.chiave == chiave), None)

    def voce(self, chiave: str) -> QTreeWidgetItem | None:
        for n in range(self.topLevelItemCount()):
            zona = self.topLevelItem(n)
            for m in range(zona.childCount()):
                if zona.child(m).data(0, Qt.ItemDataRole.UserRole) == chiave:
                    return zona.child(m)
        return None

    def _chiusa(self, voce: QTreeWidgetItem) -> None:
        if not self._riempiendo:  # rifacendo l'elenco Qt apre la zona della riga scelta: non è il coach
            self._chiusi.add(voce.text(1))

    def _aperta(self, voce: QTreeWidgetItem) -> None:
        if not self._riempiendo:
            self._chiusi.discard(voce.text(1))

    def _cliccato(self, voce: QTreeWidgetItem, colonna: int) -> None:
        chiave = voce.data(0, Qt.ItemDataRole.UserRole)
        if chiave is None or colonna != 0 or self.al_occhio is None:
            return
        riga = self.riga(chiave)
        if riga is not None:
            self.al_occhio(chiave, not riga.acceso)

    def _cambiata(self, voce: QTreeWidgetItem | None, _prima) -> None:
        if self._riempiendo or self.al_scelta is None:
            return
        self.al_scelta(None if voce is None else voce.data(0, Qt.ItemDataRole.UserRole))
