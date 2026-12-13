"""Spazio al video: la striscia fra il video e il pannello che apre e chiude i pezzi della finestra, e
le scelte di che cosa si vede sopra il video («Sul video»).

Ogni interruttore ha il suo tasto. Il programma ricorda com'erano: le scelte stanno nelle impostazioni
di chi lo usa, non nella sessione.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from PySide6.QtCore import QSettings, QSize, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QFrame, QToolButton, QVBoxLayout

from tva_app.tema import ARANCIONE, ARANCIONE_CHIARO, ARANCIONE_SCURO, TESTO_TENUE


@dataclass(frozen=True)
class Pezzo:
    """Un pezzo della finestra che si apre e si chiude dalla striscia."""

    chiave: str
    nome: str
    tasto: str
    icona: str | None
    """None: sul pulsante c'è la scritta corta."""
    corto: str = ""


PEZZI = (
    Pezzo("pannello", "Pannello del passo", "F2", "pannello"),
    Pezzo("grafici", "Grafici sotto il video", "F3", "grafici"),
    Pezzo("linea", "Linea del tempo", "F4", "linea_del_tempo"),
    Pezzo("3d", "Vista 3D accanto al video", "F5", None, "3D"),
    Pezzo("strumenti", "Strumenti", "F6", "seleziona"),
)
TASTO_SOLO_IL_VIDEO = "F10"
APERTI_DI_PARTENZA = ("pannello", "grafici", "linea", "strumenti")
"""La prima volta: tutto aperto, la vista 3D no (si accende quando c'è il modello)."""

STRATI = (
    ("punti", "punti del corpo", "1"),
    ("scheletro", "scheletro e modello", "2"),
    ("misure", "misure e angoli", "3"),
    ("centro", "centro di massa e la sua verticale", "4"),
    ("marker", "marker, sensori e forze", "5"),
    ("oggetti", "oggetti della scena", "6"),
    ("guide", "linee guida, griglia e punti della scena", "7"),
    ("disegni", "disegni", "8"),
    ("eventi", "eventi e cronometri", "9"),
)
"""Quello che si disegna sopra il video, a gruppi: chiave, nome, tasto. «O» spegne e riaccende tutto."""


def strato_del_punto(fisso: bool) -> str:
    """Un punto fisso della scena (i riferimenti che definiscono i piani) va con le linee guida, non con i
    punti del corpo: serve a calibrare, non a guardare l'atleta."""
    return "guide" if fisso else "punti"


TASTO_TUTTO = "O"

CHIAVE_APERTI = "vista/aperti"
CHIAVE_PRIMA_DEL_SOLO_VIDEO = "vista/aperti_prima"
CHIAVE_SPENTI = "vista/spenti"
CHIAVE_SPENTI_PRIMA = "vista/spenti_prima"
CHIAVE_SEGUI = "vista/segui"
CHIAVI_DA_RICORDARE = (
    CHIAVE_APERTI,
    CHIAVE_PRIMA_DEL_SOLO_VIDEO,
    CHIAVE_SPENTI,
    CHIAVE_SPENTI_PRIMA,
    CHIAVE_SEGUI,
    "vista3d/accanto",
    "vista/corsie_aperte",
)


# --------------------------------------------------------------------------- quello che si ricorda


def _lista(chiave: str, predefinita: Iterable[str]) -> list[str]:
    valore = QSettings().value(chiave, None)
    if valore is None:
        return list(predefinita)
    if isinstance(valore, str):  # una lista di un elemento torna come stringa; vuota come ""
        return [valore] if valore else []
    return [str(v) for v in valore]


def _salva_lista(chiave: str, valori: Iterable[str]) -> None:
    QSettings().setValue(chiave, list(valori) or "")


def aperti() -> set[str]:
    """I pezzi della finestra che chi usa il programma vuole aperti (la vista 3D ha la sua scelta)."""
    return set(_lista(CHIAVE_APERTI, APERTI_DI_PARTENZA))


def ricorda_aperti(chiavi: Iterable[str]) -> None:
    _salva_lista(CHIAVE_APERTI, sorted(set(chiavi) - {"3d"}))


def prima_del_solo_video() -> set[str]:
    return set(_lista(CHIAVE_PRIMA_DEL_SOLO_VIDEO, ()))


def ricorda_prima_del_solo_video(chiavi: Iterable[str]) -> None:
    _salva_lista(CHIAVE_PRIMA_DEL_SOLO_VIDEO, sorted(set(chiavi)))


def spenti() -> set[str]:
    """Gli strati spenti sopra il video."""
    noti = {chiave for chiave, _, _ in STRATI}
    return set(_lista(CHIAVE_SPENTI, ())) & noti


def ricorda_spenti(chiavi: Iterable[str]) -> None:
    _salva_lista(CHIAVE_SPENTI, sorted(set(chiavi)))


def spenti_prima() -> set[str]:
    """Gli strati che erano spenti prima di «O»: «O» li rimette com'erano."""
    noti = {chiave for chiave, _, _ in STRATI}
    return set(_lista(CHIAVE_SPENTI_PRIMA, ())) & noti


def ricorda_spenti_prima(chiavi: Iterable[str]) -> None:
    _salva_lista(CHIAVE_SPENTI_PRIMA, sorted(set(chiavi)))


def scambia_tutto(spenti_ora: set[str]) -> set[str]:
    """«O»: se qualcosa si vede, si spegne tutto (ricordando com'era); se è tutto spento, torna com'era
    prima (tutto acceso, se prima era già tutto spento)."""
    tutti = {chiave for chiave, _, _ in STRATI}
    if spenti_ora != tutti:
        ricorda_spenti_prima(spenti_ora)
        return set(tutti)
    prima = spenti_prima()
    return set() if prima == tutti else prima


def scritta_sul_video(spenti_ora: set[str]) -> str:
    """Il pulsante «Sul video»: dice se qualcosa è spento, così non si cerca un disegno che non c'è."""
    if not spenti_ora:
        return "Sul video ▾"
    if len(spenti_ora) == len(STRATI):
        return "Sul video · tutto spento ▾"
    return f"Sul video · {len(spenti_ora)} spent{'o' if len(spenti_ora) == 1 else 'i'} ▾"


# --------------------------------------------------------------------------- la striscia


STILE_STRISCIA = f"""
QFrame#striscia {{ background: #141414; border-left: 1px solid #2A2A2A; border-right: 1px solid #2A2A2A; }}
QFrame#striscia QToolButton {{
    background: transparent; border: 1px solid transparent; border-radius: 7px; padding: 0;
    color: {TESTO_TENUE}; font-weight: 600; font-size: 12px;
}}
QFrame#striscia QToolButton:hover {{ background: #242424; }}
QFrame#striscia QToolButton:checked {{
    background: {ARANCIONE_SCURO}; border: 1px solid {ARANCIONE}; color: {ARANCIONE_CHIARO};
}}
QFrame#striscia QToolButton:disabled {{ color: #6A6A6A; }}
"""

LARGHEZZA_STRISCIA = 44
LATO_PULSANTE = 34


class Striscia(QFrame):
    """Fra il video e il pannello: un interruttore per ogni pezzo della finestra, e «solo il video».
    I pulsanti mostrano i comandi della finestra (QAction), con il loro tasto e il loro stato."""

    def __init__(self, azioni: dict[str, QAction], solo_il_video: QAction):
        super().__init__()
        self.setObjectName("striscia")
        self.setFixedWidth(LARGHEZZA_STRISCIA)
        self.setStyleSheet(STILE_STRISCIA)
        colonna = QVBoxLayout(self)
        colonna.setContentsMargins(4, 8, 4, 8)
        colonna.setSpacing(6)
        self.pulsanti: dict[str, QToolButton] = {}
        for pezzo in PEZZI:
            self.pulsanti[pezzo.chiave] = self._pulsante(azioni[pezzo.chiave])
            colonna.addWidget(self.pulsanti[pezzo.chiave], 0, Qt.AlignmentFlag.AlignHCenter)
        colonna.addStretch(1)
        self.solo_il_video = self._pulsante(solo_il_video)
        colonna.addWidget(self.solo_il_video, 0, Qt.AlignmentFlag.AlignHCenter)

    def _pulsante(self, azione: QAction) -> QToolButton:
        pulsante = QToolButton()
        pulsante.setDefaultAction(azione)
        pulsante.setFixedSize(LATO_PULSANTE, LATO_PULSANTE)
        pulsante.setIconSize(QSize(18, 18))
        pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        pulsante.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        return pulsante
