"""Finestre di dialogo: punti liberi, misure libere, tabella frame per frame."""

from __future__ import annotations

import csv
from collections.abc import Callable
from datetime import date
from pathlib import Path

import numpy as np
from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from tva_app import dok as dok_app
from tva_app.controllo import CENTRO_DI_MASSA, CODIFICA_CSV, TIPI_MISURA_LIBERA, Analisi, TipoMisura
from tva_app.cronometri import COLORI, Angolo, Arrivo, Cronometro, Dopo, Formato, Partenza, Prima
from tva_app.dok import DialogoCaricaDaDok
from tva_app.lingua import Dato
from tva_app.lingua_qt import proposto, scritto
from tva_app.salvataggi import nome_pulito, percorso_proposto, scrivi_o_avvisa
from tva_app.schermo import misura
from tva_app.visibilita import Durata, Visibilita
from tva_core import (
    GRANDEZZE_NOTE,
    OBIETTIVI,
    Atleta,
    MisuraAtleta,
    OrigineTimestamp,
    ProfiloDispositivo,
    ProfiloOttico,
    Provenienza,
    Ruolo,
    Valore,
)
from tva_io import (
    UNITA,
    ColonnaSegnale,
    FormatoTempo,
    MappaCSV,
    RisultatoSegnale,
    adatta_profilo,
    elenca_atleti,
    elenca_dispositivi,
    elenca_profili,
    elimina_atleta,
    elimina_dispositivo,
    importa_segnale,
    importa_video,
    leggi_anteprima,
    nuovo_id,
    proponi_mappa,
    salva_atleta,
    salva_dispositivo,
    salva_profilo,
)
from tva_io.dok import ErroreDok, copia_da_dok
from tva_io.segnali import SEPARATORI
from tva_vision import (
    DIZIONARI_ARUCO,
    TINTE,
    Bersaglio,
    DefinizioneMarker,
    Rilevamento,
    RisultatoProfilo,
    TipoBersaglio,
    TipoMarker,
    foglio_aruco,
    immagine_bersaglio,
    scegli_viste,
    stima_profilo,
)


class DialogoPuntoLibero(QDialog):
    def __init__(self, genitore: QWidget | None = None):
        super().__init__(genitore)
        self.setWindowTitle("Nuovo punto libero")
        self.nome = QLineEdit()
        self.nome.setPlaceholderText("per esempio: linea di partenza")
        self.descrizione = QLineEdit()
        self.fisso = QCheckBox("fisso nella scena: si tocca una volta e vale in tutti i frame")
        self.fisso.setToolTip("Richiede la camera ferma: fuori dal frame del tap la posizione è dichiarata.")
        modulo = QFormLayout(self)
        modulo.addRow("Nome", self.nome)
        modulo.addRow("Descrizione", self.descrizione)
        modulo.addRow(self.fisso)
        pulsanti = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        pulsanti.accepted.connect(self.accept)
        pulsanti.rejected.connect(self.reject)
        modulo.addRow(pulsanti)


PIANI_MISURA = (
    ("automatico: piano di moto se calibrato, altrimenti pixel", None),
    ("terreno: solo per punti al suolo (passi, piedi, linee)", "terreno"),
    ("immagine: sempre in pixel", "immagine"),
)


class DialogoMisura(QDialog):
    """Tipo di misura, un punto per ciascun ruolo, nome."""

    def __init__(self, punti: tuple[str, ...], genitore: QWidget | None = None):
        super().__init__(genitore)
        self.setWindowTitle("Nuova misura")
        self.punti = (*punti, CENTRO_DI_MASSA)
        self.tipo = QComboBox()
        for tipo in TIPI_MISURA_LIBERA:
            self.tipo.addItem(tipo.etichetta)
        self.nome = QLineEdit()
        self.nome.setPlaceholderText("se vuoto, si compone da tipo e punti")
        self.ruoli = QWidget()
        self.modulo_ruoli = QFormLayout(self.ruoli)
        self.scelte: list[QComboBox] = []
        colonna = QVBoxLayout(self)
        colonna.addWidget(QLabel("La misura si ricalcola in ogni frame in cui ci sono i suoi punti."))
        alto = QFormLayout()
        alto.addRow("Tipo", self.tipo)
        colonna.addLayout(alto)
        colonna.addWidget(self.ruoli)
        self.piano = QComboBox()
        for etichetta, valore in PIANI_MISURA:
            self.piano.addItem(etichetta, valore)
        basso = QFormLayout()
        basso.addRow("Piano", self.piano)
        basso.addRow("Nome", self.nome)
        colonna.addLayout(basso)
        pulsanti = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        pulsanti.accepted.connect(self.accept)
        pulsanti.rejected.connect(self.reject)
        colonna.addWidget(pulsanti)
        self.tipo.currentIndexChanged.connect(self._tipo_cambiato)
        self._tipo_cambiato(0)

    @property
    def tipo_scelto(self) -> TipoMisura:
        return TIPI_MISURA_LIBERA[self.tipo.currentIndex()]

    def _tipo_cambiato(self, _indice: int) -> None:
        while self.modulo_ruoli.rowCount():
            self.modulo_ruoli.removeRow(0)
        self.scelte = []
        for n, ruolo in enumerate(self.tipo_scelto.ruoli):
            scelta = QComboBox()
            scelta.addItems(self.punti)
            scelta.setCurrentIndex(min(n, len(self.punti) - 1))
            self.modulo_ruoli.addRow(ruolo, scelta)
            self.scelte.append(scelta)

    @property
    def punti_scelti(self) -> list[str]:
        return [s.currentText() for s in self.scelte]

    @property
    def nome_scelto(self) -> str:
        return (
            self.nome.text().strip()
            or f"{self.tipo_scelto.etichetta.split(' (')[0]}: {', '.join(self.punti_scelti)}"
        )


class DialogoSerie(QDialog):
    """Una misura frame per frame: la tabella, il salto al frame, l'esportazione in CSV."""

    COLONNE = ("frame", "tempo (ms)", "valore", "unità", "provenienza")
    COLONNE_UNITE = ("camera", "tempo della sessione (ms)", "valore", "unità", "provenienza", "vale")

    def __init__(
        self,
        analisi: Analisi,
        misure: list[str],
        vai: Callable[[int], None],
        genitore=None,
        vai_istante: Callable[[str, float], None] | None = None,
    ):
        super().__init__(genitore)
        self.analisi, self.vai, self.vai_istante = analisi, vai, vai_istante
        self.misure = misure
        self.setWindowTitle("Misura frame per frame")
        misura(self, 640, 520)
        self.scelta = QComboBox()
        self.scelta.addItems(misure)
        self.unite = QCheckBox("tutte le camere, nel tempo della sessione")
        self.unite.setToolTip(
            "Le misure di tutte le camere e, per ogni punto, posizione e velocità su tutto il tratto. "
            "Nella zona comune «vale» la camera che vede il punto più al centro."
        )
        self.unite.setVisible(len(analisi.video_della_sessione) > 1)
        self.unite.toggled.connect(self._unite_cambiato)
        self.tabella = QTableWidget(0, len(self.COLONNE))
        self.tabella.setHorizontalHeaderLabels(self.COLONNE)
        self.tabella.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabella.cellDoubleClicked.connect(self._vai_alla_riga)
        esporta = QPushButton("Esporta CSV…")
        esporta.clicked.connect(self._esporta)
        riga = QHBoxLayout()
        riga.addWidget(self.scelta, 1)
        riga.addWidget(esporta)
        colonna = QVBoxLayout(self)
        colonna.addLayout(riga)
        colonna.addWidget(self.unite)
        colonna.addWidget(QLabel("Doppio clic su una riga per andare al frame."))
        colonna.addWidget(self.tabella)
        self.scelta.currentTextChanged.connect(lambda _testo: self.riempi(self.scelta.currentText()))
        self.riempi(self.scelta.currentText())

    def _unite_cambiato(self, attive: bool) -> None:
        self.scelta.blockSignals(True)
        self.scelta.clear()
        self.scelta.addItems(self.analisi.voci_unite() if attive else self.misure)
        self.scelta.blockSignals(False)
        self.tabella.setColumnCount(len(self.COLONNE_UNITE if attive else self.COLONNE))
        self.tabella.setHorizontalHeaderLabels(self.COLONNE_UNITE if attive else self.COLONNE)
        self.riempi(self.scelta.currentText())

    def riempi(self, nome: str) -> None:
        if self.unite.isChecked():
            righe = self.analisi.serie_unita(nome) if nome else []
            self.tabella.setRowCount(len(righe))
            for r, (t, valore, unita, camera, provenienza, preferito) in enumerate(righe):
                celle = (
                    self.analisi.nome_camera(camera), f"{t * 1000:.3f}", f"{valore:.3f}", unita,
                    str(provenienza), "✓" if preferito else "",
                )  # fmt: skip
                for c, testo in enumerate(celle):
                    voce = QTableWidgetItem(testo)
                    voce.setData(Qt.ItemDataRole.UserRole, (camera, t))
                    self.tabella.setItem(r, c, voce)
            self.tabella.resizeColumnsToContents()
            return
        righe = self.analisi.serie(nome) if nome else []
        self.tabella.setRowCount(len(righe))
        for r, (indice, tempo, valore, unita, provenienza) in enumerate(righe):
            celle = (str(indice + 1), f"{tempo:.3f}", f"{valore:.2f}", unita, str(provenienza))
            for c, testo in enumerate(celle):
                self.tabella.setItem(r, c, QTableWidgetItem(testo))
        self.tabella.resizeColumnsToContents()

    def _vai_alla_riga(self, riga: int, _colonna: int) -> None:
        if self.unite.isChecked():
            if self.vai_istante is not None:
                self.vai_istante(*self.tabella.item(riga, 0).data(Qt.ItemDataRole.UserRole))
            return
        self.vai(int(self.tabella.item(riga, 0).text()) - 1)

    def _esporta(self) -> None:
        nome = self.scelta.currentText()
        proposto = percorso_proposto(
            self.analisi, nome_pulito(nome, "misura") + ".csv"
        )  # «misura: …» ha i due punti
        percorso, _ = QFileDialog.getSaveFileName(self, "Esporta CSV", proposto, "CSV (*.csv)")
        if percorso:
            esporta = self.analisi.esporta_csv_unito if self.unite.isChecked() else self.analisi.esporta_csv
            righe = scrivi_o_avvisa(self, "Esporta CSV", lambda: esporta(nome, Path(percorso)))
            if righe is not None:
                QMessageBox.information(self, "Esportazione", f"{righe} righe salvate in {percorso}")


class DialogoVisibilita(QDialog):
    """Per quanto resta visibile un oggetto dopo l'ultimo frame in cui c'è."""

    def __init__(self, oggetto: str, regola: Visibilita, eventi: list[str], genitore: QWidget | None = None):
        super().__init__(genitore)
        self.setWindowTitle(f"Visibilità: {oggetto}")
        colonna = QVBoxLayout(self)
        colonna.addWidget(
            QLabel(
                "Dopo l'ultimo frame in cui c'è, l'oggetto resta visibile <i>sbiadito</i>: "
                "è solo visualizzazione, non entra nei calcoli."
            )
        )
        self.gruppo = QButtonGroup(self)
        self.scelte: dict[Durata, QRadioButton] = {}
        self.frame = QSpinBox()
        self.frame.setRange(1, 1_000_000)
        self.frame.setSuffix(" frame")
        self.secondi = QDoubleSpinBox()
        self.secondi.setRange(0.001, 3600)
        self.secondi.setDecimals(3)
        self.secondi.setSuffix(" s")
        self.evento = QComboBox()
        self.evento.setEditable(True)
        self.evento.addItems(eventi)
        accanto = {Durata.FRAME: self.frame, Durata.SECONDI: self.secondi, Durata.FINO_A_EVENTO: self.evento}
        for durata in Durata:
            riga = QHBoxLayout()
            scelta = QRadioButton(str(durata))
            self.gruppo.addButton(scelta)
            self.scelte[durata] = scelta
            riga.addWidget(scelta)
            if durata in accanto:
                riga.addWidget(accanto[durata])
            riga.addStretch(1)
            colonna.addLayout(riga)
        self.scelte[regola.durata].setChecked(True)
        if regola.durata is Durata.FRAME:
            self.frame.setValue(int(regola.quantita))
        elif regola.durata is Durata.SECONDI:
            self.secondi.setValue(regola.quantita)
        if regola.evento:
            self.evento.setCurrentText(regola.evento)
        pulsanti = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        pulsanti.accepted.connect(self.accept)
        pulsanti.rejected.connect(self.reject)
        colonna.addWidget(pulsanti)

    @property
    def regola(self) -> Visibilita:
        durata = next(d for d, scelta in self.scelte.items() if scelta.isChecked())
        if durata is Durata.FRAME:
            return Visibilita(durata, float(self.frame.value()))
        if durata is Durata.SECONDI:
            return Visibilita(durata, self.secondi.value())
        if durata is Durata.FINO_A_EVENTO:
            return Visibilita(durata, evento=self.evento.currentText().strip() or None)
        return Visibilita(durata)


def _combo_di(enum, scelta) -> QComboBox:
    combo = QComboBox()
    for valore in enum:
        combo.addItem(str(valore), str(valore))
    combo.setCurrentIndex(list(enum).index(scelta))
    return combo


class DialogoCronometro(QDialog):
    """Nuovo cronometro, o modifica di uno esistente: da dove parte, dove si ferma, come si vede."""

    def __init__(
        self,
        analisi: Analisi,
        eventi: list[str],
        cronometro: Cronometro | None = None,
        genitore: QWidget | None = None,
    ):
        super().__init__(genitore)
        self.analisi, self.originale = analisi, cronometro
        self.setWindowTitle("Modifica cronometro" if cronometro else "Nuovo cronometro")
        if cronometro is None:
            nomi = {c.nome for c in analisi.cronometri}
            nome = next(f"cronometro {n}" for n in range(1, len(nomi) + 2) if f"cronometro {n}" not in nomi)
            cronometro = Cronometro(nome, pts_partenza=analisi.pts_corrente)
        self._di_partenza = cronometro.nome
        self.nome = QLineEdit(proposto(cronometro.nome))

        self.partenza = _combo_di(Partenza, cronometro.partenza)
        self.frame_partenza, riga_frame_partenza = self._scelta_frame(cronometro.pts_partenza)
        self.evento_partenza = self._scelta_evento(eventi, cronometro.evento_partenza)
        self.arrivo = _combo_di(Arrivo, cronometro.arrivo)
        self.frame_arrivo, riga_frame_arrivo = self._scelta_frame(cronometro.pts_arrivo)
        self.evento_arrivo = self._scelta_evento(eventi, cronometro.evento_arrivo)
        self.prima = _combo_di(Prima, cronometro.prima)
        self.dopo = _combo_di(Dopo, cronometro.dopo)
        self.formato = _combo_di(Formato, cronometro.formato)
        self.mostra_frame = QCheckBox("scrivi anche quanti frame sono passati dalla partenza")
        self.mostra_frame.setChecked(cronometro.mostra_frame)
        self.angolo = _combo_di(Angolo, cronometro.angolo)
        self.colore = QComboBox()
        self.colore.addItems(list(COLORI))
        self.colore.setCurrentText(cronometro.colore)

        modulo = QFormLayout(self)
        modulo.addRow("Nome", self.nome)
        modulo.addRow(QLabel("<b>Partenza</b>"))
        modulo.addRow("Parte", self.partenza)
        modulo.addRow("Fotogramma", riga_frame_partenza)
        modulo.addRow("Evento", self.evento_partenza)
        modulo.addRow(QLabel("<b>Arrivo</b>"))
        modulo.addRow("Si ferma", self.arrivo)
        modulo.addRow("Fotogramma", riga_frame_arrivo)
        modulo.addRow("Evento", self.evento_arrivo)
        modulo.addRow(QLabel("<b>Come si vede</b>"))
        modulo.addRow("Prima della partenza", self.prima)
        modulo.addRow("Dopo l'arrivo", self.dopo)
        modulo.addRow("Tempo in", self.formato)
        modulo.addRow(self.mostra_frame)
        modulo.addRow("Posizione", self.angolo)
        modulo.addRow("Colore", self.colore)
        periodo = analisi.periodo_frame_ms
        nota = QLabel(
            f"Un frame di questo video dura {periodo:.2f} ms. Partenza e arrivo cadono su frame interi: "
            f"ogni estremo può essere in ritardo fino a un frame sull'istante vero."
        )
        nota.setWordWrap(True)
        modulo.addRow(nota)
        pulsanti = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        pulsanti.accepted.connect(self.accept)
        pulsanti.rejected.connect(self.reject)
        modulo.addRow(pulsanti)
        # Alta quanto serve al testo: la finestra prende l'altezza prima di sapere quante righe sono.
        nota.ensurePolished()
        margini = modulo.contentsMargins()
        nota.setMinimumHeight(
            nota.heightForWidth(modulo.sizeHint().width() - margini.left() - margini.right())
        )
        self.partenza.currentIndexChanged.connect(self._abilita)
        self.arrivo.currentIndexChanged.connect(self._abilita)
        self._abilita()

    def _scelta_frame(self, pts: int | None) -> tuple[QSpinBox, QWidget]:
        numero = QSpinBox()
        numero.setRange(1, self.analisi.n_frame)
        indice = self.analisi.frame_del_pts(pts)
        numero.setValue((self.analisi.indice if indice is None else indice) + 1)
        qui = QPushButton("questo frame")
        qui.clicked.connect(lambda: numero.setValue(self.analisi.indice + 1))
        riga = QWidget()
        disposizione = QHBoxLayout(riga)
        disposizione.setContentsMargins(0, 0, 0, 0)
        disposizione.addWidget(numero, 1)
        disposizione.addWidget(qui)
        return numero, riga

    @staticmethod
    def _scelta_evento(eventi: list[str], scelto: str | None) -> QComboBox:
        combo = QComboBox()
        combo.setEditable(True)  # anche un evento non ancora segnato, per esempio "sparo"
        combo.addItems(eventi)
        if scelto:
            combo.setCurrentText(scelto)
        return combo

    def _abilita(self) -> None:
        partenza, arrivo = Partenza(self.partenza.currentData()), Arrivo(self.arrivo.currentData())
        self.frame_partenza.parentWidget().setEnabled(partenza is Partenza.FRAME)
        self.evento_partenza.setEnabled(partenza is not Partenza.FRAME)
        self.frame_arrivo.parentWidget().setEnabled(arrivo is Arrivo.FRAME)
        self.evento_arrivo.setEnabled(arrivo is Arrivo.EVENTO)
        self.dopo.setEnabled(arrivo is not Arrivo.MAI)

    @property
    def cronometro(self) -> Cronometro:
        partenza, arrivo = Partenza(self.partenza.currentData()), Arrivo(self.arrivo.currentData())
        pts = self.analisi.video.pts
        return Cronometro(
            nome=scritto(self.nome.text().strip(), self._di_partenza),
            partenza=partenza,
            pts_partenza=int(pts[self.frame_partenza.value() - 1]) if partenza is Partenza.FRAME else None,
            evento_partenza=self.evento_partenza.currentText().strip() or None
            if partenza is not Partenza.FRAME
            else None,
            arrivo=arrivo,
            pts_arrivo=int(pts[self.frame_arrivo.value() - 1]) if arrivo is Arrivo.FRAME else None,
            video_partenza=self.analisi.id_video if partenza is Partenza.FRAME else None,
            video_arrivo=self.analisi.id_video if arrivo is Arrivo.FRAME else None,
            evento_arrivo=self.evento_arrivo.currentText().strip() or None
            if arrivo is Arrivo.EVENTO
            else None,
            prima=Prima(self.prima.currentData()),
            dopo=Dopo(self.dopo.currentData()),
            formato=Formato(self.formato.currentData()),
            mostra_frame=self.mostra_frame.isChecked(),
            angolo=Angolo(self.angolo.currentData()),
            colore=self.colore.currentText(),
        )

    def accept(self) -> None:
        cronometro = self.cronometro
        if (
            cronometro.partenza is Partenza.FRAME
            and cronometro.arrivo is Arrivo.FRAME
            and self.frame_arrivo.value() <= self.frame_partenza.value()
        ):
            QMessageBox.warning(self, "Cronometro", "L'arrivo deve venire dopo la partenza.")
            return
        try:
            self.analisi.imposta_cronometro(cronometro, self.originale.nome if self.originale else None)
        except ValueError as errore:
            QMessageBox.warning(self, "Cronometro", str(errore).capitalize() + ".")
            return
        super().accept()


class DialogoMarker(QDialog):
    """I tipi di marker da riconoscere: adesivi colorati, catarifrangenti, ArUco stampati."""

    def __init__(
        self,
        analisi: Analisi,
        prova: Callable[[list[DefinizioneMarker]], list[Rilevamento] | None],
        genitore: QWidget | None = None,
    ):
        super().__init__(genitore)
        self.setWindowTitle("Marker da riconoscere")
        self.analisi, self._prova = analisi, prova
        self.definizioni = analisi.definizioni_marker
        self._corrente: int | None = None

        self.elenco = QListWidget()
        self.elenco.currentRowChanged.connect(self._scelta)
        sinistra = QVBoxLayout()
        sinistra.addWidget(self.elenco, 1)
        riga = QHBoxLayout()
        for testo, azione in (("Nuovo", self._nuovo), ("Togli", self._togli)):
            pulsante = QPushButton(testo)
            pulsante.clicked.connect(azione)
            riga.addWidget(pulsante)
        sinistra.addLayout(riga)

        self.nome = QLineEdit()
        self.tipo = QComboBox()
        for tipo in TipoMarker:
            self.tipo.addItem(str(tipo), str(tipo))
        self.tipo.currentIndexChanged.connect(self._tipo_cambiato)
        self.pagine = QStackedWidget()
        self.pagine.addWidget(self._pagina_colore())
        self.pagine.addWidget(self._pagina_luminoso())
        self.pagine.addWidget(self._pagina_aruco())
        self.area_minima, self.area_massima = QSpinBox(), QSpinBox()
        for casella in (self.area_minima, self.area_massima):
            casella.setRange(1, 1_000_000)
            casella.setSuffix(" px")
        self.rotondita = QDoubleSpinBox()
        self.rotondita.setRange(0.0, 1.0)
        self.rotondita.setSingleStep(0.05)
        self.rotondita.setToolTip(
            "1 = cerchio perfetto. Un disco vale circa 0,85, un quadrato 0,64. Se il marker si perde "
            "quando è mosso (allungato), abbassala."
        )
        self.forma = QWidget()
        modulo_forma = QFormLayout(self.forma)
        modulo_forma.setContentsMargins(0, 0, 0, 0)
        modulo_forma.addRow("Area minima", self.area_minima)
        modulo_forma.addRow("Area massima", self.area_massima)
        modulo_forma.addRow("Rotondità minima", self.rotondita)
        self.editor = QWidget()
        modulo = QFormLayout(self.editor)
        modulo.addRow("Nome", self.nome)
        modulo.addRow("Tipo", self.tipo)
        modulo.addRow(self.pagine)
        modulo.addRow(self.forma)

        self.esito_prova = QLabel()
        self.esito_prova.setWordWrap(True)
        prova_pulsante = QPushButton("Prova sul frame corrente")
        prova_pulsante.clicked.connect(self._prova_sul_frame)
        destra = QVBoxLayout()
        destra.addWidget(self.editor, 1)
        destra.addWidget(prova_pulsante)
        destra.addWidget(self.esito_prova)

        corpo = QHBoxLayout()
        corpo.addLayout(sinistra, 1)
        corpo.addLayout(destra, 2)
        colonna = QVBoxLayout(self)
        colonna.addWidget(
            QLabel(
                "Il centro di ogni marker si calcola con precisione subpixel. Un tap vicino a un marker "
                "si aggancia al suo centro; «Segui» da un marker segue il marker."
            )
        )
        colonna.addLayout(corpo, 1)
        pulsanti = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        pulsanti.accepted.connect(self.accept)
        pulsanti.rejected.connect(self.reject)
        colonna.addWidget(pulsanti)
        misura(self, 760, 520)
        self._riempi_elenco()
        self.elenco.setCurrentRow(0 if self.definizioni else -1)
        self.editor.setEnabled(bool(self.definizioni))

    # ------------------------------------------------------------------- pagine per tipo

    def _pagina_colore(self) -> QWidget:
        pagina = QWidget()
        modulo = QFormLayout(pagina)
        modulo.setContentsMargins(0, 0, 0, 0)
        self.tinta = QComboBox()
        for nome, intervallo in TINTE.items():
            self.tinta.addItem(nome, list(intervallo))
        self.saturazione, self.luminosita = QSpinBox(), QSpinBox()
        for casella in (self.saturazione, self.luminosita):
            casella.setRange(0, 255)
        modulo.addRow("Colore", self.tinta)
        modulo.addRow("Saturazione minima", self.saturazione)
        modulo.addRow("Luminosità minima", self.luminosita)
        return pagina

    def _pagina_luminoso(self) -> QWidget:
        pagina = QWidget()
        modulo = QFormLayout(pagina)
        modulo.setContentsMargins(0, 0, 0, 0)
        self.soglia = QSpinBox()
        self.soglia.setRange(1, 255)
        modulo.addRow("Soglia di luminosità", self.soglia)
        return pagina

    def _pagina_aruco(self) -> QWidget:
        pagina = QWidget()
        colonna = QVBoxLayout(pagina)
        colonna.setContentsMargins(0, 0, 0, 0)
        riga = QHBoxLayout()
        self.dizionario = QComboBox()
        self.dizionario.addItems(DIZIONARI_ARUCO)
        riga.addWidget(QLabel("Dizionario"))
        riga.addWidget(self.dizionario, 1)
        colonna.addLayout(riga)
        colonna.addWidget(QLabel("Codice → punto (riconosciuto da solo in tutto il video)"))
        self.codici = QTableWidget(0, 2)
        self.codici.setHorizontalHeaderLabels(["codice", "punto"])
        self.codici.horizontalHeader().setStretchLastSection(True)
        colonna.addWidget(self.codici, 1)
        riga = QHBoxLayout()
        for testo, azione in (
            ("Aggiungi codice", lambda: self._aggiungi_codice()),
            ("Togli codice", self._togli_codice),
        ):
            pulsante = QPushButton(testo)
            pulsante.clicked.connect(azione)
            riga.addWidget(pulsante)
        colonna.addLayout(riga)
        riga = QHBoxLayout()
        self.lato_stampa = QDoubleSpinBox()
        self.lato_stampa.setRange(10, 180)
        self.lato_stampa.setValue(50)
        self.lato_stampa.setSuffix(" mm")
        stampa = QPushButton("Foglio da stampare…")
        stampa.clicked.connect(self._foglio_da_stampare)
        riga.addWidget(QLabel("Lato"))
        riga.addWidget(self.lato_stampa)
        riga.addWidget(stampa, 1)
        colonna.addLayout(riga)
        return pagina

    def _aggiungi_codice(self, codice: int | None = None, punto: str | None = None) -> None:
        riga = self.codici.rowCount()
        self.codici.insertRow(riga)
        numero = QSpinBox()
        numero.setRange(0, 999)
        usati = {self.codici.cellWidget(r, 0).value() for r in range(riga)}
        numero.setValue(codice if codice is not None else next(c for c in range(1000) if c not in usati))
        scelta = QComboBox()
        scelta.addItems(self.analisi.tutti_i_punti)
        if punto:
            scelta.setCurrentText(punto)
        self.codici.setCellWidget(riga, 0, numero)
        self.codici.setCellWidget(riga, 1, scelta)

    def _togli_codice(self) -> None:
        if self.codici.currentRow() >= 0:
            self.codici.removeRow(self.codici.currentRow())

    # ------------------------------------------------------------------- elenco e editor

    def _riempi_elenco(self) -> None:
        self.elenco.blockSignals(True)
        self.elenco.clear()
        for definizione in self.definizioni:
            self.elenco.addItem(f"{definizione.nome}  ({definizione.tipo})")
        self.elenco.blockSignals(False)

    def _tipo_cambiato(self) -> None:
        tipo = TipoMarker(self.tipo.currentData())
        self.pagine.setCurrentIndex(list(TipoMarker).index(tipo))
        self.forma.setVisible(tipo is not TipoMarker.ARUCO)

    def _carica(self, definizione: DefinizioneMarker) -> None:
        self.nome.setText(definizione.nome)
        self.tipo.setCurrentIndex(list(TipoMarker).index(definizione.tipo))
        indice = self.tinta.findData(list(definizione.tinta))
        if indice < 0:
            self.tinta.addItem(
                f"personalizzato {definizione.tinta[0]}-{definizione.tinta[1]}", list(definizione.tinta)
            )
            indice = self.tinta.count() - 1
        self.tinta.setCurrentIndex(indice)
        self.saturazione.setValue(definizione.saturazione_minima)
        self.luminosita.setValue(definizione.luminosita_minima)
        self.soglia.setValue(definizione.soglia_luminosa)
        self.area_minima.setValue(definizione.area_minima)
        self.area_massima.setValue(definizione.area_massima)
        self.rotondita.setValue(definizione.rotondita_minima)
        self.dizionario.setCurrentText(definizione.dizionario)
        self.codici.setRowCount(0)
        for codice, punto in sorted(definizione.punti_per_codice.items()):
            self._aggiungi_codice(codice, punto)
        self._tipo_cambiato()

    def _letta(self) -> DefinizioneMarker:
        """La definizione come la mostra l'editor."""
        codici = {
            self.codici.cellWidget(r, 0).value(): self.codici.cellWidget(r, 1).currentText()
            for r in range(self.codici.rowCount())
        }
        return DefinizioneMarker(
            nome=self.nome.text().strip(),
            tipo=TipoMarker(self.tipo.currentData()),
            tinta=tuple(self.tinta.currentData()),
            saturazione_minima=self.saturazione.value(),
            luminosita_minima=self.luminosita.value(),
            soglia_luminosa=self.soglia.value(),
            area_minima=self.area_minima.value(),
            area_massima=self.area_massima.value(),
            rotondita_minima=round(self.rotondita.value(), 2),
            dizionario=self.dizionario.currentText(),
            punti_per_codice=codici,
        )

    def _salva_corrente(self) -> None:
        if self._corrente is not None and self._corrente < len(self.definizioni):
            self.definizioni[self._corrente] = self._letta()
            voce = self.elenco.item(self._corrente)
            voce.setText(
                f"{self.definizioni[self._corrente].nome}  ({self.definizioni[self._corrente].tipo})"
            )

    def _scelta(self, riga: int) -> None:
        self._salva_corrente()
        self._corrente = riga if riga >= 0 else None
        self.editor.setEnabled(self._corrente is not None)
        if self._corrente is not None:
            self._carica(self.definizioni[riga])

    def _nuovo(self) -> None:
        self._salva_corrente()
        nomi = {d.nome for d in self.definizioni}
        nome = next(f"marker {n}" for n in range(1, len(nomi) + 2) if f"marker {n}" not in nomi)
        self.definizioni.append(DefinizioneMarker(nome, TipoMarker.COLORE))
        self._corrente = None
        self._riempi_elenco()
        self.elenco.setCurrentRow(len(self.definizioni) - 1)

    def _togli(self) -> None:
        riga = self.elenco.currentRow()
        if riga < 0:
            return
        del self.definizioni[riga]
        self._corrente = None
        self._riempi_elenco()
        self.elenco.setCurrentRow(min(riga, len(self.definizioni) - 1))

    # ------------------------------------------------------------------- prova, stampa, conferma

    def _prova_sul_frame(self) -> None:
        self._salva_corrente()
        trovati = self._prova(self.definizioni)
        if trovati is None:
            self.esito_prova.setText("Aspetta l'originale del frame, poi riprova.")
            return
        conteggi = {d.nome: 0 for d in self.definizioni}
        for rilevamento in trovati:
            conteggi[rilevamento.definizione] += 1
        self.esito_prova.setText(
            "Nel frame corrente: " + ", ".join(f"«{n}» {c}" for n, c in conteggi.items())
            if conteggi
            else "Nessun marker definito."
        )

    def _foglio_da_stampare(self) -> None:
        self._salva_corrente()
        codici = sorted(
            {self.codici.cellWidget(r, 0).value() for r in range(self.codici.rowCount())}
        ) or list(range(9))
        percorso, _ = QFileDialog.getSaveFileName(
            self, "Foglio ArUco", percorso_proposto(None, "aruco.png"), "Immagine PNG (*.png)"
        )
        if not percorso:
            return
        salvati = scrivi_o_avvisa(
            self,
            "Foglio ArUco",
            lambda: salva_foglio_aruco(
                Path(percorso), self.dizionario.currentText(), codici, self.lato_stampa.value()
            ),
        )
        if salvati is None:
            return
        self.esito_prova.setText(
            f"Salvati {len(salvati)} fogli A4 a 300 dpi: stampali al 100 %, senza adattare alla pagina."
        )

    def accept(self) -> None:
        self._salva_corrente()
        try:
            self.analisi.imposta_marker(self.definizioni)
        except ValueError as errore:
            QMessageBox.warning(self, "Marker", str(errore).capitalize() + ".")
            return
        super().accept()


def salva_foglio_aruco(
    percorso: Path, dizionario: str, codici: list[int], lato_mm: float, dpi: int = 300
) -> list[Path]:
    """Salva i fogli A4 con i marker ArUco, con la risoluzione scritta nel PNG per stampare in scala."""
    pagine = foglio_aruco(dizionario, codici, lato_mm, dpi)
    salvati = []
    for n, pagina in enumerate(pagine, start=1):
        destinazione = percorso if len(pagine) == 1 else percorso.with_stem(f"{percorso.stem}_{n}")
        altezza, larghezza = pagina.shape
        immagine = QImage(pagina.data, larghezza, altezza, larghezza, QImage.Format.Format_Grayscale8).copy()
        punti_per_metro = round(dpi / 0.0254)
        immagine.setDotsPerMeterX(punti_per_metro)
        immagine.setDotsPerMeterY(punti_per_metro)
        if not immagine.save(str(destinazione)):
            raise OSError(f"non riesco a scrivere {destinazione}")
        salvati.append(destinazione)
    return salvati


def _a_qdate(giorno: date) -> QDate:
    return QDate(giorno.year, giorno.month, giorno.day)


def _da_qdate(giorno: QDate) -> date:
    return date(giorno.year(), giorno.month(), giorno.day())


class DialogoMisuraAtleta(QDialog):
    """Una misura nuova per l'anagrafica: grandezza, valore, unità, data e come è stata presa."""

    def __init__(self, grandezze: list[str], genitore: QWidget | None = None):
        super().__init__(genitore)
        self.setWindowTitle("Nuova misura")
        self.grandezza = QComboBox()
        self.grandezza.setEditable(True)  # anche grandezze libere: un test, una circonferenza…
        self.grandezza.addItems(list(dict.fromkeys([*GRANDEZZE_NOTE, *grandezze])))
        self.valore = QDoubleSpinBox()
        self.valore.setRange(0, 1_000_000)
        self.valore.setDecimals(3)
        self.unita = QLineEdit()
        self.data = QDateEdit(_a_qdate(date.today()))
        self.data.setCalendarPopup(True)
        self.data.setDisplayFormat("dd/MM/yyyy")
        self.metodo = QLineEdit()
        self.metodo.setPlaceholderText("bilancia, stadiometro, dichiarata dall'atleta…")
        self.nota = QLineEdit()
        self.significato = QLabel()
        self.significato.setWordWrap(True)
        modulo = QFormLayout(self)
        modulo.addRow("Grandezza", self.grandezza)
        modulo.addRow(self.significato)
        modulo.addRow("Valore", self.valore)
        modulo.addRow("Unità", self.unita)
        modulo.addRow("Data", self.data)
        modulo.addRow("Come", self.metodo)
        modulo.addRow("Nota", self.nota)
        pulsanti = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        pulsanti.accepted.connect(self.accept)
        pulsanti.rejected.connect(self.reject)
        modulo.addRow(pulsanti)
        self.grandezza.currentTextChanged.connect(
            lambda _testo: self._grandezza_cambiata(self.grandezza.currentText())
        )
        self._grandezza_cambiata(self.grandezza.currentText())

    def _grandezza_cambiata(self, nome: str) -> None:
        nota = GRANDEZZE_NOTE.get(nome.strip())
        self.unita.setReadOnly(nota is not None)  # le grandezze note hanno l'unità fissata
        if nota is not None:
            self.unita.setText(nota.unita)
        self.significato.setText(f"<small>{nota.descrizione}</small>" if nota else "")

    @property
    def misura(self) -> MisuraAtleta:
        return MisuraAtleta(
            self.grandezza.currentText().strip(), self.valore.value(), self.unita.text().strip(),
            _da_qdate(self.data.date()), metodo=self.metodo.text().strip(), nota=self.nota.text().strip(),
        )  # fmt: skip

    def accept(self) -> None:
        if not self.grandezza.currentText().strip() or not self.unita.text().strip():
            QMessageBox.warning(self, "Misura", "Servono la grandezza e la sua unità.")
            return
        super().accept()


class DialogoAnagrafica(QDialog):
    """Gli atleti e le loro misure. Ogni modifica si salva subito nell'anagrafica."""

    SESSI = (("non indicato", None), ("F", "F"), ("M", "M"))
    COLONNE = ("grandezza", "valore", "unità", "data", "come", "nota")

    def __init__(self, cartella: Path | None, id_corrente: str | None, genitore: QWidget | None = None):
        super().__init__(genitore)
        self.setWindowTitle("Anagrafica atleti")
        self.cartella = cartella
        self.scelto: Atleta | None = None
        """L'atleta da usare nella sessione, se il coach l'ha scelto."""
        self.atleti = elenca_atleti(cartella)
        self._corrente: Atleta | None = None

        self.elenco = QListWidget()
        self.elenco.currentRowChanged.connect(self._scelta)
        sinistra = QVBoxLayout()
        sinistra.addWidget(self.elenco, 1)
        riga = QHBoxLayout()
        for testo, azione in (("Nuovo", self._nuovo), ("Elimina", self._elimina)):
            pulsante = QPushButton(testo)
            pulsante.clicked.connect(azione)
            riga.addWidget(pulsante)
        sinistra.addLayout(riga)
        self.da_dok = QPushButton("Carica da Dok…")
        self.da_dok.setToolTip(
            "Gli atleti della squadra dal cloud di Tekna Dok, con le loro misure: si copiano qui. "
            "Tekna Lab non scrive niente in Dok."
        )
        self.da_dok.clicked.connect(self._carica_da_dok)
        sinistra.addWidget(self.da_dok)

        self.nome = QLineEdit()
        self.nome.editingFinished.connect(self._salva_corrente)
        self.riga_dok = QWidget()
        in_riga = QHBoxLayout(self.riga_dok)
        in_riga.setContentsMargins(0, 0, 0, 0)
        self.testo_dok = QLabel()
        in_riga.addWidget(self.testo_dok, 1)
        self.aggiorna_dok = QPushButton("Aggiorna da Dok")
        self.aggiorna_dok.setToolTip("Riscarica da Dok nome, gruppo e le misure nuove di questo atleta")
        self.aggiorna_dok.clicked.connect(self._aggiorna_da_dok)
        in_riga.addWidget(self.aggiorna_dok)
        self.etichetta_dok = QLabel("Da Dok")
        self.ha_nascita = QCheckBox("data di nascita")
        self.nascita = QDateEdit()
        self.nascita.setCalendarPopup(True)
        self.nascita.setDisplayFormat("dd/MM/yyyy")
        self.ha_nascita.toggled.connect(self.nascita.setEnabled)
        self.ha_nascita.toggled.connect(lambda _: self._salva_corrente())
        self.nascita.dateChanged.connect(lambda _: self._salva_corrente())
        self.sesso = QComboBox()
        for testo, valore in self.SESSI:
            self.sesso.addItem(testo, valore)
        self.sesso.setToolTip("Serve per esempio a proporre il modello di de Leva giusto.")
        self.sesso.currentIndexChanged.connect(lambda _: self._salva_corrente())
        self.note = QLineEdit()
        self.note.editingFinished.connect(self._salva_corrente)
        self.misure = QTableWidget(0, len(self.COLONNE))
        self.misure.setHorizontalHeaderLabels(self.COLONNE)
        self.misure.horizontalHeader().setStretchLastSection(True)
        self.misure.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.misure.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        riga_misure = QHBoxLayout()
        for testo, azione in (
            ("Aggiungi misura…", self._aggiungi_misura),
            ("Togli misura", self._togli_misura),
        ):
            pulsante = QPushButton(testo)
            pulsante.clicked.connect(azione)
            riga_misure.addWidget(pulsante)
        self.dettagli = QWidget()
        modulo = QFormLayout(self.dettagli)
        modulo.addRow("Nome", self.nome)
        modulo.addRow(self.etichetta_dok, self.riga_dok)
        riga_nascita = QHBoxLayout()
        riga_nascita.addWidget(self.ha_nascita)
        riga_nascita.addWidget(self.nascita, 1)
        modulo.addRow(riga_nascita)
        modulo.addRow("Sesso", self.sesso)
        modulo.addRow("Note", self.note)
        modulo.addRow(QLabel("<b>Misure</b> (non si sovrascrivono: si aggiungono con la loro data)"))
        modulo.addRow(self.misure)
        modulo.addRow(riga_misure)

        corpo = QHBoxLayout()
        corpo.addLayout(sinistra, 1)
        corpo.addWidget(self.dettagli, 3)
        colonna = QVBoxLayout(self)
        colonna.addWidget(
            QLabel(
                "<small>Dati personali: restano su questo computer, nella cartella dati dell'utente, "
                "mai nel repository. Gli atleti da Dok sono una copia: «Aggiorna da Dok» la "
                "rinfresca.</small>"
            )
        )
        colonna.addLayout(corpo, 1)
        self.esito = QLabel()
        self.esito.setWordWrap(True)
        colonna.addWidget(self.esito)
        pulsanti = QDialogButtonBox()
        self.usa = pulsanti.addButton("Usa per questa sessione", QDialogButtonBox.ButtonRole.AcceptRole)
        self.usa.clicked.connect(self._usa)
        pulsanti.addButton(QDialogButtonBox.StandardButton.Close).clicked.connect(self.reject)
        colonna.addWidget(pulsanti)
        misura(self, 820, 520)
        self._riempi_elenco()
        indice = next((i for i, a in enumerate(self.atleti) if a.id == id_corrente), 0 if self.atleti else -1)
        self.elenco.setCurrentRow(indice)
        self.dettagli.setEnabled(indice >= 0)
        self.usa.setEnabled(indice >= 0)

    def _riempi_elenco(self) -> None:
        self.elenco.blockSignals(True)
        self.elenco.clear()
        for atleta in self.atleti:
            self.elenco.addItem(nome_in_elenco(atleta))
        self.elenco.blockSignals(False)

    def _carica(self, atleta: Atleta) -> None:
        self._corrente = None  # durante il caricamento i segnali non devono salvare
        self.nome.setText(atleta.nome)
        self.ha_nascita.setChecked(atleta.data_di_nascita is not None)
        self.nascita.setEnabled(atleta.data_di_nascita is not None)
        self.nascita.setDate(_a_qdate(atleta.data_di_nascita or date(2008, 1, 1)))
        self.sesso.setCurrentIndex(next(i for i, (_, v) in enumerate(self.SESSI) if v == atleta.sesso))
        self.note.setText(atleta.note)
        collegato = atleta.dok is not None
        self.etichetta_dok.setVisible(collegato)
        self.riga_dok.setVisible(collegato)
        if collegato:
            copiato = "" if atleta.dok.copiato is None else f" · copiato il {atleta.dok.copiato:%d/%m/%Y}"
            parti = [f"codice {atleta.dok.codice}" if atleta.dok.codice else "", atleta.dok.gruppo]
            self.testo_dok.setText(" · ".join(p for p in parti if p) + copiato)
        self._corrente = atleta
        self._riempi_misure()

    def _riempi_misure(self) -> None:
        misure = sorted(self._corrente.misure, key=lambda m: (m.grandezza, m.data)) if self._corrente else []
        self.misure.setRowCount(len(misure))
        for riga, m in enumerate(misure):
            valori = (
                m.grandezza,
                f"{m.valore:g}",
                m.unita,
                m.data.strftime("%d/%m/%Y"),
                m.metodo,
                Dato(m.nota),
            )
            for colonna, testo in enumerate(valori):
                voce = QTableWidgetItem(testo)
                voce.setData(Qt.ItemDataRole.UserRole, m)
                self.misure.setItem(riga, colonna, voce)
        self.misure.resizeColumnsToContents()

    def _salva_corrente(self) -> None:
        atleta = self._corrente
        if atleta is None:
            return
        atleta.nome = self.nome.text().strip() or atleta.nome
        atleta.data_di_nascita = _da_qdate(self.nascita.date()) if self.ha_nascita.isChecked() else None
        atleta.sesso = self.sesso.currentData()
        atleta.note = self.note.text().strip()
        salva_atleta(atleta, self.cartella)
        voce = self.elenco.item(self.atleti.index(atleta))
        if voce is not None:
            voce.setText(nome_in_elenco(atleta))

    def _scelta(self, riga: int) -> None:
        self._salva_corrente()
        self.dettagli.setEnabled(riga >= 0)
        self.usa.setEnabled(riga >= 0)
        if riga >= 0:
            self._carica(self.atleti[riga])

    def _nuovo(self) -> None:
        self._salva_corrente()
        atleta = Atleta(nuovo_id(), "Nuovo atleta")
        salva_atleta(atleta, self.cartella)
        self.atleti.append(atleta)
        self._corrente = None
        self._riempi_elenco()
        self.elenco.setCurrentRow(len(self.atleti) - 1)
        self.nome.setFocus()
        self.nome.selectAll()

    def _elimina(self) -> None:
        atleta = self._corrente
        if atleta is None:
            return
        risposta = QMessageBox.question(
            self, "Elimina atleta",
            f"Eliminare «{atleta.nome}» e tutte le sue misure dall'anagrafica? Non si può annullare. "
            "Le sessioni che lo usano tengono la loro copia di massa e statura.",
        )  # fmt: skip
        if risposta != QMessageBox.StandardButton.Yes:
            return
        elimina_atleta(atleta.id, self.cartella)
        riga = self.atleti.index(atleta)
        self.atleti.remove(atleta)
        self._corrente = None
        self._riempi_elenco()
        self.elenco.setCurrentRow(min(riga, len(self.atleti) - 1))

    def _aggiungi_misura(self) -> None:
        if self._corrente is None:
            return
        dialogo = DialogoMisuraAtleta(sorted({m.grandezza for m in self._corrente.misure}), self)
        if dialogo.exec():
            self.aggiungi_misura(dialogo.misura)

    def aggiungi_misura(self, misura: MisuraAtleta) -> None:
        try:
            self._corrente.aggiungi(misura)
        except ValueError as errore:
            QMessageBox.warning(self, "Misura", str(errore).capitalize() + ".")
            return
        self._salva_corrente()
        self._riempi_misure()

    def _togli_misura(self) -> None:
        voce = self.misure.item(self.misure.currentRow(), 0) if self.misure.currentRow() >= 0 else None
        if voce is None or self._corrente is None:
            return
        self._corrente.misure.remove(voce.data(Qt.ItemDataRole.UserRole))
        self._salva_corrente()
        self._riempi_misure()

    def _usa(self) -> None:
        self._salva_corrente()
        self.scelto = self._corrente
        self.accept()

    def _ricarica(self, scegli: str | None) -> None:
        """Rilegge l'anagrafica dal disco (dopo una copia da Dok) e sceglie quell'atleta."""
        self.atleti = elenca_atleti(self.cartella)
        self._corrente = None
        self._riempi_elenco()
        indice = next((i for i, a in enumerate(self.atleti) if a.id == scegli), 0 if self.atleti else -1)
        self.elenco.setCurrentRow(indice)
        self._scelta(indice)

    def _carica_da_dok(self) -> None:
        """«Carica da Dok…»: si entra (la prima volta), si spuntano gli atleti, si copiano qui."""
        self._salva_corrente()
        dialogo = DialogoCaricaDaDok(dok_app.cliente_dok(), self.atleti, self.cartella, self)
        dialogo.exec()
        if not dialogo.caricati:  # anche se si è chiusa dopo un errore: quelli salvati si vedono
            return
        self._ricarica(dialogo.caricati[0].id)
        self.esito.setText(dialogo.riassunto + ".")

    def _aggiorna_da_dok(self) -> None:
        """Riscarica da Dok l'atleta scelto: nome, gruppo e misure (le nuove si aggiungono, quelle che in Dok
        non contano più si tolgono). Se in Dok non c'è più, chiede se togliere la sua copia da qui."""
        atleta = self._corrente
        if atleta is None or atleta.dok is None:
            return
        self._salva_corrente()
        cliente = dok_app.cliente_dok()
        trovato, letta = None, None
        try:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                dentro = cliente.riprendi() is not None
            finally:
                QApplication.restoreOverrideCursor()
            if not dentro:
                entra = DialogoCaricaDaDok(cliente, self.atleti, self.cartella, self, solo_entra=True)
                if not entra.exec():
                    return
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                squadre = sorted(cliente.squadre(), key=lambda s: s.nome != atleta.dok.squadra)
                for squadra in squadre:
                    letta = cliente.leggi_squadra(squadra)
                    trovato = next((a for a in letta.atleti if a.id == atleta.dok.id), None)
                    if trovato is not None:
                        break
            finally:
                QApplication.restoreOverrideCursor()
        except ErroreDok as errore:
            QMessageBox.warning(self, "Aggiorna da Dok", str(errore))
            return
        if not squadre:
            QMessageBox.warning(
                self, "Aggiorna da Dok", "Questo account non è nello staff di nessuna squadra di Dok."
            )
            return
        if trovato is None or letta is None:
            self._non_c_e_piu(atleta)
            return
        copia = copia_da_dok(
            trovato, letta.misure.get(trovato.id, []), letta.squadra, date.today(), atleta, nuovo_id
        )
        salva_atleta(copia.atleta, self.cartella)
        self._ricarica(copia.atleta.id)
        testo = f"{copia.atleta.nome} aggiornato da Dok: {copia.nuove} "
        testo += "misura nuova" if copia.nuove == 1 else "misure nuove"
        if copia.tolte:
            tolte = "1 tolta" if copia.tolte == 1 else f"{copia.tolte} tolte"
            testo += f", {tolte} perché in Dok non {'conta' if copia.tolte == 1 else 'contano'} più"
        self.esito.setText(testo + ".")

    def _non_c_e_piu(self, atleta: Atleta) -> None:
        """L'atleta non è più in Dok: non più attivo, cancellato, o senza consenso. La copia resta, a meno che
        il coach non chieda di toglierla."""
        domanda = QMessageBox(
            QMessageBox.Icon.Question,
            "Aggiorna da Dok",
            f"In Dok «{atleta.nome}» non c'è più: forse non è più attivo, è stato cancellato o non ha più il "
            "consenso.\n\nVuoi togliere la sua copia da questo PC, con le sue misure? Non si può annullare. "
            "Le sessioni che lo usano tengono la loro copia di massa e statura.",
            parent=self,
        )
        togli = domanda.addButton("Togli da questo PC", QMessageBox.ButtonRole.DestructiveRole)
        tieni = domanda.addButton("Tieni", QMessageBox.ButtonRole.RejectRole)
        domanda.setDefaultButton(tieni)
        domanda.exec()
        if domanda.clickedButton() is not togli:
            self.esito.setText(f"«{atleta.nome}» non è più in Dok: la copia sul PC resta com'è.")
            return
        elimina_atleta(atleta.id, self.cartella)
        self._ricarica(None)
        self.esito.setText("La copia è stata tolta da questo PC.")

    def reject(self) -> None:
        self._salva_corrente()
        super().reject()


def nome_in_elenco(atleta: Atleta) -> str:
    """Nell'elenco dell'anagrafica: il nome e, se è una copia da Dok, il segno «Dok» con il suo codice."""
    if atleta.dok is None:
        return Dato(atleta.nome)
    return f"{atleta.nome}   ·  Dok {atleta.dok.codice}".rstrip()


SPIEGAZIONE_ORIGINE = {
    OrigineTimestamp.DISPOSITIVO: "marcato dal sensore quando misura: il caso migliore",
    OrigineTimestamp.RICEZIONE: "marcato da chi riceve (PC, telefono): ritardo variabile, +10 ms",
    OrigineTimestamp.RICOSTRUITO: "campione × periodo nominale: accumula errore se la frequenza è diversa",
}


class DialogoImportaSegnale(QDialog):
    """Un file di segnale (CSV, TXT): come leggerlo. La proposta automatica va controllata."""

    def __init__(
        self,
        percorso: Path,
        id_sorgente: str,
        cartella_profili: Path | None = None,
        genitore: QWidget | None = None,
    ):
        super().__init__(genitore)
        self.setWindowTitle(f"Importa segnale: {Path(percorso).name}")
        self.percorso, self.id_sorgente, self.cartella_profili = Path(percorso), id_sorgente, cartella_profili
        self.risultato: RisultatoSegnale | None = None
        self.anteprima = leggi_anteprima(self.percorso)

        self.separatore = QComboBox()
        for simbolo, nome in SEPARATORI.items():
            self.separatore.addItem(nome, simbolo)
        self.intestazione = QSpinBox()
        self.intestazione.setRange(1, 200)
        self.intestazione.setPrefix("riga ")
        self.decimale = QComboBox()
        self.decimale.addItem("punto", ".")
        self.decimale.addItem("virgola", ",")
        self.profilo = QComboBox()
        self.profili = elenca_profili(cartella_profili)
        self.profilo.addItem("— proposta dall'intestazione —", None)
        for nome in self.profili:
            self.profilo.addItem(nome, nome)
        self.tabella = QTableWidget()
        self.tabella.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabella.setMaximumHeight(170)
        self.tempo = QComboBox()
        self.formato = QComboBox()
        for formato in FormatoTempo:
            self.formato.addItem(str(formato), str(formato))
        self.origine = QComboBox()
        for origine in OrigineTimestamp:
            self.origine.addItem(str(origine), str(origine))
        self.spiegazione = QLabel()
        self.spiegazione.setWordWrap(True)
        self.frequenza = QDoubleSpinBox()
        self.frequenza.setRange(0, 100_000)
        self.frequenza.setDecimals(2)
        self.frequenza.setSuffix(" Hz")
        self.frequenza.setSpecialValueText("non dichiarata")
        self.dispositivo = QLineEdit()
        self.dispositivo.setPlaceholderText("per esempio: WitMotion WT901BLECL, sul sacro")
        self.canali = QTableWidget(0, 5)
        self.canali.setHorizontalHeaderLabels(["usa", "colonna", "nome", "unità nel file", "asse"])
        self.canali.horizontalHeader().setStretchLastSection(True)

        modulo = QFormLayout()
        riga = QHBoxLayout()
        riga.addWidget(QLabel("separatore"))
        riga.addWidget(self.separatore)
        riga.addWidget(QLabel("nomi delle colonne in"))
        riga.addWidget(self.intestazione)
        riga.addWidget(QLabel("decimali con la"))
        riga.addWidget(self.decimale)
        riga.addStretch(1)
        modulo.addRow("Testo", riga)
        riga_profilo = QHBoxLayout()
        riga_profilo.addWidget(self.profilo, 1)
        salva = QPushButton("Salva come profilo…")
        salva.clicked.connect(self._salva_profilo)
        riga_profilo.addWidget(salva)
        modulo.addRow("Profilo", riga_profilo)
        modulo.addRow(self.tabella)
        modulo.addRow("Tempo", self.tempo)
        modulo.addRow("Formato", self.formato)
        modulo.addRow("Origine", self.origine)
        modulo.addRow(self.spiegazione)
        modulo.addRow("Frequenza", self.frequenza)
        modulo.addRow("Dispositivo", self.dispositivo)
        modulo.addRow(QLabel("<b>Canali</b> (i valori si convertono nel Sistema Internazionale)"))
        modulo.addRow(self.canali)
        pulsanti = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        pulsanti.accepted.connect(self.accept)
        pulsanti.rejected.connect(self.reject)
        modulo.addRow(pulsanti)
        self.setLayout(modulo)
        misura(self, 900, 760)

        self.origine.currentIndexChanged.connect(self._origine_cambiata)
        self._mostra_anteprima()
        self._applica(proponi_mappa(self.anteprima))
        self.separatore.currentIndexChanged.connect(self._rileggi)
        self.intestazione.valueChanged.connect(self._rileggi)
        self.profilo.currentIndexChanged.connect(self._profilo_scelto)

    # ------------------------------------------------------------------- lettura

    def _rileggi(self) -> None:
        self.anteprima = leggi_anteprima(
            self.percorso, self.separatore.currentData(), self.intestazione.value() - 1
        )
        self._mostra_anteprima()
        self._applica(proponi_mappa(self.anteprima))

    def _mostra_anteprima(self) -> None:
        a = self.anteprima
        for combo, valore in ((self.separatore, a.separatore), (self.decimale, a.decimale)):
            combo.blockSignals(True)
            combo.setCurrentIndex(max(combo.findData(valore), 0))
            combo.blockSignals(False)
        self.intestazione.blockSignals(True)
        self.intestazione.setValue(a.riga_intestazione + 1)
        self.intestazione.blockSignals(False)
        self.tabella.setColumnCount(len(a.colonne))
        self.tabella.setHorizontalHeaderLabels(a.colonne)
        self.tabella.setRowCount(min(len(a.esempi), 8))
        for r, riga in enumerate(a.esempi[:8]):
            for c, valore in enumerate(riga[: len(a.colonne)]):
                self.tabella.setItem(r, c, QTableWidgetItem(valore))
        self.tabella.resizeColumnsToContents()

    def _applica(self, mappa: MappaCSV) -> None:
        colonne = self.anteprima.colonne
        self.tempo.clear()
        self.tempo.addItem("— nessuna: frequenza nominale —", None)
        for colonna in colonne:
            self.tempo.addItem(colonna, colonna)
        self.tempo.setCurrentIndex(max(self.tempo.findData(mappa.colonna_tempo), 0))
        self.formato.setCurrentIndex(list(FormatoTempo).index(mappa.formato_tempo))
        self.origine.setCurrentIndex(list(OrigineTimestamp).index(mappa.origine_timestamp))
        self.frequenza.setValue(mappa.frequenza_hz or 0)
        self.dispositivo.setText(mappa.dispositivo or "")
        scelti = {c.colonna: c for c in mappa.canali}
        altre = [c for c in colonne if c != mappa.colonna_tempo]
        self.canali.setRowCount(len(altre))
        for riga, colonna in enumerate(altre):
            canale = scelti.get(colonna)
            usa = QCheckBox()
            usa.setChecked(canale is not None)
            nome = QLineEdit(canale.nome if canale else colonna)
            unita = QComboBox()
            for chiave, (grandezza, si, _) in UNITA.items():
                unita.addItem(
                    f"{chiave or '—'}  ({grandezza}{' → ' + si if si and si != chiave else ''})", chiave
                )
            unita.setCurrentIndex(max(unita.findData(canale.unita_file if canale else ""), 0))
            asse = QComboBox()
            asse.addItems(["", "x", "y", "z"])
            asse.setCurrentText(canale.asse or "" if canale else "")
            self.canali.setCellWidget(riga, 0, usa)
            self.canali.setItem(riga, 1, QTableWidgetItem(colonna))
            self.canali.setCellWidget(riga, 2, nome)
            self.canali.setCellWidget(riga, 3, unita)
            self.canali.setCellWidget(riga, 4, asse)
        self.canali.resizeColumnsToContents()
        self._origine_cambiata()

    def _origine_cambiata(self) -> None:
        origine = OrigineTimestamp(self.origine.currentData())
        self.spiegazione.setText(f"<small>{SPIEGAZIONE_ORIGINE[origine]}</small>")

    def _profilo_scelto(self) -> None:
        nome = self.profilo.currentData()
        self._applica(
            proponi_mappa(self.anteprima)
            if nome is None
            else adatta_profilo(self.profili[nome], self.anteprima)
        )

    # ------------------------------------------------------------------- mappa

    @property
    def mappa(self) -> MappaCSV:
        canali = []
        for riga in range(self.canali.rowCount()):
            if not self.canali.cellWidget(riga, 0).isChecked():
                continue
            canali.append(
                ColonnaSegnale(
                    self.canali.item(riga, 1).text(),
                    self.canali.cellWidget(riga, 2).text().strip() or self.canali.item(riga, 1).text(),
                    self.canali.cellWidget(riga, 3).currentData(),
                    self.canali.cellWidget(riga, 4).currentText() or None,
                )
            )
        colonna_tempo = self.tempo.currentData()
        senza_tempo = colonna_tempo is None
        return MappaCSV(
            tuple(canali), colonna_tempo,
            FormatoTempo.NESSUNO if senza_tempo else FormatoTempo(self.formato.currentData()),
            OrigineTimestamp.RICOSTRUITO if senza_tempo else OrigineTimestamp(self.origine.currentData()),
            frequenza_hz=self.frequenza.value() or None,
            separatore=self.anteprima.separatore, decimale=self.decimale.currentData(),
            riga_intestazione=self.anteprima.riga_intestazione, codifica=self.anteprima.codifica,
            dispositivo=self.dispositivo.text().strip() or None,
        )  # fmt: skip

    def _salva_profilo(self) -> None:
        from PySide6.QtWidgets import QInputDialog

        nome, ok = QInputDialog.getText(
            self, "Profilo", "Nome del profilo (per esempio il modello del sensore):"
        )
        if ok and nome.strip():
            salva_profilo(nome.strip(), self.mappa, self.cartella_profili)

    def accept(self) -> None:
        try:
            self.risultato = importa_segnale(self.percorso, self.mappa, self.id_sorgente)
        except (ValueError, OSError) as errore:
            QMessageBox.warning(self, "Importa segnale", str(errore).capitalize() + ".")
            return
        super().accept()


def _salva_png(percorso: Path, pagina: np.ndarray, dpi: int) -> None:
    altezza, larghezza = pagina.shape
    immagine = QImage(pagina.data, larghezza, altezza, larghezza, QImage.Format.Format_Grayscale8).copy()
    immagine.setDotsPerMeterX(round(dpi / 0.0254))
    immagine.setDotsPerMeterY(round(dpi / 0.0254))
    if not immagine.save(str(percorso)):
        raise OSError(f"non riesco a scrivere {percorso}")


class DialogoNuovoProfilo(QDialog):
    """Profilo ottico dalla ripresa di un bersaglio: stesso dispositivo e stessa modalità delle analisi."""

    def __init__(self, cartella: Path | None, genitore: QWidget | None = None):
        super().__init__(genitore)
        self.setWindowTitle("Nuovo profilo ottico")
        self.cartella = cartella
        self.salvato: ProfiloDispositivo | None = None
        self.risultato: RisultatoProfilo | None = None
        self._video = None
        self._lavoro = None

        self.percorso = QLineEdit()
        self.percorso.setReadOnly(True)
        scegli = QPushButton("Scegli…")
        scegli.clicked.connect(self._scegli_video)
        self.tipo = QComboBox()
        for tipo in TipoBersaglio:
            self.tipo.addItem(str(tipo), str(tipo))
        self.colonne, self.righe = QSpinBox(), QSpinBox()
        for casella, valore in ((self.colonne, 10), (self.righe, 7)):
            casella.setRange(3, 40)
            casella.setValue(valore)
        self.lato, self.lato_marker = QDoubleSpinBox(), QDoubleSpinBox()
        for casella, valore in ((self.lato, 25.0), (self.lato_marker, 18.0)):
            casella.setRange(2, 500)
            casella.setDecimals(1)
            casella.setSuffix(" mm")
            casella.setValue(valore)
        self.dizionario = QComboBox()
        self.dizionario.addItems(["DICT_5X5_100", *DIZIONARI_ARUCO])
        self.dispositivo = QLineEdit()
        self.dispositivo.setPlaceholderText("marca e modello, se il video non lo dice")
        self.obiettivo = QComboBox()
        self.obiettivo.addItems(OBIETTIVI)
        self.zoom = QDoubleSpinBox()
        self.zoom.setRange(0, 20)
        self.zoom.setDecimals(1)
        self.zoom.setSuffix("×")
        self.zoom.setSpecialValueText("nessuno")
        self.grandangolo = QCheckBox("obiettivo molto grandangolare: stima anche k3")
        self.analizza = QPushButton("Analizza la ripresa")
        self.analizza.clicked.connect(self._analizza)
        self.stato = QLabel()
        self.stato.setWordWrap(True)
        self.salva = QPushButton("Salva nella libreria")
        self.salva.setEnabled(False)
        self.salva.clicked.connect(self._salva)
        stampa = QPushButton("Bersaglio da stampare…")
        stampa.clicked.connect(self._stampa)

        modulo = QFormLayout(self)
        istruzioni = QLabel(
            "<small>Riprendi il bersaglio stampato e incollato su un piano rigido, con lo stesso "
            "telefono e la stessa modalità delle analisi (risoluzione, fps, obiettivo, zoom; "
            "stabilizzazione spenta). Muovilo piano in tutta l'immagine, anche sui bordi e negli "
            "angoli, e inclinalo in più direzioni.</small>"
        )
        istruzioni.setWordWrap(True)
        modulo.addRow(istruzioni)
        riga = QHBoxLayout()
        riga.addWidget(self.percorso, 1)
        riga.addWidget(scegli)
        modulo.addRow("Video", riga)
        modulo.addRow("Bersaglio", self.tipo)
        riga = QHBoxLayout()
        riga.addWidget(self.colonne)
        riga.addWidget(QLabel("×"))
        riga.addWidget(self.righe)
        riga.addWidget(QLabel("quadrati da"))
        riga.addWidget(self.lato)
        modulo.addRow("Quadrati", riga)
        riga = QHBoxLayout()
        riga.addWidget(self.lato_marker)
        riga.addWidget(self.dizionario, 1)
        modulo.addRow("Marker (ChArUco)", riga)
        modulo.addRow(stampa)
        modulo.addRow("Dispositivo", self.dispositivo)
        modulo.addRow("Obiettivo", self.obiettivo)
        modulo.addRow("Zoom", self.zoom)
        modulo.addRow(self.grandangolo)
        modulo.addRow(self.analizza)
        modulo.addRow(self.stato)
        pulsanti = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        pulsanti.addButton(self.salva, QDialogButtonBox.ButtonRole.ActionRole)
        pulsanti.rejected.connect(self.reject)
        modulo.addRow(pulsanti)
        self.tipo.currentIndexChanged.connect(self._tipo_cambiato)
        self._tipo_cambiato()
        misura(self, 620, 560)

    @property
    def bersaglio(self) -> Bersaglio:
        tipo = TipoBersaglio(self.tipo.currentData())
        marker = self.lato_marker.value() if tipo is TipoBersaglio.CHARUCO else None
        return Bersaglio(
            tipo,
            self.colonne.value(),
            self.righe.value(),
            self.lato.value(),
            marker,
            self.dizionario.currentText(),
        )

    def _tipo_cambiato(self) -> None:
        charuco = TipoBersaglio(self.tipo.currentData()) is TipoBersaglio.CHARUCO
        self.lato_marker.setEnabled(charuco)
        self.dizionario.setEnabled(charuco)

    def _scegli_video(self) -> None:
        percorso, _ = QFileDialog.getOpenFileName(
            self, "Ripresa del bersaglio", "", "Video (*.mp4 *.mov *.m4v *.avi *.mkv *.MP4 *.MOV)"
        )
        if percorso:
            self.carica_video(Path(percorso))

    def carica_video(self, percorso: Path) -> None:
        """Legge la tabella dei tempi e i metadati: risoluzione, fps, marca e modello se ci sono."""
        self._video = importa_video(percorso)
        self.percorso.setText(str(percorso))
        sorgente = self._video.sorgente
        if sorgente.dispositivo is not None and not self.dispositivo.text():
            self.dispositivo.setText(str(sorgente.dispositivo.valore))
        video = sorgente.tracce[0]
        self.stato.setText(f"{video.larghezza}×{video.altezza}, {len(video)} frame, {self._fps():.0f} fps")

    def _fps(self) -> float:
        tempi = self._video.sorgente.tracce[0].tempi_ns
        return float(1e9 / np.median(np.diff(tempi))) if len(tempi) > 1 else 0.0

    def _analizza(self) -> None:
        from functools import partial

        from tva_app.decodifica import LavoroSulVideo
        from tva_app.tracciamento import frame_da_esaminare, rileva_nel_video

        if self._video is None:
            self.stato.setText("Scegli prima il video del bersaglio.")
            return
        sorgente = self._video.sorgente
        video = sorgente.tracce[0]
        lavoro = partial(
            lambda lettore, annulla, avanzamento, bersaglio, indici: rileva_nel_video(
                lettore, bersaglio, indici, annulla=annulla, avanzamento=avanzamento
            ),
            bersaglio=self.bersaglio,
            indici=frame_da_esaminare(len(video)),
        )
        self._lavoro = LavoroSulVideo(sorgente.percorso, video, lavoro, self)
        self._lavoro.avanzamento.connect(
            lambda i: self.stato.setText(f"cerco il bersaglio… frame {i + 1} / {len(video)}")
        )
        self._lavoro.finito.connect(self._analisi_finita)
        self.analizza.setEnabled(False)
        self.salva.setEnabled(False)
        self._lavoro.avvia()
        self.stato.setText("cerco il bersaglio…")

    def _analisi_finita(self, esito) -> None:
        self._lavoro = None
        self.analizza.setEnabled(True)
        if isinstance(esito, str):
            self.stato.setText(f"Analisi non riuscita: {esito}")
            return
        video = self._video.sorgente.tracce[0]
        viste = scegli_viste(esito, video.larghezza, video.altezza)
        try:
            self.risultato = stima_profilo(
                viste, video.larghezza, video.altezza, grandangolo=self.grandangolo.isChecked()
            )
        except (ValueError, Exception) as errore:  # OpenCV può rifiutare viste degeneri
            self.stato.setText(f"Bersaglio trovato in {len(esito)} frame: {errore}")
            return
        r = self.risultato
        righe = [
            f"<b>Bersaglio trovato in {len(esito)} frame, {len(r.viste)} viste diverse usate.</b>",
            f"errore di riproiezione {r.errore_rms_px:.2f} px · copertura dell'immagine {r.copertura:.0%}",
            f"focale {r.fx:.1f} × {r.fy:.1f} px (± {r.sigma['fx']:.1f}) · centro ({r.cx:.1f}, {r.cy:.1f}) px",
            "distorsione k1 {:+.4f}, k2 {:+.4f}, p1 {:+.5f}, p2 {:+.5f}, k3 {:+.4f}".format(*r.distorsione),
        ] + [f"⚠ {avviso}" for avviso in r.avvisi]
        self.stato.setText("<br>".join(righe))
        self.salva.setEnabled(True)

    def profilo_dispositivo(self) -> ProfiloDispositivo:
        r = self.risultato
        video = self._video.sorgente.tracce[0]
        bersaglio = self.bersaglio
        dispositivo = ProfiloDispositivo(
            nuovo_id(), self.dispositivo.text().strip() or "dispositivo senza nome",
            video.larghezza, video.altezza, round(self._fps(), 1), self.obiettivo.currentText(),
            self.zoom.value() or None, None, date.today(), bersaglio.descrizione, len(r.viste), r.copertura,
        )  # fmt: skip
        metodo = f"{bersaglio.descrizione}, {len(r.viste)} viste"
        errore = Valore(r.errore_rms_px, Provenienza.MISURATO_AUTOMATICO, metodo)
        dispositivo.profilo_ottico = ProfiloOttico(
            r.fx, r.fy, r.cx, r.cy, r.distorsione, errore, video.larghezza, video.altezza, dispositivo.nome
        )
        return dispositivo

    def _salva(self) -> None:
        self.salvato = self.profilo_dispositivo()
        salva_dispositivo(self.salvato, self.cartella)
        self.accept()

    def _stampa(self) -> None:
        percorso, _ = QFileDialog.getSaveFileName(
            self, "Bersaglio da stampare", percorso_proposto(None, "bersaglio.png"), "Immagine PNG (*.png)"
        )
        if percorso and scrivi_o_avvisa(
            self,
            "Bersaglio da stampare",
            lambda: _salva_png(Path(percorso), immagine_bersaglio(self.bersaglio, dpi=300), 300) or True,
        ):
            self.stato.setText(
                "Bersaglio salvato a 300 dpi: stampalo al 100 % (senza adattare alla pagina), misura un "
                "quadrato col righello e incollalo su un piano rigido."
            )

    def reject(self) -> None:
        if self._lavoro is not None:
            self._lavoro.ferma()
            self._lavoro.attendi()
        super().reject()


class DialogoProfiliOttici(QDialog):
    """La libreria dei dispositivi e il profilo ottico del video della sessione."""

    def __init__(self, cartella: Path | None, analisi: Analisi | None, genitore: QWidget | None = None):
        super().__init__(genitore)
        self.setWindowTitle("Profili ottici dei dispositivi")
        self.cartella, self.analisi = cartella, analisi
        self.corrente = QLabel()
        self.corrente.setWordWrap(True)
        self.elenco = QListWidget()
        self.elenco.currentRowChanged.connect(self._scelta)
        self.dettagli = QLabel()
        self.dettagli.setWordWrap(True)
        self.dettagli.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.usa = QPushButton("Usa per questo video")
        self.usa.clicked.connect(self._usa)
        nessuno = QPushButton("Nessun profilo per questo video")
        nessuno.clicked.connect(self._nessuno)
        nuovo = QPushButton("Nuovo dalla ripresa del bersaglio…")
        nuovo.clicked.connect(self._nuovo)
        elimina = QPushButton("Elimina")
        elimina.clicked.connect(self._elimina)
        colonna = QVBoxLayout(self)
        colonna.addWidget(self.corrente)
        corpo = QHBoxLayout()
        corpo.addWidget(self.elenco, 1)
        corpo.addWidget(self.dettagli, 1)
        colonna.addLayout(corpo, 1)
        riga = QHBoxLayout()
        for pulsante in (nuovo, elimina):
            riga.addWidget(pulsante)
        colonna.addLayout(riga)
        riga = QHBoxLayout()
        for pulsante in (self.usa, nessuno):
            riga.addWidget(pulsante)
            pulsante.setEnabled(analisi is not None)
        colonna.addLayout(riga)
        pulsanti = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        pulsanti.rejected.connect(self.reject)
        colonna.addWidget(pulsanti)
        misura(self, 760, 460)
        self._riempi()

    def _riempi(self, scegli: str | None = None) -> None:
        self.profili = elenca_dispositivi(self.cartella)
        self.elenco.clear()
        for profilo in self.profili:
            adatto = self.analisi is not None and self.analisi.compatibile(profilo.profilo_ottico)
            self.elenco.addItem(("✓ " if adatto else "   ") + profilo.nome)
        indice = next((i for i, p in enumerate(self.profili) if p.id == scegli), 0 if self.profili else -1)
        self.elenco.setCurrentRow(indice)
        if self.analisi is not None:
            video = self.analisi.video
            self.corrente.setText(
                f"Video della sessione: {video.larghezza}×{video.altezza}. Profilo in uso: "
                f"<b>{self.analisi.stato_profilo_ottico}</b>. ✓ = stessa risoluzione."
            )
        self._scelta(self.elenco.currentRow())

    def _scelta(self, riga: int) -> None:
        profilo = self.profili[riga] if 0 <= riga < len(self.profili) else None
        if profilo is None or profilo.profilo_ottico is None:
            self.dettagli.setText("")
            self.usa.setEnabled(False)
            return
        ottico = profilo.profilo_ottico
        copertura = f"{profilo.copertura:.0%}" if profilo.copertura is not None else "—"
        data = profilo.data.strftime("%d/%m/%Y") if profilo.data else "—"
        righe = [
            f"<b>{profilo.nome}</b>",
            f"misurato il {data} con {profilo.bersaglio or 'bersaglio non indicato'}",
            f"{profilo.viste} viste, copertura {copertura}, "
            f"riproiezione {ottico.errore_riproiezione_px.valore:.2f} px",
            f"focale {ottico.fx:.1f} × {ottico.fy:.1f} px, centro ({ottico.cx:.1f}, {ottico.cy:.1f})",
            "distorsione " + ", ".join(f"{c:+.4f}" for c in ottico.distorsione),
        ] + ([profilo.note] if profilo.note else [])
        self.dettagli.setText("<br>".join(righe))
        self.usa.setEnabled(self.analisi is not None and self.analisi.compatibile(ottico))

    def _usa(self) -> None:
        riga = self.elenco.currentRow()
        if self.analisi is not None and 0 <= riga < len(self.profili):
            self.analisi.imposta_profilo_ottico(self.profili[riga].profilo_ottico)
            self._riempi(self.profili[riga].id)

    def _nessuno(self) -> None:
        if self.analisi is not None:
            self.analisi.imposta_profilo_ottico(None)
            self._riempi()

    def _nuovo(self) -> None:
        dialogo = DialogoNuovoProfilo(self.cartella, self)
        if dialogo.exec() and dialogo.salvato is not None:
            self._riempi(dialogo.salvato.id)

    def _elimina(self) -> None:
        riga = self.elenco.currentRow()
        if not 0 <= riga < len(self.profili):
            return
        domanda = (
            f"Eliminare «{self.profili[riga].nome}» dalla libreria? "
            "Le sessioni che lo usano ne tengono la copia."
        )
        risposta = QMessageBox.question(self, "Elimina profilo", domanda)
        if risposta == QMessageBox.StandardButton.Yes:
            elimina_dispositivo(self.profili[riga].id, self.cartella)
            self._riempi()


class DialogoCamere(QDialog):
    """Le camere della sessione e la loro sincronizzazione. Resta aperta mentre si naviga."""

    def __init__(self, finestra):
        super().__init__(finestra)
        self.finestra = finestra
        self.setWindowTitle("Camere della sessione")
        self.setModal(False)
        self.elenco = QListWidget()
        self.elenco.currentRowChanged.connect(lambda _: self._scelta())
        self.stato = QLabel()
        self.stato.setWordWrap(True)
        self.riferimento = QComboBox()
        self.descrizione = QLineEdit(proposto("evento comune"))
        self.altre = QCheckBox("mostra sul video i punti delle altre camere")
        self.altre.setChecked(finestra.vista.mostra_altre_camere)
        self.altre.toggled.connect(finestra._altre_camere_cambiato)
        self.esito = QLabel()
        self.esito.setWordWrap(True)

        def pulsante(testo: str, azione) -> QPushButton:
            bottone = QPushButton(testo)
            bottone.clicked.connect(azione)
            return bottone

        colonna = QVBoxLayout(self)
        colonna.addWidget(self.elenco)
        riga = QHBoxLayout()
        riga.addWidget(pulsante("Vai a questa camera", self._vai))
        riga.addWidget(pulsante("Togli dalla sessione…", self._rimuovi))
        colonna.addLayout(riga)
        colonna.addWidget(self.stato)
        riga = QHBoxLayout()
        riga.addWidget(QLabel("<b>Nel montaggio</b>"))
        self.ruolo = QComboBox()
        self.ruolo.setToolTip(
            "In fila lungo la pista: si vede una camera alla volta e si passa alla successiva nella zona "
            "comune. Stessa scena da un altro angolo: si vede insieme alle altre"
        )
        self.ruolo.activated.connect(self._ruolo_scelto)
        riga.addWidget(self.ruolo, 1)
        colonna.addLayout(riga)
        colonna.addWidget(QLabel("<b>Sincronizza la camera scelta</b>"))
        riga = QHBoxLayout()
        riga.addWidget(QLabel("con"))
        riga.addWidget(self.riferimento, 1)
        colonna.addLayout(riga)
        colonna.addWidget(
            QLabel(
                "<small>Dalla zona comune: servono le due camere calibrate nelle stesse coordinate della "
                "pista (x dalla partenza) e gli stessi punti seguiti in tutte e due dove si "
                "sovrappongono (meglio un piede o una caviglia, che accelerano e frenano).</small>"
            )
        )
        colonna.addWidget(pulsante("Sincronizza dalla zona comune", self._zona_comune))
        colonna.addWidget(
            QLabel(
                "<small>Da un evento visto da tutte e due (impatto, lampo): segnalo nella prima camera, "
                "poi vai nella seconda allo stesso istante e aggancia.</small>"
            )
        )
        riga = QHBoxLayout()
        riga.addWidget(pulsante("Segna qui l'evento", self._segna))
        riga.addWidget(self.descrizione, 1)
        colonna.addLayout(riga)
        colonna.addWidget(pulsante("Aggancia la camera corrente all'evento segnato", self._aggancia))
        colonna.addWidget(pulsante("Togli la sincronizzazione della camera scelta", self._togli))
        colonna.addWidget(self.altre)
        colonna.addWidget(self.esito)
        chiudi = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        chiudi.rejected.connect(self.close)
        colonna.addWidget(chiudi)
        misura(self, 560, 620)
        self.aggiorna()

    @property
    def analisi(self) -> Analisi:
        return self.finestra.analisi

    def _scelta_id(self) -> str | None:
        voce = self.elenco.currentItem()
        return None if voce is None else voce.data(Qt.ItemDataRole.UserRole)

    def aggiorna(self) -> None:
        scelta = self._scelta_id() or self.analisi.id_video
        self.elenco.blockSignals(True)
        self.elenco.clear()
        for id_video in self.analisi.video_della_sessione:
            segno = "▶ " if id_video == self.analisi.id_video else "   "
            avviso = "" if self.analisi.camera_sincronizzata(id_video) else " ⚠"
            voce = QListWidgetItem(f"{segno}{self.analisi.nome_camera(id_video)}{avviso}")
            voce.setData(Qt.ItemDataRole.UserRole, id_video)
            self.elenco.addItem(voce)
            if id_video == scelta:
                self.elenco.setCurrentItem(voce)
        self.elenco.blockSignals(False)
        self._scelta()

    def _scelta(self) -> None:
        id_video = self._scelta_id()
        if id_video is None:
            return
        analisi = self.analisi
        calibrata = (
            "calibrata"
            if analisi.calibrazione_di(id_video) is not None
            else "senza calibrazione del piano di moto"
        )
        profilo = (
            "con profilo ottico" if id_video in analisi.sessione.profili_ottici else "senza profilo ottico"
        )
        self.stato.setText(f"<small>{analisi.descrivi_camera(id_video)}<br>{calibrata}, {profilo}</small>")
        proposto = analisi.ruolo_proposto(id_video)
        dichiarato = analisi.sessione.presentazione.get("ruoli_camere", {}).get(id_video)
        self.ruolo.clear()
        self.ruolo.addItem(f"automatico: {proposto}", None)
        for ruolo in Ruolo:
            self.ruolo.addItem(str(ruolo), str(ruolo))
        self.ruolo.setCurrentIndex(max(self.ruolo.findData(dichiarato), 0) if dichiarato else 0)
        self.riferimento.clear()
        for altra in analisi.video_della_sessione:
            if altra != id_video:
                self.riferimento.addItem(analisi.nome_camera(altra), altra)
        aggancio = analisi.sessione.agganci.get(id_video)
        if aggancio is not None:
            self.riferimento.setCurrentIndex(max(self.riferimento.findData(aggancio.riferimento), 0))
        if analisi.evento_comune is not None:
            camera, frame = analisi.evento_comune
            self.esito.setText(
                f"<small>evento segnato: {analisi.nome_camera(camera)}, frame {frame + 1}</small>"
            )

    def _ruolo_scelto(self, indice: int) -> None:
        id_video = self._scelta_id()
        if id_video is not None:
            valore = self.ruolo.itemData(indice)
            self.analisi.imposta_ruolo(id_video, None if valore is None else Ruolo(valore))
            self._dopo(f"{self.analisi.nome_camera(id_video)}: {self.analisi.ruolo_camera(id_video)}")

    def _dopo(self, messaggio: str) -> None:
        self.esito.setText(f"<small>{messaggio}</small>")
        self.finestra._riempi_camere()
        self.finestra._aggiorna()
        self.aggiorna()

    def _vai(self) -> None:
        if (id_video := self._scelta_id()) is not None:
            self.finestra._mostra_camera(id_video)
            self.aggiorna()

    def _zona_comune(self) -> None:
        id_b, id_a = self._scelta_id(), self.riferimento.currentData()
        if id_b is None or id_a is None:
            return
        try:
            stima = self.analisi.sincronizza_da_zona_comune(id_b, id_a)
        except ValueError as errore:
            self._dopo(f"Non riuscita: {errore}")
            return
        punti = ", ".join(stima.punti)
        righe = [
            f"<b>ritardo {stima.ritardo_ns / 1e9:+.4f} s ± {stima.sigma_ns / 1e6:.2f} ms</b>",
            f"{stima.campioni} campioni, punti: {punti}, scarto residuo {stima.residuo_m * 100:.1f} cm",
        ]
        for punto, (sx, sy) in stima.scarti_m.items():
            righe.append(
                f"{punto}: le camere differiscono di {sx * 100:+.1f} cm in x, {sy * 100:+.1f} cm in y"
            )
        righe += [f"⚠ {avviso}" for avviso in stima.avvisi]
        self._dopo("<br>".join(righe))

    def _segna(self) -> None:
        self.analisi.segna_evento_comune()
        camera = self.analisi.nome_camera(self.analisi.id_video)
        self._dopo(f"evento segnato: {camera}, frame {self.analisi.indice + 1}")

    def _aggancia(self) -> None:
        try:
            self.analisi.aggancia_a_evento_comune(scritto(self.descrizione.text(), "evento comune"))
        except ValueError as errore:
            self._dopo(f"Non riuscito: {errore}")
            return
        corrente = self.analisi.id_video
        self._dopo(f"{self.analisi.nome_camera(corrente)}: {self.analisi.descrivi_camera(corrente)}")

    def _togli(self) -> None:
        if (id_video := self._scelta_id()) is not None:
            self.analisi.togli_sincronizzazione(id_video)
            self._dopo("sincronizzazione tolta: tempi provvisori")

    def _rimuovi(self) -> None:
        id_video = self._scelta_id()
        if id_video is None:
            return
        domanda = (
            f"Togliere {self.analisi.nome_camera(id_video)} dalla sessione, con i suoi punti, eventi, misure "
            "e calibrazioni? Il video resta dov'è."
        )
        if QMessageBox.question(self, "Togli camera", domanda) != QMessageBox.StandardButton.Yes:
            return
        corrente = self.analisi.id_video
        try:
            self.analisi.rimuovi_video(id_video)
        except ValueError as errore:
            self._dopo(f"Non possibile: {errore}")
            return
        if id_video == corrente:
            self.finestra.carica(self.analisi)
        self._dopo("camera tolta")


class DialogoPassi(QDialog):
    """Ogni appoggio su tutte le camere sincronizzate: tempi, lunghezza, frequenza, velocità, forze."""

    COLONNE = (
        "n", "lato", "camera", "contatto (ms)", "tc (ms)", "volo (ms)", "lunghezza (m)",
        "frequenza (passi/s)", "velocità (m/s)", "avanti (N)", "vert. (N)", "PC",
    )  # fmt: skip

    def __init__(
        self, analisi: Analisi, vai_al_frame: Callable[[str, int], None], genitore: QWidget | None = None
    ):
        super().__init__(genitore)
        self.analisi, self.vai_al_frame = analisi, vai_al_frame
        self.setWindowTitle("Passi")
        self.tabella = QTableWidget(0, len(self.COLONNE))
        self.tabella.setHorizontalHeaderLabels(self.COLONNE)
        self.tabella.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabella.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabella.cellDoubleClicked.connect(self._vai)
        self.nota = QLabel()
        self.nota.setWordWrap(True)
        esporta = QPushButton("Esporta CSV…")
        esporta.clicked.connect(self._esporta)
        colonna = QVBoxLayout(self)
        colonna.addWidget(
            QLabel(
                "<small>Tempi dagli eventi di contatto e stacco di tutte le camere sincronizzate. La "
                "lunghezza è tra i contatti di due appoggi consecutivi, dallo stesso punto del piede "
                "(metatarso, punta, tallone o caviglia). Doppio clic: al contatto.</small>"
            )
        )
        colonna.addWidget(self.tabella, 1)
        colonna.addWidget(self.nota)
        riga = QHBoxLayout()
        riga.addStretch(1)
        riga.addWidget(esporta)
        chiudi = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        chiudi.rejected.connect(self.reject)
        riga.addWidget(chiudi)
        colonna.addLayout(riga)
        misura(self, 980, 460)
        self.riempi()

    def riempi(self) -> None:
        passi = self.analisi.passi()

        def numero(valore: float | None, formato: str) -> str:
            return "—" if valore is None else format(valore, formato)

        self.tabella.setRowCount(len(passi))
        for riga, passo in enumerate(passi):
            forza = passo.forza
            celle = (
                str(passo.numero), passo.lato, self.analisi.nome_camera(passo.video).split(" · ")[0],
                f"{passo.t_contatto_s * 1000:.1f}", f"{passo.contatto_s * 1000:.1f}",
                numero(None if passo.volo_s is None else passo.volo_s * 1000, ".1f"),
                numero(passo.lunghezza_m, ".3f"), numero(passo.frequenza_hz, ".2f"),
                numero(passo.velocita_m_s, ".2f"), numero(forza and forza.forza_avanti_n, ".0f"),
                numero(forza and forza.forza_verticale_n, ".0f"),
                numero(forza and forza.in_pesi_corporei, ".2f"),
            )  # fmt: skip
            for colonna, testo in enumerate(celle):
                voce = QTableWidgetItem(testo)
                voce.setData(Qt.ItemDataRole.UserRole, (passo.video, passo.frame))
                self.tabella.setItem(riga, colonna, voce)
        self.tabella.resizeColumnsToContents()
        if not passi:
            self.nota.setText(
                "<i>Nessun appoggio: segna contatto e stacco di ogni appoggio (scheda Eventi).</i>"
            )
        else:
            senza = sum(p.lunghezza_m is None for p in passi[1:])
            disaccordo = self.analisi.eventi_in_disaccordo()
            self.nota.setText(
                "".join(f"<b>⚠ camere in disaccordo</b>, {r}<br>" for r in disaccordo)
                + f"<small>{len(passi)} appoggi"
                + (
                    f"; {senza} senza lunghezza: manca il punto del piede a terra, o non è lo stesso "
                    "del passo prima"
                    if senza
                    else ""
                )
                + "</small>"
            )

    def _vai(self, riga: int, _colonna: int) -> None:
        self.vai_al_frame(*self.tabella.item(riga, 0).data(Qt.ItemDataRole.UserRole))

    def _esporta(self) -> None:
        percorso, _ = QFileDialog.getSaveFileName(
            self, "Passi", percorso_proposto(self.analisi, "passi.csv"), "CSV (*.csv)"
        )
        if percorso:
            righe = scrivi_o_avvisa(self, "Passi", lambda: self.analisi.esporta_passi_csv(Path(percorso)))
            if righe is not None:
                self.nota.setText(f"<small>{righe} appoggi salvati in {percorso}</small>")


RITARDO_DA_ALLINEARE_S = 0.02
"""Oltre questo ritardo sugli eventi segnati, gli appoggi dell'IMU non si aggiungono come eventi."""


class DialogoAppoggiImu(QDialog):
    """Contatti e stacchi dall'IMU di un piede: proposti, confrontati con quelli segnati a mano,
    usati per allineare il sensore o aggiunti come eventi."""

    COLONNE = (
        "n", "contatto (frame)", "stacco (frame)", "appoggio (ms)", "volo (ms)", "frenata (m/s)",
        "impatto (g)", "come", "Δ contatto (ms)", "Δ stacco (ms)", "note",
    )  # fmt: skip

    def __init__(
        self, analisi: Analisi, vai_al_frame: Callable[[int], None], al_cambiato: Callable[[], None],
        genitore: QWidget | None = None,
    ):  # fmt: skip
        super().__init__(genitore)
        self.analisi, self.vai_al_frame, self.al_cambiato = analisi, vai_al_frame, al_cambiato
        self.proposti: list = []
        self.setWindowTitle("Appoggi dagli IMU")
        self.sensore = QComboBox()
        for id_sorgente, lato in analisi.sensori_dei_piedi():
            self.sensore.addItem(id_sorgente, (id_sorgente, lato))
        self.lato = QComboBox()
        self.lato.addItems(["dx", "sx"])
        self.verso = QComboBox()
        for testo, valore in (("dai dati", None), ("negativo", -1), ("positivo", 1)):
            self.verso.addItem(testo, valore)
        self.soglia = QDoubleSpinBox()
        self.soglia.setRange(3, 30)
        self.soglia.setValue(8)
        self.soglia.setSuffix(" g")
        self.tabella = QTableWidget(0, len(self.COLONNE))
        self.tabella.setHorizontalHeaderLabels(self.COLONNE)
        self.tabella.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabella.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabella.cellDoubleClicked.connect(self._vai)
        self.riepilogo = QLabel()
        self.riepilogo.setWordWrap(True)
        self.come = QLabel()
        self.taratura = QLabel()
        self.taratura.setWordWrap(True)
        self.taratura.setObjectName("taratura_appoggi")
        self.taratura.setStyleSheet(
            "QLabel#taratura_appoggi { background: #222; border: 1px solid #3A3A3A; border-radius: 8px;"
            " padding: 7px 10px; }"
            "QLabel#taratura_appoggi[stato='pronta'] { background: #17251A; border: 1px solid #2C5A38; }"
        )
        self.dettagli = QPushButton("Dettagli…")
        self.dettagli.setToolTip("Gli appoggi segnati a mano che fanno la taratura, uno per riga")
        self.dettagli.clicked.connect(self._dettagli)
        self.esporta = QPushButton("Esporta CSV…")
        self.esporta.clicked.connect(self._esporta)
        self.allinea = QPushButton("Allinea il sensore sugli eventi segnati")
        self.allinea.clicked.connect(self._allinea)
        self.aggiungi = QPushButton("Aggiungi come eventi")
        self.aggiungi.clicked.connect(self._aggiungi)
        self.bacino_sul_video = QPushButton("Allinea il bacino sui contatti segnati")
        self.bacino_sul_video.setToolTip(
            "Il bacino torna a terra a ogni appoggio, destro e sinistro: i suoi contatti (la fine del volo) "
            "si fanno cadere su quelli segnati sul video. Servono almeno due contatti con un volo prima"
        )
        self.bacino_sul_video.clicked.connect(self._bacino_sul_video)
        self.piedi_sul_bacino = QPushButton("Allinea i piedi sul bacino")
        self.piedi_sul_bacino.setToolTip(
            "Ogni tratto continuo dell'orologio dei piedi si sposta perché i suoi impatti cadano sui "
            "contatti del bacino: regge per tutta la corsa, non solo dove hai segnato. Dentro un tratto i "
            "campioni restano a passo esatto"
        )
        self.piedi_sul_bacino.clicked.connect(self._piedi_sul_bacino)

        colonna = QVBoxLayout(self)
        spiegazione = QLabel(
            "<small>Con il sensore allineato (il reset) l'appoggio è il tratto quieto del piede a terra: "
            "il contatto è la punta dell'impatto che lo precede, lo stacco la sua fine, più la correzione "
            "della taratura. La frenata è la velocità in avanti che il piede ha ancora quando tocca: vale "
            "per confrontare appoggi e prove (± 0,4 m/s). Stimato: lì mancano campioni, e l'appoggio è messo "
            "dove cadono gli altri. Senza reset valgono i picchi, come prima: contatto sul picco d'impatto, "
            "stacco sul picco della rotazione di spinta. Δ è sensore meno video, sugli eventi segnati a mano "
            "con i pulsanti della scheda Eventi. Il sensore può seguire il video di qualche decimo di "
            "secondo: si misura sugli eventi segnati e si toglie con Allinea.</small>"
        )
        spiegazione.setWordWrap(True)
        colonna.addWidget(spiegazione)
        riga = QHBoxLayout()
        for etichetta, campo in (
            ("Sensore", self.sensore), ("Piede", self.lato), ("Verso della spinta", self.verso),
            ("Impatto oltre", self.soglia),
        ):  # fmt: skip
            riga.addWidget(QLabel(etichetta))
            riga.addWidget(campo)
        riga.addWidget(self.come)
        riga.addStretch(1)
        colonna.addLayout(riga)
        riga = QHBoxLayout()
        riga.addWidget(self.taratura, 1)
        riga.addWidget(self.dettagli, 0, Qt.AlignmentFlag.AlignTop)
        colonna.addLayout(riga)
        colonna.addWidget(self.tabella, 1)
        colonna.addWidget(self.riepilogo)
        riga = QHBoxLayout()
        riga.addWidget(QLabel("Bacino:"))
        riga.addWidget(self.bacino_sul_video)
        riga.addWidget(self.piedi_sul_bacino)
        riga.addStretch(1)
        colonna.addLayout(riga)
        riga = QHBoxLayout()
        riga.addWidget(self.allinea)
        riga.addWidget(self.aggiungi)
        riga.addStretch(1)
        riga.addWidget(self.esporta)
        chiudi = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        chiudi.rejected.connect(self.reject)
        riga.addWidget(chiudi)
        colonna.addLayout(riga)
        misura(self, 1040, 640)

        self.sensore.currentIndexChanged.connect(self._sensore_scelto)
        for campo in (self.lato, self.verso):
            campo.currentIndexChanged.connect(self.aggiorna)
        self.soglia.valueChanged.connect(self.aggiorna)
        self._sensore_scelto()

    def _sensore_scelto(self) -> None:
        dati = self.sensore.currentData()
        if dati is not None:
            parametri = self.analisi.parametri_appoggi_imu(dati[0])
            for campo in (self.lato, self.verso, self.soglia):
                campo.blockSignals(True)
            if dati[1] is not None:
                self.lato.setCurrentText(dati[1])
            self.verso.setCurrentIndex(max(self.verso.findData(parametri.verso_spinta), 0))
            self.soglia.setValue(parametri.soglia_impatto_g)
            for campo in (self.lato, self.verso, self.soglia):
                campo.blockSignals(False)
        self.aggiorna()

    def _parametri(self):
        from tva_core import ParametriAppoggiImu

        return ParametriAppoggiImu(
            soglia_impatto_g=self.soglia.value(), verso_spinta=self.verso.currentData()
        )

    def aggiorna(self) -> None:
        dati = self.sensore.currentData()
        if dati is None:
            self.riepilogo.setText("Nessun IMU con accelerazione e velocità angolare sui tre assi.")
            self.allinea.setEnabled(False)
            return
        # Soglia e verso valgono anche per le fasce degli appoggi sulla linea del tempo e nei grafici.
        revisione = self.analisi.revisione
        self.analisi.imposta_parametri_appoggi_imu(dati[0], self.soglia.value(), self.verso.currentData())
        if self.analisi.revisione != revisione:
            self.al_cambiato()
        try:
            self.proposti = self.analisi.appoggi_dagli_imu(
                dati[0], self.lato.currentText(), self._parametri()
            )
        except ValueError as errore:
            self.riepilogo.setText(str(errore))
            self.proposti = []

        def numero(valore, formato: str) -> str:
            return "—" if valore is None else format(valore, formato)

        quieti = bool(self.proposti) and all(p.quieto for p in self.proposti)
        # Verso della spinta e soglia dell'impatto servono solo ai picchi: con il sensore allineato no.
        self.verso.setEnabled(not quieti)
        self.soglia.setEnabled(not quieti)
        self.come.setText(
            "<small>✓ sensore allineato: appoggi dal tratto quieto</small>"
            if quieti
            else "<small>sensore senza reset: appoggi dai picchi, meno sicuri</small>"
        )
        self._mostra_taratura(quieti)
        self.righe = [self._riga(numero, p) for numero, p in enumerate(self.proposti)]
        self.tabella.setRowCount(len(self.proposti))
        for riga, (p, celle) in enumerate(zip(self.proposti, self.righe, strict=True)):
            for colonna, testo in enumerate(celle):
                voce = QTableWidgetItem(testo)
                voce.setData(Qt.ItemDataRole.UserRole, p.frame_contatto)
                if p.stimato:
                    voce.setForeground(Qt.GlobalColor.gray)
                self.tabella.setItem(riga, colonna, voce)
        self.tabella.resizeColumnsToContents()

        def sintesi(nome: str, scarti: list[float]) -> str:
            if not scarti:
                return f"{nome}: nessuno segnato a mano vicino"
            dispersione = f", dispersione ±{np.std(scarti):.0f} ms" if len(scarti) > 1 else ""
            return (
                f"{nome}: {len(scarti)} confrontati, IMU {np.median(scarti):+.0f} ms in mediana{dispersione}"
            )

        affidabili = [p for p in self.proposti if not p.incerto]
        contatti = [p.scarto_contatto_ms for p in affidabili if p.scarto_contatto_ms is not None]
        stacchi = [p.scarto_stacco_ms for p in affidabili if p.scarto_stacco_ms is not None]
        incerti = len(self.proposti) - len(affidabili)
        ritardo = self.analisi.ritardo_imu(dati[0], self.lato.currentText(), self._parametri())
        da_allineare = (
            ritardo is not None and ritardo.affidabile and abs(ritardo.ritardo_s) > RITARDO_DA_ALLINEARE_S
        )
        self.riepilogo.setText(
            f"{len(self.proposti)} appoggi ({incerti} incerti). {self._sintesi_ritardo(ritardo)} "
            f"{sintesi('Contatti', contatti)}. {sintesi('Stacchi', stacchi)}.{self._mediane()}"
        )
        self.allinea.setEnabled(ritardo is not None and ritardo.affidabile)
        con_bacino = self.analisi.sensore_del_bacino() is not None
        self.bacino_sul_video.setEnabled(con_bacino)
        self.piedi_sul_bacino.setEnabled(con_bacino)
        self.aggiungi.setEnabled(not da_allineare)
        self.aggiungi.setToolTip(
            f"Il sensore segue il video di {ritardo.ritardo_s * 1000:+.0f} ms: allinealo prima"
            if da_allineare
            else "Contatti e stacchi dell'IMU dove non ce n'è uno segnato a mano (gli incerti no)"
        )

    def _riga(self, numero: int, p) -> tuple[str, ...]:
        """Le celle di un appoggio. Di uno stimato la durata è «circa», e frenata e impatto non ci sono."""

        def numero_o_niente(valore, formato: str) -> str:
            return "—" if valore is None else format(valore, formato)

        durata = None if p.stacco_s is None else (p.stacco_s - p.contatto_s) * 1000
        volo = self.analisi.volo_dopo(p.lato, p.stacco_s)
        return (
            str(numero + 1),
            numero_o_niente(None if p.frame_contatto is None else p.frame_contatto + 1, "d"),
            numero_o_niente(None if p.frame_stacco is None else p.frame_stacco + 1, "d"),
            ("circa " if p.stimato else "") + numero_o_niente(durata, ".0f"),
            numero_o_niente(None if volo is None else volo * 1000, ".0f"),
            numero_o_niente(p.frenata, "+.1f"),
            numero_o_niente(p.picco_g, ".1f"),
            "stimato" if p.stimato else "misurato" if p.quieto else "dai picchi",
            numero_o_niente(p.scarto_contatto_ms, "+.0f"),
            numero_o_niente(p.scarto_stacco_ms, "+.0f"),
            p.incerto,
        )

    def _mediane(self) -> str:
        """In fondo al riepilogo: appoggio, volo e frenata in mediana, sugli appoggi misurati."""
        misurati = [p for p in self.proposti if p.quieto and not p.stimato and p.stacco_s is not None]
        if not misurati:
            return ""
        durate = [(p.stacco_s - p.contatto_s) * 1000 for p in misurati]
        testo = f"<br>In mediana, sui {len(misurati)} misurati: appoggio <b>{np.median(durate):.0f} ms</b>"
        voli = [
            v * 1000 for v in (self.analisi.volo_dopo(p.lato, p.stacco_s) for p in misurati) if v is not None
        ]
        if voli:
            testo += f" · volo <b>{np.median(voli):.0f} ms</b>"
        frenate = [p.frenata for p in misurati if p.frenata is not None]
        if frenate:
            testo += (
                f" · frenata <b>{np.median(frenate):+.1f} m/s</b> "
                f"(da {min(frenate):+.1f} a {max(frenate):+.1f})"
            )
        return testo + "."

    def _mostra_taratura(self, quieti: bool) -> None:
        """La riga della taratura: quanti appoggi segnati a mano la fanno, quanto corregge, quanto è
        precisa, e che cosa ci mette questa prova."""
        from tva_core.taratura_appoggi import CAMPIONI_MINIMI

        taratura = self.analisi.taratura
        validi = len(taratura.validi)
        prove = "1 prova" if taratura.prove == 1 else f"{taratura.prove} prove"
        if not quieti:
            testo = (
                "<b>Taratura.</b> Vale per i sensori allineati con il reset: questo non lo è, e i suoi "
                "appoggi vengono dai picchi."
            )
        elif not taratura.pronta:
            testo = (
                f"<b>Taratura: si fa da sola, ma servono più appoggi segnati.</b> Finora {validi} in "
                f"{prove}; ne servono almeno {CAMPIONI_MINIMI}. Fino ad allora la durata dell'appoggio è "
                "quella vista dal sensore, senza correzione: probabilmente un po' diversa dal vero."
            )
        else:
            correzione = taratura.correzione_ms()
            verso = "più" if correzione >= 0 else "meno"
            testo = (
                f"<b>Taratura: si fa da sola.</b> Finora {validi} appoggi segnati a mano in {prove}: il "
                f"contatto vero dura <b>{abs(correzione):.0f} ms {verso}</b> di quello visto dal sensore "
                f"(± {taratura.precisione_ms():.0f} ms). Applicato a tutte le prove."
            )
        if quieti:
            questa = len(self.analisi.confronti_per_la_taratura())
            testo += (
                f"<br>Questa prova: {questa} appoggi con contatto e stacco segnati. Entrano nella taratura "
                "quando salvi."
                if questa
                else "<br>Questa prova: nessun appoggio segnato per intero. Segna contatto e stacco di "
                "quelli che si vedono, anche uno solo, e salva."
            )
        self.taratura.setText(f"<small>{testo}</small>")
        stato = "pronta" if quieti and taratura.pronta else ""
        if self.taratura.property("stato") != stato:
            self.taratura.setProperty("stato", stato)
            self.taratura.style().unpolish(self.taratura)
            self.taratura.style().polish(self.taratura)

    def _dettagli(self) -> None:
        DialogoTaratura(self.analisi, self).exec()
        self.al_cambiato()
        self.aggiorna()

    def _esporta(self) -> None:
        dati = self.sensore.currentData()
        proposto = percorso_proposto(self.analisi, nome_pulito(f"appoggi-{self.lato.currentText()}") + ".csv")
        percorso, _ = QFileDialog.getSaveFileName(self, "Appoggi dagli IMU", proposto, "CSV (*.csv)")
        if percorso and dati is not None:
            righe = scrivi_o_avvisa(self, "Appoggi dagli IMU", lambda: self.salva_csv(Path(percorso)))
            if righe is not None:
                self.riepilogo.setText(f"{righe} appoggi salvati in {percorso}. " + self.riepilogo.text())

    def salva_csv(self, percorso: Path) -> int:
        """La tabella com'è a schermo, più gli istanti in secondi e la correzione della taratura usata.
        Formato italiano, come gli altri CSV: punto e virgola e virgola decimale."""
        correzione = self.analisi.taratura.correzione_ms()
        con_decimali = {self.COLONNE.index("frenata (m/s)"), self.COLONNE.index("impatto (g)")}

        def numero(valore: float | None, cifre: int) -> str:
            return "" if valore is None else f"{valore:.{cifre}f}".replace(".", ",")

        with Path(percorso).open("w", newline="", encoding=CODIFICA_CSV) as file:
            scrittore = csv.writer(file, delimiter=";")
            scrittore.writerow(
                ["piede", *self.COLONNE, "contatto (s)", "stacco (s)", "decelerazione (g)", "taratura (ms)"]
            )
            for p, celle in zip(self.proposti, self.righe, strict=True):
                # La virgola solo nelle colonne di numeri: «come» e le note sono parole.
                celle = [c.replace(".", ",") if n in con_decimali else c for n, c in enumerate(celle)]
                taratura = "" if correzione is None or not p.quieto else f"{correzione:.0f}"
                scrittore.writerow([
                    p.lato, *celle, numero(p.contatto_s, 4), numero(p.stacco_s, 4),
                    numero(p.decelerazione_g, 1), taratura,
                ])  # fmt: skip
        return len(self.proposti)

    @staticmethod
    def _sintesi_ritardo(ritardo) -> str:
        if ritardo is None:
            return (
                "Ritardo del sensore: segna contatto e stacco di un appoggio di questo piede per misurarlo."
            )
        if ritardo.dagli_appoggi:
            if not ritardo.affidabile:
                return (
                    "Ritardo del sensore non misurabile: nessun appoggio del sensore vicino a quelli segnati."
                )
            return (
                f"Il sensore segue il video di {ritardo.ritardo_s * 1000:+.0f} ms "
                f"({ritardo.contatti} contatti e {ritardo.stacchi} stacchi segnati vicini a un appoggio)."
            )
        trovati = f"picchi su {ritardo.contatti + ritardo.stacchi} eventi segnati su {ritardo.segnati}"
        if not ritardo.affidabile:
            return (
                f"Ritardo del sensore non misurabile ({trovati}): serve almeno un appoggio intero, "
                "contatto e stacco."
            )
        return f"Il sensore segue il video di {ritardo.ritardo_s * 1000:+.0f} ms ({trovati})."

    def _vai(self, riga: int, _colonna: int) -> None:
        frame = self.tabella.item(riga, 0).data(Qt.ItemDataRole.UserRole)
        if frame is not None:
            self.vai_al_frame(frame)

    def _allinea(self) -> None:
        try:
            spostamento = self.analisi.allinea_sui_contatti(
                self.sensore.currentData()[0], self.lato.currentText()
            )
        except ValueError as errore:
            QMessageBox.warning(self, "Appoggi dagli IMU", str(errore).capitalize() + ".")
            return
        self.al_cambiato()
        self.aggiorna()
        self.riepilogo.setText(f"Traccia spostata di {spostamento:+.0f} ms. " + self.riepilogo.text())

    def _bacino_sul_video(self) -> None:
        try:
            spostamento, contatti = self.analisi.allinea_bacino_sui_contatti()
        except ValueError as errore:
            QMessageBox.warning(self, "Appoggi dagli IMU", str(errore).capitalize() + ".")
            return
        self.al_cambiato()
        self.aggiorna()
        self.riepilogo.setText(
            f"Bacino spostato di {spostamento:+.0f} ms su {contatti} contatti. " + self.riepilogo.text()
        )

    def _piedi_sul_bacino(self) -> None:
        try:
            risultati = self.analisi.allinea_piedi_sul_bacino()
        except ValueError as errore:
            QMessageBox.warning(self, "Appoggi dagli IMU", str(errore).capitalize() + ".")
            return
        self.al_cambiato()
        self.aggiorna()
        fatti = "; ".join(f"{i}: {usati} impatti su {tratti} tratti" for i, usati, tratti in risultati)
        self.riepilogo.setText(
            f"Piedi allineati sul bacino ({fatti or 'nessun impatto accoppiato'}). " + self.riepilogo.text()
        )

    def _aggiungi(self) -> None:
        aggiunti = self.analisi.aggiungi_appoggi_imu(self.sensore.currentData()[0], self.proposti)
        self.al_cambiato()
        self.aggiorna()
        self.riepilogo.setText(f"{aggiunti} eventi aggiunti. " + self.riepilogo.text())


class DialogoTaratura(QDialog):
    """Gli appoggi segnati a mano che fanno la taratura, uno per riga: di ognuno la durata segnata sul
    video e quella vista dal sensore. Solo numeri: della prova c'è l'impronta del file, non un nome."""

    COLONNE = ("giorno", "prova", "piede", "segnato (ms)", "sensore (ms)", "differenza (ms)", "conta")

    def __init__(self, analisi: Analisi, genitore: QWidget | None = None):
        super().__init__(genitore)
        self.analisi = analisi
        self.setWindowTitle("Taratura degli appoggi")
        self.riepilogo = QLabel()
        self.riepilogo.setWordWrap(True)
        self.tabella = QTableWidget(0, len(self.COLONNE))
        self.tabella.setHorizontalHeaderLabels(self.COLONNE)
        self.tabella.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.ricomincia = QPushButton("Ricomincia da capo…")
        self.ricomincia.setToolTip("Butta via tutti i confronti: la correzione torna a zero")
        self.ricomincia.clicked.connect(lambda: self.ricomincia_da_capo())
        colonna = QVBoxLayout(self)
        colonna.addWidget(self.riepilogo)
        colonna.addWidget(self.tabella, 1)
        riga = QHBoxLayout()
        riga.addWidget(self.ricomincia)
        riga.addStretch(1)
        chiudi = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        chiudi.rejected.connect(self.reject)
        riga.addWidget(chiudi)
        colonna.addLayout(riga)
        misura(self, 720, 460)
        self.aggiorna()

    def aggiorna(self) -> None:
        from tva_core.taratura_appoggi import CAMPIONI_MINIMI, FUORI_MISURA_MS

        taratura = self.analisi.taratura
        campioni = sorted(taratura.campioni, key=lambda c: (c.giorno, c.prova, c.contatto_ms))
        self.tabella.setRowCount(len(campioni))
        for riga, c in enumerate(campioni):
            conta = "sì" if abs(c.differenza_ms) <= FUORI_MISURA_MS else "no: fuori misura"
            celle = (
                c.giorno, c.prova[:8], c.lato, f"{c.segnato_ms:.0f}", f"{c.sensore_ms:.0f}",
                f"{c.differenza_ms:+.0f}", conta,
            )  # fmt: skip
            for colonna, testo in enumerate(celle):
                self.tabella.setItem(riga, colonna, QTableWidgetItem(testo))
        self.tabella.resizeColumnsToContents()
        self.ricomincia.setEnabled(bool(campioni))
        if taratura.pronta:
            testo = (
                f"{len(taratura.validi)} appoggi in {taratura.prove} prove. Correzione: "
                f"<b>{taratura.correzione_ms():+.0f} ms</b> sullo stacco, cioè sulla durata dell'appoggio. "
                f"Tolta la correzione, il sensore sbaglia di solito di ± {taratura.precisione_ms():.0f} ms."
            )
        else:
            testo = (
                f"{len(taratura.validi)} appoggi: ne servono almeno {CAMPIONI_MINIMI} perché la correzione "
                "si applichi."
            )
        self.riepilogo.setText(
            testo + " Ogni riga è un appoggio di cui hai segnato a mano contatto e stacco, e che il sensore "
            "ha misurato. La prova è l'impronta del file del sensore: niente nomi."
        )

    def ricomincia_da_capo(self, chiedi: bool = True) -> None:
        if chiedi:
            risposta = QMessageBox.question(
                self,
                "Taratura degli appoggi",
                "Buttare via tutti i confronti? La correzione torna a zero finché non segni altri appoggi. "
                "Non si può annullare.",
            )
            if risposta != QMessageBox.StandardButton.Yes:
                return
        self.analisi.ricomincia_taratura()
        self.aggiorna()


class DialogoFotocellule(QDialog):
    """Le porte delle fotocellule e il loro aggancio al video. Resta aperta mentre si naviga: si va al
    frame del passaggio, si sceglie la porta e la si aggancia."""

    COLONNE = ("porta", "dal via (s)", "tratto (s)", "velocità (m/s)", "frame", "scarto (ms)")

    def __init__(
        self, analisi: Analisi, vai_al_frame: Callable[[int], None], al_cambiato: Callable[[], None],
        genitore: QWidget | None = None,
    ):  # fmt: skip
        super().__init__(genitore)
        self.analisi, self.vai_al_frame, self.al_cambiato = analisi, vai_al_frame, al_cambiato
        self.setWindowTitle("Fotocellule")
        self.prova = QComboBox()
        for id_sorgente in analisi.fotocellule():
            self.prova.addItem(id_sorgente, id_sorgente)
        self.tabella = QTableWidget(0, len(self.COLONNE))
        self.tabella.setHorizontalHeaderLabels(self.COLONNE)
        self.tabella.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabella.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabella.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tabella.cellDoubleClicked.connect(lambda riga, _: self._vai(riga))
        self.stato = QLabel()
        self.stato.setWordWrap(True)
        aggancia = QPushButton("Aggancia la porta scelta al frame corrente")
        aggancia.clicked.connect(self._aggancia)
        togli = QPushButton("Togli gli agganci")
        togli.clicked.connect(self._togli)

        colonna = QVBoxLayout(self)
        spiegazione = QLabel(
            "<small>Lo 0 è il segnale di partenza. Per sincronizzare: vai al primo frame in cui l'atleta "
            "ha superato il raggio di una porta visibile (l'anca o il busto, all'altezza del raggio), "
            "scegli la porta e premi Aggancia. Una porta basta; con più porte lo scarto di ciascuna dice "
            "quale è stata interrotta prima o dopo (un braccio, una gamba). Il via si aggancia solo se il "
            "segnale si vede nel video. Doppio clic: al passaggio.</small>"
        )
        spiegazione.setWordWrap(True)
        colonna.addWidget(spiegazione)
        if self.prova.count() > 1:
            riga = QHBoxLayout()
            riga.addWidget(QLabel("Prova"))
            riga.addWidget(self.prova, 1)
            colonna.addLayout(riga)
        colonna.addWidget(self.tabella, 1)
        colonna.addWidget(self.stato)
        riga = QHBoxLayout()
        riga.addWidget(aggancia)
        riga.addWidget(togli)
        riga.addStretch(1)
        chiudi = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        chiudi.rejected.connect(self.reject)
        riga.addWidget(chiudi)
        colonna.addLayout(riga)
        misura(self, 640, 360)
        self.prova.currentIndexChanged.connect(lambda _: self.aggiorna())
        self.aggiorna()
        self.tabella.selectRow(1)  # la prima porta: il via di solito non si vede

    @property
    def id_sorgente(self) -> str | None:
        return self.prova.currentData()

    def aggiorna(self) -> None:
        if self.id_sorgente is None or self.id_sorgente not in self.analisi.fotocellule():
            self.tabella.setRowCount(0)
            self.stato.setText("Nessuna fotocellula nella sessione: File → Aggiungi fotocellule…")
            return
        porte = self.analisi.porte(self.id_sorgente)
        scelta = self.tabella.currentRow()

        def numero(valore, formato: str) -> str:
            return "—" if valore is None else format(valore, formato)

        self.tabella.setRowCount(len(porte))
        for riga, porta in enumerate(porte):
            frame = None if porta.frame is None else porta.frame + 1
            celle = (
                porta.nome, f"{porta.tempo_s:.3f}", numero(porta.parziale_s, ".3f"),
                numero(porta.velocita, ".2f"), numero(frame, "d"), numero(porta.scarto_ms, "+.1f"),
            )  # fmt: skip
            for colonna, testo in enumerate(celle):
                self.tabella.setItem(riga, colonna, QTableWidgetItem(testo))
        self.tabella.resizeColumnsToContents()
        if scelta >= 0:
            self.tabella.selectRow(scelta)
        self.stato.setText(self.analisi.descrivi_sincronizzazione(self.id_sorgente))

    def _vai(self, riga: int) -> None:
        porta = self.analisi.porte(self.id_sorgente)[riga]
        if porta.frame is not None:
            self.vai_al_frame(porta.frame)

    def _aggancia(self) -> None:
        riga = self.tabella.currentRow()
        if self.id_sorgente is None or riga < 0:
            QMessageBox.information(
                self, "Fotocellule", "Scegli nella tabella la porta passata in questo frame."
            )
            return
        self.analisi.aggancia_porta(self.id_sorgente, riga)
        self.al_cambiato()
        self.aggiorna()

    def _togli(self) -> None:
        if self.id_sorgente is not None:
            self.analisi.togli_agganci_porte(self.id_sorgente)
            self.al_cambiato()
            self.aggiorna()
