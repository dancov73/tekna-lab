"""Il modello dell'atleta nella finestra: la scheda «Muscoli» del passo Analizza e la finestra grande.

**La scheda «Muscoli»** è la casa del modello. Tre riquadri:

- *Modello dell'atleta*: che cosa serve al calcolo e che cosa manca, il pulsante per lanciarlo (o
  rifarlo, o fermarlo), a che punto è, com'è andato. Il calcolo gira in un programma a parte
  (`tva_app.modello`): intanto si lavora.
- *Muscoli nei grafici*: quali muscoli e di quale lato mostrare sotto il video. Accanto a ognuno il
  suo allungamento massimo rispetto alla lunghezza in piedi: un clic porta a quel momento.
- *Angoli del modello*: anca, ginocchio e caviglia nel fotogramma.

La scheda non lancia niente da sola: chiede alla finestra (`al_calcola`, `al_ferma`, `al_scarica`,
`al_ingrandisci`), che tiene il lavoro anche quando il pannello si ricostruisce.

**La finestra «Muscoli e angoli»** è l'ingrandimento: le stesse scelte, e accanto le curve grandi su
tutto il tratto calcolato (lunghezza dei muscoli, velocità di allungamento, angoli del modello), la
tabella dei massimi e l'esportazione in CSV. Resta aperta mentre si scorre il video.
"""

from __future__ import annotations

from collections.abc import Callable
from html import escape
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QContextMenuEvent, QMouseEvent, QWheelEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QMenu,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from tva_app.controllo import Analisi, CorsiaVettori
from tva_app.grafici import MARGINE_SINISTRO, PannelloSegnali
from tva_app.modello import (
    ANGOLI_DEL_MODELLO,
    LATI_DA_MOSTRARE,
    MASSA_SUPPOSTA_KG,
    QUANTI_NEI_GRAFICI,
    TIPO_ANGOLO,
    TIPO_MUSCOLO,
    Massimo,
    Stato,
    angoli_nel_frame,
    angoli_scelti,
    cambia_lista_del_tipo,
    con_le_braccia,
    corsie_del_modello,
    descrivi_risultato,
    esporta_modello_csv,
    lato_dei_muscoli,
    lista_del_tipo,
    lista_di_partenza,
    massimo_del_lato,
    muscoli_del_tipo,
    muscoli_scelti,
    nel_risultato,
    preparazione,
    scegli_angolo,
    scegli_lato,
    scegli_muscolo,
    scena_del_modello,
    stato,
    tabella_dei_massimi,
    tratto_del_modello,
)
from tva_app.salvataggi import percorso_proposto, scrivi_o_avvisa
from tva_app.schermo import misura
from tva_app.tema import ARANCIONE_CHIARO, TESTO_TENUE, VERDE_FATTO, ridisegna
from tva_app.vettori import Tratto
from tva_app.vista import passi_della_rotella
from tva_app.vista3d import imposta_opzione_3d, opzioni_3d
from tva_core import Piano, nome_del_tipo
from tva_modello import GRUPPI, MUSCOLI

NOMI_DEI_LATI = {"dx": "dx", "sx": "sx", "entrambi": "tutti e due"}
ZONE = {muscolo.chiave: gruppo.zona for gruppo in GRUPPI for muscolo in gruppo.muscoli}
"""Dove sta ogni muscolo, in una parola: si legge accanto al suo nome."""
NON_NEL_CALCOLO = "Nel calcolo di prima questo muscolo non c'è: «Rifai» lo calcola"
SEGNI_DI_STATO = {
    Stato.MANCA: ("manca qualcosa", ARANCIONE_CHIARO),
    Stato.DA_CALCOLARE: ("da calcolare", TESTO_TENUE),
    Stato.CALCOLATO: ("✓ calcolato", VERDE_FATTO),
    Stato.DA_RIFARE: ("da rifare", ARANCIONE_CHIARO),
    Stato.ALTRA_CAMERA: ("di un'altra camera", ARANCIONE_CHIARO),
}


def _pulsante(testo: str, azione: Callable[[], None], spiegazione: str = "") -> QPushButton:
    pulsante = QPushButton(testo)
    pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    pulsante.setToolTip(spiegazione)
    pulsante.clicked.connect(lambda: azione())
    return pulsante


def _riquadro(titolo: str) -> tuple[QFrame, QVBoxLayout, QHBoxLayout]:
    """Un riquadro con il titolo: la colonna in cui mettere il contenuto e la riga della testata."""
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


def _tenue(testo: str = "") -> QLabel:
    etichetta = QLabel(testo)
    etichetta.setWordWrap(True)
    etichetta.setProperty("ruolo", "tenue")
    return etichetta


def righe_dei_muscoli(analisi: Analisi) -> list[str]:
    """I muscoli in elenco nella scheda: quelli del tipo di analisi, poi gli altri scelti."""
    scelti, del_tipo = muscoli_scelti(analisi), muscoli_del_tipo(analisi)
    return [*del_tipo, *(chiave for chiave in MUSCOLI if chiave in scelti and chiave not in del_tipo)]


def massimo_di(analisi: Analisi, chiave: str) -> Massimo | None:
    """Il massimo di un muscolo, fra i lati che si guardano: lo stesso numero della scheda del tipo."""
    lati = LATI_DA_MOSTRARE[lato_dei_muscoli(analisi)]
    trovati = [m for lato in lati if (m := massimo_del_lato(analisi, chiave, lato)) is not None]
    return max(trovati, key=lambda m: m.valore, default=None)


def cosa_serve(analisi: Analisi) -> list[tuple[bool | None, str]]:
    """Le righe del riquadro del modello: che cosa c'è (vero), che cosa manca (falso), che cosa si
    suppone (None)."""
    pronta = preparazione(analisi)
    righe: list[tuple[bool | None, str]] = []
    dei_punti = [m for m in pronta.mancano if m.startswith("i punti del corpo")]
    altri = [m for m in pronta.mancano if m not in dei_punti and "calibrazione" not in m]
    if dei_punti:
        righe.append((False, "punti del corpo: mancano " + dei_punti[0].split(": ", 1)[1]))
    elif pronta.richiesta is not None:
        righe.append((True, f"punti del corpo · {pronta.fotogrammi} fotogrammi"))
    elif not altri:
        righe.append((True, "punti del corpo"))
    if analisi.calibrazione(Piano.MOTO) is None:
        righe.append((False, "piano della corsa da calibrare (passo Scena)"))
    else:
        righe.append((True, "piano della corsa calibrato"))
    if pronta.massa_kg is None:
        righe.append((None, f"massa dell'atleta non registrata: uso {MASSA_SUPPOSTA_KG:.0f} kg"))
    else:
        righe.append((True, f"massa dell'atleta · {pronta.massa_kg:.0f} kg"))
    righe += [(False, manca) for manca in altri]
    return righe


# --------------------------------------------------------------------------- la scelta dei muscoli


class SceltaMuscoli(QFrame):
    """Il riquadro «Muscoli nei grafici»: il lato, i muscoli con il loro colore e il loro massimo, tutti
    gli altri muscoli del modello in un menu. Sta nella scheda «Muscoli» e nella finestra grande: la
    scelta è una sola, nella sessione."""

    def __init__(self, analisi: Analisi, genitore: QWidget | None = None):
        super().__init__(genitore)
        self.analisi = analisi
        self.al_vai: Callable[[int], None] | None = None
        self.al_cambiata: Callable[[], None] | None = None
        """Dopo una scelta di muscoli o di lato: chi la ospita ridisegna i grafici."""
        self._riempiendo = False
        self._righe: list[tuple[str, int | None]] | None = None
        self._caselle: dict[str, QCheckBox] = {}
        self._valori: dict[str, QPushButton] = {}
        self._massimi: dict[str, Massimo | None] = {}
        self.setProperty("ruolo", "riquadro")
        dentro = QVBoxLayout(self)
        dentro.setContentsMargins(12, 10, 12, 10)
        dentro.setSpacing(7)
        testa = QHBoxLayout()
        titolo = QLabel("Muscoli nei grafici")
        titolo.setStyleSheet("font-weight: 600")
        testa.addWidget(titolo, 1)
        self.lati = QButtonGroup(self)
        self.pulsanti_lato: dict[str, QPushButton] = {}
        for lato, nome in NOMI_DEI_LATI.items():
            pulsante = QPushButton(nome)
            pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            pulsante.setCheckable(True)
            pulsante.setToolTip("Il lato dell'atleta di cui mostrare i muscoli")
            pulsante.clicked.connect(lambda _=False, quale=lato: self._lato_scelto(quale))
            self.lati.addButton(pulsante)
            self.pulsanti_lato[lato] = pulsante
            testa.addWidget(pulsante)
        dentro.addLayout(testa)
        del_tipo = QHBoxLayout()
        self.del_tipo = QLabel()
        self.del_tipo.setTextFormat(Qt.TextFormat.RichText)
        self.del_tipo.setWordWrap(True)
        del_tipo.addWidget(self.del_tipo, 1)
        self.cambia_lista = QPushButton("Cambia la lista del tipo…")
        self.cambia_lista.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.cambia_lista.setProperty("riga", "lista")
        self.cambia_lista.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cambia_lista.setToolTip(
            "Quali muscoli questo tipo di analisi mostra per primi: vale su questo PC, per ogni "
            "analisi del tipo"
        )
        self.cambia_lista.clicked.connect(self._cambia_lista)
        del_tipo.addWidget(self.cambia_lista)
        dentro.addLayout(del_tipo)
        self.griglia = QGridLayout()
        self.griglia.setHorizontalSpacing(8)
        self.griglia.setVerticalSpacing(3)
        self.griglia.setColumnStretch(1, 1)
        dentro.addLayout(self.griglia)
        self.pulsanti = QHBoxLayout()
        self.altri = QPushButton("Altri muscoli…")
        self.altri.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.altri.setToolTip("Tutti i muscoli del modello, per zona del corpo")
        self.altri.clicked.connect(self._scegli_altri)
        self.pulsanti.addWidget(self.altri)
        self.pulsanti.addStretch(1)
        dentro.addLayout(self.pulsanti)
        self.nota = _tenue()
        dentro.addWidget(self.nota)

    def aggiorna(self) -> None:
        analisi = self.analisi
        self._riempiendo = True
        scelti = muscoli_scelti(analisi)
        righe = [(chiave, scelti.get(chiave)) for chiave in righe_dei_muscoli(analisi)]
        if righe != self._righe:
            self._riempi(righe)
        self.pulsanti_lato[lato_dei_muscoli(analisi)].setChecked(True)
        pieno = len(scelti) >= QUANTI_NEI_GRAFICI
        self.del_tipo.setText(f"<b>{escape(nome_del_tipo(analisi.tipo_analisi))}</b> · i muscoli del tipo")
        for chiave, casella in self._caselle.items():
            presente = nel_risultato(analisi.scheletro, chiave)
            casella.setChecked(chiave in scelti)
            casella.setEnabled((chiave in scelti or not pieno) and presente)
            casella.setToolTip("" if presente else NON_NEL_CALCOLO)
            massimo = massimo_di(analisi, chiave)
            self._massimi[chiave] = massimo
            valore = self._valori[chiave]
            valore.setText("—" if massimo is None else f"{massimo.valore:+.1f}%")
            valore.setEnabled(massimo is not None)
        nota = (
            "Il numero è l'allungamento massimo rispetto alla lunghezza in piedi: "
            "un clic porta a quel momento."
        )
        if pieno:
            nota += f" Nei grafici stanno {QUANTI_NEI_GRAFICI} muscoli: per vederne un altro, togline uno."
        self.nota.setText(nota)
        self._riempiendo = False

    def _riempi(self, righe: list[tuple[str, int | None]]) -> None:
        while self.griglia.count():
            widget = self.griglia.takeAt(0).widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self._righe, self._caselle, self._valori = righe, {}, {}
        for riga, (chiave, posto) in enumerate(righe):
            if posto is None:
                segno = QWidget()
                segno.setFixedSize(20, 14)
            else:
                segno = Tratto(f"{TIPO_MUSCOLO}{posto}")
            casella = QCheckBox(MUSCOLI[chiave].nome)
            casella.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            if len(MUSCOLI[chiave].fasci) > 1 or MUSCOLI[chiave].fasci[0].endswith("*"):
                casella.setToolTip("Nel modello è diviso in fasci: qui è la media")
            casella.toggled.connect(lambda scelto, quale=chiave: self._muscolo_scelto(quale, scelto))
            valore = QPushButton("—")
            valore.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            valore.setProperty("riga", "lista")
            valore.setCursor(Qt.CursorShape.PointingHandCursor)
            valore.setToolTip("Va al fotogramma in cui il muscolo è più lungo")
            valore.clicked.connect(lambda _=False, quale=chiave: self._vai_al_massimo(quale))
            zona = _tenue(ZONE.get(chiave, ""))
            zona.setWordWrap(False)
            self.griglia.addWidget(segno, riga, 0)
            self.griglia.addWidget(casella, riga, 1)
            self.griglia.addWidget(zona, riga, 2)
            self.griglia.addWidget(valore, riga, 3, Qt.AlignmentFlag.AlignRight)
            self._caselle[chiave], self._valori[chiave] = casella, valore

    def _cambiata(self) -> None:
        if self.al_cambiata is not None:
            self.al_cambiata()
        else:
            self.aggiorna()

    def _muscolo_scelto(self, chiave: str, scelto: bool) -> None:
        if self._riempiendo:
            return
        scegli_muscolo(self.analisi, chiave, scelto)
        self._cambiata()

    def _lato_scelto(self, lato: str) -> None:
        if self._riempiendo or lato == lato_dei_muscoli(self.analisi):
            return
        scegli_lato(self.analisi, lato)
        self._cambiata()

    def _vai_al_massimo(self, chiave: str) -> None:
        massimo = self._massimi.get(chiave)
        if massimo is not None and self.al_vai is not None:
            self.al_vai(massimo.fotogramma)

    def menu_dei_muscoli(self) -> QMenu:
        """Tutti i muscoli del modello, per zona del corpo: quelli scelti hanno il segno."""
        scelti = muscoli_scelti(self.analisi)
        pieno = len(scelti) >= QUANTI_NEI_GRAFICI
        menu = QMenu(self)
        for gruppo in GRUPPI:
            zona = menu.addMenu(gruppo.nome)
            zona.setToolTipsVisible(True)
            for muscolo in gruppo.muscoli:
                presente = nel_risultato(self.analisi.scheletro, muscolo.chiave)
                azione = zona.addAction(muscolo.nome)
                azione.setCheckable(True)
                azione.setChecked(muscolo.chiave in scelti)
                azione.setEnabled((muscolo.chiave in scelti or not pieno) and presente)
                azione.setToolTip(gruppo.nota if presente else NON_NEL_CALCOLO)
                azione.triggered.connect(
                    lambda scelto, quale=muscolo.chiave: self._muscolo_scelto(quale, scelto)
                )
        return menu

    def _scegli_altri(self) -> None:
        self.menu_dei_muscoli().exec(self.altri.mapToGlobal(self.altri.rect().bottomLeft()))

    def _cambia_lista(self) -> None:
        tipo = self.analisi.tipo_analisi
        dialogo = DialogoListaDelTipo(tipo, self)
        if dialogo.exec() != QDialog.DialogCode.Accepted:
            return
        lista = dialogo.lista()
        cambia_lista_del_tipo(tipo, None if lista == lista_di_partenza(tipo) else lista)
        self._righe = None  # l'elenco si rifà
        self._cambiata()


class DialogoListaDelTipo(QDialog):
    """«Cambia la lista del tipo…»: i muscoli che un tipo di analisi guarda per primi, per zona del corpo.
    Stanno sempre nell'elenco della scheda Muscoli, e i primi sei vanno nei grafici di ogni analisi nuova del
    tipo. L'ordine è quello in cui si scelgono: quelli che c'erano restano al loro posto, i nuovi vanno in
    fondo. Vale sul PC del coach, per tutte le analisi del tipo."""

    def __init__(self, tipo: str, genitore: QWidget | None = None):
        super().__init__(genitore)
        self.tipo = tipo
        self._ordine: list[str] = list(lista_del_tipo(tipo))
        self.setWindowTitle(f"Muscoli del tipo · {nome_del_tipo(tipo)}")
        misura(self, 640, 640)
        colonna = QVBoxLayout(self)
        spiegazione = _tenue(
            "I muscoli che questo tipo di analisi guarda per primi: stanno sempre nell'elenco della scheda "
            f"Muscoli, e i primi {QUANTI_NEI_GRAFICI} vanno nei grafici di ogni analisi nuova del tipo. "
            "Vale su questo PC, per tutte le analisi del tipo."
        )
        colonna.addWidget(spiegazione)
        self.ordine = QLabel()
        self.ordine.setWordWrap(True)
        self.ordine.setTextFormat(Qt.TextFormat.RichText)
        colonna.addWidget(self.ordine)
        dentro = QWidget()
        griglia = QGridLayout(dentro)
        griglia.setHorizontalSpacing(18)
        self.caselle: dict[str, QCheckBox] = {}
        riga = 0
        for gruppo in GRUPPI:
            titolo = QLabel(gruppo.nome)
            titolo.setStyleSheet("font-weight: 600")
            griglia.addWidget(titolo, riga, 0, 1, 2)
            riga += 1
            if gruppo.nota:
                griglia.addWidget(_tenue(gruppo.nota.capitalize()), riga, 0, 1, 2)
                riga += 1
            for posto, muscolo in enumerate(gruppo.muscoli):
                casella = QCheckBox(muscolo.nome)
                casella.setChecked(muscolo.chiave in self._ordine)
                casella.toggled.connect(lambda scelto, quale=muscolo.chiave: self._scelto(quale, scelto))
                griglia.addWidget(casella, riga + posto // 2, posto % 2)
                self.caselle[muscolo.chiave] = casella
            riga += (len(gruppo.muscoli) + 1) // 2
        scorre = QScrollArea()
        scorre.setWidgetResizable(True)
        scorre.setWidget(dentro)
        colonna.addWidget(scorre, 1)
        pulsanti = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        pulsanti.button(QDialogButtonBox.StandardButton.Ok).setText("Va bene")
        pulsanti.button(QDialogButtonBox.StandardButton.Cancel).setText("Annulla")
        self.di_partenza = pulsanti.addButton("Come all'inizio", QDialogButtonBox.ButtonRole.ResetRole)
        self.di_partenza.setToolTip("Torna alla lista che il programma propone per questo tipo")
        self.di_partenza.clicked.connect(self._di_partenza)
        pulsanti.accepted.connect(self.accept)
        pulsanti.rejected.connect(self.reject)
        colonna.addWidget(pulsanti)
        self._mostra_ordine()

    def lista(self) -> tuple[str, ...]:
        return tuple(self._ordine)

    def _scelto(self, chiave: str, scelto: bool) -> None:
        if scelto and chiave not in self._ordine:
            self._ordine.append(chiave)
        elif not scelto and chiave in self._ordine:
            self._ordine.remove(chiave)
        self._mostra_ordine()

    def _di_partenza(self) -> None:
        partenza = lista_di_partenza(self.tipo)
        self._ordine = []
        for chiave, casella in self.caselle.items():
            casella.blockSignals(True)
            casella.setChecked(chiave in partenza)
            casella.blockSignals(False)
        self._ordine = list(partenza)
        self._mostra_ordine()

    def _mostra_ordine(self) -> None:
        if not self._ordine:
            self.ordine.setText(
                "<small>Nessun muscolo: nell'elenco ci saranno solo quelli scelti a mano.</small>"
            )
            return
        nomi = [
            f"<b>{escape(MUSCOLI[chiave].nome)}</b>"
            if posto < QUANTI_NEI_GRAFICI
            else escape(MUSCOLI[chiave].nome)
            for posto, chiave in enumerate(self._ordine)
        ]
        self.ordine.setText(
            f"<small>Nell'ordine (in grassetto quelli nei grafici): {', '.join(nomi)}</small>"
        )


# --------------------------------------------------------------------------- la scheda Muscoli


class SchedaMuscoli(QWidget):
    """Nel passo Analizza: il modello dell'atleta, i muscoli da mostrare nei grafici, gli angoli."""

    def __init__(self, analisi: Analisi, genitore: QWidget | None = None):
        super().__init__(genitore)
        self.analisi = analisi
        self.al_calcola: Callable[[], None] | None = None
        self.al_ferma: Callable[[], None] | None = None
        self.al_scarica: Callable[[], None] | None = None
        """Scarica i file del modello, dopo una conferma."""
        self.al_ingrandisci: Callable[[], None] | None = None
        """Apre la finestra grande «Muscoli e angoli»."""
        self.al_esporta_3d: Callable[[], None] | None = None
        self.al_esporta_video_3d: Callable[[], None] | None = None
        """Scrive la scena 3D in un file per programmi come Blender."""
        self.al_3d: Callable[[], None] | None = None
        """Dopo una scelta della vista 3D (accesa o spenta, che cosa mostra): la finestra la ridisegna."""
        self._riempiendo = False
        self.al_braccia: Callable[[], None] | None = None
        """Sceglie il file delle braccia (MoBL-ARMS) e costruisce il modello completo, dopo una conferma."""
        self.c_e_il_motore = False
        self.mancano_i_file = False
        """Il Python con OpenSim c'è, ma i file del modello non sono ancora stati scaricati."""
        self.con_le_braccia = False
        """Il motore usa il modello completo, con le braccia di MoBL-ARMS e i loro muscoli."""
        self._in_corso = False
        self._errore = ""
        colonna = QVBoxLayout(self)
        colonna.setSpacing(8)
        # Nel pannello la scheda sta in un'area che scorre: con il vincolo non si schiaccia sotto la sua
        # altezza minima (le etichette che vanno a capo la fanno sbagliare) e l'area scorre.
        colonna.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)

        # ---- il modello
        riquadro, dentro, testa = _riquadro("Modello dell'atleta")
        self.segno_stato = QLabel()
        testa.addWidget(self.segno_stato)
        dentro.addWidget(
            _tenue(
                "Scheletro e muscoli adattati all'atleta e mossi dai punti del video. "
                "Solo nel piano della corsa."
            )
        )
        self.serve = QLabel()
        self.serve.setWordWrap(True)
        self.serve.setTextFormat(Qt.TextFormat.RichText)
        dentro.addWidget(self.serve)
        self.esito = _tenue()
        dentro.addWidget(self.esito)
        self.barra = QProgressBar()
        self.barra.setRange(0, 1000)
        self.barra.setTextVisible(False)
        self.barra.setFixedHeight(8)
        dentro.addWidget(self.barra)
        self.cosa = _tenue()
        dentro.addWidget(self.cosa)
        self.errore = QLabel()
        self.errore.setWordWrap(True)
        self.errore.setStyleSheet(f"color: {ARANCIONE_CHIARO}")
        dentro.addWidget(self.errore)
        self.braccia = QLabel()
        self.braccia.setWordWrap(True)
        self.braccia.setTextFormat(Qt.TextFormat.RichText)
        dentro.addWidget(self.braccia)
        pulsanti = QHBoxLayout()
        self.calcola = _pulsante("Calcola", lambda: self.al_calcola and self.al_calcola())
        self.calcola.setProperty("tipo", "primario")
        self.ferma = _pulsante(
            "Ferma",
            lambda: self.al_ferma and self.al_ferma(),
            "Ferma il calcolo: non resta niente a metà, e si può rilanciare",
        )
        self.scarica = _pulsante(
            "Scarica i file del modello…",
            lambda: self.al_scarica and self.al_scarica(),
            "Dice che cosa si scarica, da dove e quanto pesa; scarica solo con un sì",
        )
        self.scegli_braccia = _pulsante(
            "Scegli il file delle braccia…",
            lambda: self.al_braccia and self.al_braccia(),
            "Il file di MoBL-ARMS scaricato da SimTK: con lui il modello ha anche i muscoli delle braccia",
        )
        for pulsante in (self.calcola, self.ferma, self.scarica, self.scegli_braccia):
            pulsanti.addWidget(pulsante)
        pulsanti.addStretch(1)
        dentro.addLayout(pulsanti)
        colonna.addWidget(riquadro)

        # ---- la vista 3D
        riquadro, dentro, testa = _riquadro("Vista 3D")
        self.sopra = QCheckBox("sopra il video")
        self.sopra.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.sopra.setToolTip(
            "Le ossa e i muscoli scelti disegnati sopra l'atleta, nel fotogramma: per vedere se il modello "
            "combacia, prima di fidarsi dei numeri"
        )
        self.sopra.toggled.connect(lambda scelto: self._scelta_3d("sopra", scelto))
        testa.addWidget(self.sopra)
        self.accanto = QCheckBox("accanto al video")
        self.accanto.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.accanto.setToolTip(
            "Lo scheletro con i muscoli in una vista accanto al video, che segue il fotogramma"
        )
        self.accanto.toggled.connect(lambda scelto: self._scelta_3d("accanto", scelto))
        testa.addWidget(self.accanto)
        self.scelte_3d = QWidget()
        nelle_scelte = QVBoxLayout(self.scelte_3d)
        nelle_scelte.setContentsMargins(0, 0, 0, 0)
        nelle_scelte.setSpacing(7)
        self.pulsanti_3d: dict[tuple[str, bool], QPushButton] = {}
        for nome, opzione, voci in (
            ("Muscoli", "tutti", ((False, "quelli scelti"), (True, "tutti"))),
            ("Colore", "allungamento", ((False, "del muscolo"), (True, "di quanto è allungato"))),
        ):
            riga = QHBoxLayout()
            etichetta = QLabel(nome)
            etichetta.setFixedWidth(64)
            riga.addWidget(etichetta)
            gruppo = QButtonGroup(self)
            for valore, testo in voci:
                pulsante = QPushButton(testo)
                pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                pulsante.setCheckable(True)
                pulsante.clicked.connect(lambda _=False, o=opzione, v=valore: self._scelta_3d(o, v))
                gruppo.addButton(pulsante)
                riga.addWidget(pulsante)
                self.pulsanti_3d[opzione, valore] = pulsante
            riga.addStretch(1)
            nelle_scelte.addLayout(riga)
        riga = QHBoxLayout()
        self.caselle_3d: dict[str, QCheckBox] = {}
        voci = (
            ("ossa", "ossa"),
            ("terreno", "terreno"),
            ("piano", "piano della corsa"),
            ("oggetti", "oggetti"),
        )
        for opzione, testo in voci:
            casella = QCheckBox(testo)
            casella.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            casella.toggled.connect(lambda scelto, o=opzione: self._scelta_3d(o, scelto))
            riga.addWidget(casella)
            self.caselle_3d[opzione] = casella
        riga.addStretch(1)
        nelle_scelte.addLayout(riga)
        dentro.addWidget(self.scelte_3d)
        self.nota_3d = _tenue()
        dentro.addWidget(self.nota_3d)
        self.esporta_3d = _pulsante(
            "Esporta per Blender…",
            lambda: self.al_esporta_3d and self.al_esporta_3d(),
            "Un file glTF (.glb) con le ossa che si muovono e i muscoli scelti: lo aprono Blender e gli "
            "altri programmi 3D, con il movimento",
        )
        self.esporta_video_3d = _pulsante(
            "Esporta il video…",
            lambda: self.al_esporta_video_3d and self.al_esporta_video_3d(),
            "La vista 3D come si vede, con la stessa inquadratura e lo stesso tratto del montaggio, in un "
            "video MP4; dal dialogo si può anche mettere accanto al video",
        )
        esporta = QHBoxLayout()
        esporta.setSpacing(6)
        esporta.addWidget(self.esporta_3d)
        esporta.addWidget(self.esporta_video_3d)
        esporta.addStretch(1)
        dentro.addLayout(esporta)
        self.riquadro_3d = riquadro
        colonna.addWidget(riquadro)

        # ---- i muscoli
        self.scelta = SceltaMuscoli(analisi)
        self.ingrandisci = _pulsante(
            "Ingrandisci…",
            lambda: self.al_ingrandisci and self.al_ingrandisci(),
            "Apre la finestra «Muscoli e angoli»: curve grandi su tutto il tratto, velocità di "
            "allungamento, angoli del modello, tabella dei massimi",
        )
        self.scelta.pulsanti.insertWidget(1, self.ingrandisci)
        self.riquadro_muscoli = self.scelta
        colonna.addWidget(self.scelta)

        # ---- gli angoli
        riquadro, dentro, testa = _riquadro("Angoli del modello")
        accanto = QLabel("<small>in questo fotogramma</small>")
        accanto.setProperty("ruolo", "tenue")
        testa.addWidget(accanto)
        griglia = QGridLayout()
        griglia.setHorizontalSpacing(14)
        griglia.setVerticalSpacing(3)
        griglia.setColumnStretch(0, 1)
        self._angoli: dict[tuple[str, str], QLabel] = {}
        for colonna_lato, lato in enumerate(("dx", "sx"), start=1):
            griglia.addWidget(_tenue(lato), 0, colonna_lato, Qt.AlignmentFlag.AlignRight)
        for riga, (nome, _coordinata) in enumerate(ANGOLI_DEL_MODELLO, start=1):
            griglia.addWidget(QLabel(nome), riga, 0)
            for colonna_lato, lato in enumerate(("dx", "sx"), start=1):
                valore = QLabel("—")
                valore.setMinimumWidth(52)
                valore.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                griglia.addWidget(valore, riga, colonna_lato)
                self._angoli[nome, lato] = valore
        dentro.addLayout(griglia)
        dentro.addWidget(
            _tenue(
                "Di quanto l'articolazione è piegata: zero con l'atleta in piedi. Il lato lontano dalla "
                "camera è meno preciso di quello vicino."
            )
        )
        self.riquadro_angoli = riquadro
        colonna.addWidget(riquadro)
        colonna.addStretch(1)

    # ------------------------------------------------------------------- la scelta dei muscoli, da fuori

    @property
    def al_vai(self) -> Callable[[int], None] | None:
        return self.scelta.al_vai

    @al_vai.setter
    def al_vai(self, azione: Callable[[int], None] | None) -> None:
        self.scelta.al_vai = azione

    @property
    def al_cambiata(self) -> Callable[[], None] | None:
        """Dopo una scelta di muscoli o di lato: la finestra ridisegna i grafici."""
        return self.scelta.al_cambiata

    @al_cambiata.setter
    def al_cambiata(self, azione: Callable[[], None] | None) -> None:
        self.scelta.al_cambiata = azione

    @property
    def pulsanti_lato(self) -> dict[str, QPushButton]:
        return self.scelta.pulsanti_lato

    @property
    def altri(self) -> QPushButton:
        return self.scelta.altri

    @property
    def _caselle(self) -> dict[str, QCheckBox]:
        return self.scelta._caselle

    @property
    def _valori(self) -> dict[str, QPushButton]:
        return self.scelta._valori

    def menu_dei_muscoli(self) -> QMenu:
        return self.scelta.menu_dei_muscoli()

    # ------------------------------------------------------------------- dalla finestra

    def imposta_motore(self, c_e: bool, mancano_i_file: bool, con_le_braccia: bool = False) -> None:
        self.c_e_il_motore, self.mancano_i_file = c_e, mancano_i_file
        self.con_le_braccia = c_e and con_le_braccia

    def imposta_in_corso(self, in_corso: bool, quanto: float = 0.0, cosa: str = "") -> None:
        """Il calcolo (o lo scaricamento dei file) sta girando: a che punto è e che cosa fa."""
        self._in_corso = in_corso
        if in_corso:
            self._errore = ""
            self.barra.setValue(round(1000 * min(max(quanto, 0.0), 1.0)))
            self.cosa.setText(cosa)
        self.aggiorna()

    def imposta_errore(self, testo: str) -> None:
        self._errore = testo
        self.aggiorna()

    # ------------------------------------------------------------------- aggiornamento

    def aggiorna(self) -> None:
        """Dopo ogni modifica e quando ci si ferma su un fotogramma: stato, muscoli, angoli."""
        analisi = self.analisi
        come = stato(analisi)
        risposta = analisi.scheletro

        testo, colore = ("sto calcolando…", ARANCIONE_CHIARO) if self._in_corso else SEGNI_DI_STATO[come]
        self.segno_stato.setText(f'<span style="color:{colore}">{escape(testo)}</span>')
        segni = {True: ("✓", VERDE_FATTO), False: ("✗", ARANCIONE_CHIARO), None: ("·", TESTO_TENUE)}
        self.serve.setText(
            "<br>".join(
                f'<span style="color:{segni[c_e][1]}">{segni[c_e][0]}</span>&nbsp;{escape(riga)}'
                for c_e, riga in cosa_serve(analisi)
            )
        )
        esito = []
        if risposta is not None:
            esito.append(descrivi_risultato(risposta))
            esito += [nota.capitalize() for nota in risposta.note]
            if come is Stato.DA_RIFARE:
                esito.append(
                    "I punti, la calibrazione o la massa sono cambiati dopo il calcolo: è da rifare."
                )
            elif come is Stato.ALTRA_CAMERA:
                esito.append("È stato calcolato su un'altra camera: rifarlo qui prende il posto di quello.")
        if not self.c_e_il_motore:
            esito.append(
                "Mancano i file del modello: si scaricano una volta sola."
                if self.mancano_i_file
                else "Su questo PC il motore non è installato: il risultato si legge, ma non si può rifare."
            )
        self.esito.setText("<br>".join(escape(riga) for riga in esito))
        self.esito.setVisible(bool(esito))
        self.barra.setVisible(self._in_corso)
        self.cosa.setVisible(self._in_corso and bool(self.cosa.text()))
        self.errore.setText(escape(self._errore.capitalize()))
        self.errore.setVisible(bool(self._errore) and not self._in_corso)
        self.calcola.setText("Calcola" if risposta is None else "Rifai")
        in_evidenza = "" if come is Stato.CALCOLATO else "primario"  # già fatto: rifarlo non è il passo dopo
        if self.calcola.property("tipo") != in_evidenza:
            self.calcola.setProperty("tipo", in_evidenza)
            ridisegna(self.calcola)
        self.calcola.setVisible(self.c_e_il_motore and not self._in_corso)
        self.calcola.setEnabled(preparazione(analisi).richiesta is not None)
        self.calcola.setToolTip(
            "Lancia il calcolo in sottofondo: dura da qualche secondo a qualche minuto, intanto si lavora"
            if self.calcola.isEnabled()
            else "Prima serve quello che manca, qui sopra"
        )
        self.ferma.setVisible(self._in_corso)
        self.scarica.setVisible(self.mancano_i_file and not self.c_e_il_motore and not self._in_corso)
        self._aggiorna_braccia(risposta)

        self._aggiorna_3d(risposta is not None)
        self.scelta.aggiorna()
        self.ingrandisci.setEnabled(risposta is not None and come is not Stato.ALTRA_CAMERA)
        angoli = angoli_nel_frame(analisi)
        for chiave, etichetta in self._angoli.items():
            etichetta.setText(f"{angoli[chiave]:+.0f}°" if chiave in angoli else "—")
        self.riquadro_angoli.setVisible(risposta is not None)

    def _aggiorna_braccia(self, risposta) -> None:
        """La riga delle braccia: con i muscoli o senza, e se il calcolo è di prima."""
        if not self.c_e_il_motore:
            self.braccia.hide()
            self.scegli_braccia.hide()
            return
        if self.con_le_braccia:
            testo = f'<span style="color:{VERDE_FATTO}">✓</span>&nbsp;braccia con i muscoli (MoBL-ARMS)'
            if risposta is not None and not con_le_braccia(risposta):
                testo += " · il calcolo è di prima: «Rifai» aggiunge i muscoli delle braccia"
        else:
            testo = (
                f'<span style="color:{TESTO_TENUE}">·</span>&nbsp;braccia senza muscoli: manca il file di '
                "MoBL-ARMS, che si scarica da SimTK con un account"
            )
        self.braccia.setText(testo)
        self.braccia.show()
        self.scegli_braccia.setVisible(not self.con_le_braccia and not self._in_corso)

    # ------------------------------------------------------------------- la vista 3D

    def _aggiorna_3d(self, c_e_il_modello: bool) -> None:
        opzioni, c_e_la_scena = opzioni_3d(), scena_del_modello(self.analisi) is not None
        self._riempiendo = True
        self.riquadro_3d.setVisible(c_e_il_modello)
        self.sopra.setChecked(opzioni.sopra and c_e_la_scena)
        self.sopra.setEnabled(c_e_la_scena)
        self.accanto.setChecked(opzioni.accanto and c_e_la_scena)
        self.accanto.setEnabled(c_e_la_scena)
        self.esporta_3d.setEnabled(c_e_la_scena)
        self.esporta_video_3d.setEnabled(c_e_la_scena)
        self.scelte_3d.setVisible(opzioni.accanto and c_e_la_scena)
        for (opzione, valore), pulsante in self.pulsanti_3d.items():
            pulsante.setChecked(getattr(opzioni, opzione) == valore)
        for opzione, casella in self.caselle_3d.items():
            casella.setChecked(getattr(opzioni, opzione))
        self._riempiendo = False
        if not c_e_la_scena:
            nota = (
                "Questo modello non ha quello che serve per il 3D (è di prima, o è di un'altra camera): "
                "«Rifai» lo calcola di nuovo."
            )
        else:
            nota = (
                "Da una camera di fianco è misurato solo il piano della corsa. Ruotando, quello che si vede "
                "fuori da quel piano è il modello."
            )
            if opzioni.sopra:
                nota = (
                    "Sopra il video le ossa bianche e i muscoli scelti dovrebbero stare sull'atleta, in ogni "
                    "fotogramma. Se non combaciano, guarda i punti del corpo e la calibrazione. " + nota
                )
        self.nota_3d.setText(nota)

    def _scelta_3d(self, opzione: str, valore: bool) -> None:
        if self._riempiendo:
            return
        imposta_opzione_3d(opzione, valore)
        if self.al_3d is not None:
            self.al_3d()
        else:
            self.aggiorna()


# --------------------------------------------------------------------------- la finestra grande


class GraficoDelModello(PannelloSegnali):
    """Le curve del modello, grandi, su tutto il tratto calcolato: lunghezza dei muscoli, velocità di
    allungamento, angoli. Disegna come i grafici sotto il video, con la riga bianca sul fotogramma del
    video; un clic porta il video a quell'istante."""

    def __init__(self, analisi: Analisi, al_vai: Callable[[int], None]):
        super().__init__(analisi, lambda: None, al_vai)
        self.setMinimumHeight(260)
        self.setToolTip("Clic: porta il video a quell'istante · rotella: fotogrammi avanti e indietro")

    def _gruppi(self) -> list[tuple[str, str, list[int]]]:
        return []  # qui non ci sono le corsie dei sensori

    def _corsie_dei_vettori(self) -> list[CorsiaVettori]:
        return corsie_del_modello(self.analisi)

    def _testo_vuoto(self) -> str:
        return "Qui non c'è un modello da mostrare: si calcola nella scheda Muscoli"

    def _stato_dell_asse(self) -> str:
        return "tutto il tratto calcolato"

    def _intervallo(self) -> tuple[float, float]:
        tratto = tratto_del_modello(self.analisi)
        if tratto is None or tratto[1] <= tratto[0]:
            return super()._intervallo()
        margine = 0.02 * (tratto[1] - tratto[0])
        return tratto[0] - margine, tratto[1] + margine

    def mousePressEvent(self, evento: QMouseEvent) -> None:
        if evento.button() == Qt.MouseButton.LeftButton and evento.position().x() >= MARGINE_SINISTRO:
            self.al_vai(self.analisi.indice_del_tempo(self._secondi(evento.position().x())))

    def mouseMoveEvent(self, evento: QMouseEvent) -> None:
        return

    def mouseReleaseEvent(self, evento: QMouseEvent) -> None:
        return

    def mouseDoubleClickEvent(self, evento: QMouseEvent) -> None:
        return

    def wheelEvent(self, evento: QWheelEvent) -> None:
        passi, self._rotella = passi_della_rotella(evento, self._rotella)
        if passi and self.al_passo is not None:
            self.al_passo(passi)

    def contextMenuEvent(self, evento: QContextMenuEvent) -> None:
        return  # si vede sempre tutto il tratto: niente finestra di tempo né scala da scegliere


class DialogoMuscoli(QDialog):
    """«Muscoli e angoli»: l'ingrandimento della scheda Muscoli. Resta aperta mentre si scorre il video;
    chiusa, il calcolo e le scelte restano nella sessione."""

    COLONNE = ("muscolo", "allungamento massimo", "quando", "velocità massima")

    def __init__(
        self,
        analisi: Analisi,
        al_vai: Callable[[int], None],
        al_cambiata: Callable[[], None],
        genitore: QWidget | None = None,
    ):
        super().__init__(genitore)
        self.analisi, self.al_vai, self.al_cambiata = analisi, al_vai, al_cambiata
        self._riempiendo = False
        self.setWindowTitle("Muscoli e angoli — modello dell'atleta")
        self.stato = QLabel()
        self.stato.setWordWrap(True)
        self.stato.setTextFormat(Qt.TextFormat.RichText)

        # ---- a sinistra: le scelte, le stesse della scheda
        self.scelta = SceltaMuscoli(analisi)
        self.scelta.al_vai = al_vai
        self.scelta.al_cambiata = al_cambiata
        riquadro, dentro, _testa = _riquadro("Angoli nei grafici")
        self.caselle_angoli: dict[str, QCheckBox] = {}
        for posto, (nome, _coordinata) in enumerate(ANGOLI_DEL_MODELLO):
            riga = QHBoxLayout()
            riga.addWidget(Tratto(f"{TIPO_ANGOLO}{posto}"))
            casella = QCheckBox(nome)
            casella.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            casella.toggled.connect(lambda scelto, quale=nome: self._angolo_scelto(quale, scelto))
            riga.addWidget(casella, 1)
            dentro.addLayout(riga)
            self.caselle_angoli[nome] = casella
        dentro.addWidget(_tenue("Di quanto l'articolazione è piegata: zero con l'atleta in piedi."))
        sinistra = QWidget()
        sinistra.setFixedWidth(360)
        colonna_sinistra = QVBoxLayout(sinistra)
        colonna_sinistra.setContentsMargins(0, 0, 0, 0)
        colonna_sinistra.addWidget(self.scelta)
        colonna_sinistra.addWidget(riquadro)
        colonna_sinistra.addStretch(1)

        # ---- a destra: le curve grandi e la tabella
        self.grafico = GraficoDelModello(analisi, al_vai)
        self.tabella = QTableWidget(0, len(self.COLONNE))
        self.tabella.setHorizontalHeaderLabels(self.COLONNE)
        self.tabella.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabella.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabella.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tabella.verticalHeader().setVisible(False)
        self.tabella.cellDoubleClicked.connect(lambda riga, _colonna: self._vai(riga))
        destra = QSplitter(Qt.Orientation.Vertical)
        destra.addWidget(self.grafico)
        destra.addWidget(self.tabella)
        destra.setStretchFactor(0, 3)
        destra.setStretchFactor(1, 1)
        destra.setChildrenCollapsible(False)
        self.tabella.setMinimumHeight(150)  # l'intestazione e almeno tre muscoli, senza scorrere

        corpo = QHBoxLayout()
        corpo.addWidget(sinistra)
        corpo.addWidget(destra, 1)
        self.nota = _tenue()
        esporta = QPushButton("Esporta CSV…")
        esporta.setToolTip(
            "Le curve che si vedono, fotogramma per fotogramma, da aprire in Excel o LibreOffice"
        )
        esporta.clicked.connect(self._esporta)
        self.esporta = esporta
        chiudi = QPushButton("Chiudi")
        chiudi.clicked.connect(self.reject)
        in_fondo = QHBoxLayout()
        in_fondo.addWidget(self.nota, 1)
        in_fondo.addWidget(esporta)
        in_fondo.addWidget(chiudi)
        colonna = QVBoxLayout(self)
        colonna.addWidget(self.stato)
        colonna.addLayout(corpo, 1)
        colonna.addLayout(in_fondo)
        misura(self, 1280, 820)
        self.aggiorna()

    def aggiorna(self, leggero: bool = False) -> None:
        """Dopo ogni modifica: stato, scelte, curve e tabella. `leggero` (scorrendo il video): solo la
        riga bianca sul fotogramma."""
        self.grafico.update()
        if leggero:
            return
        analisi = self.analisi
        come, risposta = stato(analisi), analisi.scheletro
        testo, colore = SEGNI_DI_STATO[come]
        if come is Stato.CALCOLATO:  # «✓ Calcolato oggi alle 14:20 · …»: dirlo due volte non serve
            parti = [f'<span style="color:{colore}">✓</span> {escape(descrivi_risultato(risposta))}']
        else:
            parti = [f'<span style="color:{colore}">{escape(testo)}</span>']
            if risposta is not None:
                parti.append(escape(descrivi_risultato(risposta)))
        parti.append("solo nel piano della corsa")
        if come is not Stato.CALCOLATO:
            parti.append("il calcolo si lancia dalla scheda Muscoli")
        self.stato.setText(" · ".join(parti))
        self.scelta.aggiorna()
        self._riempiendo = True
        for nome, casella in self.caselle_angoli.items():
            casella.setChecked(nome in angoli_scelti(analisi))
        self._riempiendo = False
        self._riempi_tabella()
        self.esporta.setEnabled(self.tabella.rowCount() > 0)
        self.nota.setText(
            "Un clic su una curva porta il video a quell'istante; doppio clic su una riga, al massimo di "
            "quel muscolo. La velocità è quanto in fretta il muscolo si allunga, in percento della "
            "lunghezza in piedi al secondo."
        )

    def _riempi_tabella(self) -> None:
        righe = tabella_dei_massimi(self.analisi)
        self.tabella.setRowCount(len(righe))
        for posto, riga in enumerate(righe):
            celle = (
                f"{MUSCOLI[riga.chiave].nome} {riga.lato}",
                f"{riga.massimo.valore:+.1f}%",
                "—" if riga.quando is None else riga.quando,
                "—" if riga.velocita is None else f"{riga.velocita:+.0f} % al secondo",
            )
            for colonna, testo in enumerate(celle):
                voce = QTableWidgetItem(testo)
                voce.setData(Qt.ItemDataRole.UserRole, riga.massimo.fotogramma)
                if colonna == 2 and riga.quando is None:
                    voce.setToolTip(f"Per dirlo servono due contatti del piede {riga.lato}")
                self.tabella.setItem(posto, colonna, voce)
        self.tabella.resizeColumnsToContents()

    def _vai(self, riga: int) -> None:
        self.al_vai(self.tabella.item(riga, 0).data(Qt.ItemDataRole.UserRole))

    def _angolo_scelto(self, nome: str, scelto: bool) -> None:
        if self._riempiendo:
            return
        scegli_angolo(self.analisi, nome, scelto)
        self.al_cambiata()

    def esporta_in(self, percorso: Path) -> int:
        righe = esporta_modello_csv(self.analisi, percorso)
        self.nota.setText(f"{righe} fotogrammi salvati in {percorso}")
        return righe

    def _esporta(self) -> None:
        percorso, _ = QFileDialog.getSaveFileName(
            self, "Muscoli e angoli", percorso_proposto(self.analisi, "muscoli.csv"), "CSV (*.csv)"
        )
        if percorso:
            scrivi_o_avvisa(self, "Muscoli e angoli", lambda: self.esporta_in(Path(percorso)))
