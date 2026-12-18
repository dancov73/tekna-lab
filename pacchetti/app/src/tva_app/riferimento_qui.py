"""Il clic destro sul video, nel passo Scena: la scheda «Riferimento qui».

È la proposta 1 della tavola del 18/12/2026, scelta dall'utente: accanto al punto cliccato si sceglie il
piano (della corsa o terreno) e il riferimento, uno già scritto o uno nuovo, se ne scrivono le misure e lo si
mette lì con Invio. Una lente mostra il video ingrandito attorno al clic, perché è lì che conta il
centimetro. Su un riferimento già messo la scheda si apre sulle sue misure, con «Togli». Trascinare con il
tasto destro sposta ancora il video ingrandito: la scheda si apre solo con un clic fermo.

Il punto si affina nella scheda stessa (richiesta dell'utente del 18/12/2026): un clic nella lente lo sposta
lì, Alt e una freccia di un pixel del video; la lente e l'anello sul video lo seguono.

La scheda non tocca la sessione: dice alla finestra che cosa mettere (`al_metti`) o togliere (`al_togli`).
"""

from __future__ import annotations

from collections.abc import Callable
from html import escape

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent, QPixmap, QWheelEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from tva_app.controllo import Analisi
from tva_app.piani import NOMI_DEI_PIANI, _numero, nome_libero, riferimenti
from tva_core import Piano

LATO_DELLA_LENTE, INGRANDIMENTO_DELLA_LENTE = 120, 4.0
"""La lente della scheda, in pixel dello schermo, e quante volte ingrandisce il video com'è a schermo."""
FRECCE = {
    Qt.Key.Key_Left: (-1, 0),
    Qt.Key.Key_Right: (1, 0),
    Qt.Key.Key_Up: (0, -1),
    Qt.Key.Key_Down: (0, 1),
}
"""Con Alt, il punto di un pixel del video in quella direzione sullo schermo."""

AlMetti = Callable[[Piano, str, float, float, bool, tuple[float, float] | None], None]
"""«Metti qui»: il piano, il nome, le misure, se è di controllo e dove va (None: resta dov'è)."""


class _Lente(QLabel):
    """La lente: un clic dentro sposta il punto dove si è cliccato."""

    def __init__(self) -> None:
        super().__init__()
        self.al_clic: Callable[[float, float], None] | None = None
        """Di quanto si è cliccato lontano dal mirino, in pixel della lente."""
        self.setCursor(Qt.CursorShape.CrossCursor)

    def mousePressEvent(self, evento: QMouseEvent) -> None:
        if evento.button() == Qt.MouseButton.LeftButton and self.al_clic is not None:
            centro = self.width() / 2
            self.al_clic(evento.position().x() - centro, evento.position().y() - centro)
        evento.accept()


class SchedaRiferimento(QFrame):
    """Accanto al clic destro: il piano, il riferimento, le sue misure, la lente, «Metti qui»."""

    def __init__(self, genitore: QWidget) -> None:
        super().__init__(genitore)
        self.analisi: Analisi | None = None
        self.piano = Piano.MOTO
        self.dove: tuple[float, float] = (0.0, 0.0)
        """Il punto cliccato, nel fotogramma codificato: lì va il riferimento."""
        self.sul: str | None = None
        """Il riferimento già messo su cui si è cliccato (None: un punto vuoto del video)."""
        self._riempito_da: str | None = None
        """Il riferimento di cui i campi mostrano le misure: cambiando nome, si svuotano."""
        self.al_metti: AlMetti | None = None
        """Un ValueError dice che cosa non va, e la scheda resta aperta."""
        self.al_togli: Callable[[Piano, str], None] | None = None
        self.al_chiudi: Callable[[], None] | None = None
        self.al_sposta: Callable[[float, float, bool], None] | None = None
        """Affinare il punto: di quanto in orizzontale e in verticale sullo schermo, in pixel dello
        schermo (False) o del video (True). Lo sposta il video, che sa com'è ingrandito: poi `dove` è il
        punto nuovo."""
        self._dove_aperto: tuple[float, float] = (0.0, 0.0)

        self.setObjectName("scheda_riferimento")
        self.setStyleSheet(
            "QFrame#scheda_riferimento { background: rgba(28,28,28,0.97); border: 1px solid #FF9900;"
            " border-radius: 9px; }"
            "QFrame#scheda_riferimento QLabel { background: transparent; border: 0; }"
        )
        colonna = QVBoxLayout(self)
        colonna.setContentsMargins(14, 10, 10, 12)
        colonna.setSpacing(8)

        testa = QHBoxLayout()
        titolo = QLabel("Riferimento qui")
        titolo.setStyleSheet("font-weight: 600")
        testa.addWidget(titolo, 1)
        esc = QLabel("<small>Esc chiude</small>")
        esc.setProperty("ruolo", "tenue")
        testa.addWidget(esc)
        chiudi = QToolButton()
        chiudi.setText("×")
        chiudi.setToolTip("Chiudi (Esc)")
        chiudi.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        chiudi.setStyleSheet(
            "QToolButton { background: transparent; border: 0; padding: 0 6px; font-size: 16px }"
        )
        chiudi.clicked.connect(self.chiudi)
        testa.addWidget(chiudi)
        colonna.addLayout(testa)

        piani = QHBoxLayout()
        piani.setSpacing(6)
        self.gruppo_piano = QButtonGroup(self)
        self.pulsanti_piano: dict[Piano, QPushButton] = {}
        for piano in (Piano.MOTO, Piano.TERRENO):
            pulsante = QPushButton(NOMI_DEI_PIANI[piano])
            pulsante.setCheckable(True)
            pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            pulsante.clicked.connect(lambda _=False, piano=piano: self._piano_scelto(piano))
            self.gruppo_piano.addButton(pulsante)
            self.pulsanti_piano[piano] = pulsante
            piani.addWidget(pulsante)
        piani.addStretch(1)
        colonna.addLayout(piani)

        sotto = QHBoxLayout()
        sotto.setSpacing(12)
        con_la_lente = QVBoxLayout()
        con_la_lente.setSpacing(4)
        self.lente = _Lente()
        self.lente.setFixedSize(LATO_DELLA_LENTE, LATO_DELLA_LENTE)
        self.lente.setStyleSheet("border: 1px solid #3A3A3A")
        self.lente.setToolTip(
            "Il video ingrandito attorno al clic: il riferimento va al centro del mirino. Un clic nella "
            "lente sposta lì il punto; Alt e le frecce lo spostano di un pixel del video"
        )
        self.lente.al_clic = lambda dx, dy: self._sposta(
            dx / INGRANDIMENTO_DELLA_LENTE, dy / INGRANDIMENTO_DELLA_LENTE, False
        )
        con_la_lente.addWidget(self.lente)
        affina = QLabel("<small>clic nella lente o Alt+frecce per affinare</small>")
        affina.setProperty("ruolo", "tenue")
        affina.setWordWrap(True)
        affina.setFixedWidth(LATO_DELLA_LENTE)
        con_la_lente.addWidget(affina)
        con_la_lente.addStretch(1)
        sotto.addLayout(con_la_lente)
        griglia = QGridLayout()
        griglia.setHorizontalSpacing(6)
        griglia.setVerticalSpacing(6)
        griglia.addWidget(QLabel("Nome"), 0, 0)
        self.nome = QComboBox()
        self.nome.setEditable(True)
        self.nome.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.nome.setCompleter(None)  # un nome nuovo si scrive com'è, senza che lo completi
        self.nome.setFixedWidth(150)
        self.nome.setToolTip("Un riferimento già scritto, o il nome di uno nuovo")
        self.nome.currentTextChanged.connect(self._nome_cambiato)
        griglia.addWidget(self.nome, 0, 1, 1, 3)
        griglia.addWidget(QLabel("x"), 1, 0)
        self.x = self._campo("x")
        griglia.addWidget(self.x, 1, 1)
        self.nome_seconda = QLabel("y")
        griglia.addWidget(self.nome_seconda, 1, 2)
        self.y = self._campo("y")
        griglia.addWidget(self.y, 1, 3)
        self.controllo = QCheckBox("di controllo")
        self.controllo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.controllo.setToolTip(
            "Di controllo: non entra nel calcolo, e dice di quanto sbaglia la calibrazione"
        )
        griglia.addWidget(self.controllo, 2, 1, 1, 3)
        self.unita = QLabel()
        self.unita.setProperty("ruolo", "tenue")
        griglia.addWidget(self.unita, 3, 1, 1, 3)
        sotto.addLayout(griglia)
        colonna.addLayout(sotto)

        self.stato = QLabel()
        self.stato.setProperty("ruolo", "tenue")
        self.stato.setWordWrap(True)
        colonna.addWidget(self.stato)
        self.errore = QLabel()
        self.errore.setWordWrap(True)
        self.errore.setStyleSheet("color: #FFB84D")
        self.errore.hide()
        colonna.addWidget(self.errore)

        pulsanti = QHBoxLayout()
        self.togli = QPushButton("Togli")
        self.togli.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.togli.clicked.connect(self._togli)
        pulsanti.addWidget(self.togli)
        pulsanti.addStretch(1)
        annulla = QPushButton("Annulla")
        annulla.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        annulla.clicked.connect(self.chiudi)
        pulsanti.addWidget(annulla)
        self.metti = QPushButton("Metti qui ↵")
        self.metti.setProperty("tipo", "primario")
        self.metti.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.metti.setToolTip("Invio")
        self.metti.clicked.connect(self.conferma)
        pulsanti.addWidget(self.metti)
        colonna.addLayout(pulsanti)
        self.setFixedWidth(self.sizeHint().width() + 40)
        self.hide()

    @staticmethod
    def _campo(suggerimento: str) -> QLineEdit:
        campo = QLineEdit()
        campo.setFixedWidth(64)
        campo.setAlignment(Qt.AlignmentFlag.AlignRight)
        campo.setPlaceholderText(suggerimento)
        return campo

    # ------------------------------------------------------------------- aprire e chiudere

    def apri(
        self,
        analisi: Analisi,
        piano: Piano,
        dove: tuple[float, float],
        sul: str | None = None,
        preferito: str | None = None,
    ) -> None:
        """La scheda per il punto `dove` del fotogramma codificato. `sul`: il riferimento già messo su cui
        si è cliccato; `preferito`: quello da proporre (il riferimento che si aveva in mano). Senza l'uno e
        l'altro propone il primo del piano non ancora sul video."""
        self.analisi, self.piano, self.dove, self.sul = analisi, piano, dove, sul
        self._dove_aperto = dove
        self._riempito_da = None
        self.pulsanti_piano[piano].setChecked(True)
        self.errore.hide()
        for campo in (self.x, self.y):  # niente delle misure della volta prima
            campo.clear()
        self.controllo.setChecked(False)
        nome = sul or preferito
        if nome is None:
            nome = next((r.nome for r in riferimenti(analisi, piano) if not r.messo), "")
        self._riempi_nomi(nome)
        self.show()
        self.raise_()
        campo = self.x if not self.x.text() or self.y.text() else self.y
        campo.setFocus()
        campo.selectAll()

    def chiudi(self) -> None:
        if not self.isVisible():
            return
        self.hide()
        if self.al_chiudi is not None:
            self.al_chiudi()

    def mostra_lente(self, lente: QPixmap | None) -> None:
        if lente is None:
            self.lente.clear()
        else:
            self.lente.setPixmap(lente)

    # ------------------------------------------------------------------- quello che si vede

    def _riempi_nomi(self, nome: str) -> None:
        """Nell'elenco i riferimenti del piano, prima quelli ancora da mettere; scritto, `nome`."""
        righe = riferimenti(self.analisi, self.piano) if self.analisi is not None else []
        nomi = [r.nome for r in righe if not r.messo] + [r.nome for r in righe if r.messo]
        self.nome.blockSignals(True)
        self.nome.clear()
        self.nome.addItems(nomi)
        self.nome.setEditText(nome)
        self.nome.blockSignals(False)
        if self.analisi is not None:
            self.nome.lineEdit().setPlaceholderText(nome_libero(self.analisi))
        terreno = self.piano is Piano.TERRENO
        self.nome_seconda.setText("z" if terreno else "y")
        self.y.setPlaceholderText("z" if terreno else "y")
        self.unita.setText(
            "<small>metri · z verso la destra dell'atleta</small>"
            if terreno
            else "<small>metri · y in alto</small>"
        )
        self._nome_cambiato(nome)

    def _nome_cambiato(self, testo: str) -> None:
        if self.analisi is None:
            return
        nome = testo.strip()
        riferimento = next((r for r in riferimenti(self.analisi, self.piano) if r.nome == nome), None)
        if riferimento is not None:
            self.x.setText(f"{riferimento.x:.2f}")
            self.y.setText(f"{riferimento.y:.2f}")
            self.controllo.setChecked(riferimento.controllo)
            self._riempito_da = nome
        elif self._riempito_da is not None:  # erano le misure di un altro: non valgono per questo
            self.x.clear()
            self.y.clear()
            self.controllo.setChecked(False)
            self._riempito_da = None
        self.togli.setVisible(riferimento is not None)
        self.togli.setToolTip(f"Togli {nome} dai riferimenti di questo piano")
        self.metti.setText("Salva ↵" if self._e_lui(nome) else "Metti qui ↵")
        self.stato.setText(f"<small>{escape(self._stato(nome, riferimento is not None))}</small>")
        self.errore.hide()

    def _stato(self, nome: str, del_piano: bool) -> str:
        """In poche parole che cosa farà «Metti qui» con questo nome."""
        if self._e_lui(nome):
            return "È questo riferimento: puoi cambiarne le misure, o toglierlo."
        traccia = self.analisi.traccia_punti(nome) if nome else None
        sul_video = traccia is not None and len(traccia) > 0
        if sul_video:
            return f"{nome} è già sul video: si sposta qui."
        if del_piano:
            return f"{nome} è scritto e non ancora sul video: va qui."
        return f"Un riferimento nuovo del {NOMI_DEI_PIANI[self.piano]}."

    def _e_lui(self, nome: str) -> bool:
        """Il nome è del riferimento su cui si è cliccato, e il punto non si è mosso: resta dov'è."""
        return bool(nome) and nome == self.sul and self.dove == self._dove_aperto

    # ------------------------------------------------------------------- quello che si fa

    def _sposta(self, dx: float, dy: float, del_video: bool) -> None:
        if self.al_sposta is None or (dx == 0 and dy == 0):
            return
        self.al_sposta(dx, dy, del_video)
        self._nome_cambiato(self.nome.currentText())  # «Salva» diventa «Metti qui»

    def _piano_scelto(self, piano: Piano) -> None:
        if piano is self.piano:
            return
        self.piano = piano
        self._riempito_da = None
        self._riempi_nomi(self.nome.currentText().strip())

    def conferma(self) -> None:
        """«Metti qui», o Invio."""
        if self.analisi is None or self.al_metti is None:
            return
        x, y = _numero(self.x.text()), _numero(self.y.text())
        if x is None or y is None:
            self._di(
                "Scrivi le misure, x e z in metri"
                if self.piano is Piano.TERRENO
                else "Scrivi le misure, x e y in metri"
            )
            campo = self.x if x is None else self.y
            campo.setFocus()
            campo.selectAll()
            return
        nome = self.nome.currentText().strip() or nome_libero(self.analisi)
        dove = None if self._e_lui(nome) else self.dove  # sul riferimento stesso, non mosso: resta lì
        try:
            self.al_metti(self.piano, nome, x, y, self.controllo.isChecked(), dove)
        except ValueError as errore:
            self._di(str(errore)[:1].upper() + str(errore)[1:])
            return
        self.chiudi()

    def _togli(self) -> None:
        nome = self.nome.currentText().strip()
        if self.al_togli is not None and nome:
            self.al_togli(self.piano, nome)
        self.chiudi()

    def _di(self, testo: str) -> None:
        self.errore.setText(f"<small>{escape(testo)}</small>")
        self.errore.show()

    # ------------------------------------------------------------------- tastiera e mouse

    def keyPressEvent(self, evento: QKeyEvent) -> None:
        """Esc chiude, Invio mette. Gli altri tasti restano qui: non arrivano al video, dove sposterebbero
        il fotogramma."""
        alt = bool(evento.modifiers() & Qt.KeyboardModifier.AltModifier)
        if evento.key() == Qt.Key.Key_Escape:
            self.chiudi()
        elif evento.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.conferma()
        elif alt and evento.key() in FRECCE:
            self._sposta(*FRECCE[evento.key()], True)
        evento.accept()

    def mousePressEvent(self, evento: QMouseEvent) -> None:
        evento.accept()  # un clic sulla scheda non è un clic sul video

    def mouseReleaseEvent(self, evento: QMouseEvent) -> None:
        evento.accept()

    def wheelEvent(self, evento: QWheelEvent) -> None:
        evento.accept()

    def event(self, evento: QEvent) -> bool:
        if evento.type() == QEvent.Type.MouseButtonDblClick:
            evento.accept()
            return True
        if evento.type() == QEvent.Type.ShortcutOverride and evento.key() in (*FRECCE, Qt.Key.Key_Escape):
            evento.accept()  # le frecce e Esc sono della scheda, non delle scorciatoie della finestra
            return True
        return super().event(evento)
