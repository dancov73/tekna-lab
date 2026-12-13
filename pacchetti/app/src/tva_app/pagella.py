"""La pagella della rete nella finestra (tavola AP1, con le croci sul video della AP2, scelta del 3/12/2026).

- `DialogoPagella`: la finestra. In alto i fotogrammi di prova e le reti da confrontare; al centro la tabella,
  un punto per riga e una rete per colonna, con l'errore medio e una barretta lunga quanto l'errore; a destra
  i fotogrammi in cui la rete scelta sbaglia di più quel punto; in basso «Usa questa rete».
- `LavoroPagella`: fa girare le reti sui fotogrammi di prova, in un thread.

Le reti più grandi non sono sul PC: si scaricano dopo la conferma del coach, come la prima. I conti sono in
`tva_core.pagella`; i fotogrammi di prova e i punti delle reti stanno nella sessione (`Analisi.pagella`).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QModelIndex, QObject, QRect, QSettings, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from tva_app.colori import COLORE_AUTOMATICO
from tva_app.controllo import DELLO_SCHELETRO, Analisi
from tva_app.corpo import (
    ScaricaModelli,
    descrivi_modelli,
    durata_a_parole,
    in_parole,
    nome_da_mostrare,
    rete_in_uso,
    secondi_a_frame,
    stimatore_per_la_pagella,
    usa_la_rete,
)
from tva_app.decodifica import LavoroSulVideo
from tva_app.schermo import misura
from tva_app.tracciamento import EsitoPagella, reti_nei_fotogrammi
from tva_core import RiferimentoTraccia
from tva_core.pagella import PARTI_DEL_CORPO, QUANTI_IN_PIU, Pagella, parte_del_corpo
from tva_io.modelli import (
    MODELLO_PERSONE,
    RETI_DEI_PUNTI,
    installato,
    modelli_mancanti,
    modello_della_rete,
    rete_del_modello,
)

CHIAVE_SCELTE = "pagella/reti"
"""Le reti spuntate nella finestra, per la prossima volta."""
CHIAVE_CROCI = "pagella/croci"
"""Se sul video, nei fotogrammi di prova, accanto ai punti del coach c'è la croce della rete."""
CHIAVE_MOSTRA_RETE = "pagella/mostra_rete"
"""Se nei fotogrammi di prova si vedono i punti della rete mentre il coach segna (di solito no)."""
RUOLO_VALORE = Qt.ItemDataRole.UserRole + 1
"""In una casella della tabella: (errore, errore più grande della tabella, la migliore della riga)."""
RUOLO_PUNTO = Qt.ItemDataRole.UserRole + 2
TUTTE_LE_RETI = tuple(rete_del_modello(m) for m in RETI_DEI_PUNTI)


def croci_accese() -> bool:
    return QSettings().value(CHIAVE_CROCI, True, type=bool)


def rete_visibile_in_prova() -> bool:
    return QSettings().value(CHIAVE_MOSTRA_RETE, False, type=bool)


# --------------------------------------------------------------------------- il lavoro


class LavoroPagella(QObject):
    """Le reti scelte sui fotogrammi di prova della camera corrente, in sottofondo. Alla fine quello che
    hanno trovato entra nella sessione: anche se fermato, i fotogrammi già fatti valgono."""

    passo = Signal(int, int)
    """Passi fatti e passi in tutto (un passo: una rete in un fotogramma)."""
    finito = Signal(str)
    """Vuoto se è andata bene; altrimenti che cosa non ha funzionato."""

    def __init__(
        self,
        analisi: Analisi,
        reti: list[str],
        crea: Callable[[str, bool], object],
        parent: QObject | None = None,
    ):
        """`crea(rete, con_le_persone)`: la rete pronta; la prima dell'elenco sa trovare anche le persone."""
        super().__init__(parent)
        self.analisi = analisi
        self.id_video = analisi.id_video
        da_fare = {rete: analisi.da_calcolare(rete) for rete in reti}
        self.reti = [rete for rete in reti if da_fare[rete]]
        self.in_tutto = sum(len(da_fare[rete]) for rete in self.reti)
        self.abbandonato = False
        quarti = analisi.quarti_vista()
        prova = set(analisi.fotogrammi_di_prova())
        semi = {i: xy for i, xy in analisi.semi_del_corpo().items() if i in prova}
        di_scorta = analisi.riquadri_di_scorta()
        elenco = [
            (rete, lambda rete=rete, prima=posto == 0: crea(rete, prima), da_fare[rete])
            for posto, rete in enumerate(self.reti)
        ]
        emetti, in_tutto = self.passo.emit, self.in_tutto

        def lavoro(lettore, annulla, _avanzamento):
            return reti_nei_fotogrammi(
                lettore, elenco, quarti=quarti, semi=semi, di_scorta=di_scorta,
                annulla=annulla, avanzamento=lambda fatti: emetti(fatti, in_tutto),
            )  # fmt: skip

        video = analisi.sessione.traccia(RiferimentoTraccia(self.id_video, "video"))
        self._lavoro = LavoroSulVideo(analisi.sessione.sorgenti[self.id_video].percorso, video, lavoro, self)
        self._lavoro.finito.connect(self._finito)

    @property
    def vuoto(self) -> bool:
        return not self.in_tutto

    def avvia(self) -> None:
        self._lavoro.avvia()

    def ferma(self, abbandona: bool = False) -> None:
        self.abbandonato = self.abbandonato or abbandona
        self._lavoro.ferma()

    def attendi(self, secondi: float = 10) -> None:
        self._lavoro.attendi(secondi)

    def _finito(self, esito) -> None:
        if self.abbandonato:
            return
        if isinstance(esito, str):
            self.finito.emit(esito)
            return
        assert isinstance(esito, EsitoPagella)
        if self.id_video in self.analisi.video_della_sessione:
            self.analisi.registra_reti_di_prova(esito.punti, self.id_video)
        self.finito.emit("")


# --------------------------------------------------------------------------- la tabella


class DelegatoErrore(QStyledItemDelegate):
    """Una casella della tabella: l'errore scritto e, sotto, una barretta lunga quanto l'errore (la più
    lunga è l'errore più grande della tabella). La rete migliore della riga è in grassetto."""

    def paint(self, pittore: QPainter, opzione: QStyleOptionViewItem, indice: QModelIndex) -> None:
        valore = indice.data(RUOLO_VALORE)
        if valore is None:
            super().paint(pittore, opzione, indice)
            return
        errore, massimo, migliore = valore
        if migliore:
            opzione.font.setBold(True)
        super().paint(pittore, opzione, indice)
        if errore is None or massimo <= 0:
            return
        rettangolo: QRect = opzione.rect
        lunghezza = max(2, round((rettangolo.width() - 16) * min(errore / massimo, 1.0)))
        colore = QColor(COLORE_AUTOMATICO)
        colore.setAlpha(230 if migliore else 140)
        pittore.save()
        pittore.fillRect(rettangolo.left() + 8, rettangolo.bottom() - 5, lunghezza, 3, colore)
        pittore.restore()


# --------------------------------------------------------------------------- la finestra


class DialogoPagella(QDialog):
    """La pagella della rete. Resta aperta mentre si va da un fotogramma all'altro."""

    def __init__(
        self,
        analisi: Analisi,
        cartella_modelli: Path | None = None,
        crea_stimatore: Callable[[str], object] | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.analisi = analisi
        self.cartella_modelli = cartella_modelli
        self.crea_stimatore = crea_stimatore
        """Per le prove: al posto delle reti vere. Con questo non si scarica niente."""
        self.al_vai: Callable[[int], None] | None = None
        self.al_prova: Callable[[], None] | None = None
        self.al_cambio: Callable[[], None] | None = None
        """Qualcosa che si vede fuori dalla finestra è cambiato: i fotogrammi di prova, le croci sul video,
        la rete in uso."""
        self.scarico_altrove: Callable[[], bool] | None = None
        """Vero mentre la finestra principale scarica i modelli per «Riconosci»: due scaricamenti degli
        stessi file insieme si rovinerebbero a vicenda."""
        self._abbandonata = False
        """La prova a cui era legata non c'è più: quello che arriva in ritardo non deve far partire niente."""
        self.lavoro: LavoroPagella | None = None
        self.scarico: ScaricaModelli | None = None
        self._reti_in_attesa: list[str] = []
        self.rete_scelta = rete_in_uso()
        """La rete della colonna scelta: le sue croci vanno sul video, «Usa questa rete» usa lei."""
        self._scelta_a_mano = False
        """Il coach ha scelto una colonna nella tabella: resta quella."""
        self._punto_scelto: str | None = None
        self._reti_in_tabella: list[str] = []
        self._fatto_per: tuple | None = None
        """La sessione com'era all'ultimo aggiornamento: se non è cambiata, non si rifà la tabella."""
        self.setWindowTitle("Pagella della rete")
        self.setModal(False)
        misura(self, 1000, 640)

        colonna = QVBoxLayout(self)
        colonna.setSpacing(10)
        # I fotogrammi di prova.
        riga = QHBoxLayout()
        etichetta = QLabel("Fotogrammi di prova")
        etichetta.setFixedWidth(140)
        riga.addWidget(etichetta)
        self.testo_prova = QLabel()
        self.testo_prova.setWordWrap(True)
        riga.addWidget(self.testo_prova, 1)
        self.segna = self._pulsante(
            "Segna i fotogrammi di prova",
            self._segna,
            "Ti porta, uno dopo l'altro, nei fotogrammi di prova: lì segni a mano i punti da controllare",
        )
        self.aggiungi = self._pulsante(
            f"Aggiungine {QUANTI_IN_PIU}",
            self._aggiungi,
            "Altri fotogrammi scelti a caso, sparsi su tutta la prova: più fotogrammi, pagella più sicura",
        )
        riga.addWidget(self.segna)
        riga.addWidget(self.aggiungi)
        colonna.addLayout(riga)
        # Le reti.
        riga = QHBoxLayout()
        etichetta = QLabel("Reti")
        etichetta.setFixedWidth(140)
        riga.addWidget(etichetta)
        scelte = QSettings().value(CHIAVE_SCELTE, None)
        scelte = (
            set(TUTTE_LE_RETI) if scelte is None else {scelte} if isinstance(scelte, str) else set(scelte)
        )
        self.caselle: dict[str, QCheckBox] = {}
        for rete in TUTTE_LE_RETI:
            casella = QCheckBox(nome_da_mostrare(rete))
            casella.setChecked(rete in scelte)
            casella.toggled.connect(lambda _: self._reti_cambiate())
            self.caselle[rete] = casella
            riga.addWidget(casella)
        riga.addStretch(1)
        self.calcola = self._pulsante(
            "Calcola", self._calcola, "Fa girare le reti spuntate sui fotogrammi di prova"
        )
        self.calcola.setProperty("tipo", "primario")
        riga.addWidget(self.calcola)
        colonna.addLayout(riga)
        self.stato = QLabel()
        self.stato.setWordWrap(True)
        self.stato.setProperty("ruolo", "tenue")
        colonna.addWidget(self.stato)
        # La tabella e i fotogrammi peggiori.
        corpo = QHBoxLayout()
        corpo.setSpacing(14)
        self.tabella = QTableWidget()
        self.tabella.setItemDelegate(DelegatoErrore(self.tabella))
        self.tabella.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabella.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabella.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.tabella.verticalHeader().hide()
        self.tabella.setShowGrid(False)
        self.tabella.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.tabella.currentCellChanged.connect(lambda *_: self._casella_scelta())
        corpo.addWidget(self.tabella, 1)
        destra = QVBoxLayout()
        destra.setSpacing(8)
        self.riquadro_peggiori = QFrame()
        self.riquadro_peggiori.setProperty("ruolo", "riquadro")
        nel_riquadro = QVBoxLayout(self.riquadro_peggiori)
        nel_riquadro.setContentsMargins(12, 10, 12, 10)
        self.titolo_peggiori = QLabel()
        self.titolo_peggiori.setWordWrap(True)
        self.titolo_peggiori.setStyleSheet("font-weight: 600")
        nel_riquadro.addWidget(self.titolo_peggiori)
        self.peggiori: list[QPushButton] = []
        for _ in range(3):
            pulsante = QPushButton()
            pulsante.setFlat(True)
            pulsante.setStyleSheet("text-align: left; padding: 3px 2px")
            pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            pulsante.clicked.connect(lambda _=False, p=pulsante: self._vai(p.property("frame")))
            self.peggiori.append(pulsante)
            nel_riquadro.addWidget(pulsante)
        self.aiuto_peggiori = QLabel(
            "<small>Clicca un fotogramma: ci vai, con la croce della rete accanto ai tuoi punti.</small>"
        )
        self.aiuto_peggiori.setWordWrap(True)
        self.aiuto_peggiori.setProperty("ruolo", "tenue")
        nel_riquadro.addWidget(self.aiuto_peggiori)
        nel_riquadro.addStretch(1)
        self.riquadro_peggiori.setFixedWidth(290)
        destra.addWidget(self.riquadro_peggiori, 1)
        corpo.addLayout(destra)
        colonna.addLayout(corpo, 1)
        # In fondo.
        riga = QHBoxLayout()
        self.nota = QLabel()
        self.nota.setWordWrap(True)
        self.nota.setProperty("ruolo", "tenue")
        riga.addWidget(self.nota, 1)
        self.croci = QCheckBox("sul video, la rete accanto ai tuoi punti")
        self.croci.setToolTip(
            "Nei fotogrammi di prova: una croce azzurra dove la rete della colonna scelta ha messo il punto, "
            "unita al tuo, con l'errore"
        )
        self.croci.setChecked(croci_accese())
        self.croci.toggled.connect(self._croci_cambiate)
        riga.addWidget(self.croci)
        self.usa = self._pulsante("Usa questa rete", self._usa, "Da adesso «Riconosci» usa questa rete")
        riga.addWidget(self.usa)
        riga.addWidget(self._pulsante("Chiudi", self.close, ""))
        colonna.addLayout(riga)
        self.aggiorna()

    @staticmethod
    def _pulsante(testo: str, azione: Callable[[], None], spiegazione: str) -> QPushButton:
        pulsante = QPushButton(testo)
        pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        pulsante.setToolTip(spiegazione)
        pulsante.clicked.connect(lambda: azione())
        return pulsante

    # ------------------------------------------------------------------- che cosa c'è

    def _reti_spuntate(self) -> list[str]:
        return [rete for rete, casella in self.caselle.items() if casella.isChecked()]

    def _reti_cambiate(self) -> None:
        QSettings().setValue(CHIAVE_SCELTE, self._reti_spuntate() or "")
        self._aggiorna_stato()

    def _da_scaricare(self, reti: list[str]) -> list:
        if self.crea_stimatore is not None:
            return []
        modelli = [modello_della_rete(rete) for rete in reti]
        return modelli_mancanti(self.cartella_modelli, (*[m for m in modelli if m], MODELLO_PERSONE))

    def aggiorna(self, forza: bool = False) -> None:
        """Dopo ogni modifica della sessione: i fotogrammi di prova, la tabella, lo stato. Se la sessione
        non è cambiata (si è solo passati a un altro fotogramma) non c'è niente da rifare."""
        analisi = self.analisi
        segno = (analisi.revisione, analisi.id_video, rete_in_uso())
        if segno == self._fatto_per and not forza:
            return
        self._fatto_per = segno
        prova = analisi.fotogrammi_di_prova()
        tuoi = analisi.punti_tuoi_di_prova()
        punti = sum(len(p) for p in tuoi.values())
        if not prova:
            self.testo_prova.setText(
                "nessuno ancora: «Segna i fotogrammi di prova» ne sceglie 20 a caso, sparsi su tutta la prova"
            )
        else:
            self.testo_prova.setText(
                f"<b>{len(prova)}</b> scelti a caso · <b>{len(tuoi)}</b> segnati da te ({punti} punti). Le "
                "correzioni fatte fuori da questi fotogrammi non contano: cadono dove la rete ha sbagliato."
            )
        self.aggiungi.setEnabled(bool(prova))
        for rete, casella in self.caselle.items():
            modello = modello_della_rete(rete)
            sul_pc = self.crea_stimatore is not None or (
                modello is not None and installato(modello, self.cartella_modelli)
            )
            dove = (
                "in uso"
                if rete == rete_in_uso()
                else "sul PC"
                if sul_pc
                else f"da scaricare, {modello.byte / 1e6:.0f} MB"
            )
            casella.setText(f"{nome_da_mostrare(rete)} ({dove})")
        self._riempi_tabella()
        self._aggiorna_stato()

    def _aggiorna_stato(self) -> None:
        analisi = self.analisi
        in_corso = self.lavoro is not None or self.scarico is not None
        self.calcola.setText("Ferma" if in_corso else "Calcola")
        for casella in self.caselle.values():
            casella.setEnabled(not in_corso)
        if in_corso:
            self.calcola.setEnabled(True)
            return
        prova = analisi.fotogrammi_di_prova()
        spuntate = self._reti_spuntate()
        mancano = sorted({i for rete in spuntate for i in analisi.da_calcolare(rete)})
        self.calcola.setEnabled(bool(mancano))
        pagella = analisi.pagella()
        if not prova:
            testo = ""
        elif not spuntate:
            testo = "Spunta almeno una rete."
        elif not analisi.punti_tuoi_di_prova():
            testo = "Segna a mano i punti nei fotogrammi di prova: la pagella li confronta con le reti."
        elif mancano:
            passi = sum(len(analisi.da_calcolare(rete)) * secondi_a_frame(rete) for rete in spuntate)
            testo = (
                f"Le reti spuntate non hanno ancora girato su {len(mancano)} dei fotogrammi che hai "
                f"segnato: «Calcola», {durata_a_parole(passi + len(mancano) * 0.2)}. Le reti lavorano solo "
                "su questo PC."
            )
        else:
            testo = "Le reti spuntate hanno girato su tutti i fotogrammi che hai segnato."
        if pagella.reti and pagella.confrontati < pagella.fotogrammi:
            testo += (
                f" Il confronto è su {pagella.confrontati} dei {pagella.fotogrammi} fotogrammi segnati: "
                "negli altri non hanno ancora girato tutte le reti della tabella."
            )
        self.stato.setText(testo.strip())

    def _riempi_tabella(self) -> None:
        pagella = self.analisi.pagella()
        reti = [
            r
            for r in (*TUTTE_LE_RETI, DELLO_SCHELETRO)
            if any(v.misurati + v.mancati for (_, rr), v in pagella.voci.items() if rr == r)
        ]
        tabella = self.tabella
        tabella.blockSignals(True)
        tabella.clearSpans()  # i nomi delle parti del corpo prendono tutta la riga: con clear() resterebbero
        tabella.clear()
        tabella.setColumnCount(2 + len(reti))
        tabella.setHorizontalHeaderLabels(
            ["punto", "segnato in"]
            + [f"{nome_da_mostrare(r)}{' · in uso' if r == rete_in_uso() else ''}" for r in reti]
        )
        intestazione = tabella.horizontalHeader()
        intestazione.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        intestazione.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        for colonna in range(2, 2 + len(reti)):
            intestazione.setSectionResizeMode(colonna, QHeaderView.ResizeMode.Stretch)
        massimo = max((v.media for v in pagella.voci.values() if v.media is not None), default=0.0)
        vicino = self._lato_vicino()
        righe: list[tuple[str, str | None]] = []
        if pagella.punti:
            righe.append(("in tutto", None))
        for parte, _ in PARTI_DEL_CORPO:
            suoi = [p for p in pagella.punti if parte_del_corpo(p) == parte]
            if suoi:
                righe.append((parte.upper(), None))
                righe += [(p, p) for p in suoi]
        tabella.setRowCount(len(righe))
        grassetto = QFont(tabella.font())
        grassetto.setBold(True)
        for numero, (testo, punto) in enumerate(righe):
            tabella.setRowHeight(numero, 30)
            if punto is None and testo != "in tutto":  # il nome di una parte del corpo
                voce = QTableWidgetItem(testo)
                voce.setFlags(Qt.ItemFlag.NoItemFlags)
                voce.setForeground(QColor("#A8A8A8"))
                tabella.setItem(numero, 0, voce)
                tabella.setSpan(numero, 0, 1, 2 + len(reti))
                tabella.setRowHeight(numero, 24)
                continue
            nome = testo
            if punto is not None and vicino and punto.endswith((" dx", " sx")):
                nome += " · vicino" if punto.endswith(vicino) else " · lontano"
            voce = QTableWidgetItem(nome)
            voce.setFlags(Qt.ItemFlag.ItemIsEnabled)
            if punto is None:
                voce.setFont(grassetto)
            tabella.setItem(numero, 0, voce)
            segnati = pagella.fotogrammi if punto is None else pagella.segnati(punto)
            voce = QTableWidgetItem(f"{segnati} fotogrammi" if segnati != 1 else "1 fotogramma")
            voce.setFlags(Qt.ItemFlag.ItemIsEnabled)
            voce.setForeground(QColor("#A8A8A8"))
            tabella.setItem(numero, 1, voce)
            migliore = None if punto is None else pagella.migliore(punto)
            for posto, rete in enumerate(reti):
                if punto is None:
                    errore, mancati = pagella.in_tutto(rete), pagella.mancati(rete)
                    if rete == DELLO_SCHELETRO:  # solo gli arti: «in tutto» non si confronta con le reti
                        errore, mancati = None, 0
                else:
                    dati = pagella.voce(punto, rete)
                    errore, mancati = (None, 0) if dati is None else (dati.media, dati.mancati)
                testo_casella = in_parole(errore, pagella.unita)
                if mancati:
                    testo_casella += f" · {mancati} non trovat{'o' if mancati == 1 else 'i'}"
                voce = QTableWidgetItem(testo_casella)
                voce.setData(RUOLO_VALORE, (errore, massimo, rete == migliore))
                voce.setData(RUOLO_PUNTO, (punto, rete))
                voce.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                if punto is None:
                    voce.setFont(grassetto)
                tabella.setItem(numero, 2 + posto, voce)
        tabella.blockSignals(False)
        self._reti_in_tabella = reti
        # Si torna sulla casella di prima, se c'è ancora; altrimenti sulla rete scelta, al primo punto.
        # Se il coach non ha scelto una colonna, la rete in uso appena c'è (lo scheletro c'è subito).
        da_scegliere = self.rete_scelta not in reti or (
            self.rete_scelta == DELLO_SCHELETRO and not self._scelta_a_mano
        )
        if da_scegliere and reti:
            reti_vere = [r for r in reti if r != DELLO_SCHELETRO]
            self.rete_scelta = rete_in_uso() if rete_in_uso() in reti else (reti_vere or reti)[0]
        self._scegli_casella(self._punto_scelto, self.rete_scelta)
        unita = (
            "in centimetri sul piano calibrato"
            if pagella.unita == "m"
            else "in pixel (la camera non è calibrata)"
        )
        self.nota.setText(
            f"<small>Errore medio fra il punto della rete e il tuo, {unita}: più è basso, meglio è. In "
            "grassetto la rete migliore per quel punto. Le reti girano solo su questo PC.</small>"
        )
        self._aggiorna_peggiori()
        self._aggiorna_usa()

    def _lato_vicino(self) -> str | None:
        """ " dx" o " sx": il lato dell'atleta verso la camera, se la prospettiva lo sa."""
        prospettiva = self.analisi.prospettiva()
        if prospettiva is None:
            return None
        return " dx" if prospettiva.lato_vicino == "destro" else " sx"

    def _scegli_casella(self, punto: str | None, rete: str) -> None:
        tabella = self.tabella
        for riga in range(tabella.rowCount()):
            for colonna in range(2, tabella.columnCount()):
                voce = tabella.item(riga, colonna)
                if voce is not None and voce.data(RUOLO_PUNTO) == (punto, rete):
                    tabella.blockSignals(True)
                    tabella.setCurrentCell(riga, colonna)
                    tabella.blockSignals(False)
                    return

    def _casella_scelta(self) -> None:
        voce = self.tabella.currentItem()
        dati = None if voce is None else voce.data(RUOLO_PUNTO)
        if dati is None:
            return
        self._punto_scelto, rete = dati
        cambiata = rete != self.rete_scelta
        self.rete_scelta = rete
        self._scelta_a_mano = True
        self._aggiorna_peggiori()
        self._aggiorna_usa()
        if cambiata and self.al_cambio is not None:
            self.al_cambio()

    def _aggiorna_peggiori(self) -> None:
        pagella: Pagella = self.analisi.pagella()
        punto, rete = self._punto_scelto, self.rete_scelta
        if punto is None:
            scarti = sorted((s for s in pagella.scarti if s.rete == rete), key=lambda s: -s.distanza)[:3]
            titolo = f"Dove sbaglia di più · {nome_da_mostrare(rete)}"
        else:
            voce = pagella.voce(punto, rete)
            scarti = [] if voce is None else list(voce.peggiori)
            titolo = f"Dove sbaglia di più · {punto} · {nome_da_mostrare(rete)}"
        self.titolo_peggiori.setText(titolo)
        appoggi = self._appoggi()
        for pulsante, scarto in zip(self.peggiori, [*scarti, None, None, None], strict=False):
            pulsante.setVisible(scarto is not None)
            if scarto is None:
                continue
            quando = appoggi.get(scarto.frame, "")
            nome = "" if punto is not None else f"{scarto.punto} · "
            pulsante.setText(
                f"fotogramma {scarto.frame + 1} · {nome}{in_parole(scarto.distanza, pagella.unita)}{quando}"
            )
            pulsante.setProperty("frame", scarto.frame)
        self.aiuto_peggiori.setVisible(bool(scarti))
        if not scarti:
            self.titolo_peggiori.setText(f"{titolo}<br><small>niente da mostrare</small>")

    def _appoggi(self) -> dict[int, str]:
        """Per i fotogrammi di prova: « · in appoggio» o « · in volo», se gli eventi dicono gli appoggi."""
        analisi = self.analisi
        risposta = {}
        for indice in analisi.fotogrammi_di_prova():
            fase = analisi.fase_nel_frame("eventi", indice)
            if fase is not None:
                risposta[indice] = " · in appoggio" if fase.tipo == "appoggio" else " · in volo"
        return risposta

    def _aggiorna_usa(self) -> None:
        rete = self.rete_scelta
        modello = modello_della_rete(rete)
        pronto = self.crea_stimatore is not None or (
            modello is not None and installato(modello, self.cartella_modelli)
        )
        self.usa.setText("È la rete in uso" if rete == rete_in_uso() else f"Usa {nome_da_mostrare(rete)}")
        self.usa.setEnabled(
            rete != rete_in_uso() and modello is not None and pronto and rete in self._reti_in_tabella
        )
        if rete == DELLO_SCHELETRO:
            self.usa.setText("Lo scheletro si usa da solo")

    # ------------------------------------------------------------------- i comandi

    def _segna(self) -> None:
        if self.al_prova is not None:
            self.al_prova()
        self.close()

    def _aggiungi(self) -> None:
        nuovi = self.analisi.aggiungi_fotogrammi_di_prova()
        self.aggiorna(forza=True)
        if not nuovi:
            self.stato.setText("Non ci sono altri fotogrammi da scegliere.")
        elif self.al_cambio is not None:
            self.al_cambio()

    def _vai(self, indice) -> None:
        if indice is None:
            return
        if not self.croci.isChecked():
            self.croci.setChecked(True)
        if self.al_vai is not None:
            self.al_vai(int(indice))

    def _croci_cambiate(self, accese: bool) -> None:
        QSettings().setValue(CHIAVE_CROCI, bool(accese))
        if self.al_cambio is not None:
            self.al_cambio()

    def _usa(self) -> None:
        rete = self.rete_scelta
        usa_la_rete(rete)
        self.aggiorna()
        if self.al_cambio is not None:
            self.al_cambio()

    def _calcola(self) -> None:
        if self.lavoro is not None or self.scarico is not None:
            self.ferma()
            return
        reti = self._reti_spuntate()
        mancanti = self._da_scaricare(reti)
        if mancanti:
            if self.scarico_altrove is not None and self.scarico_altrove():
                self.stato.setText("Sto già scaricando i modelli per «Riconosci»: aspetta che finisca.")
                return
            if not self._chiedi_di_scaricare(mancanti):
                return
            self._reti_in_attesa = reti
            self.scarico = ScaricaModelli(mancanti, self.cartella_modelli, self)
            self.scarico.avanzamento.connect(
                lambda arrivati, in_tutto: self.stato.setText(
                    f"Scarico le reti… {arrivati / 1e6:.0f} di {in_tutto / 1e6:.0f} MB"
                )
            )
            self.scarico.finito.connect(self._scaricate)
            self.scarico.avvia()
            self._aggiorna_stato()
            return
        self._avvia(reti)

    def _chiedi_di_scaricare(self, mancanti: list) -> bool:
        domanda = QMessageBox(self)
        domanda.setWindowTitle("Pagella della rete")
        domanda.setTextFormat(Qt.TextFormat.RichText)
        domanda.setText(descrivi_modelli(mancanti, self.cartella_modelli))
        scarica = domanda.addButton("Scarica", QMessageBox.ButtonRole.AcceptRole)
        domanda.addButton("Non adesso", QMessageBox.ButtonRole.RejectRole)
        domanda.exec()
        return domanda.clickedButton() is scarica

    def _scaricate(self, errore: str) -> None:
        self.scarico = None
        if self._abbandonata:
            return
        if errore == "fermato":
            self.aggiorna(forza=True)
            self.stato.setText("Scaricamento fermato: le reti non sono state installate.")
            return
        if errore:
            QMessageBox.warning(self, "Pagella della rete", errore)
        self.aggiorna(forza=True)
        if not errore and self.isVisible():  # chiusa intanto: le reti sono arrivate, il calcolo aspetta
            self._avvia(self._reti_in_attesa)

    def _avvia(self, reti: list[str]) -> None:
        cartella, finta = self.cartella_modelli, self.crea_stimatore
        if finta is not None:
            crea = lambda rete, _persone: finta(rete)  # noqa: E731
        else:
            crea = lambda rete, persone: stimatore_per_la_pagella(rete, cartella, persone)  # noqa: E731
        lavoro = LavoroPagella(self.analisi, reti, crea, self)
        if lavoro.vuoto:
            self._aggiorna_stato()
            return
        self.lavoro = lavoro
        lavoro.passo.connect(self._a_che_punto)
        lavoro.finito.connect(self._finito)
        self._aggiorna_stato()
        self.stato.setText(f"Carico le reti… 0 di {lavoro.in_tutto}")
        lavoro.avvia()

    def _a_che_punto(self, fatti: int, in_tutto: int) -> None:
        if self.lavoro is not None:
            self.stato.setText(f"Le reti al lavoro: {fatti} di {in_tutto}")

    def _finito(self, errore: str) -> None:
        self.lavoro = None
        if errore:
            QMessageBox.warning(self, "Pagella della rete", errore)
        self.aggiorna(forza=True)
        if self.al_cambio is not None:
            self.al_cambio()

    def ferma(self, abbandona: bool = False) -> None:
        """Ferma il calcolo o lo scaricamento. Con `abbandona` quello che è stato trovato non entra nella
        sessione: la sessione si sta chiudendo, e la finestra non servirà più."""
        self._abbandonata = self._abbandonata or abbandona
        if self.scarico is not None:
            self.scarico.ferma()
        if self.lavoro is not None:
            self.stato.setText("Mi fermo…")
            self.lavoro.ferma(abbandona)
            if abbandona:
                self.lavoro.attendi(5)
                self.lavoro = None

    def closeEvent(self, evento) -> None:
        """Chiudendo, uno scaricamento si ferma; un calcolo no: finisce in sottofondo, e quello che trova
        entra nella sessione."""
        if self.scarico is not None:
            self.scarico.ferma()
        super().closeEvent(evento)
