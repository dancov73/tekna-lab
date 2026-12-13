"""«Carica da Dok…»: gli atleti della squadra di Tekna Dok nell'anagrafica del PC (tavola AN1, scelta
dell'utente il 02/12/2026).

La prima volta si entra con l'email dell'account di Dok e il codice che arriva per posta; poi la sessione
resta nel portachiavi del sistema. Si vede la squadra, con chi è nuovo, chi c'è già e chi ha misure nuove;
si spuntano gli atleti e «Carica» li copia nell'anagrafica con le loro misure. Tekna Lab non scrive niente
in Dok. Il collegamento con il cloud sta in `tva_io.dok`.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from tva_app.schermo import misura
from tva_core import Atleta
from tva_io import nuovo_id, salva_atleta
from tva_io.dok import (
    AtletaDok,
    ClienteDok,
    Copia,
    ErroreDok,
    SquadraDok,
    SquadraLetta,
    copia_da_dok,
    misure_nuove,
    misure_superate,
    trova_sul_pc,
)

CHIAVE_EMAIL = "dok/email"
"""L'email dell'ultimo accesso, per non riscriverla: è quella del coach, sul suo PC."""
COLONNE = ("", "codice", "atleta", "gruppo", "anno", "sul PC")
COLORE_NUOVO, COLORE_AGGIORNATO, COLORE_DA_AGGIORNARE = "#CFCFCF", "#7FD39A", "#FFB84D"
NOTA = (
    "In Dok ci sono solo gli atleti con il consenso. Si copiano nome, cognome, codice, sesso, data di "
    "nascita, gruppo e le misure: statura, altezza da seduto, piede, apertura delle braccia, peso. Tekna Lab "
    "non scrive niente in Dok."
)


_CLIENTE: ClienteDok | None = None


def cliente_dok() -> ClienteDok:
    """Il cliente del cloud di Dok, uno per tutto il programma: senza portachiavi la sessione resta finché il
    programma è aperto (nelle prove se ne mette uno finto)."""
    global _CLIENTE
    if _CLIENTE is None:
        _CLIENTE = ClienteDok()
    return _CLIENTE


@contextmanager
def _attesa():
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        yield
    finally:
        QApplication.restoreOverrideCursor()


def _quante(n: int, una: str, tante: str) -> str:
    return f"{n} {una if n == 1 else tante}"


def stato_sul_pc(atleti_del_pc: list[Atleta], atleta: AtletaDok, letta: SquadraLetta) -> tuple[str, str]:
    """Che cosa c'è di lui sul PC, detto in breve, e il suo colore."""
    misure = letta.misure.get(atleta.id, [])
    sul_pc = trova_sul_pc(atleti_del_pc, atleta, letta.atleti)
    if sul_pc is None:
        return ("nuovo" if misure else "nuovo · nessuna misura"), COLORE_NUOVO
    nuove, superate = len(misure_nuove(sul_pc, misure)), len(misure_superate(sul_pc, misure))
    if nuove == superate == 0:
        return "c'è · aggiornato", COLORE_AGGIORNATO
    parti = [_quante(nuove, "misura nuova", "misure nuove")] if nuove else []
    if superate:
        parti.append(_quante(superate, "da togliere", "da togliere"))
    return "c'è · " + ", ".join(parti), COLORE_DA_AGGIORNARE


def riassunto(copie: list[Copia]) -> str:
    """«3 atleti da Dok: 1 nuovo, 2 aggiornati, 9 misure nuove, 1 tolta»."""
    nuovi = sum(not c.era_sul_pc for c in copie)
    aggiornati = len(copie) - nuovi
    parti = [_quante(nuovi, "nuovo", "nuovi")] if nuovi else []
    if aggiornati:
        parti.append(_quante(aggiornati, "aggiornato", "aggiornati"))
    parti.append(_quante(sum(c.nuove for c in copie), "misura nuova", "misure nuove"))
    tolte = sum(c.tolte for c in copie)
    if tolte:
        verbo = "conta" if tolte == 1 else "contano"
        parti.append(f"{_quante(tolte, 'tolta', 'tolte')} perché in Dok non {verbo} più")
    return f"{_quante(len(copie), 'atleta', 'atleti')} da Dok: {', '.join(parti)}"


def copia_nell_anagrafica(
    scelti: list[AtletaDok], letta: SquadraLetta, atleti_del_pc: list[Atleta], cartella: Path | None
) -> tuple[list[Atleta], str, str]:
    """Copia gli atleti scelti nell'anagrafica del PC: gli atleti salvati, il riassunto per il coach e,
    se il disco ha dato un errore a metà, che cosa è successo (quelli già salvati restano)."""
    sul_pc = list(atleti_del_pc)
    copie: list[Copia] = []
    oggi = date.today()
    for atleta in scelti:
        prima = trova_sul_pc(sul_pc, atleta, letta.atleti)
        copia = copia_da_dok(atleta, letta.misure.get(atleta.id, []), letta.squadra, oggi, prima, nuovo_id)
        try:
            salva_atleta(copia.atleta, cartella)
        except OSError as errore:
            salvati = [c.atleta for c in copie]
            fatto = f"{riassunto(copie)}. " if copie else ""
            perche = errore.strerror or errore
            return salvati, fatto, f"L'anagrafica non si è scritta ({perche}): {fatto}gli altri no."
        # La copia prende il posto dell'atleta di prima: un omonimo che viene dopo non lo ritrova.
        sul_pc = [a for a in sul_pc if prima is None or a.id != prima.id] + [copia.atleta]
        copie.append(copia)
    return [c.atleta for c in copie], riassunto(copie), ""


class DialogoCaricaDaDok(QDialog):
    """Entrare in Dok e scegliere gli atleti da copiare. Con `solo_entra` si ferma dopo l'accesso (per
    «Aggiorna da Dok»)."""

    def __init__(
        self,
        cliente: ClienteDok,
        atleti_del_pc: list[Atleta],
        cartella: Path | None,
        genitore: QWidget | None = None,
        solo_entra: bool = False,
    ):
        super().__init__(genitore)
        self.setWindowTitle("Carica da Dok")
        self.cliente, self.atleti_del_pc, self.cartella = cliente, list(atleti_del_pc), cartella
        self.solo_entra = solo_entra
        self.squadre: list[SquadraDok] = []
        self.letta: SquadraLetta | None = None
        self.caricati: list[Atleta] = []
        self.riassunto = ""
        self._gruppo = ""
        self.pagine = QStackedWidget()
        self.pagine.addWidget(self._pagina_entra())
        self.pagine.addWidget(self._pagina_squadra())
        colonna = QVBoxLayout(self)
        colonna.addWidget(self.pagine)
        misura(self, 740, 560)
        # Invio: «Entra» o «Carica», secondo la pagina; gli altri pulsanti non si premono per sbaglio.
        for pulsante in self.findChildren(QPushButton):
            pulsante.setAutoDefault(False)
        self._mostra(0)
        riuscita, sessione = self._di(self.cliente.riprendi)
        if riuscita and sessione is not None:
            self._dentro()

    def _mostra(self, pagina: int) -> None:
        self.pagine.setCurrentIndex(pagina)
        predefinito = self.pulsante_entra if pagina == 0 else self.carica
        predefinito.setDefault(True)
        if pagina == 1:
            self.cerca.setFocus()
        else:
            (self.codice if self.email.text() else self.email).setFocus()

    # ------------------------------------------------------------------- entrare

    def _pagina_entra(self) -> QWidget:
        pagina = QWidget()
        colonna = QVBoxLayout(pagina)
        spiegazione = QLabel(
            "<b>Entra in Dok</b><br>Con l'email del tuo account di Dok: arriva per posta un codice, come "
            "nelle pagine degli allenatori. Poi questo PC resta dentro finché non esci."
        )
        spiegazione.setWordWrap(True)
        colonna.addWidget(spiegazione)
        riga = QHBoxLayout()
        riga.addWidget(QLabel("Email"))
        self.email = QLineEdit(QSettings().value(CHIAVE_EMAIL, "", type=str))
        self.email.setPlaceholderText("l'email con cui entri in Dok")
        riga.addWidget(self.email, 1)
        self.manda = QPushButton("Mandami il codice")
        self.manda.clicked.connect(self._manda_codice)
        riga.addWidget(self.manda)
        colonna.addLayout(riga)
        riga = QHBoxLayout()
        riga.addWidget(QLabel("Codice"))
        self.codice = QLineEdit()
        self.codice.setPlaceholderText("il codice della mail")
        self.codice.setMaxLength(14)  # fino a 10 cifre, con qualche spazio
        self.codice.returnPressed.connect(self._entra)
        riga.addWidget(self.codice)
        self.pulsante_entra = QPushButton("Entra")
        self.pulsante_entra.setProperty("tipo", "primario")
        self.pulsante_entra.clicked.connect(self._entra)
        riga.addWidget(self.pulsante_entra)
        riga.addStretch(1)
        colonna.addLayout(riga)
        self.messaggio = QLabel()
        self.messaggio.setWordWrap(True)
        colonna.addWidget(self.messaggio)
        colonna.addStretch(1)
        nota = QLabel(f"<small>{NOTA}</small>")
        nota.setWordWrap(True)
        nota.setProperty("ruolo", "tenue")
        colonna.addWidget(nota)
        riga = QHBoxLayout()
        riga.addStretch(1)
        annulla = QPushButton("Annulla")
        annulla.clicked.connect(self.reject)
        riga.addWidget(annulla)
        colonna.addLayout(riga)
        return pagina

    def _di(self, azione: Callable[[], object]) -> tuple[bool, object]:
        """Una chiamata al cloud, con il cursore d'attesa: (riuscita, risposta). L'errore si dice nella
        finestra."""
        try:
            with _attesa():
                return True, azione()
        except ErroreDok as errore:
            self._di_errore(str(errore))
            return False, None

    def _di_errore(self, testo: str) -> None:
        if self.cliente.sessione is None and self.pagine.currentIndex() == 1:
            self._mostra(0)  # la sessione è scaduta: si rientra
        etichetta = self.messaggio if self.pagine.currentIndex() == 0 else self.stato
        etichetta.setText(f"<span style='color:#F08A8A'>{testo}</span>")

    def _manda_codice(self) -> None:
        email = self.email.text().strip()
        riuscita, _ = self._di(lambda: self.cliente.manda_codice(email))
        if not riuscita:
            return
        QSettings().setValue(CHIAVE_EMAIL, email)
        self.messaggio.setText("Codice mandato: guarda la posta (anche nello spam) e scrivilo qui sotto.")
        self.codice.setFocus()

    def _entra(self) -> None:
        email, codice = self.email.text().strip(), self.codice.text()
        riuscita, _ = self._di(lambda: self.cliente.entra(email, codice))
        if not riuscita:
            return
        QSettings().setValue(CHIAVE_EMAIL, email)
        self.codice.clear()
        self.messaggio.clear()
        self._dentro()

    def _dentro(self) -> None:
        """Entrati: le squadre dell'account; con `solo_entra` basta, altrimenti la prima squadra."""
        riuscita, squadre = self._di(self.cliente.squadre)
        if not riuscita:
            self._mostra(0)
            return
        if not squadre:  # non serve a niente restare dentro: si esce, e lo si dice
            with _attesa():
                self.cliente.esci()
            self._mostra(0)
            self._di_errore("Questo account non è nello staff di nessuna squadra di Dok: sei uscito.")
            return
        if self.solo_entra:
            self.accept()
            return
        self.squadre = squadre
        self.scelta_squadra.blockSignals(True)
        self.scelta_squadra.clear()
        for squadra in squadre:
            self.scelta_squadra.addItem(squadra.nome or "squadra senza nome", squadra.id)
        self.scelta_squadra.blockSignals(False)
        self.scelta_squadra.setVisible(len(squadre) > 1)
        self._mostra(1)
        self._leggi(squadre[0])

    # ------------------------------------------------------------------- la squadra

    def _pagina_squadra(self) -> QWidget:
        pagina = QWidget()
        colonna = QVBoxLayout(pagina)
        riga = QHBoxLayout()
        self.chi = QLabel()
        riga.addWidget(self.chi, 1)
        self.scelta_squadra = QComboBox()
        self.scelta_squadra.currentIndexChanged.connect(self._cambia_squadra)
        riga.addWidget(self.scelta_squadra)
        esci = QPushButton("Esci da questo PC")
        esci.setToolTip("Chiude solo la sessione di Tekna Lab: il telefono resta dentro")
        esci.clicked.connect(self._esci)
        riga.addWidget(esci)
        colonna.addLayout(riga)
        riga = QHBoxLayout()
        riga.addWidget(QLabel("Cerca"))
        self.cerca = QLineEdit()
        self.cerca.setPlaceholderText("nome, cognome o codice")
        self.cerca.textChanged.connect(lambda _: self._filtra())
        riga.addWidget(self.cerca)
        riga.addSpacing(8)
        riga.addWidget(QLabel("Gruppo"))
        self.riga_gruppi = QHBoxLayout()
        self.riga_gruppi.setSpacing(4)
        riga.addLayout(self.riga_gruppi)
        self.gruppi = QButtonGroup(self)
        self.gruppi.setExclusive(True)
        riga.addStretch(1)
        self.tutti = QCheckBox("tutti")
        self.tutti.setToolTip("Spunta o toglie tutti quelli in elenco")
        self.tutti.clicked.connect(self._tutti)
        riga.addWidget(self.tutti)
        colonna.addLayout(riga)
        self.elenco = QTreeWidget()
        self.elenco.setColumnCount(len(COLONNE))
        self.elenco.setHeaderLabels(COLONNE)
        self.elenco.setRootIsDecorated(False)
        self.elenco.setUniformRowHeights(True)
        self.elenco.itemChanged.connect(lambda *_: self._conta())
        colonna.addWidget(self.elenco, 1)
        self.stato = QLabel()
        self.stato.setWordWrap(True)
        colonna.addWidget(self.stato)
        nota = QLabel(f"<small>{NOTA}</small>")
        nota.setWordWrap(True)
        nota.setProperty("ruolo", "tenue")
        colonna.addWidget(nota)
        riga = QHBoxLayout()
        self.scelti = QLabel()
        riga.addWidget(self.scelti)
        riga.addStretch(1)
        self.carica = QPushButton("Carica")
        self.carica.setProperty("tipo", "primario")
        self.carica.clicked.connect(self._carica)
        riga.addWidget(self.carica)
        annulla = QPushButton("Annulla")
        annulla.clicked.connect(self.reject)
        riga.addWidget(annulla)
        colonna.addLayout(riga)
        return pagina

    def _cambia_squadra(self, indice: int) -> None:
        if 0 <= indice < len(self.squadre) and not self._leggi(self.squadre[indice]):
            # Non si è letta: la tendina torna sulla squadra che si vede.
            mostrata = next(
                (i for i, s in enumerate(self.squadre) if self.letta and s.id == self.letta.squadra.id), 0
            )
            self.scelta_squadra.blockSignals(True)
            self.scelta_squadra.setCurrentIndex(mostrata)
            self.scelta_squadra.blockSignals(False)

    def _leggi(self, squadra: SquadraDok) -> bool:
        riuscita, letta = self._di(lambda: self.cliente.leggi_squadra(squadra))
        if not riuscita:
            return False
        self.letta = letta
        email = self.cliente.sessione.email if self.cliente.sessione is not None else ""
        self.chi.setText(
            f"<span style='color:#46BE64'>●</span> Squadra <b>{squadra.nome}</b>"
            + (f" · entrato come {email}" if email else "")
        )
        for pulsante in self.gruppi.buttons():
            self.gruppi.removeButton(pulsante)
            pulsante.deleteLater()
        for gruppo in ["", *sorted({a.gruppo for a in letta.atleti if a.gruppo}, key=str.casefold)]:
            pulsante = QPushButton(gruppo or "tutti")
            pulsante.setAutoDefault(False)
            pulsante.setCheckable(True)
            pulsante.setChecked(gruppo == "")
            pulsante.clicked.connect(lambda _=False, g=gruppo: self._scegli_gruppo(g))
            self.gruppi.addButton(pulsante)
            self.riga_gruppi.addWidget(pulsante)
        self._gruppo = ""
        self._riempi()
        return True

    def _riempi(self) -> None:
        letta = self.letta
        self.elenco.blockSignals(True)
        self.elenco.clear()
        for atleta in letta.atleti:
            stato, colore = stato_sul_pc(self.atleti_del_pc, atleta, letta)
            anno = "" if atleta.nascita is None else str(atleta.nascita.year)
            voce = QTreeWidgetItem(["", atleta.codice, atleta.nome_completo, atleta.gruppo, anno, stato])
            voce.setFlags(voce.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            voce.setCheckState(0, Qt.CheckState.Unchecked)
            voce.setForeground(5, QColor(colore))
            voce.setData(0, Qt.ItemDataRole.UserRole, atleta)
            self.elenco.addTopLevelItem(voce)
        for colonna in range(len(COLONNE) - 1):
            self.elenco.resizeColumnToContents(colonna)
        self.elenco.blockSignals(False)
        quanti = len(letta.atleti)
        testo = f"{quanti} atleti in Dok." if quanti else "In Dok non ci sono atleti."
        if self.cliente.senza_portachiavi:
            testo += " Il portachiavi del sistema non c'è: resti dentro finché il programma è aperto."
        self.stato.setText(testo)
        self._filtra()

    def _scegli_gruppo(self, gruppo: str) -> None:
        self._gruppo = gruppo
        self._filtra()

    def _voci(self) -> list[QTreeWidgetItem]:
        return [self.elenco.topLevelItem(i) for i in range(self.elenco.topLevelItemCount())]

    def _filtra(self) -> None:
        testo = self.cerca.text().strip().casefold()
        for voce in self._voci():
            atleta: AtletaDok = voce.data(0, Qt.ItemDataRole.UserRole)
            dentro = (not self._gruppo or atleta.gruppo == self._gruppo) and (
                not testo
                or testo in atleta.nome_completo.casefold()
                or testo in f"{atleta.nome} {atleta.cognome}".casefold()
                or testo in atleta.codice.casefold()
            )
            voce.setHidden(not dentro)
        self._conta()

    def _tutti(self, spunta: bool) -> None:
        self.elenco.blockSignals(True)
        for voce in self._voci():
            if not voce.isHidden():
                voce.setCheckState(0, Qt.CheckState.Checked if spunta else Qt.CheckState.Unchecked)
        self.elenco.blockSignals(False)
        self._conta()

    def scelti_da_caricare(self) -> list[AtletaDok]:
        return [
            v.data(0, Qt.ItemDataRole.UserRole)
            for v in self._voci()
            if v.checkState(0) == Qt.CheckState.Checked
        ]

    def _conta(self) -> None:
        quanti = len(self.scelti_da_caricare())
        self.scelti.setText(f"{quanti} {'scelto' if quanti == 1 else 'scelti'}")
        parola = "atleta" if quanti == 1 else "atleti"
        self.carica.setText(f"Carica {quanti} {parola}" if quanti else "Carica")
        self.carica.setEnabled(quanti > 0)
        visibili = [v for v in self._voci() if not v.isHidden()]
        self.tutti.blockSignals(True)
        spuntati = all(v.checkState(0) == Qt.CheckState.Checked for v in visibili)
        self.tutti.setChecked(bool(visibili) and spuntati)
        self.tutti.blockSignals(False)

    def _carica(self) -> None:
        scelti = self.scelti_da_caricare()
        if not scelti or self.letta is None:
            return
        salvati, self.riassunto, errore = copia_nell_anagrafica(
            scelti, self.letta, self.atleti_del_pc, self.cartella
        )
        self.caricati += salvati
        if errore:  # quelli già salvati restano: la prossima volta non si doppiano
            ids = {a.id for a in salvati}
            self.atleti_del_pc = [a for a in self.atleti_del_pc if a.id not in ids] + salvati
            self._riempi()
            self._di_errore(errore)
            return
        self.accept()

    def _esci(self) -> None:
        with _attesa():
            self.cliente.esci()
        self.letta = None
        self.elenco.clear()
        self._mostra(0)
        self.messaggio.setText("Sei uscito da Dok su questo PC.")
