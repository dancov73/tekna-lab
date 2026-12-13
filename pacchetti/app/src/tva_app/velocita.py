"""La velocità di un video esportato: com'è scritta e come si sceglie (tavole AV1 e AV2, scelte dell'utente
del 13/12/2026).

Dal 2 al 100% del tempo vero, in tre modi che dicono la stessa cosa: i pulsanti delle velocità di sempre, il
cursore, il numero. Il cursore è logaritmico: fra 2 e 4% c'è lo stesso spazio che fra 50 e 100%, e vicino a
una delle velocità di sempre ci cade sopra.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtGui import QKeyEvent, QMouseEvent, QWheelEvent
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

MINIMA, MASSIMA = 0.02, 1.0
SCRITTE = {1.0: "1×", 0.5: "½×", 0.25: "¼×", 0.125: "⅛×", 1 / 16: "1/16×"}
"""Le velocità di sempre, con un pulsante ciascuna."""
PASSI_DEL_CURSORE = 1000
AGGANCIO_PASSI = 10
"""Il cursore a meno di tanti passi da una velocità di sempre ci cade sopra."""


def percento(velocita: float) -> str:
    """«20%», «12,5%»."""
    return f"{velocita * 100:.2f}".rstrip("0").rstrip(".").replace(".", ",") + "%"


def scritta(velocita: float) -> str:
    """Come si legge una velocità: «¼×» per quelle di sempre, «20%» per le altre."""
    for nota, testo in SCRITTE.items():
        if math.isclose(nota, velocita, rel_tol=1e-6):
            return testo
    if velocita > 1:
        return f"{velocita:.2f}".rstrip("0").rstrip(".").replace(".", ",") + "×"
    return percento(velocita)


def durata_in_parole(secondi: float) -> str:
    """«4,6 s», «5 min 20 s»."""
    if secondi < 99.95:
        return f"{secondi:.1f} s".replace(".", ",")
    minuti, resto = divmod(round(secondi), 60)
    return f"{minuti} min {resto} s" if resto else f"{minuti} min"


def nei_limiti(velocita: float) -> float:
    return min(max(velocita, MINIMA), MASSIMA)


class NumeroCorto(QDoubleSpinBox):
    """Un numero senza gli zeri in fondo: «20», «12,5». Vale a scrittura finita (Invio, o lasciato il campo),
    e si scrive anche con il punto, come dà il tastierino numerico."""

    fatto = Signal()
    """Invio, o una freccetta lasciata: la tastiera può tornare al video."""

    def __init__(self) -> None:
        super().__init__()
        self.setKeyboardTracking(False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)  # la rotella cambia il numero, non prende la tastiera

    def _col_separatore(self, testo: str) -> str:
        return testo.replace(
            "," if self.locale().decimalPoint() == "." else ".", self.locale().decimalPoint()
        )

    def validate(self, testo: str, posizione: int) -> object:
        return super().validate(self._col_separatore(testo), posizione)

    def valueFromText(self, testo: str) -> float:
        return super().valueFromText(self._col_separatore(testo))

    def keyPressEvent(self, evento: QKeyEvent) -> None:
        prima = self.value()
        super().keyPressEvent(evento)
        if evento.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.value() != prima:
                evento.accept()  # ha confermato il numero: non anche il dialogo che lo contiene
            self.fatto.emit()

    def mouseReleaseEvent(self, evento: QMouseEvent) -> None:
        super().mouseReleaseEvent(evento)
        self.fatto.emit()

    def mostra(self, valore: float) -> None:
        """Il numero da fuori: se è già quello non si tocca, qualcuno lo sta forse riscrivendo."""
        if abs(self.value() - valore) > 10 ** -self.decimals() / 2 + 1e-9:
            self.setValue(valore)

    def textFromValue(self, valore: float) -> str:
        testo = super().textFromValue(valore)
        virgola = self.locale().decimalPoint()
        return testo.rstrip("0").removesuffix(virgola) if virgola in testo else testo


def _cursore_di(velocita: float) -> int:
    frazione = math.log(nei_limiti(velocita) / MINIMA) / math.log(MASSIMA / MINIMA)
    return round(PASSI_DEL_CURSORE * frazione)


def _dal_cursore(passo: int) -> float:
    for nota in SCRITTE:
        if abs(passo - _cursore_di(nota)) <= AGGANCIO_PASSI:
            return nota
    velocita = MINIMA * (MASSIMA / MINIMA) ** (passo / PASSI_DEL_CURSORE)
    return round(velocita, 2) if velocita >= 0.1 else round(velocita * 200) / 200  # 1%, sotto il 10% mezzo


class _Cursore(QSlider):
    """La rotella lo muove di uno scatto alla volta: i suoi passi sarebbero più corti degli arrotondamenti."""

    scatti = Signal(int)

    def __init__(self) -> None:
        super().__init__(Qt.Orientation.Horizontal)
        self._rotella = 0.0

    def wheelEvent(self, evento: QWheelEvent) -> None:
        self._rotella += (evento.angleDelta().y() or evento.angleDelta().x()) / 120
        scatti = int(self._rotella)
        self._rotella -= scatti
        if scatti and not self.isSliderDown():
            self.scatti.emit(scatti)
        evento.accept()


class SceltaVelocita(QWidget):
    """I pulsanti, il cursore e il numero. `cambiata` a scelta fatta, `in_corso` mentre il cursore si
    muove, `in_scrittura` mentre si scrive il numero."""

    cambiata = Signal(float)
    in_corso = Signal(float)
    in_scrittura = Signal(float)

    def __init__(self, di_sempre: tuple[float, ...] = tuple(SCRITTE), su_due_righe: bool = False):
        super().__init__()
        self._valore = 1.0
        self.pulsanti: dict[float, QPushButton] = {}
        sopra = QHBoxLayout()
        sopra.setSpacing(6)
        for velocita in di_sempre:
            pulsante = QPushButton(SCRITTE[velocita])
            pulsante.setCheckable(True)
            pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            pulsante.setToolTip(f"{percento(velocita)} del tempo vero")
            pulsante.clicked.connect(lambda _si, v=velocita: self._scegli(v))
            self.pulsanti[velocita] = pulsante
            sopra.addWidget(pulsante)
        self.cursore = _Cursore()
        self.cursore.setRange(0, PASSI_DEL_CURSORE)
        self.cursore.setPageStep(PASSI_DEL_CURSORE // 20)
        self.cursore.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.cursore.setMinimumWidth(150)
        self.cursore.setToolTip("Dal 2 al 100% del tempo vero")
        self.cursore.valueChanged.connect(self._dal_cursore_mosso)
        self.cursore.sliderReleased.connect(lambda: self.cambiata.emit(self._valore))
        self.cursore.scatti.connect(self._un_punto)
        self.numero = NumeroCorto()
        self.numero.setDecimals(2)
        self.numero.setRange(MINIMA * 100, MASSIMA * 100)
        self.numero.setToolTip("La velocità in percento del tempo vero: 100 è il tempo vero, 50 la metà")
        self.numero.valueChanged.connect(lambda n: self._scegli(n / 100))
        self.numero.lineEdit().textEdited.connect(self._mentre_si_scrive)
        sotto = QHBoxLayout() if su_due_righe else sopra
        sotto.addWidget(self.cursore, 1)
        sotto.addWidget(self.numero)
        sotto.addWidget(QLabel("%"))
        if su_due_righe:
            sopra.addStretch(1)
            colonna = QVBoxLayout(self)
            colonna.setContentsMargins(0, 0, 0, 0)
            colonna.setSpacing(6)
            colonna.addLayout(sopra)
            colonna.addLayout(sotto)
        else:
            self.setLayout(sopra)
            sopra.setContentsMargins(0, 0, 0, 0)
        self.imposta(1.0)

    @property
    def valore(self) -> float:
        return self._valore

    def conferma(self) -> None:
        """Il numero scritto e non ancora confermato vale."""
        self.numero.interpretText()

    def imposta(self, velocita: float) -> None:
        """Mostra una velocità, senza dirla a nessuno. Con il cursore sotto il dito vale quello."""
        if not self.cursore.isSliderDown():
            self._mostra(velocita)

    def _mostra(self, velocita: float) -> None:
        self._valore = velocita
        with QSignalBlocker(self.cursore), QSignalBlocker(self.numero):
            if not self.cursore.isSliderDown():
                self.cursore.setValue(_cursore_di(velocita))
            self.numero.mostra(velocita * 100)
        for nota, pulsante in self.pulsanti.items():
            pulsante.setChecked(math.isclose(nota, velocita, rel_tol=1e-6))

    def _scegli(self, velocita: float) -> None:
        self._mostra(velocita)
        self.cambiata.emit(velocita)

    def _un_punto(self, scatti: int) -> None:
        """La rotella: un punto percentuale per scatto."""
        velocita = nei_limiti(round(self._valore * 100 + scatti) / 100)
        if velocita != self._valore:
            self._scegli(velocita)

    def _mentre_si_scrive(self, _testo: str) -> None:
        percentuale = self.numero.valueFromText(self.numero.text())
        if self.numero.hasAcceptableInput():
            self.in_scrittura.emit(percentuale / 100)

    def _dal_cursore_mosso(self, passo: int) -> None:
        velocita, prima = _dal_cursore(passo), self._valore
        self._mostra(velocita)
        if self.cursore.isSliderDown():
            self.in_corso.emit(velocita)
        elif velocita != prima:
            self.cambiata.emit(velocita)
