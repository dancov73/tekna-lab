"""La barra in alto: il lavoro aperto a sinistra, i passi al centro, i comandi a destra. I passi si leggono
sempre per intero: quando la finestra è stretta «Scena a parte» e «Salva» diventano icone, e se non basta
si accorcia il nome del lavoro, poi il tipo. In una finestra rimpicciolita a mano il tipo è solo un'icona, del
nome resta il pallino (il nome è anche nel titolo) e i passi si stringono."""

from __future__ import annotations

from html import escape

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QAction, QFontMetrics
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QToolButton, QWidget

from tva_app.lingua import Dato
from tva_app.tema import ridisegna

ALTEZZA = 54
MARGINE = 14
SPAZI = {False: 10, True: 8}
"""Fra una cosa e l'altra: con la barra larga e con la barra stretta."""
SPAZI_DEI_PASSI = {False: 10, True: 4}
TRATTINI = {False: 12, True: 8}
RESPIRO = 12
"""Quanto deve restare libero ai lati dei passi, in tutto."""
NOME_MINIMO, SOLO_IL_PALLINO = 90, 42
TIPO_MINIMO, TIPO_IN_ICONA = 120, 44
BORDO_DEI_PASSI = {False: 12, True: 6}
"""Lo spazio ai lati del nome di un passo, come in tema.py: normale e nella finestra più piccola."""


class NomeDelLavoro(QLabel):
    """Il pallino (verde salvato, arancione da salvare) e il nome del file, che si accorcia in fondo."""

    BORDI = 24
    PALLINO = "●\N{NO-BREAK SPACE} "

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("sessione")
        self.setFixedHeight(28)
        self._nome, self._colore = "", ""

    def mostra(self, nome: str, colore: str) -> None:
        """Il nome com'è: quello di un file non si traduce."""
        if (nome, colore) != (self._nome, self._colore):
            self._nome, self._colore = nome, colore
            self._scrivi(self.width())
            self.updateGeometry()

    def sizeHint(self) -> QSize:
        """Quanto serve al nome intero, anche quando adesso è accorciato."""
        return QSize(self.BORDI + self._metrica().horizontalAdvance(self.PALLINO + self._nome) + 2, 28)

    def minimumSizeHint(self) -> QSize:
        return QSize(SOLO_IL_PALLINO, 28)

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self._scrivi(self.width())

    def _metrica(self) -> QFontMetrics:
        self.ensurePolished()
        return QFontMetrics(self.font())

    def _scrivi(self, larghezza: int) -> None:
        metrica = self._metrica()
        posto = larghezza - self.BORDI - metrica.horizontalAdvance(self.PALLINO)
        corto = metrica.elidedText(self._nome, Qt.TextElideMode.ElideRight, posto)
        testo = f'<span style="color:{self._colore}">●</span>'
        if larghezza > SOLO_IL_PALLINO:
            testo += self.PALLINO[1:] + escape(corto)
        if testo != self.text():
            self.setText(Dato(testo))


class BarraAlta(QWidget):
    """Mette in fila le parti e decide da sé, dalla larghezza, come scriverle."""

    def __init__(
        self,
        inizio: tuple[QWidget, ...],
        nome: NomeDelLavoro,
        tipo: QToolButton,
        passi: list[QPushButton],
        comandi: tuple[QToolButton, ...],
        in_icona: tuple[QToolButton, ...],
    ) -> None:
        """`in_icona`: quali dei `comandi`, con la barra stretta, restano solo con l'icona."""
        super().__init__()
        self.setObjectName("barra_alta")
        self.setFixedHeight(ALTEZZA)
        self.stretta = self.fitti = False
        self.nome, self.tipo, self.passi, self.in_icona = nome, tipo, passi, in_icona
        self._fissi = (*inizio, *(c for c in comandi if c not in in_icona))
        self._larghezze: dict[tuple[QToolButton, bool], int] = {}
        self._riga = QHBoxLayout(self)
        self._riga.setContentsMargins(MARGINE, 0, MARGINE, 0)
        for widget in (*inizio, nome, tipo):
            self._riga.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
        self._riga.addStretch(1)
        self._riga_passi = QHBoxLayout()
        self.trattini: list[QFrame] = []
        for passo in passi:
            if self._riga_passi.count():
                trattino = QFrame()
                trattino.setProperty("ruolo", "trattino")
                self.trattini.append(trattino)
                self._riga_passi.addWidget(trattino)
            self._riga_passi.addWidget(passo)
        self._riga.addLayout(self._riga_passi)
        self._riga.addStretch(1)
        for comando in comandi:
            self._riga.addWidget(comando)
        tipo.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._vesti(False)

    def event(self, evento) -> bool:
        fatto = super().event(evento)
        if evento.type() in (QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.LayoutRequest):
            self.adatta()
        return fatto

    def serve(self, stretta: bool) -> int:
        """Quanti punti occupa la barra con tutti i nomi interi e i passi larghi."""
        in_vista = [w for w in (*self._fissi, self.nome, self.tipo) if not w.isHidden()]
        bordo = 2 * (BORDO_DEI_PASSI[False] - BORDO_DEI_PASSI[self.fitti])
        passi = sum(p.sizeHint().width() + bordo for p in self.passi) + len(self.trattini) * (
            TRATTINI[stretta] + 2 * SPAZI_DEI_PASSI[stretta]
        )
        return (
            2 * MARGINE
            + RESPIRO
            + sum(w.sizeHint().width() for w in in_vista)
            + sum(self._larghezza(comando, stretta) for comando in self.in_icona)
            + passi
            + SPAZI[stretta] * (len(in_vista) + len(self.in_icona))  # i passi contano per uno
        )

    def _larghezza(self, comando: QToolButton, stretta: bool) -> int:
        """Quella di un comando scritto o in icona: si misura una volta per modo, poi non cambia."""
        if (comando, stretta) not in self._larghezze:
            prima = self.stretta
            _in_icona(comando, stretta)
            self._larghezze[comando, stretta] = comando.sizeHint().width()
            _in_icona(comando, prima)
        return self._larghezze[comando, stretta]

    def adatta(self) -> None:
        """I conti, con la larghezza di adesso. Da chiamare anche dopo aver cambiato il nome o il tipo: hanno
        una misura fissa, e Qt non avvisa la barra quando cambia il loro testo."""
        _in_icona(self.tipo, False)  # i conti partono dal suo nome intero
        stretta = self.serve(False) > self.width()
        if stretta != self.stretta:
            self._vesti(stretta)
        manca = max(0, self.serve(stretta) - self.width())
        nome_intero, tipo_intero = (
            0 if w.isHidden() else w.sizeHint().width() for w in (self.nome, self.tipo)
        )
        nome = max(min(NOME_MINIMO, nome_intero), nome_intero - manca)
        manca -= nome_intero - nome
        tipo = max(min(TIPO_MINIMO, tipo_intero), tipo_intero - manca)
        manca -= tipo_intero - tipo
        if manca and tipo:
            _in_icona(self.tipo, True)
            manca -= tipo - TIPO_IN_ICONA
            tipo = TIPO_IN_ICONA
            nome, manca = min(nome_intero, nome + max(0, -manca)), max(0, manca)
        if manca and nome:
            manca, nome = max(0, manca - nome + SOLO_IL_PALLINO), SOLO_IL_PALLINO
        for widget, larga in ((self.nome, nome), (self.tipo, tipo)):
            if larga and not widget.minimumWidth() == widget.maximumWidth() == larga:
                widget.setFixedWidth(larga)
        if bool(manca) != self.fitti:
            self.fitti = bool(manca)
            for passo in self.passi:
                passo.setProperty("fitto", "si" if self.fitti else "no")
                ridisegna(passo)
                passo.updateGeometry()

    def _vesti(self, stretta: bool) -> None:
        self.stretta = stretta
        self._riga.setSpacing(SPAZI[stretta])
        self._riga_passi.setSpacing(SPAZI_DEI_PASSI[stretta])
        for trattino in self.trattini:
            trattino.setFixedSize(TRATTINI[stretta], 2)
        for comando in self.in_icona:
            _in_icona(comando, stretta)


def _in_icona(pulsante: QToolButton, si: bool) -> None:
    modo = Qt.ToolButtonStyle.ToolButtonIconOnly if si else Qt.ToolButtonStyle.ToolButtonTextOnly
    if pulsante.property("solo_icona") is None or pulsante.toolButtonStyle() != modo:
        pulsante.setToolButtonStyle(modo)
        pulsante.setProperty("solo_icona", "si" if si else "no")
        ridisegna(pulsante)


def comando_della_barra(azione: QAction, nome: str = "") -> QToolButton:
    """Un pulsante della barra per un'azione del programma."""
    pulsante = QToolButton()
    if nome:
        pulsante.setObjectName(nome)
    pulsante.setDefaultAction(azione)
    pulsante.setIconSize(QSize(20, 20))
    pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return pulsante
