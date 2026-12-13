"""Salvare e caricare la scena dentro il passo Scena (tavole AW1 e AW2, scelta dell'utente del 13/12/2026).

In cima al passo, sopra le schede, una riga dice da dove viene la scena della prova, con «Carica» e
«Salva…». Carica apre un riquadro: le scene della libreria di questo tipo di analisi, «Da un altro lavoro…» e
la libreria intera. «Da un altro lavoro…» apre una finestra con due elenchi, le scene salvate e i lavori già
fatti: di ognuno si vede la pianta e si sceglie che cosa prendere, la camera, la pista o gli oggetti.

Di un altro lavoro si legge solo la scena (`tva_io.leggi_per_la_scena`): il suo video può non esserci più, e
dell'atleta non si prende niente, nemmeno il nome del file.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from tva_app.controllo import Analisi
from tva_app.dall_alto import DisegnoDellaPianta
from tva_app.libreria import (
    CODA_DELLE_SESSIONI,
    PARTE_CAMERA,
    PARTE_OGGETTI,
    PARTE_PISTA,
    dettagli_della_scena,
    detto_il_giorno,
    nome_del_lavoro,
    parti_della_scena,
    scena_di_un_altro_lavoro,
    scena_di_un_lavoro,
    scena_usata,
)
from tva_app.pianta import pianta_da_dict
from tva_app.schermo import misura
from tva_core import Piano, tipo_di_analisi
from tva_core.libreria_scene import ScenaDellaLibreria
from tva_io.scene import elenca_la_libreria

CHIAVE_LAVORI = "lavori/recenti"
"""I percorsi delle sessioni salvate o aperte per ultime, su questo computer."""
LAVORI_RICORDATI = 20
LAVORI_IN_ELENCO = 12
SCENE_NEL_RIQUADRO = 5
TESTI_DELLE_PARTI = {
    PARTE_CAMERA: ("camera e calibrazione", "se la camera non si è mossa"),
    PARTE_PISTA: ("pista e segni a terra", ""),
    PARTE_OGGETTI: ("oggetti della scena", ""),
}
"""Che cosa si può prendere, come si legge, e la nota accanto."""


# --------------------------------------------------------------------------- gli altri lavori


def lavori_ricordati() -> list[Path]:
    try:
        voci = json.loads(QSettings().value(CHIAVE_LAVORI, "[]", type=str))
    except ValueError:
        return []
    return [Path(voce) for voce in voci if isinstance(voce, str)] if isinstance(voci, list) else []


def ricorda_il_lavoro(percorso: Path) -> None:
    """Una sessione salvata o aperta: la prima dell'elenco."""
    percorso = Path(percorso).absolute()
    voci = [percorso, *(p for p in lavori_ricordati() if p != percorso)][:LAVORI_RICORDATI]
    QSettings().setValue(CHIAVE_LAVORI, json.dumps([str(p) for p in voci], ensure_ascii=False))


def altri_lavori(analisi: Analisi) -> list[Path]:
    """Le sessioni da cui si può prendere la scena: quelle ricordate e quelle nella cartella di questa prova,
    senza questa, la più recente per prima."""
    aperta = analisi.percorso_sessione
    cartelle = {analisi.sorgente.percorso.parent} | ({aperta.parent} if aperta is not None else set())
    trovati = list(lavori_ricordati())
    for cartella in cartelle:
        with suppress(OSError):
            trovati += cartella.glob(f"*{CODA_DELLE_SESSIONI}")
    questa = None if aperta is None else aperta.absolute()
    con_la_data: dict[Path, float] = {}
    for percorso in trovati:
        percorso = percorso.absolute()
        if percorso == questa or percorso in con_la_data:
            continue
        with suppress(OSError):  # spostata o cancellata: non si propone
            con_la_data[percorso] = percorso.stat().st_mtime
    return sorted(con_la_data, key=lambda p: -con_la_data[p])[:LAVORI_IN_ELENCO]


def _riassunto(scena: ScenaDellaLibreria, *altro: str) -> str:
    camere = "1 camera" if len(scena.camere) == 1 else f"{len(scena.camere)} camere"
    if scena.con_i_clic:
        stato = "✓ calibrata"
    elif scena.da_fare:
        stato = "da fare"
    else:
        stato = "senza calibrazione"
    return " · ".join([camere, stato, *(a for a in altro if a)])


def _ultima_volta(scena: ScenaDellaLibreria) -> str:
    return max(scena.usata_il or "", scena.salvata)


# --------------------------------------------------------------------------- la riga in cima al passo


class RigaDellaScena(QFrame):
    """Sopra le schede del passo Scena: da dove viene la scena della prova, «Carica» e «Salva…»."""

    def __init__(self) -> None:
        super().__init__()
        self.al_carica: Callable[[], None] | None = None
        self.al_salva: Callable[[], None] | None = None
        self.setObjectName("riga_della_scena")
        self.setStyleSheet(
            "QFrame#riga_della_scena { background: #1C1C1C; border: 1px solid #2E2E2E; border-radius: 10px; }"
            " QFrame#riga_della_scena QLabel { background: transparent; }"
        )
        riga = QHBoxLayout(self)
        riga.setContentsMargins(12, 8, 10, 8)
        riga.setSpacing(8)
        testi = QVBoxLayout()
        testi.setSpacing(1)
        titolo = QLabel("La scena di questa prova")
        titolo.setProperty("ruolo", "nome_tipo")
        self.stato = QLabel()
        self.stato.setTextFormat(Qt.TextFormat.PlainText)
        self.stato.setWordWrap(True)
        testi.addWidget(titolo)
        testi.addWidget(self.stato)
        riga.addLayout(testi, 1)
        self.carica = QPushButton("Carica ▾")
        self.carica.setToolTip("Prende una scena salvata, o quella di un altro lavoro")
        self.carica.clicked.connect(lambda: self.al_carica and self.al_carica())
        self.salva = QPushButton("Salva…")
        self.salva.setToolTip("Mette questa scena nella libreria, per le prove dopo")
        self.salva.clicked.connect(lambda: self.al_salva and self.al_salva())
        for pulsante in (self.carica, self.salva):
            pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            riga.addWidget(pulsante)

    def aggiorna(self, analisi: Analisi) -> None:
        self.stato.setText(stato_della_scena(analisi))


def stato_della_scena(analisi: Analisi) -> str:
    """Che cosa dice la riga: da dove viene la scena e se è calibrata."""
    calibrata = analisi.calibrazione(Piano.MOTO) is not None
    usata = scena_usata(analisi)
    if usata is not None:
        da_dove = "presa da un altro lavoro" if scena_di_un_altro_lavoro(analisi) else f"«{usata[1]}»"
        return da_dove if calibrata else f"{da_dove} · da calibrare"
    return "calibrata · non salvata" if calibrata else "da calibrare"


# --------------------------------------------------------------------------- il riquadro di «Carica»


class RiquadroCarica(QFrame):
    """Le scene della libreria di questo tipo, «Da un altro lavoro…» e la libreria intera. Si apre sotto il
    pulsante e si chiude con un clic fuori o con Esc; con Tab e Invio si sceglie dalla tastiera."""

    LARGHEZZA = 390

    def __init__(
        self,
        genitore: QWidget,
        tipo: str,
        scene: list[ScenaDellaLibreria],
        al_usa: Callable[[ScenaDellaLibreria], None],
        al_altro_lavoro: Callable[[], None],
        al_libreria: Callable[[], None],
        adesso: str | None = None,
    ):
        super().__init__(genitore, Qt.WindowType.Popup)
        self.setObjectName("riquadro_barra")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFixedWidth(self.LARGHEZZA)
        colonna = QVBoxLayout(self)
        colonna.setContentsMargins(8, 10, 8, 8)
        colonna.setSpacing(2)
        definito = tipo_di_analisi(tipo)
        titolo = QLabel(f"SCENE SALVATE · {(definito.nome if definito is not None else tipo).upper()}")
        titolo.setProperty("ruolo", "occhiello")
        titolo.setContentsMargins(8, 0, 0, 4)
        colonna.addWidget(titolo)
        self.scene: dict[str, QPushButton] = {}
        recenti = sorted(scene, key=_ultima_volta, reverse=True)
        for scena in recenti[:SCENE_NEL_RIQUADRO]:
            giorno = detto_il_giorno(scena.usata_il) if scena.usata_il else ""
            detto = "è quella di questa prova" if scena.id == adesso else f"usata {giorno}" if giorno else ""
            self.scene[scena.id] = self._voce(scena.nome, _riassunto(scena, detto), lambda s=scena: al_usa(s))
            colonna.addWidget(self.scene[scena.id])
        if not scene:
            vuota = QLabel("Ancora nessuna: calibrata una prova, «Salva…» la mette qui.")
            vuota.setWordWrap(True)
            vuota.setProperty("ruolo", "tenue")
            vuota.setContentsMargins(8, 0, 8, 4)
            colonna.addWidget(vuota)
        separa = QFrame()
        separa.setFrameShape(QFrame.Shape.HLine)
        separa.setStyleSheet("color: #333333")
        colonna.addWidget(separa)
        self.altro_lavoro = self._voce(
            "Da un altro lavoro…", "una prova già fatta: si prende solo la sua scena, tutta o una parte",
            al_altro_lavoro,
        )  # fmt: skip
        altre = len(scene) - SCENE_NEL_RIQUADRO
        self.libreria = self._voce(
            "Libreria delle scene…",
            (f"altre {altre} di questo tipo, e " if altre > 1 else "un'altra di questo tipo, e " if altre == 1
             else "") + "tutte le scene con la pianta; rinomina, elimina",
            al_libreria,
        )  # fmt: skip
        colonna.addWidget(self.altro_lavoro)
        colonna.addWidget(self.libreria)

    def _voce(self, nome: str, sotto: str, azione: Callable[[], None]) -> QPushButton:
        voce = QPushButton()
        voce.setProperty("tipo", "voce")
        voce.setAccessibleName(f"{nome}: {sotto}")
        dentro = QVBoxLayout(voce)
        dentro.setContentsMargins(9, 6, 9, 6)
        dentro.setSpacing(1)
        for testo, ruolo in ((nome, None), (sotto, "tenue")):
            riga = QLabel(testo)
            riga.setTextFormat(Qt.TextFormat.PlainText)
            riga.setWordWrap(True)
            riga.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            if ruolo is not None:
                riga.setProperty("ruolo", ruolo)
            dentro.addWidget(riga)
        voce.setMinimumHeight(dentro.heightForWidth(self.LARGHEZZA - 18))
        voce.clicked.connect(lambda: self._fai(azione))
        return voce

    def _fai(self, azione: Callable[[], None]) -> None:
        self.close()  # prima si chiude: l'azione può aprire una finestra
        azione()

    def apri_sotto(self, pulsante: QWidget) -> None:
        """Sotto il pulsante, con il bordo destro in fila con il suo, senza uscire dallo schermo."""
        self.adjustSize()
        schermo = pulsante.screen().availableGeometry()
        angolo = pulsante.mapToGlobal(QPoint(pulsante.width(), pulsante.height() + 4))
        x = angolo.x() - self.width()
        self.move(
            max(schermo.left(), min(x, schermo.right() - self.width())),
            max(schermo.top(), min(angolo.y(), schermo.bottom() - self.height())),
        )
        self.show()


# --------------------------------------------------------------------------- la finestra


@dataclass
class _Voce:
    """Una riga di uno dei due elenchi."""

    nome: str
    percorso: Path | None = None
    """Il file della sessione; None per una scena della libreria."""
    scena: ScenaDellaLibreria | None = None
    errore: str = ""
    letta: bool = False


class DialogoCaricaScena(QDialog):
    """Le scene salvate e gli altri lavori: si sceglie da dove e che cosa prendere. Qui non cambia niente: la
    scelta è in `scena`, `parti` e `altro_lavoro`, e la scrive nella prova chi ha aperto la finestra."""

    def __init__(
        self, analisi: Analisi, cartella_libreria: Path | None, genitore: QWidget | None = None,
        lavori: bool = True,
    ):  # fmt: skip
        super().__init__(genitore)
        self.analisi = analisi
        self.scena: ScenaDellaLibreria | None = None
        self.parti: frozenset[str] = frozenset()
        self.altro_lavoro = False
        self.setWindowTitle("Carica una scena")
        misura(self, 1000, 620)
        colonna = QVBoxLayout(self)
        colonna.setSpacing(10)
        tipo = tipo_di_analisi(analisi.tipo_analisi)
        camere = len(analisi.video_della_sessione)
        per_chi = QLabel(
            f"Per questa prova: {tipo.nome if tipo is not None else analisi.tipo_analisi}, "
            f"{'1 camera' if camere == 1 else f'{camere} camere'}."
        )
        per_chi.setProperty("ruolo", "tenue")
        colonna.addWidget(per_chi)

        centro = QHBoxLayout()
        centro.setSpacing(16)
        sinistra = QVBoxLayout()
        sopra = QHBoxLayout()
        self.scene_salvate = QPushButton()
        self.altri = QPushButton()
        self.quale_elenco = QButtonGroup(self)
        for pulsante in (self.scene_salvate, self.altri):
            pulsante.setCheckable(True)
            pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.quale_elenco.addButton(pulsante)
            sopra.addWidget(pulsante)
        sopra.addStretch(1)
        self.sfoglia = QPushButton("Sfoglia…")
        self.sfoglia.setToolTip("Il file di una sessione che non è nell'elenco")
        self.sfoglia.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.sfoglia.clicked.connect(self._sfoglia)
        sopra.addWidget(self.sfoglia)
        sinistra.addLayout(sopra)
        self.elenco = QListWidget()
        self.elenco.setMinimumWidth(380)
        self.elenco.currentRowChanged.connect(lambda _riga: self._scelta())
        self.elenco.itemDoubleClicked.connect(lambda _voce: self.carica.isEnabled() and self._carica())
        sinistra.addWidget(self.elenco, 1)
        self.nota = QLabel()
        self.nota.setWordWrap(True)
        self.nota.setProperty("ruolo", "tenue")
        sinistra.addWidget(self.nota)
        centro.addLayout(sinistra, 4)

        destra = QVBoxLayout()
        self.disegno = DisegnoDellaPianta()
        destra.addWidget(self.disegno, 1)
        self.titolo = QLabel()
        self.titolo.setTextFormat(Qt.TextFormat.PlainText)
        self.titolo.setProperty("ruolo", "nome_tipo")
        destra.addWidget(self.titolo)
        self.dettagli = QLabel()
        self.dettagli.setWordWrap(True)
        destra.addWidget(self.dettagli)
        che_cosa = QLabel("Che cosa prendere")
        che_cosa.setProperty("ruolo", "nome_tipo")
        destra.addWidget(che_cosa)
        self.caselle: dict[str, QCheckBox] = {}
        self.note: dict[str, QLabel] = {}
        for parte, (nome, _nota) in TESTI_DELLE_PARTI.items():
            riga = QHBoxLayout()
            casella = QCheckBox(nome)
            casella.setChecked(True)
            casella.toggled.connect(lambda _si: self._aggiorna_il_pulsante())
            nota = QLabel()
            nota.setProperty("ruolo", "tenue")
            riga.addWidget(casella)
            riga.addStretch(1)
            riga.addWidget(nota)
            destra.addLayout(riga)
            self.caselle[parte], self.note[parte] = casella, nota
        centro.addLayout(destra, 5)
        colonna.addLayout(centro, 1)

        sotto = QHBoxLayout()
        niente = QLabel("Dell'atleta non si prende niente: né punti, né eventi, né misure, né nomi.")
        niente.setProperty("ruolo", "tenue")
        sotto.addWidget(niente, 1)
        annulla = QPushButton("Annulla")
        annulla.clicked.connect(self.reject)
        self.carica = QPushButton("Carica in questa prova")
        self.carica.setProperty("tipo", "primario")
        self.carica.setDefault(True)
        self.carica.clicked.connect(self._carica)
        sotto.addWidget(annulla)
        sotto.addWidget(self.carica)
        colonna.addLayout(sotto)

        self._salvate = [_Voce(s.nome, scena=s, letta=True) for s in elenca_la_libreria(cartella_libreria)]
        # prima quelle di questo tipo, dentro ogni gruppo la più recente
        self._salvate.sort(key=lambda v: _ultima_volta(v.scena), reverse=True)
        self._salvate.sort(key=lambda v: v.scena.tipo != analisi.tipo_analisi)
        self._lavori = [_Voce(nome_del_lavoro(p), p) for p in altri_lavori(analisi)]
        self.scene_salvate.toggled.connect(lambda _si: self._riempi())
        (self.altri if lavori else self.scene_salvate).setChecked(True)
        self._riempi()

    # ---- gli elenchi

    def _voci(self) -> list[_Voce]:
        return self._lavori if self.altri.isChecked() else self._salvate

    def _leggi(self, voce: _Voce) -> None:
        if voce.letta or voce.percorso is None:
            return
        voce.letta = True
        try:
            voce.scena = scena_di_un_lavoro(voce.percorso)
        except (ValueError, OSError) as errore:
            voce.errore = str(errore)

    def _riempi(self, scegli: int = 0) -> None:
        self.scene_salvate.setText(f"Scene salvate · {len(self._salvate)}")
        self.altri.setText(f"Altri lavori · {len(self._lavori)}")
        voci = self._voci()
        if any(not voce.letta for voce in voci):
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                for voce in voci:
                    self._leggi(voce)
            finally:
                QApplication.restoreOverrideCursor()
        self.elenco.blockSignals(True)
        self.elenco.clear()
        for voce in voci:
            if voce.scena is None:
                sotto = "non si legge"
            else:
                tipo = tipo_di_analisi(voce.scena.tipo)
                giorno = detto_il_giorno(voce.scena.salvata)
                sotto = _riassunto(voce.scena, tipo.nome if tipo is not None else voce.scena.tipo, giorno)
            riga = QListWidgetItem(f"{voce.nome}\n{sotto}")
            if voce.percorso is not None:
                riga.setToolTip(str(voce.percorso))
            self.elenco.addItem(riga)
        self.elenco.blockSignals(False)
        if self.altri.isChecked():
            self.nota.setText(
                "I lavori salvati o aperti di recente su questo computer, e quelli nella cartella di questa "
                "prova. «Sfoglia…» per un file che sta altrove."
            )
        else:
            self.nota.setText("Le scene della libreria. Si rinominano e si tolgono dal menu ≡.")
        self.elenco.setCurrentRow(scegli if voci else -1)
        self._scelta()

    def voce_scelta(self) -> _Voce | None:
        voci, riga = self._voci(), self.elenco.currentRow()
        return voci[riga] if 0 <= riga < len(voci) else None

    def _scelta(self) -> None:
        voce = self.voce_scelta()
        scena = voce.scena if voce is not None else None
        self.disegno.mostra(None if scena is None else pianta_da_dict(scena.anteprima))
        if scena is None:
            self.titolo.setText("" if voce is None else voce.nome)
            if voce is not None:
                self.dettagli.setText(f"Il file non si legge: {voce.errore}")
            elif self.altri.isChecked():
                self.dettagli.setText("Qui non ci sono altri lavori: «Sfoglia…» per cercarne uno.")
            else:
                self.dettagli.setText("La libreria è vuota.")
        else:
            self.titolo.setText(voce.nome)
            self.dettagli.setText(dettagli_della_scena(scena))
        ci_sono = frozenset() if scena is None else parti_della_scena(scena)
        stesso_tipo = scena is not None and scena.tipo == self.analisi.tipo_analisi
        for parte, casella in self.caselle.items():
            nota = TESTI_DELLE_PARTI[parte][1]
            si_puo = parte in ci_sono
            if scena is not None and not si_puo:
                nota = "non ci sono" if parte == PARTE_OGGETTI else "non c'è"
            elif parte == PARTE_OGGETTI and si_puo and not stesso_tipo:
                si_puo, nota = False, "l'altra prova è di un altro tipo"
            casella.setEnabled(si_puo)
            casella.setChecked(si_puo)
            self.note[parte].setText(nota if scena is not None else "")
        self._aggiorna_il_pulsante()

    def _prese(self) -> frozenset[str]:
        return frozenset(p for p, c in self.caselle.items() if c.isEnabled() and c.isChecked())

    def _aggiorna_il_pulsante(self) -> None:
        self.carica.setEnabled(bool(self._prese()))

    # ---- quello che si fa

    def _sfoglia(self) -> None:
        dove = self.analisi.percorso_sessione or self.analisi.sorgente.percorso
        percorso, _ = QFileDialog.getOpenFileName(
            self, "La prova da cui prendere la scena", str(dove.parent), f"Sessione (*{CODA_DELLE_SESSIONI})"
        )
        if percorso:
            self.prendi_dal_file(Path(percorso))

    def prendi_dal_file(self, percorso: Path) -> None:
        """Un lavoro indicato dal coach: in cima all'elenco, già scelto."""
        percorso = percorso.absolute()
        aperta = self.analisi.percorso_sessione
        if aperta is not None and percorso == aperta.absolute():
            QMessageBox.information(self, "Carica una scena", "È la prova aperta: scegline un'altra.")
            return
        voce = _Voce(nome_del_lavoro(percorso), percorso)
        self._leggi(voce)
        if voce.scena is None:
            QMessageBox.warning(
                self, "Carica una scena", f"La scena non si legge.\n\n{percorso.name}: {voce.errore}"
            )
            return
        self._lavori = [voce, *(v for v in self._lavori if v.percorso != percorso)]
        if self.altri.isChecked():
            self._riempi()
        else:
            self.altri.setChecked(True)  # e l'elenco si rifà da sé

    def _carica(self) -> None:
        voce = self.voce_scelta()
        if voce is None or voce.scena is None or not self._prese():
            return
        self.scena, self.parti = voce.scena, self._prese()
        self.altro_lavoro = voce.percorso is not None
        self.accept()
