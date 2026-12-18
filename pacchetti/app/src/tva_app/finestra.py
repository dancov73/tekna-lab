"""Finestra principale: un video, i suoi frame, i tap, gli angoli e gli eventi."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from contextlib import suppress
from datetime import datetime
from functools import partial
from html import escape
from pathlib import Path

import numpy as np
import shiboken6
from PySide6.QtCore import QItemSelectionModel, QObject, QSettings, QSize, QStandardPaths, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QCloseEvent, QColor, QImage, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from tva_app import angoli
from tva_app.angoli import ElencoMisure, RigaMisura
from tva_app.barra import BarraAlta, NomeDelLavoro, comando_della_barra
from tva_app.benvenuto import Benvenuto, ricorda_tipo, tipo_per_le_nuove
from tva_app.carica_scena import DialogoCaricaScena, RigaDellaScena, RiquadroCarica, ricorda_il_lavoro
from tva_app.colori import COLORI_FRECCE, FONTI_APPOGGI
from tva_app.come_farla import ottiche_della_libreria
from tva_app.confronto import COLORE_A, COLORE_B, Confronto, GraficoConfronto, VistaB
from tva_app.controllo import (
    ANGOLI_DEL_SENSORE,
    CANALE_MODULO,
    DELLO_SCHELETRO,
    ETICHETTE_EVENTI,
    FRECCE,
    MISURA_DAL_DISEGNO,
    ORIGINE_RETE,
    POSTI_DEL_RIQUADRO,
    PREFISSO_LIBERA,
    Analisi,
    AppoggioDelPiede,
    DatiDelloScheletro,
    convenzione,
    formatta_valore,
)
from tva_app.corpo import (
    CHIAVE_MODO_SCHELETRO,
    CHIAVE_SCHELETRO,
    RUOLO_RIEPILOGO,
    BarraCorpo,
    DelegatoPunti,
    LavoroCorpo,
    ScaricaModelli,
    SceltaCorpo,
    SchedaCorpo,
    descrivi_modelli,
    migliaia,
    modello_in_uso,
    nome_da_mostrare,
    rete_in_uso,
    stimatore_della_rete,
    testo_del_punto,
)
from tva_app.cronometri import SIMBOLI
from tva_app.dall_alto import PiantaGrande, SchedaDallAlto
from tva_app.decodifica import (
    MEMORIA_ANTEPRIMA,
    ORIGINALE,
    PROXY,
    Decodificatore,
    GeneratoreProxy,
    LavoroSulVideo,
    rgb_originale,
)
from tva_app.dialoghi import (
    DialogoAnagrafica,
    DialogoAppoggiImu,
    DialogoCamere,
    DialogoCronometro,
    DialogoFotocellule,
    DialogoImportaSegnale,
    DialogoMarker,
    DialogoMisura,
    DialogoPassi,
    DialogoProfiliOttici,
    DialogoPuntoLibero,
    DialogoSerie,
    DialogoVisibilita,
)
from tva_app.disegni import PER_CHIAVE, STRUMENTI
from tva_app.documenti import FinestraGuida, documento, guida_della_lingua
from tva_app.esportazione import (
    DialogoEsportaVideo,
    Esportatore,
    descrivi_zoom,
    immagini_chiave_nel_montaggio,
    zoom_della_vista,
)
from tva_app.foglio import Foglio, foglio_della_prova, menu_del_foglio
from tva_app.grafici import PannelloSegnali
from tva_app.impostazioni import decimale
from tva_app.informazioni import TITOLO_DELLA_LINGUA, DialogoInformazioni, RigaInFondo, manca
from tva_app.libreria import (
    PARTE_CAMERA,
    PARTI,
    BarraDaCompletare,
    BarraScena,
    DialogoLibreriaScene,
    qualche_camera_calibrata,
    salva_la_scena,
    scena_completata,
    scena_da_fare,
    scena_di_un_altro_lavoro,
    scena_usata,
    scena_usata_da_fare,
    segna_la_scena,
    togli_i_clic_della_camera,
    usa_la_scena,
)
from tva_app.lingua import CHIAVE_LINGUA, LINGUE, Dato
from tva_app.lingua_qt import lingua_in_uso, proposto, scritto
from tva_app.modello import (
    CostruisciModelloCompleto,
    LavoroModello,
    MotoreDaLanciare,
    ScaricaFileDelModello,
    corsie_dei_muscoli,
    descrivi_file_del_modello,
    descrivi_file_delle_braccia,
    esporta_scena_3d,
    metti_risultato,
    modello_sul_video,
    preparazione,
    scena_del_modello,
)
from tva_app.montaggio import PannelloMontaggio
from tva_app.muscoli import DialogoMuscoli, SchedaMuscoli
from tva_app.oggetti import (
    SchedaScena,
    da_esportare,
    descrivi,
    ha_oggetti,
    lascia_trascinato,
    nome_di,
    prossimo_da_mettere,
)
from tva_app.oggetti import del_tipo as oggetto_del_tipo
from tva_app.oggetti import metti as metti_oggetto
from tva_app.oggetti import oggetto as oggetto_nel_video
from tva_app.oggetti import ritocca as ritocca_oggetto
from tva_app.pagella import CHIAVE_MOSTRA_RETE, DialogoPagella, croci_accese, rete_visibile_in_prova
from tva_app.pannelli import (
    APERTI_DI_PARTENZA,
    CHIAVE_SEGUI,
    PEZZI,
    STRATI,
    TASTO_SOLO_IL_VIDEO,
    TASTO_TUTTO,
    Striscia,
    aperti,
    prima_del_solo_video,
    ricorda_aperti,
    ricorda_prima_del_solo_video,
    ricorda_spenti,
    scambia_tutto,
    spenti,
)
from tva_app.piani import (
    NOMI_DEI_PIANI,
    SchedaPiani,
    metti_qui,
    metti_riferimento,
    riferimenti,
    scena_pronta,
    stato_del_piano,
    togli_riferimento,
)
from tva_app.piani import prossimo_da_mettere as prossimo_riferimento
from tva_app.prepara import apri_prepara
from tva_app.quando import (
    A_TRATTI,
    COSA_CENTRO,
    COSA_FORZA,
    COSA_VERTICALE,
    Quando,
    cosa_disegno,
    cosa_freccia,
    disegno_della_cosa,
    freccia_della_cosa,
)
from tva_app.riferimento_qui import SchedaRiferimento
from tva_app.riproduzione import ETICHETTE_VELOCITA, VELOCITA, Riproduzione
from tva_app.ritaglio import PannelloRitaglio
from tva_app.salvataggi import (
    cartella_provvisoria,
    documenti,
    percorso_proposto,
    porta_sul_computer,
    registrazione_dal_telefono,
    scrivi_o_avvisa,
)
from tva_app.scena import FinestraScena
from tva_app.schermo import schermo_piccolo
from tva_app.storia import Storia
from tva_app.tema import (
    ARANCIONE,
    ARANCIONE_CHIARO,
    ICONE,
    VERDE_FATTO,
    icona,
    icona_interruttore,
    logo,
    ridisegna,
)
from tva_app.timeline import CorsiaMisura, Timeline
from tva_app.tipo import ListaDelTipo, SchedaDelTipo
from tva_app.tracciamento import insegui, passa_di_camera, riconosci_aruco
from tva_app.velocita import durata_in_parole
from tva_app.versione import NOME_E_VERSIONE
from tva_app.vettori import RiquadroPunto, SchedaVettori, VassoioSensori
from tva_app.visibilita import Durata
from tva_app.vista import (
    COLORE_CENTRO_DI_MASSA,
    COLORE_FORZA,
    COLORE_VERTICALE,
    PASSO_ZOOM_TASTI,
    Anteprima,
    BarraSpaziatrice,
    Vista,
)
from tva_app.vista3d import Pannello3D, Ripresa3D, imposta_opzione_3d, opzioni_3d
from tva_core import (
    ANALISI_LIBERA,
    GRUPPI_DI_ANALISI,
    MODELLI,
    TIPI_DI_ANALISI,
    EventoDelTipo,
    Piano,
    nome_del_tipo,
)
from tva_core.dinamica import G, etichetta_standard
from tva_core.disegni import Disegno, Stile, TipoDisegno
from tva_core.libreria_scene import ScenaDellaLibreria
from tva_core.scheletro import adatta
from tva_io import (
    ErroreSorgente,
    ProvaFotocellule,
    importa_wplay,
    leggi_fotocellule,
    nuovo_id,
    percorso_proxy,
    prova_piu_vicina,
    registrazione_accanto,
)
from tva_io.modelli import MODELLO_PERSONE, modelli_mancanti
from tva_io.scene import elenca_la_libreria, leggi_dalla_libreria, salva_in_libreria
from tva_modello.dove import cartella_opensim, python_del_motore, trova_motore
from tva_modello.installa import cartella_modello
from tva_vision import DefinizioneMarker, Rilevamento, rileva, vicino

FILTRO_VIDEO = "Video (*.mp4 *.mov *.m4v *.avi *.mkv *.MP4 *.MOV);;Tutti i file (*)"
FILTRO_SESSIONE = "Sessione (*.tva.json)"
FILTRO_PREDEFINITO_HZ = 20
"""Il taglio proposto per il filtro dei grafici: toglie le vibrazioni, lascia la forma del passo."""
DISPOSIZIONI = (
    ("una", "una vista"),
    ("affiancate", "viste affiancate"),
    ("sovrapposte", "una sopra l'altra"),
)
MOSTRA_ANCHE_ACCANTO = (
    "mostra_griglia", "mostra_centro_di_massa", "mostra_verticale_centro_di_massa", "mostra_imu",
    "mostra_fase", "fonte_appoggi", "mostra_fotocellule", "mostra_oggetti",
)  # fmt: skip
"""Le scelte di cosa mostrare che valgono anche per le altre camere accanto."""
FILTRO_LAB = "Registrazioni Tekna-Cam Lab (*.json);;Tutti i file (*)"
FILTRO_FOTOCELLULE = "Esportazione delle fotocellule (*.xlsx);;Tutti i file (*)"
FILTRO_SEGNALI = (
    "Segnali (*.csv *.txt *.tsv *.wplay *.CSV *.TXT);;Registrazioni WitMotion (*.wplay);;Tutti i file (*)"
)
AGGANCIO_A_SCHERMO_PX = 14
"""Un tap entro questa distanza sullo schermo dal centro di un marker si aggancia al marker."""
STILE_INDICATORE = {
    ORIGINALE: ("ORIGINALE · tap attivo", "#1f7a3a"),
    PROXY: ("PROXY · attendi l'originale", "#a86400"),
    None: ("caricamento…", "#555555"),
}
PASSI = (
    ("prova", "Prova", "La prova e i suoi dati", "Atleta, camere, sensori e fotocellule della prova"),
    (
        "scena",
        "Scena",
        "Dove stanno le cose",
        "La camera, i piani su cui si misura e gli oggetti della scena",
    ),
    ("sincronizza", "Sincronizza", "Tempi allineati", "Camere e sensori sullo stesso orologio"),
    ("segna", "Segna", "Eventi e punti", "Contatti, stacchi, momenti chiave e punti del corpo"),
    ("analizza", "Analizza", "Misure e risultati", "Angoli, distanze, forze e cronometri"),
    ("racconta", "Racconta", "Immagini e tabelle", "Quello che si porta all'atleta: immagini e tabelle"),
)
"""I passi del lavoro, in alto: chiave, nome, titolo del pannello, spiegazione. Si va avanti in ordine,
ma ogni passo si apre quando serve."""
PASSO_INIZIALE = "segna"
LARGHEZZA_PANNELLO = 400
"""La larghezza minima del pannello di destra, e quella con cui parte su uno schermo piccolo (1280 punti
di un portatile con Windows al 150%, scelta AZ1 dell'utente del 18/12/2026): tutto ci sta; nel passo
Analizza le ultime schede si raggiungono con le frecce."""
ALTEZZA_SEGNAPOSTO = 52
"""La riga che resta al posto del video quando la scena è su un'altra finestra."""
ZOOM_SUL_PIEDE = 4.0
"""Nel giro degli appoggi il video si ingrandisce sul piede almeno così (quattro volte l'immagine intera)."""
RITARDO_COPIA_MS = 40
"""Dopo una modifica, quanto si aspetta a fare la copia per l'annulla: prima si ridisegna."""
DA_QUANDO_RIAPRI = {
    "it": "Da quando lo riapri, Tekna Lab sarà in italiano. Il lavoro aperto resta com'è.",
    "en": "Da quando lo riapri, Tekna Lab sarà in inglese. Il lavoro aperto resta com'è.",
}
"""Che cosa si dice a chi cambia lingua con un lavoro aperto."""
RITARDO_AGGIORNA_MS = 80
"""Scorrendo i frame (linea del tempo, rotella, frecce) si muovono subito video, grafici e cursori;
elenchi e pannelli si rifanno quando ci si ferma da questo tempo."""
PER_CHIAVE_TIPO = {s.tipo: s.nome for s in STRUMENTI if s.tipo is not None}


RITARDO_SCHELETRO_MS = 600
"""Dopo una correzione lo scheletro si rifà quando il coach si ferma un momento: non a ogni tap."""


class LavoroScheletro(QObject):
    """Lo scheletro di una camera che si adatta in un altro thread (`tva_core.scheletro.adatta`): il motore
    lavora su una copia dei dati, la finestra intanto risponde. `finito` porta i dati e lo scheletro, o
    l'errore."""

    finito = Signal(object, object)

    def __init__(self, dati: DatiDelloScheletro, genitore: QObject | None = None):
        super().__init__(genitore)
        self.dati = dati

    def avvia(self) -> None:
        threading.Thread(target=self._lavora, daemon=True).start()

    def _lavora(self) -> None:
        dati = self.dati
        try:
            esito = adatta(dati.osservati, dati.n, dati.fps, dati.appoggi)
        except Exception as errore:  # qualunque cosa vada storta, la finestra lo dice
            esito = errore
        with suppress(RuntimeError):  # la finestra si è chiusa nel frattempo: non c'è più a chi dirlo
            self.finito.emit(dati, esito)


class PannelloDelPasso(QWidget):
    """Il pannello di destra. Sugli schermi piccoli parte alla sua larghezza minima, così il video ha più
    spazio; sugli altri, largo quanto chiede. Il bordo si trascina sempre."""

    def sizeHint(self) -> QSize:
        misura = super().sizeHint()
        if schermo_piccolo(self.window()):
            misura.setWidth(self.minimumWidth())
        return misura


class Finestra(QMainWindow):
    def __init__(
        self,
        analisi: Analisi | None = None,
        cartella_proxy: Path | None = None,
        cartella_atleti: Path | None = None,
        cartella_profili: Path | None = None,
        cartella_dispositivi: Path | None = None,
        cartella_modelli: Path | None = None,
        cartella_libreria: Path | None = None,
        cambia_lingua: Callable[[str], None] | None = None,
    ):
        super().__init__()
        self._cambia_lingua = cambia_lingua
        """Rifà la finestra in un'altra lingua, senza un lavoro aperto; None: vale dalla prossima volta."""
        self.finestra_guida: FinestraGuida | None = None
        self.cartella_libreria = cartella_libreria
        """La libreria delle scene; None: la cartella dati dell'utente."""
        self._ricalibrando = False
        self._oggetti_da_rimettere: list[str] = []
        """«Ricalibra» in corso: finiti i riferimenti del piano della corsa, si passa a quelli del terreno."""
        self._scena_da_verificare: str | None = None
        """Il nome della scena della libreria appena messa nella prova: finché il coach non dice «Va bene»,
        sul video la griglia di verifica e la striscia «la camera si è mossa?»."""
        self._da_completare_chieste: set[str] = set()
        """Le scene da fare per cui la striscia «aggiornarla con i clic?» ha già avuto una risposta."""
        self._ancora_da_fare: dict[str, bool] = {}
        """Per id: la scena della libreria è ancora da fare (letta una volta sola, finché la libreria non
        cambia)."""
        self.cartella_modelli = cartella_modelli
        """I modelli della rete che riconosce il corpo; None: la cartella dati dell'utente."""
        self.crea_stimatore_corpo: Callable[[], object] | None = None
        """Nei test: una rete finta al posto di quella vera (e niente modelli da scaricare)."""
        self.lavoro_corpo: LavoroCorpo | None = None
        self.scelta_atleta: tuple[str, int, object] | None = None
        """Mentre il coach dice chi è l'atleta: la camera, il frame e le persone trovate lì dalla rete
        (None se lo indica di sua iniziativa, con «Indica sul video…»)."""
        """La rete al lavoro in sottofondo: resta anche quando la finestra si ricostruisce."""
        self.scarico_modelli: ScaricaModelli | None = None
        self._scelta_in_attesa: SceltaCorpo | None = None
        """Che cosa riconoscere appena i modelli sono arrivati."""
        self.scheda_corpo: SchedaCorpo | None = None
        self.barra_corpo: BarraCorpo | None = None
        self.scheda_vettori: SchedaVettori | None = None
        self.scheda_muscoli: SchedaMuscoli | None = None
        self._posto_della_scena: tuple[QTabWidget, int] | None = None
        """Dove sta la scheda «Oggetti» fra quelle del passo Scena; None finché il pannello non c'è."""
        self.motore_modello: MotoreDaLanciare | None = trova_motore()
        """Il motore del modello dell'atleta (OpenSim, in un programma a parte); None se non è installato.
        Nei test: un motore finto."""
        self.python_del_modello = python_del_motore() is not None
        """Il Python con OpenSim c'è: se mancano solo i file del modello, si possono scaricare."""
        self.cartella_opensim: Path | None = None
        """Dove stanno il Python con OpenSim e i file del modello; None: la cartella dati dell'utente."""
        self.lavoro_modello: LavoroModello | None = None
        """Il calcolo del modello in sottofondo: resta anche quando la finestra si ricostruisce."""
        self._camera_del_calcolo, self._calcolo_girato = "", False
        self._avanzamento_del_modello: tuple[float, str] = (0.0, "")
        self.scarico_del_modello: ScaricaFileDelModello | None = None
        self.costruzione_completo: CostruisciModelloCompleto | None = None
        """Il modello completo (con le braccia di MoBL-ARMS) che si costruisce in sottofondo."""
        self.pannello_3d: Pannello3D | None = None
        """La vista 3D del modello, accanto al video quando è accesa."""
        self.pianta_grande: PiantaGrande | None = None
        self.dall_alto = False
        """Nel passo Scena, la pianta grande al posto del video («Video · Dall'alto»): non si salva."""
        self.finestra_scena: FinestraScena | None = None
        self._a_schermo_intero = False
        self._pannello_a_schermo_intero = False
        """Il video e il 3D in una finestra a parte, da mettere su un secondo schermo."""
        self.scena_staccata = False
        self.segnaposto_scena: QFrame | None = None
        """Al posto del video, nella finestra dei comandi, finché la scena è staccata."""
        self.dialogo_muscoli: DialogoMuscoli | None = None
        """La finestra grande «Muscoli e angoli»: resta aperta mentre si scorre il video."""
        self.riquadro_punto: RiquadroPunto | None = None
        """Sul video, accanto al punto su cui si è fatto clic: le sue frecce da accendere."""
        self.vassoio: VassoioSensori | None = None
        """Sul video, a sinistra: i sensori da mettere sul corpo."""
        self.cartella_dispositivi = cartella_dispositivi
        """Libreria dei dispositivi e dei profili ottici; None: la cartella dati dell'utente."""
        self.cartella_profili = cartella_profili
        """Profili d'importazione dei segnali; None: la cartella di configurazione dell'utente."""
        self.cartella_proxy = cartella_proxy
        self.cartella_atleti = cartella_atleti
        """Anagrafica degli atleti; None: la cartella dati dell'utente."""
        self.analisi: Analisi | None = None
        self.decodificatore: Decodificatore | None = None
        self.generatore: GeneratoreProxy | None = None
        self.inseguimento: LavoroSulVideo | None = None
        self.riconoscimento: LavoroSulVideo | None = None
        self._marker: list[Rilevamento] | None = None
        """Marker nell'originale del frame corrente; None finché non arrivano."""
        self._punto_seguito: str | None = None
        self._note_passaggio: list[str] = []
        self.vista: Vista | None = None
        self.anteprime: dict[str, Anteprima] = {}
        """Le altre camere accanto alla vista, con la disposizione «affiancate» o «una sopra l'altra»."""
        self.decodificatori_anteprime: dict[str, Decodificatore] = {}
        self.generatori_anteprime: dict[str, GeneratoreProxy] = {}
        self.riproduzione: Riproduzione | None = None
        self.dialogo_camere: DialogoCamere | None = None
        self.dialogo_fotocellule: DialogoFotocellule | None = None
        self.dialogo_pagella: DialogoPagella | None = None
        self.crea_stimatore_pagella: Callable[[str], object] | None = None
        """Nei test: per nome di rete, una rete finta al posto di quella vera (e niente da scaricare)."""
        self.domanda_a_terra: tuple[str, str, int, AppoggioDelPiede, tuple[float, float]] | None = None
        """Dopo una correzione del metatarso o della punta in un appoggio: la camera, il punto, il fotogramma,
        l'appoggio e dove l'ha messo il coach, finché non risponde se vale per tutto l'appoggio."""
        self.giro_appoggi: tuple[str, str, int] | None = None
        """Il giro degli appoggi (tavola AQ3): la camera, il lato e il primo fotogramma dell'appoggio in cui
        si è (non il suo numero: aggiungendo un appoggio prima, i numeri cambiano)."""
        self._prima_del_giro: tuple[tuple[float, float] | None, float, bool] | None = None
        """Com'era il video prima del giro: centro e zoom dell'inquadratura, «segui l'atleta»."""
        self._invio_del_piede: str | None = None
        """A che cosa risponde Invio sopra il video: "domanda" (vale per tutto l'appoggio) o "giro"."""
        self.lavoro_scheletro: LavoroScheletro | None = None
        """Lo scheletro che si adatta in un altro thread, se ce n'è uno in corso."""
        self._scheletro_richiesto: str | None = None
        """«Rifai lo scheletro» mentre ce n'era già uno in corso: la camera da rifare appena finisce."""
        self.timer_scheletro = QTimer(self)
        self.timer_scheletro.setSingleShot(True)
        self.timer_scheletro.setInterval(RITARDO_SCHELETRO_MS)
        self.timer_scheletro.timeout.connect(self._adatta_lo_scheletro_ora)
        self.in_prova = False
        """Il coach sta segnando i fotogrammi di prova della pagella: sopra il video la loro barra, e lì i
        punti della rete non si vedono."""
        self.orologio = time.monotonic
        """Orologio della riproduzione: nei test si sostituisce con uno finto."""
        self.timer_riproduzione = QTimer(self)
        self.timer_riproduzione.setInterval(15)  # circa 60 volte al secondo
        self.timer_riproduzione.timeout.connect(self._passo_riproduzione)
        self.timer_anteprima = QTimer(self)
        self.timer_anteprima.setInterval(15)
        self.timer_anteprima.timeout.connect(self._passo_anteprima)
        self.timer_aggiorna = QTimer(self)
        self.timer_aggiorna.setSingleShot(True)
        self.timer_aggiorna.setInterval(RITARDO_AGGIORNA_MS)
        self.timer_aggiorna.timeout.connect(self._aggiorna_dopo_lo_scorrimento)
        self._indicatore_mostrato: str | None = ""
        """Il tipo d'immagine scritto nell'indicatore: lo stile si rifà solo quando cambia."""
        self._anteprima: tuple | None = None
        """(montaggio, da dove nel video, quando è partita) mentre si guarda l'anteprima del montaggio."""
        self._cambio_per_anteprima = False
        self.storia: Storia | None = None
        """Annulla e ripeti: le copie della sessione dopo ogni modifica."""
        self._registrazione_in_attesa = False
        self.confronto: Confronto | None = None
        """La prova B a confronto con quella aperta."""
        self.vista_b: VistaB | None = None
        self.decodificatore_b: Decodificatore | None = None
        self.generatore_b: GeneratoreProxy | None = None
        self.modo_confronto = "affiancate"
        self._ultima_b: tuple[int, QImage, str] | None = None
        """L'ultimo fotogramma di B arrivato: la vista si ricostruisce, il fotogramma resta."""
        self._crea_menu()
        self._crea_scorciatoie()
        self.azione_scena = QAction("Scena a parte", self)
        self.azione_scena.setIcon(icona("a_parte"))
        self.azione_scena.setCheckable(True)
        self.azione_scena.setEnabled(False)  # finché non c'è un video
        self.azione_scena.setToolTip(
            "Scena a parte: il video e il 3D passano in un'altra finestra, da mettere su un secondo schermo. "
            "Qui restano i passi, il pannello, i grafici e la linea del tempo"
        )
        self.azione_scena.toggled.connect(self._stacca_scena)
        self._crea_barra_alta()
        self.indicatore = QLabel()
        self.stato_proxy = QLabel()
        self.statusBar().addPermanentWidget(self.stato_proxy)
        self.statusBar().addPermanentWidget(self.indicatore)
        if analisi is None:
            self.setCentralWidget(self._benvenuto())
            self._aggiorna_titolo()
            self._aggiorna_passi()
        else:
            self.carica(analisi)

    # ----------------------------------------------------------------------- costruzione

    def _crea_menu(self) -> None:
        """Il menu sta dietro il pulsante ≡ della barra alta; le scorciatoie valgono anche a menu chiuso."""
        self.menu_principale = QMenu(self)
        menu = self.menu_principale.addMenu("&File")
        voci = [
            ("Apri &video…", QKeySequence.StandardKey.Open, self._apri_video),
            ("Apri &sessione…", QKeySequence("Ctrl+Shift+O"), self._apri_sessione),
            (
                "Apri &registrazione Tekna-Cam Lab…",
                QKeySequence("Ctrl+Shift+L"),
                self._scegli_registrazione_lab,
            ),
            ("Aggiungi &video alla sessione…", QKeySequence("Ctrl+Shift+V"), self._aggiungi_video),
            ("Aggiungi se&gnale…", QKeySequence("Ctrl+Shift+G"), self._aggiungi_segnale),
            ("Aggiungi &fotocellule…", QKeySequence("Ctrl+Shift+F"), self._aggiungi_fotocellule),
            ("&Salva sessione", QKeySequence.StandardKey.Save, self._salva),
            ("Salva sessione &con nome…", QKeySequence.StandardKey.SaveAs, self._salva_con_nome),
            ("Salva &immagine del frame…", QKeySequence("Ctrl+E"), self._salva_immagine),
            (
                "Salva immagine &senza disegni…",
                QKeySequence("Ctrl+Shift+E"),
                lambda: self._salva_immagine(con_disegni=False),
            ),
            ("Esporta &video…", QKeySequence("Ctrl+Shift+R"), self._esporta_video),
            # Scritta per esteso: su Windows la scorciatoia «standard» per uscire non ha nessun tasto.
            ("&Esci", QKeySequence("Ctrl+Q"), self.close),
        ]
        self.azioni_file: dict[str, QAction] = {}
        for testo, tasto, azione in voci:
            voce = QAction(testo, self)
            voce.setShortcut(tasto)
            voce.triggered.connect(azione)
            menu.addAction(voce)
            self.addAction(voce)
            self.azioni_file[testo.replace("&", "").rstrip("…")] = voce
        self._crea_comandi()
        anagrafica = QAction("&Anagrafica atleti…", self)
        anagrafica.setShortcut(QKeySequence("Ctrl+Shift+A"))
        anagrafica.triggered.connect(self._anagrafica)
        self.addAction(anagrafica)
        self.menu_principale.addMenu("&Atleti").addAction(anagrafica)
        profili = QAction("&Profili ottici…", self)
        profili.triggered.connect(self._profili_ottici)
        self.menu_principale.addMenu("&Dispositivi").addAction(profili)
        self.azione_libreria_scene = QAction("&Libreria delle scene…", self)
        self.azione_libreria_scene.triggered.connect(self._libreria_delle_scene)
        self.menu_principale.addAction(self.azione_libreria_scene)
        self.menu_principale.addSeparator()
        self.menu_lingua = self.menu_principale.addMenu(TITOLO_DELLA_LINGUA)
        gruppo = QActionGroup(self)
        self.azioni_lingua: dict[str, QAction] = {}
        for lingua, nome in LINGUE.items():
            voce = QAction(Dato(nome), self)
            voce.setCheckable(True)
            voce.setChecked(lingua == lingua_in_uso())
            voce.triggered.connect(partial(self._scegli_lingua, lingua))
            gruppo.addAction(voce)
            self.menu_lingua.addAction(voce)
            self.azioni_lingua[lingua] = voce
        self.azione_guida = QAction("&Guida", self)
        self.azione_guida.setShortcut(QKeySequence("F1"))
        self.azione_guida.triggered.connect(lambda: self._guida())
        self.addAction(self.azione_guida)
        self.menu_principale.addAction(self.azione_guida)
        self.azione_informazioni = QAction("&Informazioni…", self)
        self.azione_informazioni.triggered.connect(lambda: self._informazioni())
        self.menu_principale.addAction(self.azione_informazioni)

    def _azione(
        self, testo: str, funzione: Callable[[], object], tasti: tuple[str, ...], spiegazione: str
    ) -> QAction:
        """Un comando con le sue scorciatoie, valide in tutta la finestra, e la spiegazione con i tasti."""
        azione = QAction(testo, self)
        azione.setShortcuts([QKeySequence(t) for t in tasti])
        nomi = " o ".join(QKeySequence(t).toString(QKeySequence.SequenceFormat.NativeText) for t in tasti)
        azione.setToolTip(f"{spiegazione} ({nomi})" if nomi else spiegazione)
        azione.setStatusTip(azione.toolTip())
        azione.triggered.connect(funzione)
        self.addAction(azione)
        return azione

    def _crea_comandi(self) -> None:
        """Menu Modifica e barra dei comandi: gli stessi comandi delle scorciatoie, a portata di clic."""
        self.azione_momento = self._azione(
            "Momento chiave", self._momento_chiave, ("M",),
            "Segna un momento chiave in questo frame: un segno giallo sulla linea del tempo",
        )  # fmt: skip
        self.azione_segno_prima = self._azione(
            "◀ Segno", lambda: self._vai_al_segno(-1), ("Ctrl+Left",), "Al momento chiave o evento precedente"
        )
        self.azione_segno_dopo = self._azione(
            "Segno ▶", lambda: self._vai_al_segno(1), ("Ctrl+Right",), "Al momento chiave o evento successivo"
        )
        self.azione_togli_punto = self._azione(
            "Togli punto",
            self._cancella_punto,
            ("Delete", "Backspace"),
            "Toglie il punto scelto da questo frame",
        )
        self.azione_zoom = self._azione(
            "Zoom intero",
            lambda: self.vista and self.vista.azzera_zoom(),
            ("0",),
            "Torna all'immagine intera",
        )
        self.azione_ingrandisci = self._azione(
            "Ingrandisci",
            lambda: self.vista and self.vista.zooma_al_centro(PASSO_ZOOM_TASTI),
            ("+", "="),
            "Ingrandisce il video attorno al centro della vista",
        )
        self.azione_riduci = self._azione(
            "Riduci",
            lambda: self.vista and self.vista.zooma_al_centro(1 / PASSO_ZOOM_TASTI),
            ("-",),
            "Riduce il video attorno al centro della vista",
        )
        self.azione_annulla = self._azione("Annulla", self._annulla, ("Ctrl+Z",), "Annulla l'ultima modifica")
        self.azione_ripeti = self._azione(
            "Ripeti", self._ripeti, ("Ctrl+Shift+Z", "Ctrl+Y"), "Rifà la modifica appena annullata"
        )
        for azione, nome in ((self.azione_annulla, "annulla"), (self.azione_ripeti, "ripeti")):
            azione.setIcon(icona(nome, lato=20))
            azione.setEnabled(False)
        modifica = self.menu_principale.addMenu("&Modifica")
        modifica.addAction(self.azione_annulla)
        modifica.addAction(self.azione_ripeti)
        modifica.addSeparator()
        for azione in (self.azione_momento, self.azione_segno_prima, self.azione_segno_dopo):
            modifica.addAction(azione)
        modifica.addSeparator()
        modifica.addAction(self.azione_togli_punto)
        modifica.addAction(self.azione_ingrandisci)
        modifica.addAction(self.azione_riduci)
        modifica.addAction(self.azione_zoom)
        self.azione_taglia = self._azione(
            "Taglia alla testina", lambda: self._comando_montaggio("taglia"), ("X",),
            "Montaggio: divide il pezzo nel fotogramma corrente",
        )  # fmt: skip
        self.azione_fermo = self._azione(
            "Fermo immagine", lambda: self._comando_montaggio("fermo"), ("K",),
            "Montaggio: tiene il fotogramma corrente per qualche secondo",
        )  # fmt: skip
        self.azione_togli_pezzo = self._azione(
            "Togli il pezzo", lambda: self._comando_montaggio("togli"), ("Shift+Delete",),
            "Montaggio: toglie il pezzo scelto e chiude il buco (anche Canc, subito dopo averlo scelto)",
        )  # fmt: skip
        self.azione_anteprima = self._azione(
            "Anteprima del montaggio", self._anteprima_montaggio, ("Shift+Space",),
            "Il montaggio come uscirà: ralenti, fermi e cambi di camera",
        )  # fmt: skip
        self.azione_schermo_intero = self._azione(
            "Schermo intero",
            self._schermo_intero,
            ("F11",),
            "Solo il video e i suoi comandi, a tutto schermo",
        )
        self.azione_griglia = self._azione(
            "Griglia", lambda: self.mostra_griglia.toggle(), ("G",),
            "La griglia sul video: metrica sul piano calibrato, altrimenti regolare",
        )  # fmt: skip
        self.azione_griglia.setIcon(icona("griglia"))
        self.azione_segui = self._azione(
            "Segui ▶",
            lambda: self._segui(avanti=True),
            (),
            "Segue il punto scelto nei frame che vengono dopo",
        )
        self._crea_comandi_dello_spazio()
        for azione, nome in (
            (self.azione_momento, "momento"), (self.azione_segno_prima, "segno_prima"),
            (self.azione_segno_dopo, "segno_dopo"), (self.azione_segui, "segui"),
            (self.azione_togli_punto, "togli_punto"), (self.azione_zoom, "zoom_intero"),
        ):  # fmt: skip
            azione.setIcon(icona(nome))

        # Gli strumenti sul video: uno alla volta, ognuno con la sua lettera.
        self.gruppo_strumenti = QActionGroup(self)
        self.azioni_strumento: dict[str, QAction] = {}
        for strumento in STRUMENTI:
            tasti = (strumento.tasto,) if strumento.tasto else ()
            azione = self._azione(
                strumento.nome,
                partial(self._scegli_strumento, strumento.chiave),
                tasti,
                strumento.spiegazione,
            )
            azione.setIcon(icona(strumento.icona))
            azione.setCheckable(True)
            self.gruppo_strumenti.addAction(azione)
            self.azioni_strumento[strumento.chiave] = azione
        self.azioni_strumento["punti"].setChecked(True)
        self.strumento = "punti"
        self.stile_disegni: Stile | None = None
        """Lo stile dell'ultimo disegno cambiato: i disegni nuovi lo riprendono."""

        salva = self.azioni_file["Salva sessione"]
        salva.setIconText("Salva")
        salva.setIcon(icona("salva"))  # per la barra in alto, quando è stretta
        salva.setIconVisibleInMenu(False)
        salva.setToolTip("Salva la sessione (Ctrl+S)")
        immagine, senza = (
            self.azioni_file["Salva immagine del frame"],
            self.azioni_file["Salva immagine senza disegni"],
        )
        immagine.setIconText("Salva immagine")
        immagine.setIcon(icona("immagine"))
        immagine.setToolTip("Il frame a piena risoluzione, con i disegni come a schermo (Ctrl+E)")
        senza.setToolTip("Solo il frame, senza disegni (Ctrl+Maiusc+E)")
        self.azioni_con_video = [
            salva, immagine, senza, self.azione_momento, self.azione_segno_prima, self.azione_segno_dopo,
            self.azione_segui, self.azione_togli_punto, self.azione_zoom, self.azione_ingrandisci,
            self.azione_riduci, *self.azioni_strumento.values(),
            self.azioni_file["Esporta video"], self.azione_taglia, self.azione_fermo, self.azione_togli_pezzo,
            self.azione_anteprima, self.azione_schermo_intero, self.azione_griglia,
            *self.azioni_pezzi.values(), self.azione_solo_il_video, self.azione_tutto_sul_video,
            *self.azioni_strati.values(),
        ]  # fmt: skip
        for azione in self.azioni_con_video:
            azione.setEnabled(False)  # finché non c'è un video

    def _crea_comandi_dello_spazio(self) -> None:
        """Spazio al video: i pezzi della finestra che si aprono e si chiudono (da F2 a F6, F10 solo il
        video) e gli strati sopra il video (da 1 a 9, O tutto). Gli stessi comandi stanno nella striscia
        accanto al video, nel menu «Sul video» e nel menu Vista."""
        vista = self.menu_principale.addMenu("&Vista")
        self.azioni_pezzi: dict[str, QAction] = {}
        for pezzo in PEZZI:
            azione = self._azione(
                pezzo.nome,
                partial(self._scambia_pezzo, pezzo.chiave),
                (pezzo.tasto,),
                f"{pezzo.nome}: apri o chiudi",
            )
            azione.setCheckable(True)
            if pezzo.icona is not None:
                azione.setIcon(icona_interruttore(pezzo.icona))
            else:
                azione.setIconText(pezzo.corto)
            self.azioni_pezzi[pezzo.chiave] = azione
            vista.addAction(azione)
        self.azione_solo_il_video = self._azione(
            "Solo il video", self._solo_il_video, (TASTO_SOLO_IL_VIDEO,),
            "Chiude tutto intorno al video; di nuovo, torna com'era",
        )  # fmt: skip
        self.azione_solo_il_video.setIcon(icona("schermo_intero", colore="#CFCFCF", lato=18))
        vista.addAction(self.azione_solo_il_video)
        vista.addSeparator()
        self.menu_sul_video = QMenu("Sul video", self)
        self.azione_tutto_sul_video = self._azione(
            "Tutto", self._scambia_tutto_sul_video, (TASTO_TUTTO,),
            "Spegne tutto quello che c'è sopra il video; di nuovo, lo riaccende com'era",
        )  # fmt: skip
        self.menu_sul_video.addAction(self.azione_tutto_sul_video)
        self.menu_sul_video.addSeparator()
        self.azioni_strati: dict[str, QAction] = {}
        for chiave, nome, tasto in STRATI:
            azione = self._azione(
                nome, partial(self._scambia_strato, chiave), (tasto,), f"Sul video: {nome}, accendi o spegni"
            )
            azione.setCheckable(True)
            self.azioni_strati[chiave] = azione
            self.menu_sul_video.addAction(azione)
        self.menu_sul_video.addSeparator()
        self.azione_verticale = QAction("asse del baricentro (la verticale del centro di massa)", self)
        self.azione_verticale.setCheckable(True)
        self.azione_verticale.setToolTip("Accende e spegne la verticale, senza toccare il punto")
        self.azione_verticale.triggered.connect(
            lambda si: self.mostra_verticale.setChecked(si) if self.analisi is not None else None
        )
        self.menu_sul_video.addAction(self.azione_verticale)
        self.menu_sul_video.setToolTipsVisible(True)
        vista.addMenu(self.menu_sul_video)
        self._segna_strati()

    # ----------------------------------------------------------------------- spazio al video

    def _voluto(self, chiave: str) -> bool:
        """Il pezzo è voluto aperto: per la vista 3D la sua scelta, per gli altri quella ricordata. A
        schermo intero il pannello ha una scelta sua, che non si ricorda (parte chiuso)."""
        if chiave == "3d":
            return opzioni_3d().accanto
        if chiave == "pannello" and self._a_schermo_intero:
            return self._pannello_a_schermo_intero
        return chiave in aperti()

    def _si_vede(self, chiave: str) -> bool:
        """Il pezzo è aperto e ha qualcosa da mostrare: i grafici un segnale, la vista 3D il modello."""
        if not self._voluto(chiave):
            return False
        if chiave == "grafici":
            return self._ci_sono_grafici()
        if chiave == "3d":
            return scena_del_modello(self.analisi) is not None
        return True

    def _imposta_voluti(self, voluti: set[str]) -> None:
        """I pezzi da tenere aperti, tutti insieme."""
        if self._a_schermo_intero:
            self._pannello_a_schermo_intero = "pannello" in voluti
            voluti = (voluti - {"pannello"}) | (aperti() & {"pannello"})  # quello di fuori non cambia
        ricorda_aperti(voluti)
        if self._voluto("3d") != ("3d" in voluti):
            imposta_opzione_3d("accanto", "3d" in voluti)
            self._aggiorna_3d()
            if self.scheda_muscoli is not None:
                self.scheda_muscoli.aggiorna()
        self._metti_i_pezzi()
        self._segna_pezzi()

    def _scambia_pezzo(self, chiave: str) -> None:
        """Da un interruttore della striscia, dal suo tasto o dal menu Vista."""
        if self.analisi is None:
            return
        voluti = {pezzo.chiave for pezzo in PEZZI if self._voluto(pezzo.chiave)}
        self._imposta_voluti(voluti ^ {chiave})

    def _solo_il_video(self) -> None:
        """F10: chiude tutto quello che si vede intorno al video, ricordando com'era; di nuovo, lo
        riapre."""
        if self.analisi is None:
            return
        voluti = {pezzo.chiave for pezzo in PEZZI if self._voluto(pezzo.chiave)}
        if any(self._si_vede(pezzo.chiave) for pezzo in PEZZI):
            ricorda_prima_del_solo_video(voluti)
            self._imposta_voluti(set())
            self.statusBar().showMessage("Solo il video: F10 riapre quello che c'era", 6000)
        else:
            self._imposta_voluti(prima_del_solo_video() or set(APERTI_DI_PARTENZA))
            self.statusBar().clearMessage()

    def _metti_i_pezzi(self) -> None:
        """Apre e chiude i pezzi come sono voluti; i grafici si vedono solo se c'è qualcosa da
        disegnarci, la vista 3D solo con il modello (`_aggiorna_3d`)."""
        if self.analisi is None:
            return
        voluti = aperti()
        self.lati.widget(1).setVisible(self._voluto("pannello"))
        self.cursore.setVisible("linea" in voluti)
        self.barra_strumenti.setVisible("strumenti" in voluti)
        self._mostra_grafici()

    def _segna_pezzi(self) -> None:
        """Gli interruttori dicono che cosa si vede, e se c'è il modello per la vista 3D (i grafici li
        segna `_mostra_grafici`)."""
        if self.analisi is None:
            return
        for pezzo in PEZZI:
            if pezzo.chiave == "grafici":
                continue
            azione = self.azioni_pezzi[pezzo.chiave]
            azione.blockSignals(True)
            azione.setChecked(self._si_vede(pezzo.chiave))
            azione.blockSignals(False)
        con_il_modello = scena_del_modello(self.analisi) is not None
        self.azioni_pezzi["3d"].setEnabled(con_il_modello)
        self.azioni_pezzi["3d"].setToolTip(
            "Vista 3D accanto al video (F5)"
            if con_il_modello
            else "Vista 3D accanto al video (F5): prima calcola il modello, nella scheda Muscoli"
        )

    def _scambia_strato(self, chiave: str) -> None:
        """Da un tasto da 1 a 9 o dal menu «Sul video»: uno strato sopra il video si spegne o si riaccende."""
        spenti_ora = spenti()
        spenti_ora ^= {chiave}
        ricorda_spenti(spenti_ora)
        self._segna_strati()

    def _scambia_tutto_sul_video(self) -> None:
        """«O»: via tutto quello che c'è sopra il video; di nuovo, torna com'era."""
        ricorda_spenti(scambia_tutto(spenti()))
        self._segna_strati()

    def _segna_strati(self) -> None:
        """Gli strati spenti valgono per tutte le viste (anche le camere accanto e la prova B)."""
        spenti_ora = spenti()
        for chiave, azione in self.azioni_strati.items():
            azione.blockSignals(True)
            azione.setChecked(chiave not in spenti_ora)
            azione.blockSignals(False)
        tutto_spento = len(spenti_ora) == len(STRATI)
        self.azione_tutto_sul_video.setText("Riaccendi com'era" if tutto_spento else "Spegni tutto")
        for vista in self.findChildren(Vista):
            vista.imposta_spenti(spenti_ora)

    def _punti_spenti(self, strato: str) -> None:
        self.statusBar().showMessage(
            "I punti della scena sono spenti sul video: per metterli o spostarli riaccendi le linee guida "
            "(tasto 7)"
            if strato == "guide"
            else "I punti del corpo sono spenti sul video: per metterli o spostarli riaccendili (tasto 1)",
            6000,
        )

    def _crea_barra_alta(self) -> None:
        """In alto: marchio, menu, la sessione e il suo tipo di analisi, i passi del lavoro, Salva ed
        Esporta."""
        marchio = QLabel()
        marchio.setPixmap(logo(26))
        menu = QToolButton()
        menu.setObjectName("menu_principale")
        menu.setIcon(icona("menu"))
        menu.setIconSize(QSize(20, 20))
        menu.setToolTip("Menu: file, modifica, atleti, dispositivi")
        menu.setMenu(self.menu_principale)
        menu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.etichetta_sessione = NomeDelLavoro()
        self.pulsante_tipo = QToolButton()
        self.pulsante_tipo.setObjectName("tipo_analisi")
        self.pulsante_tipo.setFixedHeight(28)
        self.pulsante_tipo.setIconSize(QSize(20, 20))
        self.pulsante_tipo.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.pulsante_tipo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.pulsante_tipo.setMenu(self._menu_dei_tipi())
        self.pulsanti_passo: dict[str, QPushButton] = {}
        for chiave, nome, _titolo, spiegazione in PASSI:
            pulsante = QPushButton(nome)
            pulsante.setProperty("passo", "dopo")
            pulsante.setToolTip(spiegazione)
            pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            pulsante.clicked.connect(partial(self._scegli_passo, chiave))
            self.pulsanti_passo[chiave] = pulsante
        annulla, ripeti = (
            comando_della_barra(a, "icona_barra") for a in (self.azione_annulla, self.azione_ripeti)
        )
        scena = comando_della_barra(self.azione_scena)
        salva = comando_della_barra(self.azioni_file["Salva sessione"])
        # Esporta: per ora le immagini del frame; il video con i disegni arriverà qui.
        self.pulsante_esporta = QToolButton()
        self.pulsante_esporta.setText("Esporta")
        self.pulsante_esporta.setProperty("tipo", "primario")
        self.pulsante_esporta.setToolTip("Il video del montaggio, l'immagine del frame con o senza disegni")
        self.pulsante_esporta.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.pulsante_esporta.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        scelte = QMenu(self.pulsante_esporta)
        scelte.addAction(self.azioni_file["Esporta video"])
        scelte.addAction(self.azioni_file["Salva immagine del frame"])
        scelte.addAction(self.azioni_file["Salva immagine senza disegni"])
        self.pulsante_esporta.setMenu(scelte)
        self.pulsante_esporta.setEnabled(False)  # finché non c'è un video
        self.barra_alta = BarraAlta(
            (marchio, menu),
            self.etichetta_sessione,
            self.pulsante_tipo,
            list(self.pulsanti_passo.values()),
            (annulla, ripeti, scena, salva, self.pulsante_esporta),
            in_icona=(scena, salva),
        )
        self.setMenuWidget(self.barra_alta)

    def _benvenuto(self) -> QWidget:
        """Senza una prova aperta: il tipo di analisi, poi i modi di cominciare."""
        return Benvenuto(
            apri=(
                ("Apri video…", "Ctrl+O", self._apri_video),
                ("Apri Tekna-Cam Lab…", "Ctrl+Maiusc+L", self._scegli_registrazione_lab),
                ("Prepara la ripresa…", "", lambda: self._prepara(None)),
            ),
            riprendi=("Apri sessione…", "Ctrl+Maiusc+O", self._apri_sessione),
            scene=lambda tipo: elenca_la_libreria(self.cartella_libreria, tipo),
            in_fondo=RigaInFondo(self._informazioni, self._guida, self._scegli_lingua),
        )

    def _informazioni(self) -> None:
        DialogoInformazioni(self._guida, self).exec()

    def _guida(self) -> None:
        """La guida resta aperta accanto al lavoro: una sola, e di nuovo in primo piano se c'è già."""
        if self.finestra_guida is None:
            percorso = documento(guida_della_lingua(lingua_in_uso()))
            if percorso is None:
                manca(self)
                return
            self.finestra_guida = FinestraGuida(percorso, self)
        self.finestra_guida.show()
        self.finestra_guida.raise_()
        self.finestra_guida.activateWindow()

    def _scegli_lingua(self, lingua: str, *_altro: object) -> None:
        """Senza un lavoro aperto la lingua cambia subito; con un lavoro aperto, da quando si riapre."""
        QSettings().setValue(CHIAVE_LINGUA, lingua)
        if lingua == lingua_in_uso():
            return
        if self.analisi is None and self._cambia_lingua is not None:
            self._cambia_lingua(lingua)
            return
        QMessageBox.information(self, "Lingua", DA_QUANDO_RIAPRI[lingua])

    def _menu_dei_tipi(self) -> QMenu:
        """I tipi di analisi a gruppi, per cambiare quello della sessione: i non pronti sono spenti."""
        menu = QMenu(self)
        self.azioni_tipo: dict[str, QAction] = {}
        for gruppo in GRUPPI_DI_ANALISI:
            titolo = QLabel(gruppo.upper())
            titolo.setProperty("ruolo", "occhiello")
            titolo.setContentsMargins(14, 8, 14, 2)
            intestazione = QWidgetAction(menu)
            intestazione.setDefaultWidget(titolo)
            menu.addAction(intestazione)
            for tipo in TIPI_DI_ANALISI:
                if tipo.gruppo != gruppo:
                    continue
                azione = QAction(tipo.nome if tipo.pronto else f"{tipo.nome} · più avanti", menu)
                azione.setCheckable(True)
                azione.setEnabled(tipo.pronto)
                azione.triggered.connect(partial(self._cambia_tipo, tipo.chiave))
                menu.addAction(azione)
                self.azioni_tipo[tipo.chiave] = azione
        return menu

    def _cambia_tipo(self, chiave: str, _spuntata: bool = False) -> None:
        """Dal menu in alto: il tipo della sessione aperta, che diventa anche quello delle prossime."""
        if self.analisi is None:
            return
        self.analisi.imposta_tipo_analisi(chiave)
        ricorda_tipo(chiave)
        self._aggiorna()
        self.statusBar().showMessage(f"Tipo di analisi: {nome_del_tipo(chiave)}", 4000)

    def _crea_strumenti(self) -> QToolBar:
        """A sinistra, gli strumenti sul video: scegliere, la mano, i punti, i disegni a famiglie (il
        pulsante tiene l'ultimo usato, la freccia accanto mostra gli altri), poi i comandi del frame."""
        barra = QToolBar("Strumenti")
        barra.setObjectName("strumenti")
        barra.setOrientation(Qt.Orientation.Vertical)
        barra.setMovable(False)
        barra.setIconSize(QSize(22, 22))
        barra.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.pulsanti_famiglia: dict[str, QToolButton] = {}
        famiglie: dict[str, list[str]] = {}
        for strumento in STRUMENTI:
            famiglie.setdefault(strumento.famiglia, []).append(strumento.chiave)
        gruppi = (
            ("seleziona", "mano"), ("punti",), ("linee", "frecce", "figure", "testo"), ("misure", "guarda"),
        )  # fmt: skip
        for n, gruppo in enumerate(gruppi):
            if n:
                barra.addSeparator()
            for famiglia in gruppo:
                chiavi = famiglie[famiglia]
                if len(chiavi) == 1:
                    barra.addAction(self.azioni_strumento[chiavi[0]])
                    continue
                pulsante = QToolButton()
                pulsante.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
                pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                scelte = QMenu(pulsante)
                for chiave in chiavi:
                    scelte.addAction(self.azioni_strumento[chiave])
                pulsante.setMenu(scelte)
                attuale = self.strumento if self.strumento in chiavi else chiavi[0]
                pulsante.setDefaultAction(self.azioni_strumento[attuale])
                self.pulsanti_famiglia[famiglia] = pulsante
                barra.addWidget(pulsante)
        comandi = (
            (self.azione_momento, self.azione_segno_prima, self.azione_segno_dopo),
            (self.azione_segui, self.azione_togli_punto),
            (self.azione_zoom, self.azione_griglia),  # salva immagine sta in Esporta e nel passo Racconta
        )
        for gruppo in comandi:
            barra.addSeparator()
            for azione in gruppo:
                barra.addAction(azione)
        return barra

    def _scegli_strumento(self, chiave: str) -> None:
        self.strumento = chiave
        self.azioni_strumento[chiave].setChecked(True)
        famiglia = PER_CHIAVE[chiave].famiglia
        if famiglia in getattr(self, "pulsanti_famiglia", {}):
            self.pulsanti_famiglia[famiglia].setDefaultAction(self.azioni_strumento[chiave])
        if self.vista is not None:
            self.vista.imposta_strumento(chiave)
            self._aggiorna_barra_corpo()
            self._aggiorna_vettori()
            self.statusBar().showMessage(f"{PER_CHIAVE[chiave].nome}: {PER_CHIAVE[chiave].spiegazione}", 6000)

    # ----------------------------------------------------------------------- montaggio ed esportazione

    def _mostra_montaggio(self, aperto: bool) -> None:
        QSettings().setValue("vista/montaggio", bool(aperto))
        self.pulsante_montaggio.setChecked(bool(aperto))
        self.pannello_montaggio.setVisible(bool(aperto))
        if aperto:
            self.pannello_montaggio.aggiorna()

    # ----------------------------------------------------------------------- annulla e ripeti

    # ----------------------------------------------------------------------- ritaglio delle tracce

    def _mostra_ritaglio(self, aperto: bool) -> None:
        QSettings().setValue("vista/ritaglio", bool(aperto))
        self._aggiorna_ritaglio()

    def _aggiorna_ritaglio(self) -> None:
        """Il pannello «Ritaglia» si vede nel passo Sincronizza, se è aperto; nel passo, su che cosa si
        lavora."""
        if self.analisi is None:
            return
        aperto = QSettings().value("vista/ritaglio", False, type=bool)
        visibile = aperto and self._passo_corrente() == "sincronizza"
        self.pannello_ritaglio.setVisible(visibile)
        self.pulsante_ritaglio.setChecked(aperto)
        self.testo_ritaglio.setText(f"<small>{self.analisi.riassunto_del_ritaglio()}</small>")
        if visibile:
            self.pannello_ritaglio.aggiorna()

    def _vai_all_istante(self, t_master_ns: int) -> None:
        """Un clic sulle corsie del ritaglio: il video va a quell'istante. Se la camera corrente non lo
        riprende (o l'ha tagliato) e un'altra sì, si passa a quella."""
        intere = [t for t in self.analisi.tracce_intere() if t.tipo == "camera"]
        corrente = next((t for t in intere if t.id == self.analisi.id_video), None)
        if corrente is None or not corrente.tenuta_ns[0] <= t_master_ns <= corrente.tenuta_ns[1]:
            altra = next((t for t in intere if t.tenuta_ns[0] <= t_master_ns <= t.tenuta_ns[1]), None)
            if altra is not None:
                self._mostra_camera(altra.id)
        self._vai(self.analisi.indice_del_master(t_master_ns))

    def _ritaglia(self, azione: Callable[[], list[str]], fatto: str, vai_a: str | None = None) -> None:
        """Un cambio dei ritagli: fermati i lavori, si ritaglia e la finestra si ricostruisce sulle
        tracce nuove. `azione` ritorna i nomi delle tracce che non ha potuto toccare."""
        analisi = self.analisi
        if analisi is None:
            return
        if self.inseguimento is not None or self.riconoscimento is not None or self.lavoro_corpo is not None:
            self.statusBar().showMessage("Aspetta che finisca il lavoro sui fotogrammi, poi ritaglia", 6000)
            return
        self._ferma_riproduzione(aggiorna=False)
        self._ferma_anteprima()
        col_fermo, revisione = analisi.fermo_dei_sensori() is not None, analisi.revisione
        saltate = azione()
        if analisi.revisione == revisione:
            perche = f"non resterebbe nulla di {', '.join(saltate)}" if saltate else "il ritaglio è già così"
            self.statusBar().showMessage(f"Niente da fare: {perche}", 6000)
            return
        if vai_a is not None:
            analisi.vai(0 if vai_a == "inizio" else analisi.n_frame - 1)
        self._ricarica()
        messaggi = [fatto]
        if saltate:
            messaggi.append(f"non toccate, perché non resterebbe nulla: {', '.join(saltate)}")
        da_parte = analisi.sessione.fuori_ritaglio()
        if da_parte:
            messaggi.append(f"{da_parte} fra punti ed eventi segnati nelle parti tagliate restano da parte")
        if col_fermo and analisi.fermo_dei_sensori() is None:
            messaggi.append("attenzione: nella parte tenuta non c'è più il fermo in piedi per il reset")
        self.statusBar().showMessage(" · ".join(messaggi), 12000)
        for dialogo in (self.dialogo_camere, getattr(self, "dialogo_appoggi_imu", None)):
            if dialogo is not None and dialogo.isVisible():
                dialogo.aggiorna()

    def _comincia_qui(self, t_master_ns: int, cosa: str) -> None:
        self._ritaglia(lambda: self.analisi.comincia_da(t_master_ns, cosa), "Il lavoro comincia da qui")

    def _finisci_qui(self, t_master_ns: int, cosa: str) -> None:
        self._ritaglia(lambda: self.analisi.finisci_a(t_master_ns, cosa), "Il lavoro finisce qui")

    def _bordo_del_ritaglio(self, id_sorgente: str, lato: str, t_master_ns: int) -> None:
        analisi = self.analisi
        nome = analisi.nome_registrazione(id_sorgente)

        def sposta() -> list[str]:
            return [] if analisi.sposta_bordo(id_sorgente, lato, t_master_ns) else [nome]

        quale = "L'inizio" if lato == "inizio" else "La fine"
        self._ritaglia(sposta, f"{quale} di {nome} è qui", lato if id_sorgente == analisi.id_video else None)

    def _lavora_sul_montaggio(self) -> None:
        """«Lavora solo su questo», dal montaggio: le tracce ritagliate dal primo all'ultimo pezzo."""
        self._ritaglia(
            lambda: self.analisi.lavora_sul_montaggio(),
            "Ora lavori solo sul montaggio: «Rimetti tutto», in Ritaglia (passo Sincronizza), riporta "
            "il resto",
        )

    def _rimetti_ritagli(self) -> None:
        self._ritaglia(lambda: self.analisi.rimetti_tracce() or [], "Le registrazioni sono tornate intere")

    def _cambio_della_sessione(self) -> None:
        """Dopo ogni modifica: la copia si fa una volta sola, quando l'azione è finita e lo schermo è
        già aggiornato (prima si vede il risultato, poi si prepara l'annulla)."""
        if not self._registrazione_in_attesa:
            self._registrazione_in_attesa = True
            QTimer.singleShot(RITARDO_COPIA_MS, self._registra_storia)

    def _registra_storia(self) -> None:
        self._registrazione_in_attesa = False
        if self.storia is None:
            return
        if self.inseguimento is not None or self.riconoscimento is not None:
            # Un lavoro lungo che tocca tanti frame: un solo passo, alla fine.
            self._registrazione_in_attesa = True
            QTimer.singleShot(250, self._registra_storia)
            return
        self.storia.registra()
        self._aggiorna_annulla()

    def _aggiorna_annulla(self) -> None:
        storia = self.storia
        indietro, avanti = (len(storia.indietro), len(storia.avanti)) if storia is not None else (0, 0)
        self.azione_annulla.setEnabled(indietro > 0)
        self.azione_ripeti.setEnabled(avanti > 0)
        self.azione_annulla.setToolTip(f"Annulla l'ultima modifica (Ctrl+Z) · {indietro} da annullare")
        self.azione_ripeti.setToolTip(f"Rifà la modifica annullata (Ctrl+Maiusc+Z) · {avanti} da rifare")

    def _annulla(self) -> None:
        self._torna("annulla")

    def _ripeti(self) -> None:
        self._torna("ripeti")

    def _torna(self, verso: str) -> None:
        if self.storia is None or self.inseguimento is not None or self.riconoscimento is not None:
            return
        self._conferma_ripresa()  # anche quello che si sta scrivendo in un campo: un segno, un numero
        self._registra_storia()  # una modifica appena fatta conta prima di tornare indietro
        fatto = self.storia.annulla() if verso == "annulla" else self.storia.ripeti()
        if not fatto:
            self.statusBar().showMessage(
                "Niente da annullare" if verso == "annulla" else "Niente da rifare", 4000
            )
            return
        self._ferma_riproduzione(aggiorna=False)
        self._ferma_anteprima()
        if self.storia.solo_contenuti:
            # Punti, eventi, misure, disegni, montaggio: la finestra è la stessa, si aggiorna e basta.
            self.vista.annulla_tracciato()
            if self.vista.selezionato not in self.analisi.sessione.disegni:
                self.vista.scegli_disegno(None)
            self._aggiorna()
        else:
            self._ricarica()  # camere, sensori, sincronizzazioni, impostazioni: tutto torna com'era
        self._aggiorna_annulla()
        self.statusBar().showMessage(
            "Annullata l'ultima modifica" if verso == "annulla" else "Rifatta la modifica annullata", 4000
        )

    # ----------------------------------------------------------------------- come si vede il video

    def _ricarica(self) -> None:
        """Ricostruisce viste e decodifica (rotazione cambiata), restando nel passo e nella scheda."""
        scheda = self._scheda_del_passo()
        self.carica(self.analisi)
        pagina = self.pagine.currentWidget()
        if isinstance(pagina, QTabWidget):
            pagina.setCurrentIndex(scheda)

    def _ruota_vista(self) -> None:
        self.analisi.ruota_vista()
        self._ricarica()

    def _specchia_vista(self) -> None:
        self.analisi.specchia_vista()
        self.vista.specchio = self.analisi.specchio()
        self.vista.update()
        self._aggiorna_titolo()

    def _schermo_intero(self) -> None:
        """F11: solo il video, gli strumenti e i comandi; di nuovo F11 torna com'era."""
        if self.analisi is None:
            return
        if self.scena_staccata:  # la scena è una finestra sua: a tutto schermo ci va lei
            scena = self.finestra_scena
            if scena.isFullScreen():
                scena.showNormal()
            else:
                scena.showFullScreen()
            return
        intero = not self._a_schermo_intero
        self._a_schermo_intero = intero
        self._pannello_a_schermo_intero = False  # a schermo intero il pannello parte chiuso (F2 lo apre)
        self._metti_i_pezzi()
        self._segna_pezzi()
        self.menuWidget().setVisible(not intero)
        self.statusBar().setVisible(not intero)
        if intero:
            self.showFullScreen()
        else:
            self.showNormal()

    def _anteprima_montaggio(self) -> None:
        """Il montaggio come uscirà, dall'istante corrente se è nel montaggio, altrimenti dall'inizio.
        Si vede la prima camera dell'inquadratura; le altre accanto se la disposizione delle viste lo
        prevede."""
        if self.analisi is None:
            return
        if self._anteprima is not None:
            self._ferma_anteprima()
            return
        self._ferma_riproduzione(aggiorna=False)
        if not self.pannello_montaggio.isVisible():
            self._mostra_montaggio(True)
        self.pannello_montaggio.conferma()
        montaggio = self.analisi.montaggio
        partenza = montaggio.tempo_montaggio(self.analisi.secondi_adesso())
        if partenza is None or partenza >= montaggio.durata_s - 0.05:
            partenza = 0.0
        self._anteprima = (montaggio, partenza, self.orologio())
        self._solo_proxy(True)
        self.pannello_montaggio.segna_anteprima(True)
        self.timer_anteprima.start()
        self._passo_anteprima()

    def _decodificatori(self) -> list[Decodificatore]:
        """Quello della vista, delle altre camere accanto e della prova B a confronto."""
        tutti = [self.decodificatore, *self.decodificatori_anteprime.values(), self.decodificatore_b]
        return [d for d in tutti if d is not None]

    def _solo_proxy(self, attivo: bool) -> None:
        for decodificatore in self._decodificatori():
            decodificatore.solo_proxy(attivo)

    def _passo_anteprima(self) -> None:
        if self._anteprima is None:
            self.timer_anteprima.stop()
            return
        montaggio, partenza, avvio = self._anteprima
        trascorso = partenza + self.orologio() - avvio
        finita = trascorso >= montaggio.durata_s
        _pezzo, t = montaggio.tempo_sessione_al(min(trascorso, montaggio.durata_s - 1e-6))
        camera = self.analisi.inquadratura_al(t, montaggio).camere[0]
        if camera != self.analisi.id_video:
            self._cambio_per_anteprima = True
            try:
                self._mostra_camera(camera)
            finally:
                self._cambio_per_anteprima = False
            self._solo_proxy(True)
        indice = self.analisi.indice_dai_secondi_sessione(t)
        if indice != self.analisi.indice:
            self._vai(indice, leggero=True)
        self.pannello_montaggio.traccia.tempo_in_anteprima = min(trascorso, montaggio.durata_s)
        self.pannello_montaggio.traccia.update()
        if finita:
            self._ferma_anteprima()

    def _ferma_anteprima(self) -> None:
        if self._anteprima is None:
            return
        self._anteprima = None
        self.pannello_montaggio.traccia.tempo_in_anteprima = None
        self.timer_anteprima.stop()
        self._solo_proxy(False)
        self.pannello_montaggio.segna_anteprima(False)
        self._aggiorna()

    def _comando_montaggio(self, comando: str) -> None:
        """X, K, Maiusc+Canc: aprono il montaggio se è chiuso, poi tagliano, fermano o tolgono."""
        if self.analisi is None:
            return
        if not self.pannello_montaggio.isVisible():
            self._mostra_montaggio(True)
        pannello = self.pannello_montaggio
        fatto = {
            "taglia": pannello.taglia_alla_testina,
            "fermo": pannello.fermo_alla_testina,
            "togli": pannello.togli_scelto,
        }[comando]()
        if fatto and comando == "togli":
            self.statusBar().showMessage("Tolto dal video da esportare (Ctrl+Z lo rimette)", 5000)
        if not fatto:
            spiegazioni = {
                "taglia": "Qui non si taglia: il fotogramma è tolto dal montaggio o è il primo del pezzo",
                "fermo": "Qui non si ferma: il fotogramma è tolto dal montaggio o è già un fermo",
                "togli": "Scegli un pezzo da togliere con un clic; l'ultimo pezzo di video resta",
            }
            self.statusBar().showMessage(spiegazioni[comando], 6000)

    def _montaggio_cambiato(self, montaggio) -> None:
        self.analisi.imposta_montaggio(montaggio)
        if self._anteprima is not None:  # continua da dov'è, con il montaggio nuovo
            prima, partenza, avvio = self._anteprima
            _indice, t = prima.tempo_sessione_al(partenza + self.orologio() - avvio)
            nuovo = self.analisi.montaggio
            da_dove = nuovo.tempo_montaggio(t)
            if da_dove is None:
                self._ferma_anteprima()
            else:
                self._anteprima = (nuovo, da_dove, self.orologio())
        self._aggiorna()

    def _vai_al_tempo(self, t: float, camera: str | None = None) -> None:
        """All'istante della sessione: nella camera indicata, o in quella corrente se lo riprende,
        altrimenti in quella che il montaggio mostra lì."""
        if camera is None:
            corrente = next(c for c in self.analisi.camere_nel_tempo() if c.id == self.analisi.id_video)
            if not corrente.copre(t):
                camera = self.analisi.inquadratura_al(t).camere[0]
        if camera is not None and camera != self.analisi.id_video:
            self._mostra_camera(camera)
        self._vai(self.analisi.indice_dai_secondi_sessione(t))

    def _esporta_video(self, vista_3d: str | None = None) -> None:
        """Il montaggio (senza: tutto il video) in un MP4, con i disegni come a schermo. Con il modello,
        anche la vista 3D: accanto al video o da sola (`vista_3d` la propone, dal riquadro della vista
        3D)."""
        if self.analisi is None:
            return
        self._ferma_riproduzione()
        self.pannello_montaggio.conferma()
        montaggio = self.analisi.montaggio
        quanti = len(montaggio.pezzi)
        durata = montaggio.durata_s
        descrizione = f"{quanti} {'pezzo' if quanti == 1 else 'pezzi'} · {durata_in_parole(durata)}"
        con_il_3d = scena_del_modello(self.analisi) is not None
        # Si esporta quello che si vede: ogni camera con lo zoom della sua vista (e «segui l'atleta»).
        zoom = {
            id_video: z
            for id_video, vista in ((self.analisi.id_video, self.vista), *self.anteprime.items())
            if (z := zoom_della_vista(vista)) is not None
        }
        dialogo = DialogoEsportaVideo(
            descrizione,
            bool(self.analisi.canali_visibili()),
            self,
            con_il_3d=con_il_3d,
            vista_3d=vista_3d,
            zoom=descrivi_zoom(zoom.get(self.analisi.id_video))
            or ("come a schermo: le altre camere ingrandite" if zoom else ""),
            immagini_chiave=len(immagini_chiave_nel_montaggio(self.analisi, montaggio)),
            montaggio=montaggio,
            ripresa_fps=self.analisi.fps_della_ripresa(),
        )
        if not dialogo.exec():
            return
        opzioni = dialogo.opzioni()
        origine = (self.analisi.percorso_sessione or self.analisi.sorgente.percorso).with_suffix("").name
        coda = "-3d" if opzioni.vista_3d == "sola" else "-montaggio"
        percorso, _ = QFileDialog.getSaveFileName(
            self,
            "Esporta il video",
            percorso_proposto(self.analisi, f"{origine}{coda}.mp4"),
            "Video MP4 (*.mp4)",
        )
        if not percorso:
            return
        percorso = Path(percorso).with_suffix(".mp4")
        ripresa = None
        disegna_il_3d = None
        if opzioni.vista_3d != "niente" and con_il_3d:
            come = self.pannello_3d.vista if self.pannello_3d is not None else None
            ripresa = Ripresa3D(self.analisi, self._cartella_delle_forme(), come)
            disegna_il_3d = ripresa.immagine
        try:
            esportatore = Esportatore(
                self.analisi, montaggio, opzioni, self.vista, disegna_il_3d, self.analisi.id_video, zoom
            )
        except Exception:
            if ripresa is not None:
                ripresa.chiudi()
            raise
        avanzamento = QProgressDialog("Esporto il video…", "Annulla", 0, len(esportatore), self)
        avanzamento.setWindowTitle("Esporta il video")
        avanzamento.setWindowModality(Qt.WindowModality.WindowModal)
        avanzamento.setMinimumDuration(300)

        def a_che_punto(fatti: int, totale: int) -> bool:
            avanzamento.setValue(fatti)
            QApplication.processEvents()
            return not avanzamento.wasCanceled()

        try:
            finito = esportatore.scrivi(percorso, a_che_punto)
        except (OSError, RuntimeError) as errore:
            QMessageBox.warning(self, "Esporta il video", f"Il video non si è scritto: {errore}")
            return
        finally:
            esportatore.chiudi()
            if ripresa is not None:
                ripresa.chiudi()
            avanzamento.close()
        larghezza, altezza = esportatore.dimensioni
        scritto = esportatore.scritto or percorso
        self.statusBar().showMessage(
            f"Video esportato: {scritto.name}, {larghezza}×{altezza}, {len(esportatore)} fotogrammi"
            if finito
            else "Esportazione annullata",
            10000,
        )
        if finito and scritto != percorso:
            QMessageBox.information(
                self,
                "Esporta il video",
                f"{percorso.name} è aperto in un altro programma e non si è potuto riscrivere.\n\n"
                f"Il video nuovo è accanto, con il nome {scritto.name}.",
            )

    # ----------------------------------------------------------------------- disegni

    def _disegno_finito(self, tipo: TipoDisegno, punti: list, ancore: list) -> None:
        """Un disegno tracciato sulla vista. Angolo e distanza sui punti del corpo diventano misure."""
        if tipo in MISURA_DAL_DISEGNO and ancore and all(ancore):
            nome, nuova = self.analisi.misura_dal_disegno(tipo, list(ancore))
            nome = nome.removeprefix(PREFISSO_LIBERA)
            self.statusBar().showMessage(
                f"Misura «{nome}» aggiunta: segue i punti in ogni frame, con la sua tabella (passo Analizza)"
                if nuova
                else f"C'è già la misura «{nome}» su questi punti",
                10000,
            )
            self._aggiorna()
            return
        testo = ""
        if tipo is TipoDisegno.ETICHETTA:
            testo, ok = QInputDialog.getText(self, "Etichetta", "Testo dell'etichetta:")
            if not ok or not testo.strip():
                return
        elif tipo is TipoDisegno.NUMERO:
            testo = str(self.analisi.prossimo_numero())
        stile = self.stile_disegni
        disegno = self.analisi.aggiungi_disegno(tipo, punti, ancore, stile, testo.strip())
        self._aggiorna()
        self.vista.scegli_disegno(disegno.id)

    def _disegno_selezionato(self, _id_disegno: str | None) -> None:
        self.pannello_montaggio.scelto_ora = False  # Canc toglie il disegno, non un pezzo del montaggio
        self._riempi_disegni()

    def _modifica_disegno(self, id_disegno: str, **modifiche) -> None:
        try:
            disegno = self.analisi.modifica_disegno(id_disegno, **modifiche)
        except ValueError as errore:
            self.statusBar().showMessage(str(errore).capitalize(), 8000)
            return
        if "stile" in modifiche:
            self.stile_disegni = disegno.stile
        self._aggiorna()

    def _togli_disegno(self, id_disegno: str) -> None:
        self.analisi.togli_disegno(id_disegno)
        self.vista.scegli_disegno(None)
        self._aggiorna()

    def _disegno_scelto_nell_elenco(self) -> Disegno | None:
        voce = self.elenco_disegni.currentItem()
        return (
            None if voce is None else self.analisi.sessione.disegni.get(voce.data(Qt.ItemDataRole.UserRole))
        )

    def _vai_al_disegno(self) -> None:
        """Al fotogramma in cui il disegno è stato fatto, con lo strumento Seleziona e il disegno scelto."""
        disegno = self._disegno_scelto_nell_elenco()
        if disegno is None:
            return
        indice = self.analisi.dove_si_vede(disegno)
        self._scegli_strumento("seleziona")
        self._vai(indice)
        self.vista.scegli_disegno(disegno.id)

    def _togli_disegno_scelto(self) -> None:
        disegno = self._disegno_scelto_nell_elenco()
        if disegno is not None:
            self._togli_disegno(disegno.id)

    @staticmethod
    def nome_del_disegno(disegno: Disegno) -> str:
        """Nella linea del tempo: «disegno: linea 2»."""
        nome = PER_CHIAVE_TIPO.get(disegno.tipo, str(disegno.tipo)).lower()
        return f"disegno: {nome} " + (f"«{disegno.testo}»" if disegno.testo else disegno.id.removeprefix("d"))

    def descrivi_disegno(self, disegno: Disegno) -> str:
        nome = PER_CHIAVE_TIPO.get(disegno.tipo, str(disegno.tipo))
        if disegno.testo:
            nome += f" «{disegno.testo}»"
        if disegno.da is None and disegno.a is None:
            quando = self.analisi.testo_del_quando(cosa_disegno(disegno.id))
        elif disegno.da == disegno.a:
            quando = f"solo nel fotogramma {disegno.da + 1}"
        elif disegno.a is None:
            quando = f"dal fotogramma {disegno.da + 1}"
        elif disegno.da is None:
            quando = f"fino al fotogramma {disegno.a + 1}"
        else:
            quando = f"fotogrammi da {disegno.da + 1} a {disegno.a + 1}"
        seguiti = [a for a in disegno.ancore if a]
        return f"{nome} · {quando}" + (f" · segue {', '.join(seguiti)}" if seguiti else "")

    def _riempi_disegni(self) -> None:
        scelto = self.vista.selezionato if self.vista is not None else None
        self.elenco_disegni.blockSignals(True)
        self.elenco_disegni.clear()
        for disegno in self.analisi.disegni():
            voce = QListWidgetItem(self.descrivi_disegno(disegno))
            voce.setData(Qt.ItemDataRole.UserRole, disegno.id)
            self.elenco_disegni.addItem(voce)
            if disegno.id == scelto:
                self.elenco_disegni.setCurrentItem(voce)
        self.elenco_disegni.blockSignals(False)

    def _scheda_disegni(self) -> QWidget:
        scheda = QWidget()
        colonna = QVBoxLayout(scheda)
        colonna.addWidget(
            self._testo(
                "<small>Gli strumenti sono a sinistra del video: linee, frecce, figure, testo e misure. "
                "Un vertice lasciato su un punto del corpo lo segue in ogni frame (Alt: resta libero). "
                "Con <b>Seleziona</b> (V) un disegno si sposta e si cambia accanto; Canc lo toglie.</small>"
            )
        )
        self.elenco_disegni = QListWidget()
        self.elenco_disegni.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.elenco_disegni.itemDoubleClicked.connect(lambda _voce: self._vai_al_disegno())
        colonna.addWidget(self.elenco_disegni, 1)
        riga = QHBoxLayout()
        riga.addWidget(self._pulsante("Vai al disegno", self._vai_al_disegno))
        riga.addWidget(self._pulsante("Togli", self._togli_disegno_scelto))
        colonna.addLayout(riga)
        self._riempi_disegni()
        return scheda

    def _scegli_passo(self, chiave: str) -> None:
        """Apre un passo del lavoro: il pannello a destra mostra le sue schede."""
        QSettings().setValue("vista/passo", chiave)
        if self.analisi is not None:
            indice = [p[0] for p in PASSI].index(chiave)
            _chiave, nome, titolo, _spiegazione = PASSI[indice]
            self.pagine.setCurrentIndex(indice)
            self.occhiello.setText(f"PASSO {indice + 1} · {nome.upper()}")
            self.titolo_passo.setText(titolo)
            dopo = PASSI[indice + 1] if indice + 1 < len(PASSI) else None
            self.pulsante_avanti.setVisible(dopo is not None)
            if dopo is not None:
                self.pulsante_avanti.setText(f"Avanti: {dopo[1]}")
            self._aggiorna_barra_corpo()
            self._aggiorna_vettori()
            self._aggiorna_ritaglio()
            self._scheda_cambiata()
        self._aggiorna_passi()

    def _passo_corrente(self) -> str:
        chiave = QSettings().value("vista/passo", PASSO_INIZIALE, type=str)
        return chiave if chiave in {p[0] for p in PASSI} else PASSO_INIZIALE

    def _passi_fatti(self) -> set[str]:
        """I passi con il lavoro già fatto: un segno ✓ in alto. Analizza e Racconta non finiscono mai."""
        analisi = self.analisi
        if analisi is None:
            return set()
        fatti = {"prova"}
        if scena_pronta(analisi):
            fatti.add("scena")
        if all(analisi.camera_sincronizzata(v) for v in analisi.video_della_sessione) and all(
            analisi.sincronizzato(s.id) for s in analisi.sorgenti_segnale
        ):
            fatti.add("sincronizza")
        if analisi.eventi():
            fatti.add("segna")
        return fatti

    def _aggiorna_passi(self) -> None:
        corrente, fatti = self._passo_corrente(), self._passi_fatti()
        for n, (chiave, nome, _titolo, _spiegazione) in enumerate(PASSI):
            pulsante = self.pulsanti_passo[chiave]
            pulsante.setEnabled(self.analisi is not None)
            if self.analisi is not None and chiave == corrente:
                stato = "attivo"
            else:
                stato = "fatto" if chiave in fatti else "dopo"
            pulsante.setText(f"{'✓' if stato == 'fatto' else n + 1}  {nome}")
            if pulsante.property("passo") != stato:
                pulsante.setProperty("passo", stato)
                ridisegna(pulsante)
        for n, trattino in enumerate(self.barra_alta.trattini):
            fatto = "si" if PASSI[n][0] in fatti else "no"
            if trattino.property("fatto") != fatto:
                trattino.setProperty("fatto", fatto)
                ridisegna(trattino)

    def _crea_scorciatoie(self) -> None:
        passi = {
            "Right": 1, "Left": -1, "Shift+Right": 10, "Shift+Left": -10,
            "PgDown": 100, "PgUp": -100,
        }  # fmt: skip
        for tasto, passo in passi.items():
            QShortcut(QKeySequence(tasto), self, lambda p=passo: self._sposta(p))
        # La barra spaziatrice: premuta e lasciata riproduce; tenuta giù fa trascinare l'immagine.
        self.barra_spaziatrice = BarraSpaziatrice(
            self,
            lambda: tuple(f for f in (self, self.finestra_scena) if f is not None),
            lambda: self.findChildren(Vista),
            self._riproduci,
        )
        QShortcut(QKeySequence("Home"), self, lambda: self._vai(0))
        QShortcut(QKeySequence("End"), self, lambda: self._vai(10**9))
        QShortcut(QKeySequence("Up"), self, lambda: self._cambia_punto(-1))
        QShortcut(QKeySequence("Down"), self, lambda: self._cambia_punto(1))
        # Con la scheda «Oggetti» davanti: l'oggetto scelto di un centimetro, o la sua dimensione di un passo.
        ritocchi = {"Alt+Right": (1, 0), "Alt+Left": (-1, 0), "Alt+Up": (0, 1), "Alt+Down": (0, -1)}
        for tasto, (a_destra, in_piu) in ritocchi.items():
            QShortcut(QKeySequence(tasto), self, lambda d=a_destra, p=in_piu: self._ritocca_oggetto(d, p))
        # Le risposte a un tratto da controllare: valgono solo mentre la barra è sul video.
        self.scorciatoie_dubbio = [
            QShortcut(QKeySequence("D"), self, self._scambia_dubbio),
            QShortcut(QKeySequence("Return"), self, self._invio),
            QShortcut(QKeySequence("Enter"), self, self._invio),
            QShortcut(QKeySequence("N"), self, self._dubbio_nascosto),
        ]
        for scorciatoia in self.scorciatoie_dubbio:
            scorciatoia.setEnabled(False)

    def carica(self, analisi: Analisi) -> None:
        if self.storia is None or self.storia.analisi is not analisi:
            self.storia = Storia(analisi)  # un'altra prova: si ricomincia
            self._scena_da_verificare, self._ricalibrando = None, False  # erano di quella di prima
            analisi.al_cambio = self._cambio_della_sessione
            self._aggiorna_annulla()
        if self.confronto is not None and self.confronto.a is not analisi:
            self._chiudi_confronto(aggiorna=False)  # un'altra prova: il confronto era con quella di prima
        if self.analisi is not analisi:
            self.scelta_atleta = None  # era di un'altra prova
            self.in_prova = False
            self.domanda_a_terra = self.giro_appoggi = self._prima_del_giro = None
            if self.dialogo_pagella is not None:  # la pagella era di quella prova
                self.dialogo_pagella.ferma(abbandona=True)
                self.dialogo_pagella.close()
                self.dialogo_pagella.deleteLater()
                self.dialogo_pagella = None
            if self.dialogo_muscoli is not None:
                self.dialogo_muscoli.close()  # i muscoli erano di quella prova
                self.dialogo_muscoli = None
        self._chiudi_lavori(anche_il_corpo=self.analisi is not analisi)
        for azione in self.azioni_con_video:
            azione.setEnabled(True)
        self.pulsante_esporta.setEnabled(True)
        if self.cartella_atleti is not None:
            analisi.cartella_atleti = self.cartella_atleti
        self.analisi = analisi
        video = analisi.video
        quarti = analisi.quarti_vista()
        self.vista = Vista(analisi, quarti, self._tap)
        self.vista.specchio = analisi.specchio()
        self.vista.crea_comandi(self._ruota_vista, self._specchia_vista, self._schermo_intero)
        self.vista.imposta_segui(QSettings().value(CHIAVE_SEGUI, False, type=bool))
        self.vista.al_cambio_segui = lambda acceso: QSettings().setValue(CHIAVE_SEGUI, bool(acceso))
        self.vista.crea_sul_video(self.menu_sul_video)
        self.vista.al_punti_spenti = self._punti_spenti
        self.vista.mostra_scheletro = QSettings().value("vista/scheletro", True, type=bool)
        self.vista.modo_scheletro = QSettings().value(CHIAVE_MODO_SCHELETRO, "tutti", type=str)
        self.barra_scena = self.vista.barra_scena = BarraScena(self.vista)
        self.barra_scena.al_va_bene = self._scena_va_bene
        self.barra_scena.al_ricalibra = self._ricalibra_la_scena
        self.barra_da_completare = self.vista.barra_da_completare = BarraDaCompletare(self.vista)
        self.barra_da_completare.al_aggiorna = self._completa_la_scena
        self.barra_da_completare.al_no = self._non_completare_la_scena
        self.barra_corpo = self.vista.barra_corpo = BarraCorpo(self.vista)
        self.barra_corpo.al_scambia = self._scambia_dubbio
        self.barra_corpo.al_va_bene = self._dubbio_va_bene
        self.barra_corpo.al_nascosto = self._dubbio_nascosto
        self.barra_corpo.al_prossimo = lambda: self._vai_al_dubbio(1)
        self.barra_corpo.al_annulla_scelta = self._annulla_scelta_atleta
        self.barra_corpo.al_vai_alla_scelta = self._vai_alla_scelta_atleta
        self.barra_corpo.al_prova = self._vai_alla_prova
        self.barra_corpo.al_mostra_rete = self._mostra_rete_in_prova
        self.barra_corpo.al_fine_prova = self._fine_prova
        self.barra_corpo.al_a_terra = self._risposta_a_terra
        self.barra_corpo.al_appoggio_va_bene = self._appoggio_va_bene
        self.barra_corpo.al_appoggio = self._appoggio_accanto
        self.barra_corpo.al_fine_appoggi = self._fine_appoggi
        self.vista.proposta_di = self._proposta_a_schermo
        self.vista.accanto_di = self._rete_accanto
        self.vista.rete_nascosta_di = self._rete_nascosta
        self.vista.al_atleta_scelto = self._atleta_scelto
        self.vista.al_scelta_annullata = self._annulla_scelta_atleta
        self.riquadro_punto = self.vista.riquadro = RiquadroPunto(analisi, self.vista)
        self.riquadro_punto.al_cambia = self._accendi_freccia
        self.riquadro_punto.al_sposta = self._prendi_sensore
        self.riquadro_punto.al_asse = self._asse_del_sensore
        self.riquadro_punto.al_azzera = self._azzera_qui
        self.riquadro_punto.al_inverti = self._inverti_sensore
        self.riquadro_punto.al_chiudi = self._chiudi_riquadro
        self.vassoio = self.vista.vassoio = VassoioSensori(analisi, self.vista)
        self.vassoio.al_prendi = self._prendi_sensore
        self.vassoio.al_azzera = self._azzera_qui
        self.vista.al_apri = self._apri_riquadro
        self.vista.al_metti_sensore = self._metti_sensore
        self.vista.al_lascia_posa = lambda: self._prendi_sensore(None)
        self.vista.al_metti_oggetto = self._metti_oggetto
        self.vista.al_metti_riferimento = self._metti_riferimento
        self.vista.al_lascia_riferimento = lambda: self._prendi_riferimento(None)
        self.vista.al_sposta_riferimento = self._sposta_riferimento
        self.vista.al_menu_riferimento = self._riferimento_qui
        self.scheda_riferimento = self.vista.scheda_riferimento = SchedaRiferimento(self.vista)
        self.scheda_riferimento.al_metti = self._metti_dalla_scheda
        self.scheda_riferimento.al_togli = self._togli_dalla_scheda
        self.scheda_riferimento.al_chiudi = self._scheda_riferimento_chiusa
        self.scheda_riferimento.al_sposta = self.vista.affina_scheda_riferimento
        self.vista.al_lascia_oggetto = lambda: self._prendi_oggetto(None)
        self.vista.al_scegli_oggetto = self._scegli_oggetto_dal_video
        self.vista.al_trascinato_oggetto = self._oggetto_trascinato
        self.vista.al_oggetto_fermo = self._oggetto_fermo
        self.vista.al_cambio_zoom = self._zoom_cambiato
        self.vista.al_scegli = self._scegli_punto
        self.vista.al_sposta = self._sposta_punto
        self.vista.al_passo = self._sposta
        self.vista.al_disegno_finito = self._disegno_finito
        self.vista.al_modifica_disegno = self._modifica_disegno
        self.vista.al_togli_disegno = self._togli_disegno
        self.vista.al_seleziona_disegno = self._disegno_selezionato
        self.vista.imposta_strumento(self.strumento)
        self.vista.mostra_altre_camere = QSettings().value("vista/altre_camere", True, type=bool)

        self.cursore = Timeline(analisi)
        self.cursore.setRange(0, analisi.n_frame - 1)
        self.cursore.setToolTip("")
        self.cursore.valueChanged.connect(self._scorri)
        self.cursore.al_scegli_camera = self._mostra_camera
        self.cursore.al_sposta_camera = lambda id_video, s: self._sposta_camera(id_video, round(s * 1e9))
        self.cursore.imposta_tracce(analisi.tracce_camere())
        self.cursore.al_sposta_fotocellule = lambda id_sorgente, s: self._sposta_segnale(
            id_sorgente, round(s * 1e9)
        )
        self.cursore.imposta_fotocellule(analisi.tracce_fotocellule())
        self.cursore.al_regola = self._regola_cambiata
        self.cursore.al_stessa_regola = self._stessa_regola
        self.cursore.al_tratti = lambda chiave, tratti: self._regola_cambiata(
            chiave, Quando(A_TRATTI, tuple(tratti))
        )
        self.cursore.al_togli_dal_video = self._togli_dal_video
        self.cursore.al_accendi_appoggi = self._accendi_gli_appoggi
        self.cursore.al_fonte_appoggi = self._prendi_gli_appoggi
        self.cursore.al_fascia = self._scambia_nella_fascia
        self.cursore.al_fascia_tutti = self._fascia_tutti
        self.posizione = QLabel()
        velocita = decimale("riproduzione/velocita", 0.125)
        self.riproduzione = Riproduzione(
            (video.tempi_ns - video.tempi_ns[0]) / 1e9, velocita if velocita in VELOCITA else 0.125
        )
        self.pulsante_play = self._pulsante("▶", self._riproduci)
        self.pulsante_play.setToolTip("Riproduci / pausa (barra spaziatrice)")
        self.pulsante_play.setProperty("tipo", "primario")
        self.pulsante_play.setFixedWidth(44)
        self.scelta_velocita = QComboBox()
        self.scelta_velocita.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scelta_velocita.setToolTip("Velocità rispetto al tempo reale, dai tempi veri dei frame")
        for valore in VELOCITA:
            self.scelta_velocita.addItem(ETICHETTE_VELOCITA[valore], valore)
        self.scelta_velocita.setCurrentIndex(VELOCITA.index(self.riproduzione.velocita))
        self.scelta_velocita.currentIndexChanged.connect(self._velocita_cambiata)
        self.ciclo = QCheckBox("ciclo")
        self.ciclo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.ciclo.toggled.connect(self._ciclo_cambiato)
        inizio = self._pulsante("⇤", lambda: self._segna_tratto(inizio=True))
        inizio.setToolTip("Il ciclo parte da questo frame")
        fine = self._pulsante("⇥", lambda: self._segna_tratto(inizio=False))
        fine.setToolTip("Il ciclo finisce a questo frame")
        tutto = self._pulsante("↔", self._tratto_intero)
        tutto.setToolTip("Il ciclo su tutto il video")
        for pulsante in (inizio, fine, tutto):
            pulsante.setFixedWidth(30)
        self.testo_tratto = QLabel()
        self.scelta_camera = QComboBox()
        self.scelta_camera.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scelta_camera.setToolTip("La camera mostrata: cambiando si resta allo stesso istante")
        self.scelta_camera.activated.connect(lambda i: self._mostra_camera(self.scelta_camera.itemData(i)))
        self.pulsante_camere = self._pulsante("Camere…", self._camere)
        self.scelta_disposizione = QComboBox()
        self.scelta_disposizione.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scelta_disposizione.setToolTip(
            "Le altre camere accanto, nello stesso istante: un clic su una la rende la camera su cui lavorare"
        )
        for valore, testo in DISPOSIZIONI:
            self.scelta_disposizione.addItem(testo, valore)
        self.scelta_disposizione.setCurrentIndex(
            max(self.scelta_disposizione.findData(QSettings().value("vista/disposizione", "una")), 0)
        )
        self.scelta_disposizione.activated.connect(self._disposizione_cambiata)
        # Sotto il video: riproduzione e passi a sinistra, camere e ciclo a destra.
        trasporto = QWidget()
        trasporto.setObjectName("trasporto")
        riga = QHBoxLayout(trasporto)
        riga.setContentsMargins(12, 6, 12, 6)
        riga.addWidget(self.pulsante_play)
        passi = (("-10", -10, "Maiusc+←"), ("-1", -1, "←"), ("+1", 1, "→"), ("+10", 10, "Maiusc+→"))
        for testo, passo, tasto in passi:
            pulsante = self._pulsante(testo, lambda _=False, p=passo: self._sposta(p))
            quanti = "un frame" if abs(passo) == 1 else f"{abs(passo)} frame"
            pulsante.setToolTip(f"{quanti} {'indietro' if passo < 0 else 'avanti'} ({tasto})")
            pulsante.setFixedWidth(44)
            riga.addWidget(pulsante)
        riga.addWidget(self.scelta_velocita)
        riga.addSpacing(10)
        riga.addWidget(self.posizione)
        riga.addStretch(1)
        riga.addWidget(self.scelta_camera)
        riga.addWidget(self.pulsante_camere)
        riga.addWidget(self.scelta_disposizione)
        self.interruttore_dall_alto = QWidget()
        coppia = QHBoxLayout(self.interruttore_dall_alto)
        coppia.setContentsMargins(10, 0, 0, 0)
        coppia.setSpacing(0)
        self.pulsante_video = self._pulsante("Video", lambda: self._vista_dall_alto(False))
        self.pulsante_dall_alto = self._pulsante("Dall'alto", lambda: self._vista_dall_alto(True))
        self.pulsante_dall_alto.setToolTip("La scena vista dall'alto, grande e in scala, al posto del video")
        gruppo = QButtonGroup(self.interruttore_dall_alto)
        for pulsante in (self.pulsante_video, self.pulsante_dall_alto):
            pulsante.setCheckable(True)
            gruppo.addButton(pulsante)
            coppia.addWidget(pulsante)
        self.pulsante_video.setChecked(not self.dall_alto)
        self.pulsante_dall_alto.setChecked(self.dall_alto)
        riga.addWidget(self.interruttore_dall_alto)
        riga.addSpacing(10)
        self.pulsante_montaggio = self._pulsante("Montaggio", self._mostra_montaggio)
        self.pulsante_montaggio.setIcon(icona("lama", lato=18))
        self.pulsante_montaggio.setCheckable(True)
        self.pulsante_montaggio.setToolTip(
            "I pezzi del video da esportare: tagli, ralenti, fermi immagine (X, K, Canc, tasto destro)"
        )
        riga.addWidget(self.pulsante_montaggio)
        riga.addWidget(self.ciclo)
        self._riempi_camere()
        for widget in (inizio, fine, tutto, self.testo_tratto):
            riga.addWidget(widget)
        self._aggiorna_tratto()
        self.grafici = PannelloSegnali(analisi, self._punto_scelto_nel_segnale, self._vai)
        self.grafici.al_sposta = self._sposta_segnale
        self.grafici.al_passo = self._sposta
        self.divisore = QSplitter(Qt.Orientation.Vertical)
        self.viste = QSplitter(Qt.Orientation.Horizontal)
        self.viste.setChildrenCollapsible(False)
        self.divisore.addWidget(self.viste)
        self.divisore.addWidget(self.grafici)
        self.divisore.setStretchFactor(0, 3)
        self.divisore.setStretchFactor(1, 1)
        self.pannello_montaggio = PannelloMontaggio(analisi)
        self.pannello_montaggio.al_cambia = self._montaggio_cambiato
        self.pannello_montaggio.al_vai = self._vai_al_tempo
        self.pannello_montaggio.al_esporta = self._esporta_video
        self.pannello_montaggio.al_anteprima = self._anteprima_montaggio
        self.pannello_montaggio.al_lavora_solo = self._lavora_sul_montaggio
        self.pannello_montaggio.segna_anteprima(self._anteprima is not None)
        aperto = QSettings().value("vista/montaggio", False, type=bool)
        self.pannello_montaggio.setVisible(aperto)
        self.pulsante_montaggio.setChecked(aperto)
        self.pannello_ritaglio = PannelloRitaglio(analisi)
        self.pannello_ritaglio.al_comincia = self._comincia_qui
        self.pannello_ritaglio.al_finisci = self._finisci_qui
        self.pannello_ritaglio.al_bordo = self._bordo_del_ritaglio
        self.pannello_ritaglio.al_rimetti = self._rimetti_ritagli
        self.pannello_ritaglio.al_vai = self._vai_all_istante
        self.pannello_ritaglio.al_chiudi = lambda: self._mostra_ritaglio(False)
        self.pannello_ritaglio.setVisible(False)  # si vede nel passo Sincronizza, se è aperto
        # Video e grafici al centro, il pannello del passo a destra: il bordo fra i due si trascina.
        # Prima i contenitori, vuoti e già uno dentro l'altro, poi i contenuti: con il foglio di stile
        # ogni volta che un widget cambia genitore Qt ripassa tutti i suoi figli, e montando le schede
        # dal basso ogni controllo veniva ripassato sette volte.
        centro = QWidget()
        centro.setObjectName("centro")
        colonna = QVBoxLayout(centro)
        colonna.setContentsMargins(0, 0, 0, 0)
        colonna.setSpacing(0)
        alto = QHBoxLayout()
        alto.setSpacing(0)
        colonna.addLayout(alto, 1)
        self.lati = QSplitter(Qt.Orientation.Horizontal)
        self.lati.setChildrenCollapsible(False)
        alto.addWidget(self.lati, 1)
        sinistra = QWidget()  # il video con, sul suo bordo destro, la striscia dei pannelli
        accanto = QHBoxLayout(sinistra)
        accanto.setContentsMargins(0, 0, 0, 0)
        accanto.setSpacing(0)
        accanto.addWidget(self.divisore, 1)
        self.striscia = Striscia(self.azioni_pezzi, self.azione_solo_il_video)
        accanto.addWidget(self.striscia)
        self.lati.addWidget(sinistra)
        self._crea_pannello(self.lati)
        self.lati.setStretchFactor(0, 1)
        self.lati.setStretchFactor(1, 0)
        self.barra_strumenti = self._crea_strumenti()
        alto.insertWidget(0, self.barra_strumenti)
        self._riga_alta = alto
        self.segnaposto_scena = None  # se c'era, è andato via con il centro di prima
        colonna.addWidget(trasporto)
        colonna.addWidget(self.pannello_ritaglio)
        colonna.addWidget(self.pannello_montaggio)
        colonna.addWidget(self.cursore)  # la linea del tempo, a tutta larghezza
        self.setCentralWidget(centro)

        sorgente = analisi.sorgente
        self.decodificatore = Decodificatore(sorgente.percorso, video, quarti, self)
        self.decodificatore.immagine_pronta.connect(self._immagine_pronta)
        self.decodificatore.errore.connect(self._errore)
        self.decodificatore.marker_pronti.connect(self._marker_pronti)
        self.decodificatore.imposta_marker(analisi.definizioni_marker)
        proxy = percorso_proxy(sorgente.impronta.sha256, self.cartella_proxy)
        if proxy.is_file():
            self.decodificatore.usa_proxy(proxy)
            self.stato_proxy.setText("Proxy pronto")
        elif sorgente.percorso.is_file():
            self.generatore = GeneratoreProxy(
                sorgente.percorso,
                sorgente.impronta.sha256,
                analisi.frame_del_file(),
                self.cartella_proxy,
                self,
            )
            self.generatore.avanzamento.connect(lambda n, tot: self.stato_proxy.setText(f"Proxy: {n}/{tot}"))
            self.generatore.pronto.connect(self._proxy_pronto)
            self.generatore.errore.connect(self._errore)
            self.generatore.avvia()
            self.stato_proxy.setText("Proxy: in preparazione")
        self._disponi_viste()
        self._metti_i_pezzi()
        self._segna_pezzi()
        self._segna_strati()
        self.azione_scena.setEnabled(True)
        if self.scena_staccata:  # la scena era su un'altra finestra: ci va anche quella nuova
            self._metti_nella_scena()
        self._vai(analisi.indice)
        self._mostra_scelta_atleta()  # se la rete aspettava di sapere chi è l'atleta, aspetta ancora
        self._mostra_verifica_della_scena()
        self.vista.setFocus()

    # ----------------------------------------------------------------------- più viste

    def _disponi_viste(self) -> None:
        """La vista della camera corrente e, con più camere e la disposizione scelta, le altre accanto
        nell'ordine delle camere: affiancate o una sopra l'altra."""
        self._chiudi_anteprime()
        disposizione = QSettings().value("vista/disposizione", "una")
        camere = self.analisi.video_della_sessione
        accanto = self._camere_accanto()
        insieme = bool(accanto) or (self.confronto is not None and self.modo_confronto == "affiancate")
        verticale = disposizione == "sovrapposte"
        self.viste.setOrientation(Qt.Orientation.Vertical if verticale else Qt.Orientation.Horizontal)
        for indice in reversed(range(self.viste.count())):
            widget = self.viste.widget(indice)
            if widget is self.pannello_3d or widget is self.pianta_grande:
                widget.setParent(None)  # torna in fondo, se serve: non si butta, ha già letto le ossa
            elif widget is not self.vista:
                widget.setParent(None)
                widget.deleteLater()
        self.vista_b = None
        for id_video in camere:
            if id_video == self.analisi.id_video:
                self.viste.addWidget(self.vista)
            elif id_video in accanto:
                self.viste.addWidget(self._crea_anteprima(id_video))
        if self.confronto is not None and self.modo_confronto == "affiancate":
            self.vista_b = self._crea_vista_b()
            self.viste.addWidget(self.vista_b)
        if self._serve_il_3d():
            if self.pannello_3d is None or self.pannello_3d.analisi is not self.analisi:
                if self.pannello_3d is not None:
                    self.pannello_3d.deleteLater()
                self.pannello_3d = Pannello3D(self.analisi, self._cartella_delle_forme())
                self.pannello_3d.vista.al_passo = self._sposta
            self.viste.addWidget(self.pannello_3d)
            self.pannello_3d.aggiorna()
        elif self.pannello_3d is not None:
            self.pannello_3d.deleteLater()
            self.pannello_3d = None
        if self.dall_alto:
            if self.pianta_grande is None or not shiboken6.isValid(self.pianta_grande):
                self.pianta_grande = PiantaGrande()  # la prima volta, o la finestra si è ricostruita
                self.pianta_grande.disegno.al_sposta = self._segno_spostato_sulla_pianta_grande
                self.pianta_grande.interruttore.al_modo = self._modo_dalla_pianta_grande
            self.viste.addWidget(self.pianta_grande)
            self._aggiorna_pianta_grande()
        for indice in range(self.viste.count()):  # con la pianta grande, le viste ci sono ma non si vedono
            widget = self.viste.widget(indice)
            widget.setVisible(not self.dall_alto or widget is self.pianta_grande)
        self.viste.setSizes([1000] * self.viste.count())
        self.vista.attiva = insieme
        self.vista.etichetta_camera = self._etichetta_camera(self.analisi.id_video) if insieme else None
        if self.vista_b is not None:
            self.vista.etichetta_camera = f"A · {self._etichetta_camera(self.analisi.id_video)}"
        self._aggiorna_anteprime()
        self._segna_strati()
        self.vista.update()

    # ----------------------------------------------------------------------- confronto tra due prove

    def _leggi_sessione(self, percorso: Path) -> Analisi | None:
        """Apre una sessione, chiedendo dove sono finiti i file spostati; None se si rinuncia o se il file
        non è una sessione che si può leggere (e lo dice)."""
        ricollega: dict[str, Path] = {}
        lasciati: set[str] = set()  # i video che il coach ha scelto di non ricollegare
        while True:
            try:
                analisi = Analisi.da_file_sessione(Path(percorso), ricollega=ricollega)
            except ErroreSorgente as errore:
                id_sorgente, motivo = next(iter(errore.problemi.items()))
                nuovo = self._chiedi_dove_sta(id_sorgente, motivo)
                if nuovo is not None:
                    ricollega[id_sorgente] = nuovo
                elif ricollega.pop(id_sorgente, None) is None:
                    return None
                else:  # aveva scelto il file sbagliato: si riprova senza, dai tempi tenuti in memoria
                    lasciati.add(id_sorgente)
                continue
            except (ValueError, KeyError, OSError) as errore:
                QMessageBox.warning(
                    self, "Apri sessione", f"La sessione non si apre.\n\n{Path(percorso).name}: {errore}"
                )
                return None
            # Un video che non c'è più si apre lo stesso, dai tempi tenuti in memoria: ma senza il file non
            # si vede niente e non si può seguire, riconoscere né esportare. Meglio chiedere dov'è finito.
            mancanti = [
                sorgente
                for sorgente in analisi.sessione.sorgenti.values()
                if sorgente.tipo == "video"
                and sorgente.id not in lasciati
                and not Path(sorgente.percorso).is_file()
            ]
            if not mancanti:
                if lasciati:
                    self.statusBar().showMessage(
                        "Manca il file di un video: si vedono i punti e le misure, non le immagini", 10000
                    )
                return analisi
            sorgente = mancanti[0]
            nuovo = self._chiedi_dove_sta(
                sorgente.id, f"{sorgente.percorso} non trovato: il video è stato spostato o rinominato."
            )
            if nuovo is None:
                lasciati.add(sorgente.id)
            else:
                ricollega[sorgente.id] = nuovo

    def _chiedi_dove_sta(self, id_sorgente: str, motivo: str) -> Path | None:
        QMessageBox.warning(self, "Sorgente da ricollegare", f"{motivo}\n\nIndica dove si trova ora il file.")
        nuovo, _ = QFileDialog.getOpenFileName(self, f"Ricollega «{id_sorgente}»", "", "Tutti i file (*)")
        return Path(nuovo) if nuovo else None

    def apri_sessione_da_file(self, percorso: Path) -> None:
        """Una sessione indicata all'avvio (trascinata sull'icona, «Apri con»): come da «Apri sessione»."""
        analisi = self._leggi_sessione(Path(percorso))
        if analisi is not None:
            ricorda_il_lavoro(percorso)
            self.carica(analisi)

    def _scegli_prova_b(self) -> None:
        if self.analisi is None:
            return
        percorso, _ = QFileDialog.getOpenFileName(self, "La prova da confrontare (B)", "", FILTRO_SESSIONE)
        if percorso:
            self.confronta_con(Path(percorso))

    def confronta_con(self, percorso: Path) -> None:
        """Apre la sessione B accanto alla prova aperta, allineata su un istante comune."""
        if self.analisi is not None and self.analisi.percorso_sessione == Path(percorso):
            QMessageBox.information(self, "Confronto", "È la stessa prova: scegli un'altra sessione.")
            return
        analisi_b = self._leggi_sessione(percorso)
        if analisi_b is None:
            return
        self._chiudi_confronto(aggiorna=False)
        self.confronto = Confronto(self.analisi, analisi_b, Path(percorso))
        video = analisi_b.video
        self._quarti_b = analisi_b.quarti_vista()
        sorgente = analisi_b.sorgente
        self.decodificatore_b = Decodificatore(
            sorgente.percorso, video, self._quarti_b, self, MEMORIA_ANTEPRIMA
        )
        self.decodificatore_b.immagine_pronta.connect(self._immagine_b)
        self.decodificatore_b.errore.connect(self._errore)
        proxy = percorso_proxy(sorgente.impronta.sha256, self.cartella_proxy)
        if proxy.is_file():
            self.decodificatore_b.usa_proxy(proxy)
        elif sorgente.percorso.is_file():
            self.generatore_b = GeneratoreProxy(
                sorgente.percorso, sorgente.impronta.sha256, len(video), self.cartella_proxy, self
            )
            self.generatore_b.pronto.connect(self.decodificatore_b.usa_proxy)
            self.generatore_b.errore.connect(self._errore)
            self.generatore_b.avvia()
        self._disponi_viste()
        self._riempi_confronto()
        self._sincronizza_b()

    def _crea_vista_b(self) -> VistaB:
        vista = VistaB(self.confronto.b, self._quarti_b)
        vista.specchio = self.confronto.b.specchio()
        vista.al_passo = self._sposta
        vista.etichetta_camera = f"B · {self.confronto.nome_b}"
        return vista

    def _chiudi_confronto(self, aggiorna: bool = True) -> None:
        if self.confronto is None:
            return
        if self.generatore_b is not None:
            self.generatore_b.annulla()
        if self.decodificatore_b is not None:
            self.decodificatore_b.chiudi()
            self.decodificatore_b.deleteLater()
        self.confronto = self.decodificatore_b = self.generatore_b = self._ultima_b = None
        if self.vista is not None:
            self.vista.sovrapposta = None
        if aggiorna and self.analisi is not None:
            self._disponi_viste()
            self._riempi_confronto()
            self._aggiorna()

    def _sincronizza_b(self, scorrendo: bool = False) -> None:
        """B allo stesso momento di A, secondo l'allineamento scelto."""
        if self.confronto is None or self.decodificatore_b is None:
            return
        indice, dentro = self.confronto.indice_b()
        self.confronto.b.vai(indice)
        if self._ultima_b is not None and self._ultima_b[0] == indice:
            self._immagine_b(*self._ultima_b)  # già arrivato: il decodificatore non lo rimanda
        self.decodificatore_b.richiedi(indice, scorrendo)
        if self.vista_b is not None:
            self.vista_b.fuori = not dentro
            self.vista_b.update()

    def _immagine_b(self, indice: int, immagine: QImage, tipo: str) -> None:
        if self.confronto is None or indice != self.confronto.b.indice:
            return
        self._ultima_b = (indice, immagine, tipo)
        if self.vista_b is not None:
            self.vista_b.mostra(indice, immagine, tipo)
        if self.modo_confronto == "sovrapposte" and self.vista is not None:
            self.vista.sovrapposta = immagine
            self.vista.update()

    def _modo_confronto_cambiato(self) -> None:
        self.modo_confronto = self.scelta_modo_confronto.currentData()
        self.vista.sovrapposta = None
        self.trasparenza_b.setVisible(self.modo_confronto == "sovrapposte")
        self._disponi_viste()
        self._sincronizza_b()

    def _allineamento_cambiato(self) -> None:
        if self.confronto is not None:
            self.confronto.allineamento = self.scelta_allineamento.currentData()
            self._sincronizza_b()
            self._riempi_confronto()

    def _scheda_confronto(self) -> QWidget:
        scheda = QWidget()
        colonna = QVBoxLayout(scheda)
        colonna.addWidget(
            self._testo(
                "<small>Questa prova (<b style='color:#FF9900'>A</b>) accanto a un'altra sessione salvata "
                "(<b style='color:#4FB3F0'>B</b>), allineate su un istante che hanno tutte e due: "
                "spostandosi in A, B mostra lo stesso momento. B si guarda soltanto.</small>"
            )
        )
        riga = QHBoxLayout()
        riga.addWidget(self._pulsante("Scegli la prova B…", self._scegli_prova_b))
        self.pulsante_chiudi_confronto = self._pulsante("Chiudi il confronto", self._chiudi_confronto)
        riga.addWidget(self.pulsante_chiudi_confronto)
        colonna.addLayout(riga)
        self.testo_b = self._testo()
        colonna.addWidget(self.testo_b)
        riga = QHBoxLayout()
        riga.addWidget(QLabel("Vista"))
        self.scelta_modo_confronto = QComboBox()
        self.scelta_modo_confronto.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for testo, valore in (
            ("affiancate", "affiancate"),
            ("sovrapposte", "sovrapposte"),
            ("solo A", "una"),
        ):
            self.scelta_modo_confronto.addItem(testo, valore)
        self.scelta_modo_confronto.setCurrentIndex(
            max(self.scelta_modo_confronto.findData(self.modo_confronto), 0)
        )
        self.scelta_modo_confronto.activated.connect(lambda _i: self._modo_confronto_cambiato())
        riga.addWidget(self.scelta_modo_confronto, 1)
        self.trasparenza_b = QSpinBox()
        self.trasparenza_b.setRange(10, 90)
        self.trasparenza_b.setSingleStep(10)
        self.trasparenza_b.setSuffix(" % B")
        self.trasparenza_b.setValue(round(self.vista.opacita_sovrapposta * 100))
        self.trasparenza_b.setToolTip("Quanto si vede B sopra A")
        self.trasparenza_b.valueChanged.connect(self._trasparenza_cambiata)
        self.trasparenza_b.setVisible(self.modo_confronto == "sovrapposte")
        riga.addWidget(self.trasparenza_b)
        colonna.addLayout(riga)
        riga = QHBoxLayout()
        riga.addWidget(QLabel("Allineate su"))
        self.scelta_allineamento = QComboBox()
        self.scelta_allineamento.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scelta_allineamento.activated.connect(lambda _i: self._allineamento_cambiato())
        riga.addWidget(self.scelta_allineamento, 1)
        colonna.addLayout(riga)
        self.tabella_confronto = QTableWidget(0, 4)
        self.tabella_confronto.setHorizontalHeaderLabels(["", "A", "B", "A − B"])
        for colonna_tabella, colore in ((1, COLORE_A), (2, COLORE_B)):
            self.tabella_confronto.horizontalHeaderItem(colonna_tabella).setForeground(colore)
        self.tabella_confronto.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabella_confronto.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tabella_confronto.verticalHeader().setVisible(False)
        intestazione = self.tabella_confronto.horizontalHeader()
        intestazione.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)  # i nomi lunghi si accorciano
        for colonna_tabella in (1, 2, 3):
            intestazione.setSectionResizeMode(colonna_tabella, QHeaderView.ResizeMode.ResizeToContents)
        colonna.addWidget(self.tabella_confronto, 1)
        riga = QHBoxLayout()
        riga.addWidget(QLabel("Grafico"))
        self.misura_confronto = QComboBox()
        self.misura_confronto.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.misura_confronto.activated.connect(lambda _i: self._misura_confronto_scelta())
        riga.addWidget(self.misura_confronto, 1)
        colonna.addLayout(riga)
        self.grafico_confronto = GraficoConfronto(lambda: self.confronto)
        colonna.addWidget(self.grafico_confronto)
        self._riempi_confronto()
        return scheda

    def _trasparenza_cambiata(self, valore: int) -> None:
        self.vista.opacita_sovrapposta = valore / 100
        self.vista.update()

    def _misura_confronto_scelta(self) -> None:
        self.grafico_confronto.misura = self.misura_confronto.currentData()
        self.grafico_confronto.update()

    def _riempi_confronto(self) -> None:
        confronto = self.confronto
        attivo = confronto is not None
        for widget in (
            self.pulsante_chiudi_confronto, self.scelta_modo_confronto, self.scelta_allineamento,
            self.tabella_confronto, self.misura_confronto, self.grafico_confronto,
        ):  # fmt: skip
            widget.setEnabled(attivo)
        if not attivo:
            self.testo_b.setText("<small>Nessuna prova B.</small>")
            self.tabella_confronto.setRowCount(0)
            self.scelta_allineamento.clear()
            self.misura_confronto.clear()
            self.grafico_confronto.misura = None
            self.grafico_confronto.update()
            return
        scarto = confronto.scarto_s
        quando = "stesso istante" if not scarto else f"B spostata di {-scarto:+.3f} s"
        self.testo_b.setText(f"<small><b style='color:#4FB3F0'>B</b>: {confronto.nome_b} · {quando}</small>")
        self.scelta_allineamento.blockSignals(True)
        self.scelta_allineamento.clear()
        for chiave, testo in confronto.scelte_allineamento():
            self.scelta_allineamento.addItem(testo, chiave)
        self.scelta_allineamento.setCurrentIndex(
            max(self.scelta_allineamento.findData(confronto.allineamento), 0)
        )
        self.scelta_allineamento.blockSignals(False)
        righe = confronto.righe()
        self.tabella_confronto.setRowCount(len(righe))
        for n, riga in enumerate(righe):
            celle = (riga.nome, riga.testo(riga.a), riga.testo(riga.b), riga.differenza)
            for colonna, testo in enumerate(celle):
                cella = QTableWidgetItem(testo)
                cella.setToolTip(testo)
                self.tabella_confronto.setItem(n, colonna, cella)
        scelta = self.misura_confronto.currentData()
        self.misura_confronto.blockSignals(True)
        self.misura_confronto.clear()
        self.misura_confronto.addItem("nessuna", None)
        for nome in confronto.misure_comuni():
            self.misura_confronto.addItem(nome.removeprefix("misura: "), nome)
        self.misura_confronto.setCurrentIndex(max(self.misura_confronto.findData(scelta), 0))
        self.misura_confronto.blockSignals(False)
        self.grafico_confronto.misura = self.misura_confronto.currentData()
        self.grafico_confronto.update()

    def _camere_accanto(self) -> list[str]:
        """Le camere da mostrare accanto a quella corrente, con la disposizione scelta."""
        if QSettings().value("vista/disposizione", "una") == "una":
            return []
        return [v for v in self.analisi.video_della_sessione if v != self.analisi.id_video]

    def _etichetta_camera(self, id_video: str, indice: int | None = None) -> str:
        testo = self.analisi.nome_camera(id_video).split(" · ")[0]
        if indice is not None:
            testo += f" · frame {indice + 1}"
        if not self.analisi.camera_sincronizzata(id_video):
            testo += " · ⚠ da sincronizzare"
        return testo

    def _crea_anteprima(self, id_video: str) -> Anteprima:
        with self.analisi.in_camera(id_video, 0):
            video = self.analisi.video
        sorgente = self.analisi.sessione.sorgenti[id_video]
        quarti = self.analisi.quarti_vista(id_video)
        anteprima = Anteprima(self.analisi, id_video, quarti, self._mostra_camera, self._scorri_camera)
        anteprima.specchio = self.analisi.specchio(id_video)
        anteprima.mostra_scheletro = QSettings().value("vista/scheletro", True, type=bool)
        anteprima.modo_scheletro = QSettings().value(CHIAVE_MODO_SCHELETRO, "tutti", type=str)
        anteprima.al_passo = self._sposta
        decodificatore = Decodificatore(sorgente.percorso, video, quarti, self, MEMORIA_ANTEPRIMA)
        decodificatore.immagine_pronta.connect(
            lambda indice, immagine, tipo, v=id_video: self._immagine_anteprima(v, indice, immagine, tipo)
        )
        decodificatore.errore.connect(self._errore)
        proxy = percorso_proxy(sorgente.impronta.sha256, self.cartella_proxy)
        if proxy.is_file():
            decodificatore.usa_proxy(proxy)
        elif sorgente.percorso.is_file():
            generatore = GeneratoreProxy(
                sorgente.percorso, sorgente.impronta.sha256, self.analisi.frame_del_file(id_video),
                self.cartella_proxy, self,
            )  # fmt: skip
            generatore.pronto.connect(decodificatore.usa_proxy)
            generatore.errore.connect(self._errore)
            generatore.avvia()
            self.generatori_anteprime[id_video] = generatore
        if self.riproduzione is not None and self.riproduzione.attiva:
            decodificatore.solo_proxy(True)
        self.anteprime[id_video] = anteprima
        self.decodificatori_anteprime[id_video] = decodificatore
        return anteprima

    def _chiudi_anteprime(self) -> None:
        for generatore in self.generatori_anteprime.values():
            generatore.annulla()
        for decodificatore in self.decodificatori_anteprime.values():
            decodificatore.chiudi()
            decodificatore.deleteLater()
        self.anteprime, self.decodificatori_anteprime, self.generatori_anteprime = {}, {}, {}

    def _immagine_anteprima(self, id_video: str, indice: int, immagine: QImage, tipo: str) -> None:
        anteprima = self.anteprime.get(id_video)
        if anteprima is not None and (indice == anteprima.indice_anteprima or anteprima.immagine is None):
            anteprima.mostra(indice, immagine, tipo)

    def _aggiorna_anteprime(self, scorrendo: bool = False) -> None:
        """Ogni altra camera al suo frame nell'istante corrente, con le stesse cose da mostrare."""
        if set(self._camere_accanto()) != set(self.anteprime):  # camere aggiunte o tolte
            self._disponi_viste()
            return
        if self.anteprime:
            self.vista.etichetta_camera = self._etichetta_camera(self.analisi.id_video, self.analisi.indice)
        for id_video, anteprima in self.anteprime.items():
            indice, dentro = self.analisi.frame_nell_istante(id_video)
            anteprima.indice_anteprima, anteprima.fuori = indice, not dentro
            anteprima.etichetta_camera = self._etichetta_camera(id_video, indice)
            for nome in MOSTRA_ANCHE_ACCANTO:
                setattr(anteprima, nome, getattr(self.vista, nome))
            self.decodificatori_anteprime[id_video].richiedi(indice, scorrendo)
            anteprima.update()

    def _disposizione_cambiata(self, indice: int) -> None:
        QSettings().setValue("vista/disposizione", self.scelta_disposizione.itemData(indice))
        self._disponi_viste()

    def _scorri_camera(self, id_video: str, frame: int) -> None:
        """Un'altra camera, nello stesso istante, mostra un frame più avanti o indietro."""
        try:
            self.analisi.scorri_camera(id_video, frame)
        except ValueError as errore:
            QMessageBox.warning(self, "Sincronizzazione a mano", str(errore).capitalize() + ".")
            return
        self._dopo_sincronizzazione()

    def _sposta_camera(self, id_video: str, delta_ns: int) -> None:
        """Traccia della camera trascinata sulla linea del tempo."""
        try:
            self.analisi.sposta_camera(id_video, delta_ns)
        except ValueError as errore:
            QMessageBox.warning(self, "Sincronizzazione a mano", str(errore).capitalize() + ".")
            return
        self._dopo_sincronizzazione()

    def _dopo_sincronizzazione(self) -> None:
        self._riempi_camere()
        self._aggiorna_anteprime()
        self._aggiorna()
        if self.dialogo_camere is not None:
            self.dialogo_camere.aggiorna()

    def _crea_pannello(self, lati: QSplitter) -> QWidget:
        """A destra, dentro `lati`: il passo del lavoro scelto in alto, con le sue schede."""
        self._posto_della_scena = None  # quello di un pannello di prima non vale più
        self._posto_dall_alto = None
        # Le schede si costruiscono nell'ordine di sempre: alcune leggono quello che le precedenti preparano.
        punti, misure, eventi = self._scheda_punti(), self._scheda_misure(), self._scheda_eventi()
        cronometri, atleta, forze = self._scheda_cronometri(), self._sezione_atleta(), self._scheda_forze()
        segnali, disegni, confronto = self._scheda_segnali(), self._scheda_disegni(), self._scheda_confronto()
        vettori, muscoli, scena = self._scheda_vettori(), self._scheda_muscoli(), self._scheda_scena()
        piani, dall_alto = self._scheda_piani(), self._scheda_dall_alto()
        # Per ogni passo: una pagina sola, o le sue schede con il nome.
        pagine: dict[str, QWidget | tuple[tuple[QWidget, str], ...]] = {
            "prova": self._pagina_prova(atleta),
            "scena": ((piani, "Camera e piani"), (scena, "Oggetti"), (dall_alto, "Dall'alto")),
            "sincronizza": self._pagina_sincronizza(segnali),
            "segna": ((eventi, "Eventi"), (punti, "Punti")),
            "analizza": (
                (misure, "Misure"),
                (disegni, "Disegni"),
                (confronto, "Confronto"),
                (forze, "Forze"),
                (vettori, "Vettori"),
                (muscoli, "Muscoli"),
                (cronometri, "Cronometri"),
            ),
            "racconta": self._pagina_racconta(),
        }
        pannello = PannelloDelPasso()
        pannello.setObjectName("pannello")
        pannello.setMinimumWidth(LARGHEZZA_PANNELLO)
        self.pannello_dei_passi = pannello
        colonna = QVBoxLayout(pannello)
        colonna.setContentsMargins(14, 14, 14, 12)
        colonna.setSpacing(4)
        self.occhiello = QLabel()
        self.occhiello.setProperty("ruolo", "occhiello")
        self.titolo_passo = QLabel()
        self.titolo_passo.setProperty("ruolo", "titolo")
        self.pagine = QStackedWidget()
        self.pulsante_avanti = self._pulsante("", self._passo_avanti)
        self.pulsante_avanti.setIcon(icona("avanti", lato=18))
        self.pulsante_avanti.setLayoutDirection(Qt.LayoutDirection.RightToLeft)  # la freccia dopo il testo
        colonna.addWidget(self.occhiello)
        colonna.addWidget(self.titolo_passo)
        colonna.addSpacing(6)
        self.riga_scena = RigaDellaScena()
        self.riga_scena.al_carica = self._apri_il_carica
        self.riga_scena.al_salva = self._salva_questa_scena
        self.riga_scena.hide()  # si vede nel passo Scena
        colonna.addWidget(self.riga_scena)
        colonna.addWidget(self.pagine, 1)
        colonna.addSpacing(6)
        colonna.addWidget(self.pulsante_avanti)
        lati.addWidget(pannello)
        # Lo scheletro è al suo posto: ogni scheda entra nella sua area una volta sola.
        for chiave, *_ in PASSI:
            contenuto = pagine[chiave]
            if isinstance(contenuto, QWidget):
                area = self._scorrevole()
                self.pagine.addWidget(area)
                area.setWidget(contenuto)
                continue
            insieme = QTabWidget()
            insieme.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            insieme.setDocumentMode(True)
            insieme.currentChanged.connect(lambda _: self._aggiorna_vettori())
            insieme.currentChanged.connect(lambda _: self._scheda_cambiata())
            self.pagine.addWidget(insieme)
            for scheda, nome in contenuto:
                area = self._scorrevole()
                insieme.addTab(area, nome)
                area.setWidget(scheda)
                if scheda is muscoli:
                    self._posto_dei_muscoli = (insieme, insieme.count() - 1)
                elif scheda is scena:
                    self._posto_della_scena = (insieme, insieme.count() - 1)
                elif scheda is dall_alto:
                    self._posto_dall_alto = (insieme, insieme.count() - 1)
        self.elenco_punti.setCurrentRow(self.analisi.tutti_i_punti.index(self.analisi.punto_corrente))
        self._mostra_scheda_muscoli()
        self._scegli_passo(self._passo_corrente())
        return pannello

    def _passo_avanti(self) -> None:
        chiavi = [p[0] for p in PASSI]
        indice = chiavi.index(self._passo_corrente())
        if indice + 1 < len(chiavi):
            self._scegli_passo(chiavi[indice + 1])

    def _scheda_cambiata(self) -> None:
        """Un'altra scheda del passo: la scheda delle misure del tipo si rilegge quando si vede, e Invio
        vale per la lista degli eventi solo con la scheda Eventi davanti."""
        if self.analisi is not None and hasattr(self, "scheda_del_tipo"):
            self.scheda_del_tipo.aggiorna(self.analisi)
            self._aggiorna_invio()
            self._aggiorna_oggetti()
            if self.scheda_dall_alto.isVisible():
                self.scheda_dall_alto.aggiorna(self.analisi)

    def _scheda_del_passo(self) -> int:
        """La scheda aperta dentro il passo corrente; 0 se il passo ha una pagina sola."""
        pagina = self.pagine.currentWidget()
        return pagina.currentIndex() if isinstance(pagina, QTabWidget) else 0

    @staticmethod
    def _scorrevole() -> QScrollArea:
        """L'area in cui il contenuto di un passo scorre in verticale se la finestra è bassa."""
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        return area

    @staticmethod
    def _sezione(testo: str) -> QLabel:
        etichetta = QLabel(testo)
        etichetta.setProperty("ruolo", "sezione")
        return etichetta

    def _pagina_prova(self, atleta: QWidget) -> QWidget:
        pagina = QWidget()
        colonna = QVBoxLayout(pagina)
        colonna.setContentsMargins(0, 4, 4, 0)
        colonna.addWidget(self._sezione("Atleta"))
        colonna.addWidget(atleta)
        colonna.addWidget(self._sezione("Camere"))
        self.testo_camere = self._testo()
        colonna.addWidget(self.testo_camere)
        riga = QHBoxLayout()
        riga.addWidget(self._pulsante("Aggiungi video…", self._aggiungi_video))
        riga.addWidget(self._pulsante("Camere…", self._camere))
        colonna.addLayout(riga)
        colonna.addWidget(self._sezione("Ripresa"))
        colonna.addWidget(self._sezione_ripresa())
        colonna.addWidget(self._sezione("Sensori e fotocellule"))
        self.testo_sorgenti = self._testo()
        colonna.addWidget(self.testo_sorgenti)
        riga = QHBoxLayout()
        riga.addWidget(self._pulsante("Aggiungi segnale…", self._aggiungi_segnale))
        riga.addWidget(self._pulsante("Aggiungi fotocellule…", self._aggiungi_fotocellule))
        colonna.addLayout(riga)
        colonna.addWidget(self._sezione("Avvisi dell'import"))
        colonna.addWidget(
            self._testo("<br>".join(f"• {a.messaggio}" for a in self.analisi.avvisi) or "nessuno")
        )
        colonna.addStretch(1)
        return pagina

    def _sezione_ripresa(self) -> QWidget:
        """Com'è stata fatta la ripresa della camera su cui si lavora, detto dal coach: serve a confrontare
        le prove finché la ripresa standard non è decisa; distanza e altezza, se la camera non si ricava
        dai piani calibrati, correggono la prospettiva."""
        sezione = QWidget()
        griglia = QGridLayout(sezione)
        griglia.setContentsMargins(0, 0, 0, 0)
        self.testo_ripresa = self._testo()
        griglia.addWidget(self.testo_ripresa, 0, 0, 1, 2)
        self.campi_ripresa: dict[str, QDoubleSpinBox | QLineEdit] = {}
        self.ripresa_in_scrittura: set[str] = set()
        """Le voci toccate e non ancora confermate: il campo non è stato lasciato."""
        voci = (
            ("altezza_m", "altezza della camera", 0.05),
            ("distanza_m", "distanza dall'atleta", 0.5),
            ("allineata_su", "allineata su", "per esempio: linea di partenza"),
            ("nota", "nota", "obiettivo, zoom, treppiede…"),
        )
        for riga, (voce, testo, dettaglio) in enumerate(voci, start=1):
            if isinstance(dettaglio, float):
                campo = QDoubleSpinBox()
                campo.setRange(0.0, 200.0)
                campo.setDecimals(2)
                campo.setSingleStep(dettaglio)
                campo.setSuffix(" m")
                campo.setSpecialValueText("non detta")
                campo.valueChanged.connect(partial(self._ripresa_toccata, voce))
            else:
                campo = QLineEdit()
                campo.setPlaceholderText(dettaglio)
                campo.textEdited.connect(partial(self._ripresa_toccata, voce))
            campo.editingFinished.connect(partial(self._ripresa_cambiata, voce))
            griglia.addWidget(QLabel(testo), riga, 0)
            griglia.addWidget(campo, riga, 1)
            self.campi_ripresa[voce] = campo
        return sezione

    def _vai_alla_ripresa(self) -> None:
        """«Scrivi nella ripresa…» della prospettiva: il passo Prova, con il cursore sulla distanza."""
        self._scegli_passo("prova")
        self.campi_ripresa["distanza_m"].setFocus()

    def _ripresa_toccata(self, voce: str, _valore: object = None) -> None:
        self.ripresa_in_scrittura.add(voce)

    def _ripresa_cambiata(self, voce: str) -> None:
        self.ripresa_in_scrittura.discard(voce)
        campo = self.campi_ripresa[voce]
        prima = self.analisi.revisione_dei_dati
        self.analisi.imposta_ripresa(
            voce, campo.value() if isinstance(campo, QDoubleSpinBox) else campo.text()
        )
        self._aggiorna_titolo()
        if self.analisi.revisione_dei_dati != prima:
            self._aggiorna()  # distanza e altezza possono correggere la prospettiva: cambiano le misure

    def _conferma_ripresa(self) -> None:
        """Prima di salvare o chiudere: quello che è scritto nei campi della ripresa vale, anche se il
        campo non è stato ancora lasciato. Lo stesso per i numeri degli oggetti della scena."""
        if self.analisi is not None:
            for voce in sorted(self.ripresa_in_scrittura):
                self._ripresa_cambiata(voce)
            self.scheda_scena.conferma()
            self.scheda_piani.conferma()
            self.scheda_dall_alto.conferma()
            self.pannello_montaggio.conferma()

    def _pagina_sincronizza(self, segnali: QWidget) -> QWidget:
        pagina = QWidget()
        colonna = QVBoxLayout(pagina)
        colonna.setContentsMargins(0, 4, 4, 0)
        colonna.addWidget(self._sezione("Camere"))
        colonna.addWidget(
            self._testo(
                "<small>Più camere si allineano sugli eventi comuni o trascinando la loro traccia sulla "
                "linea del tempo.</small>"
            )
        )
        colonna.addWidget(self._pulsante("Camere…", self._camere))
        colonna.addWidget(self._sezione("Ritaglio"))
        colonna.addWidget(
            self._testo(
                "<small>Se una registrazione comincia troppo presto o finisce troppo tardi, qui si taglia "
                "via: il video, i sensori o tutte le tracce. Da lì in poi si lavora solo su quello che "
                "resta. I file non si toccano.</small>"
            )
        )
        self.pulsante_ritaglio = self._pulsante("Ritaglia le tracce…", self._mostra_ritaglio)
        self.pulsante_ritaglio.setCheckable(True)
        self.pulsante_ritaglio.setToolTip("Apre sotto il video tutta la registrazione, da ritagliare")
        colonna.addWidget(self.pulsante_ritaglio)
        self.testo_ritaglio = self._testo("")
        colonna.addWidget(self.testo_ritaglio)
        colonna.addWidget(self._sezione("Piedi e bacino"))
        colonna.addWidget(self._pulsante("Appoggi dagli IMU e allineamento…", self._appoggi_imu))
        colonna.addWidget(segnali, 1)
        return pagina

    def _pagina_racconta(self) -> QWidget:
        pagina = QWidget()
        colonna = QVBoxLayout(pagina)
        colonna.setContentsMargins(0, 4, 4, 0)
        colonna.addWidget(self._sezione("Immagini"))
        riga = QHBoxLayout()
        riga.addWidget(self._pulsante("Salva immagine…", self._salva_immagine))
        riga.addWidget(self._pulsante("Senza disegni…", lambda: self._salva_immagine(con_disegni=False)))
        colonna.addLayout(riga)
        colonna.addWidget(self._sezione("Tabelle"))
        for testo, azione in (
            ("Tabella dei passi…", self._passi),
            ("Tabella delle misure…", self._tabella),
            ("Forze di ogni appoggio in CSV…", self._esporta_forze),
        ):
            colonna.addWidget(self._pulsante(testo, azione))
        colonna.addWidget(self._sezione("Video"))
        colonna.addWidget(
            self._testo(
                "<small>Il video si taglia e si monta con <b>Montaggio</b>, sotto il video: pezzi, "
                "ralenti e fermi immagine. Senza montaggio si esporta tutto il video.</small>"
            )
        )
        riga = QHBoxLayout()
        riga.addWidget(self._pulsante("Montaggio…", lambda: self._mostra_montaggio(True)))
        esporta = self._pulsante("Esporta il video…", self._esporta_video)
        esporta.setProperty("tipo", "primario")
        riga.addWidget(esporta)
        colonna.addLayout(riga)
        colonna.addStretch(1)
        return pagina

    def _riempi_prova(self) -> None:
        analisi = self.analisi
        righe = []
        for id_video in analisi.video_della_sessione:
            stato = "" if analisi.camera_sincronizzata(id_video) else " · ⚠ da sincronizzare"
            righe.append(f"• {analisi.nome_camera(id_video)}{stato}")
        self.testo_camere.setText("<br>".join(righe))
        di_chi = f" di <b>{analisi.nome_camera(analisi.id_video)}</b>" if len(righe) > 1 else ""
        self.testo_ripresa.setText(
            f"<small>Come hai messo la camera{di_chi}: serve a confrontare le prove. Distanza e altezza "
            "correggono anche la prospettiva, se la camera non si ricava dai piani calibrati.</small>"
        )
        ripresa = analisi.ripresa()
        for voce, campo in self.campi_ripresa.items():
            if campo.hasFocus() or voce in self.ripresa_in_scrittura:
                continue  # lo si sta scrivendo
            campo.blockSignals(True)
            if isinstance(campo, QDoubleSpinBox):
                campo.setValue(float(ripresa.get(voce, 0.0)))
            else:
                campo.setText(str(ripresa.get(voce, "")))
            campo.blockSignals(False)
        righe = []
        for sorgente in analisi.sorgenti_segnale:
            stato = "sincronizzato" if analisi.sincronizzato(sorgente.id) else "⚠ da sincronizzare"
            righe.append(f"• {sorgente.id} · {stato}")
        self.testo_sorgenti.setText("<br>".join(righe) or "nessuno")

    @staticmethod
    def _testo(html: str = "") -> QLabel:
        etichetta = QLabel(html)
        etichetta.setWordWrap(True)
        return etichetta

    @staticmethod
    def _pulsante(testo: str, azione) -> QPushButton:
        pulsante = QPushButton(testo)
        pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        pulsante.clicked.connect(azione)
        return pulsante

    def _scheda_punti(self) -> QWidget:
        scheda = QWidget()
        colonna = QVBoxLayout(scheda)
        self.scheda_corpo = SchedaCorpo(self.analisi)
        self.scheda_corpo.al_riconosci = self._riconosci_corpo
        self.scheda_corpo.al_ferma = self._ferma_corpo
        self.scheda_corpo.al_dubbio = self._vai_al_dubbio
        self.scheda_corpo.al_va_bene = self._dubbio_va_bene
        self.scheda_corpo.al_indica = self._indica_atleta
        self.scheda_corpo.al_togli_atleta = self._togli_atleta_indicato
        self.scheda_corpo.al_prova = self._segna_le_prove
        self.scheda_corpo.al_pagella = self._apri_pagella
        self.scheda_corpo.al_giro_appoggi = self._giro_degli_appoggi
        self.scheda_corpo.al_rifai_scheletro = self._rifai_lo_scheletro
        self.scheda_corpo.al_modo_scheletro = self._modo_scheletro_cambiato
        self.scheda_corpo.al_vai_appoggio = self._vai_all_appoggio_del_piede
        self.scheda_corpo.al_rete = self._rete_cambiata
        self.scheda_corpo.cartella_modelli = self.cartella_modelli
        self.scheda_corpo.aggiorna()  # la riga «Rete» guarda la cartella dei modelli di questa finestra
        if self.lavoro_corpo is not None:
            self.scheda_corpo.imposta_in_corso(True)  # la finestra si è ricostruita, la rete lavora ancora
        colonna.addWidget(self.scheda_corpo)
        colonna.addWidget(QLabel("<b>Punto da toccare</b> (↑ ↓)"))
        self.elenco_punti = QListWidget()
        self.elenco_punti.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.elenco_punti.setItemDelegate(DelegatoPunti(self.elenco_punti))
        self.elenco_punti.setMinimumHeight(180)
        self._riempi_elenco_punti()
        self.elenco_punti.currentRowChanged.connect(self._punto_scelto)
        colonna.addWidget(self.elenco_punti, 1)
        riga_punti = QHBoxLayout()
        riga_punti.addWidget(self._pulsante("Nuovo punto libero…", self._nuovo_punto_libero))
        riga_punti.addWidget(
            self._pulsante(
                "Visibilità…",
                lambda: self._visibilita(f"punto:{self.analisi.punto_corrente}", self.analisi.punto_corrente),
            )
        )
        colonna.addLayout(riga_punti)
        riga_segui = QHBoxLayout()
        riga_segui.addWidget(self._pulsante("◀ Segui", lambda: self._segui(avanti=False)))
        riga_segui.addWidget(self._pulsante("Segui ▶", lambda: self._segui(avanti=True)))
        riga_segui.addWidget(self._pulsante("Ferma", self._ferma_inseguimento))
        colonna.addLayout(riga_segui)
        self.pulsante_passaggio = self._pulsante("Riprendi dalle altre camere", self._passaggio)
        self.pulsante_passaggio.setToolTip(
            "I punti che le altre camere seguono e questa no: ripresi dove le camere si sovrappongono "
            "(sul marker, se c'è) e seguiti"
        )
        self.pulsante_passaggio.setVisible(len(self.analisi.video_della_sessione) > 1)
        colonna.addWidget(self.pulsante_passaggio)
        self.testo_inseguimento = self._testo(
            "<small>Segue il punto da questo frame (marker o punto ben contrastato); "
            "si ferma se lo perde o davanti a un tuo tap.</small>"
        )
        colonna.addWidget(self.testo_inseguimento)
        riga_marker = QHBoxLayout()
        riga_marker.addWidget(self._pulsante("Marker…", self._definisci_marker))
        riga_marker.addWidget(self._pulsante("Riconosci ArUco", self._riconosci_aruco))
        colonna.addLayout(riga_marker)
        riga_marker = QHBoxLayout()
        self.mostra_marker = QCheckBox("mostra i marker")
        self.mostra_marker.setChecked(QSettings().value("vista/marker", True, type=bool))
        self.mostra_marker.toggled.connect(self._mostra_marker_cambiato)
        self.aggancia_marker = QCheckBox("aggancia il tap")
        self.aggancia_marker.setToolTip(
            "Un tap vicino a un marker prende il suo centro, calcolato al subpixel."
        )
        self.aggancia_marker.setChecked(QSettings().value("vista/aggancia_marker", True, type=bool))
        self.aggancia_marker.toggled.connect(
            lambda attivo: QSettings().setValue("vista/aggancia_marker", attivo)
        )
        for casella in (self.mostra_marker, self.aggancia_marker):
            casella.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            riga_marker.addWidget(casella)
        colonna.addLayout(riga_marker)
        self.vista.mostra_marker = self.mostra_marker.isChecked()
        self.testo_marker = self._testo()
        colonna.addWidget(self.testo_marker)
        self.guida = self._testo()
        colonna.addWidget(self.guida)
        aiuto = QLabel(
            "<small>Clic su un punto: lo scegli · trascinalo per spostarlo · Canc lo toglie dal frame · "
            "Ctrl+clic: tocca anche sopra un altro punto · Maiusc+clic: punto nascosto, stimato "
            "(dedotto) · un punto trovato in automatico si corregge allo stesso modo, e diventa tuo</small>"
        )
        aiuto.setWordWrap(True)
        colonna.addWidget(aiuto)

        colonna.addWidget(QLabel("<b>Centro di massa</b>"))
        self.scelta_modello = QComboBox()
        self.scelta_modello.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for id_modello, modello in MODELLI.items():
            self.scelta_modello.addItem(modello.descrizione, id_modello)
        if self.analisi.modello is not None:
            self.scelta_modello.setCurrentIndex(list(MODELLI).index(self.analisi.modello))
        self.scelta_modello.currentIndexChanged.connect(self._modello_scelto)
        colonna.addWidget(self.scelta_modello)
        self.testo_centro_di_massa = self._testo()
        colonna.addWidget(self.testo_centro_di_massa)
        colonna.addWidget(
            self._pulsante(
                "Visibilità del centro di massa…",
                lambda: self._visibilita("centro di massa", "centro di massa"),
            )
        )
        impostazioni = QSettings()
        self.mostra_centro = QCheckBox("mostra il centro di massa sul frame")
        self.mostra_centro.setChecked(impostazioni.value("vista/centro_di_massa", True, type=bool))
        self.mostra_verticale = QCheckBox("asse del baricentro: la verticale del centro di massa")
        self.mostra_verticale.setToolTip(
            "Dove sta il piede rispetto al centro di massa. Serve il verso di corsa. Si accende anche senza "
            "il punto, pure dal menu «Sul video»; quando si vede, sulla sua riga nella linea del tempo"
        )
        self.mostra_verticale.setChecked(
            impostazioni.value("vista/verticale_centro_di_massa", False, type=bool)
        )
        for casella in (self.mostra_centro, self.mostra_verticale):
            casella.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            casella.toggled.connect(self._visualizzazione_cambiata)
            casella.toggled.connect(lambda _si: self._aggiorna_corsie())
            colonna.addWidget(casella)
        self._visualizzazione_cambiata()
        return scheda

    def _scheda_misure(self) -> QWidget:
        scheda = QWidget()
        colonna = QVBoxLayout(scheda)
        self.scheda_del_tipo = SchedaDelTipo()
        self.scheda_del_tipo.al_muscoli = self._apri_scheda_muscoli
        self.scheda_del_tipo.alla_scena = self._apri_scheda_scena
        colonna.addWidget(self.scheda_del_tipo)
        # La calibrazione, il verso di corsa e il profilo ottico stanno nel passo Scena: qui lo stato.
        riga_metri = QHBoxLayout()
        self.testo_metri = self._testo()
        riga_metri.addWidget(self.testo_metri, 1)
        riga_metri.addWidget(
            self._pulsante("Passo Scena", lambda: self._scegli_passo("scena")), 0, Qt.AlignmentFlag.AlignTop
        )
        colonna.addLayout(riga_metri)

        riga = QHBoxLayout()
        titolo = QLabel("<b>Misure</b> (valori nel frame)")
        titolo.setWordWrap(True)  # nel pannello stretto va a capo, e i pulsanti restano interi
        riga.addWidget(titolo, 1)
        riga.addWidget(QLabel("sul video:"))
        self.quelli_del_tipo = self._pulsante("quelli del tipo", self._quelli_del_tipo)
        self.quelli_del_tipo.setToolTip(
            "Sul video le misure che la scheda del tipo legge (del lato vicino alla camera, se si sa); "
            "le altre misure standard si spengono, le tue restano come sono"
        )
        riga.addWidget(self.quelli_del_tipo)
        riga.addWidget(self._pulsante("nessuna", self._nessuna_sul_video))
        colonna.addLayout(riga)
        self.elenco_misure = ElencoMisure()
        self.elenco_misure.setMinimumHeight(220)  # con la scheda del tipo sopra, la pagina scorre
        self.elenco_misure.al_occhio = self._occhio_della_misura
        self.elenco_misure.al_scelta = self._misura_scelta
        colonna.addWidget(self.elenco_misure, 1)
        riga = QHBoxLayout()
        riga.addWidget(QLabel("Riquadro dei numeri"))
        self.posto_del_riquadro = QComboBox()
        self.posto_del_riquadro.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for chiave, testo in POSTI_DEL_RIQUADRO.items():
            self.posto_del_riquadro.addItem(testo, chiave)
        self.posto_del_riquadro.setToolTip("Dove stanno sul video i numeri grandi delle misure accese")
        self.posto_del_riquadro.activated.connect(self._posto_del_riquadro)
        riga.addWidget(self.posto_del_riquadro, 1)
        colonna.addLayout(riga)
        self.testo_in_attesa = self._testo()
        colonna.addWidget(self.testo_in_attesa)
        riga_misure = QHBoxLayout()
        riga_misure.addWidget(self._pulsante("Nuova misura…", self._nuova_misura))
        riga_misure.addWidget(self._pulsante("Togli", self._togli_misura))
        colonna.addLayout(riga_misure)
        riga_misure = QHBoxLayout()
        riga_misure.addWidget(self._pulsante("Tabella…", self._tabella))
        riga_misure.addWidget(self._pulsante("Visibilità…", self._visibilita_misura))
        colonna.addLayout(riga_misure)
        self._riempi_elenco_misure()
        return scheda

    def _scheda_eventi(self) -> QWidget:
        scheda = QWidget()
        colonna = QVBoxLayout(scheda)
        self.lista_del_tipo = ListaDelTipo()
        self.lista_del_tipo.al_segna = self._segna_evento_del_tipo
        self.lista_del_tipo.al_vai = self._vai
        colonna.addWidget(self.lista_del_tipo)
        pulsanti = QGridLayout()
        for n, etichetta in enumerate(ETICHETTE_EVENTI):
            pulsante = self._pulsante(etichetta, lambda _=False, e=etichetta: self._evento(e))
            pulsante.setToolTip(
                "nel primo frame con il piede a terra"
                if etichetta.startswith("contatto")
                else "nel primo frame con il piede in aria"
            )
            pulsanti.addWidget(pulsante, n // 2, n % 2)
        momento = self._pulsante("momento chiave… (M)", self._momento_chiave)
        momento.setToolTip(
            "Un evento con l'etichetta che vuoi (sparo, 10 m, massima flessione…): un segno giallo sulla "
            "linea del tempo. Ctrl+→ e Ctrl+← vanno da un segno all'altro"
        )
        pulsanti.addWidget(momento, 2, 0)
        pulsanti.addWidget(self._pulsante("togli eventi del frame", self._togli_eventi), 2, 1)
        pulsanti.addWidget(self._pulsante("Tabella dei passi…", self._passi), 3, 0)
        pulsanti.addWidget(self._pulsante("Appoggi dagli IMU…", self._appoggi_imu), 3, 1)
        colonna.addLayout(pulsanti)
        riga = QHBoxLayout()
        riga.addWidget(QLabel("<b>Appoggi e voli</b>"))
        self.fonte_appoggi = QComboBox()
        self.fonte_appoggi.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.fonte_appoggi.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.fonte_appoggi.setMinimumContentsLength(10)
        for chiave, testo in FONTI_APPOGGI.items():
            self.fonte_appoggi.addItem(testo, chiave)
        self.fonte_appoggi.setToolTip(
            "Fasce sotto la linea del tempo e sullo sfondo dei grafici: destro verde, sinistro rosso, "
            "vuoto il volo; dall'IMU tratteggiate"
        )
        riga.addWidget(self.fonte_appoggi, 1)
        colonna.addLayout(riga)
        self.mostra_fase = QCheckBox("fase sul video (appoggio o volo, da quanto)")
        self.mostra_fase.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        colonna.addWidget(self.mostra_fase)
        fonte = QSettings().value("vista/appoggi", "nessuna", type=str)
        self.fonte_appoggi.setCurrentIndex(max(self.fonte_appoggi.findData(fonte), 0))
        self.mostra_fase.setChecked(QSettings().value("vista/fase", False, type=bool))
        self.fonte_appoggi.currentIndexChanged.connect(self._appoggi_cambiati)
        self.mostra_fase.toggled.connect(self._appoggi_cambiati)
        self._appoggi_cambiati()
        self.testo_eventi = self._testo()
        self.testo_eventi.setAlignment(Qt.AlignmentFlag.AlignTop)
        colonna.addWidget(self.testo_eventi, 1)
        self.testo_disaccordo = self._testo()
        colonna.addWidget(self.testo_disaccordo)
        colonna.addWidget(
            self._pulsante("Visibilità degli eventi…", lambda: self._visibilita("eventi", "eventi"))
        )
        return scheda

    # ----------------------------------------------------------------------- oggetti della scena

    def _scheda_scena(self) -> QWidget:
        """Nel passo Scena, dove il tipo di analisi ha oggetti da mettere: la linea, i blocchi, gli
        ostacoli."""
        self.scheda_scena = SchedaScena()
        self.scheda_scena.al_prendi = self._prendi_oggetto
        self.scheda_scena.al_cambio = self._aggiorna
        self.scheda_scena.al_mostra = self._mostra_oggetti
        self.scheda_scena.al_messaggio = lambda testo: self.statusBar().showMessage(testo, 8000)
        self.vista.mostra_oggetti = self.scheda_scena.mostra.isChecked()
        return self.scheda_scena

    def _scheda_piani(self) -> QWidget:
        """Nel passo Scena: la camera, il verso di corsa, il profilo ottico e la calibrazione dei piani,
        con i riferimenti messi sul video."""
        self.scheda_piani = SchedaPiani()
        self.scheda_piani.al_cambio = self._aggiorna
        self.scheda_piani.al_prendi = self._prendi_riferimento
        self.scheda_piani.al_profilo = self._profili_ottici
        self.scheda_piani.al_camera = self._mostra_camera
        self.scheda_piani.al_griglia = self._griglia_cambiata
        self.scheda_piani.al_messaggio = lambda testo: self.statusBar().showMessage(testo, 8000)
        self.scheda_piani.al_ripresa = self._vai_alla_ripresa
        self.mostra_griglia = self.scheda_piani.griglia
        """La griglia di verifica: la casella della scheda, che anche il tasto G accende e spegne."""
        self.vista.mostra_griglia = self.mostra_griglia.isChecked()
        return self.scheda_piani

    def _scheda_dall_alto(self) -> QWidget:
        """Nel passo Scena: la scena vista dall'alto, con la pista e gli oggetti in metri."""
        self.scheda_dall_alto = SchedaDallAlto()
        self.scheda_dall_alto.al_cambio = self._aggiorna
        self.scheda_dall_alto.al_scelta = self._aggiorna_pianta_grande
        self.scheda_dall_alto.la_prova = lambda: self.analisi
        self.scheda_dall_alto.al_salva_da_fare = self._salva_la_scena_da_fare
        self.scheda_dall_alto.ottiche = lambda: ottiche_della_libreria(self.cartella_dispositivi)
        menu_del_foglio(self.scheda_dall_alto.foglio, self._foglio_per_il_campo)
        return self.scheda_dall_alto

    def _prendi_riferimento(self, nome: str | None) -> None:
        """Prende in mano un riferimento della calibrazione (None: lo lascia): il prossimo clic sul video
        lo mette."""
        if nome is not None:
            self._ferma_riproduzione(aggiorna=False)
            if self.vista.strumento != "punti":
                self._scegli_strumento("punti")
            if self.vista.posa is not None:
                self._prendi_sensore(None)
            if self.vista.oggetto_in_mano is not None:
                self.vista.inizia_oggetto(None)
            self.statusBar().showMessage(
                f"{nome}: un clic sul suo segno, sul video · Esc lascia stare", 15000
            )
            self.vista.setFocus()  # Esc arriva al video
        elif self.vista.riferimento_in_mano is not None:
            self.statusBar().showMessage("Lasciato com'era", 3000)
        self.vista.inizia_riferimento(nome)
        self._aggiorna()

    def _metti_riferimento(self, nome: str, x: float, y: float) -> None:
        """Il clic con un riferimento in mano. Se ne mancano altri dello stesso piano, si prende in mano il
        prossimo."""
        metti_riferimento(self.analisi, nome, x, y)
        self.vista.inizia_riferimento(None)
        prossimo = prossimo_riferimento(self.analisi, self.scheda_piani.piano)
        if prossimo is None and self._ricalibrando and self.scheda_piani.piano is Piano.MOTO:
            prossimo = prossimo_riferimento(self.analisi, Piano.TERRENO)  # dopo la corsa, il terreno
            if prossimo is not None:
                self.scheda_piani.scegli_piano(Piano.TERRENO)
        self._aggiorna()
        if prossimo is not None:
            self._prendi_riferimento(prossimo)
            return
        _pronto, stato = stato_del_piano(self.analisi, self.scheda_piani.piano)
        messaggio = f"{nome} messo · {stato} · Ctrl+Z per tornare indietro"
        if self._ricalibrando:
            self._ricalibrando = False
            if self._oggetti_da_rimettere:
                messaggio = (
                    f"Riferimenti rimessi · ora rimetti sul video, nella scheda «Oggetti»: "
                    f"{', '.join(self._oggetti_da_rimettere)}"
                )
        self.statusBar().showMessage(messaggio, 15000)

    def _sposta_riferimento(self, nome: str, x: float, y: float) -> None:
        """Un riferimento trascinato sul video, nel passo Scena: il suo clic si sposta lì."""
        metti_riferimento(self.analisi, nome, x, y)
        self._aggiorna()
        _pronto, stato = stato_del_piano(self.analisi, self.scheda_piani.piano)
        self.statusBar().showMessage(f"{nome} spostato · {stato} · Ctrl+Z per tornare indietro", 8000)

    def _riferimento_qui(self, dove: tuple[float, float], sotto: str | None) -> None:
        """Il clic destro fermo sul video, nel passo Scena: accanto, la scheda «Riferimento qui». Il piano è
        quello aperto nel pannello; su un riferimento che sta solo nell'altro piano, l'altro. Il riferimento
        che si aveva in mano si lascia, e la scheda lo propone."""
        in_mano = self.vista.riferimento_in_mano
        self._ferma_riproduzione(aggiorna=False)
        if in_mano is not None:
            self.vista.inizia_riferimento(None)
        if self.vista.oggetto_in_mano is not None:
            self.vista.inizia_oggetto(None)
        self.scheda_piani.conferma()
        piano = self.scheda_piani.piano
        if sotto is not None and not any(r.nome == sotto for r in riferimenti(self.analisi, piano)):
            altro = Piano.TERRENO if piano is Piano.MOTO else Piano.MOTO
            if any(r.nome == sotto for r in riferimenti(self.analisi, altro)):
                piano = altro
        self.scheda_riferimento.apri(self.analisi, piano, dove, sul=sotto, preferito=in_mano)
        self.vista.sistema_scheda_riferimento()
        self._aggiorna()

    def _metti_dalla_scheda(
        self, piano: Piano, nome: str, x: float, y: float, controllo: bool, dove: tuple[float, float] | None
    ) -> None:
        """«Metti qui» nella scheda del clic destro: il riferimento con le sue misure, lì. Il pannello passa
        al suo piano."""
        nome = metti_qui(self.analisi, piano, nome, x, y, controllo, dove)
        if self.scheda_piani.piano is not piano:
            self.scheda_piani.scegli_piano(piano)
        self._aggiorna()
        _pronto, stato = stato_del_piano(self.analisi, piano)
        if dove is None:  # sul riferimento stesso: cambiano solo le misure
            messaggio = f"{nome}: misure scritte · {stato} · Ctrl+Z per tornare indietro"
        else:
            messaggio = f"{nome} messo · {stato} · Ctrl+Z per tornare indietro"
        self.statusBar().showMessage(messaggio, 15000)

    def _togli_dalla_scheda(self, piano: Piano, nome: str) -> None:
        """«Togli» nella scheda del clic destro: il riferimento esce dal piano, come con × nel pannello."""
        togli_riferimento(self.analisi, piano, nome)
        if self.scheda_piani.piano is not piano:
            self.scheda_piani.scegli_piano(piano)
        self._aggiorna()
        self.statusBar().showMessage(
            f"{nome} tolto dai riferimenti del {NOMI_DEI_PIANI[piano]} · Ctrl+Z per tornare indietro", 8000
        )

    def _scheda_riferimento_chiusa(self) -> None:
        self.vista.setFocus()  # Esc e le frecce tornano al video
        self.vista.update()

    def _aggiorna_metri(self) -> None:
        """Nella scheda Misure, della calibrazione una riga: com'è il piano della corsa."""
        _pronto, stato = stato_del_piano(self.analisi, Piano.MOTO)
        self.testo_metri.setText(
            f"<small><b>Metri</b> · piano della corsa: {escape(stato)}. La calibrazione, il verso di corsa "
            "e il profilo ottico stanno nel passo Scena.</small>"
        )

    def _scena_davanti(self) -> bool:
        """Si vede la scheda «Oggetti»: passo Scena, e la sua scheda aperta."""
        schede, posto = self._posto_della_scena
        return self._passo_corrente() == "scena" and schede.currentIndex() == posto

    def _aggiorna_oggetti(self) -> None:
        """La scheda «Oggetti» c'è se il tipo di analisi ha oggetti. L'oggetto scelto si vede più chiaro
        sul video solo con la scheda davanti; lasciandola, quello che si aveva in mano si lascia. Nel passo
        Scena un clic sul video non mette un punto del corpo: mette o sposta riferimenti e oggetti."""
        if self._posto_della_scena is None:
            return
        nella_scena = self._passo_corrente() == "scena"
        self.vista.solo_scena = nella_scena
        self.interruttore_dall_alto.setVisible(nella_scena)
        self.riga_scena.setVisible(nella_scena)
        if nella_scena:
            self.riga_scena.aggiorna(self.analisi)
        if self.dall_alto and not nella_scena:
            self._vista_dall_alto(False)
        if self.vista.riferimento_in_mano is not None and not nella_scena:
            self.vista.inizia_riferimento(None)
        if not nella_scena:
            self.scheda_riferimento.chiudi()
        schede, posto = self._posto_della_scena
        si_vede = ha_oggetti(self.analisi)
        if schede.isTabVisible(posto) != si_vede:
            schede.setTabVisible(posto, si_vede)
        davanti = si_vede and self._scena_davanti()
        if self.vista.oggetto_in_mano is not None and not davanti:
            self.vista.inizia_oggetto(None)
        self.vista.oggetti_da_prendere = davanti
        self.scheda_scena.in_mano = self.vista.oggetto_in_mano
        self.scheda_scena.aggiorna(self.analisi)
        self.vista.oggetto_scelto = self.scheda_scena.scelto if davanti else None
        self.vista.update()

    def _vista_dall_alto(self, acceso: bool) -> None:
        """«Video · Dall'alto»: la pianta grande al posto del video, e nel pannello la scheda «Dall'alto»."""
        self.pulsante_dall_alto.setChecked(acceso)
        self.pulsante_video.setChecked(not acceso)
        if acceso == self.dall_alto:
            return
        self.dall_alto = acceso
        if acceso and self._posto_dall_alto is not None:
            schede, posto = self._posto_dall_alto
            schede.setCurrentIndex(posto)
        self._disponi_viste()

    def _segno_spostato_sulla_pianta_grande(self, chiave: str, dove: tuple[float, float] | None) -> None:
        """La scheda «Dall'alto» si rifà con la finestra (un'altra prova, un'altra camera, Ctrl+Z), la pianta
        grande no: il segno va alla scheda di adesso, che legge la prova se non l'ha ancora vista (si rilegge
        solo quando la si guarda, e il pannello può essere su un'altra scheda)."""
        if self.analisi is None:
            return
        if self.scheda_dall_alto.analisi is not self.analisi or not self.scheda_dall_alto.isVisible():
            self.scheda_dall_alto.aggiorna(self.analisi)  # nascosta non segue Ctrl+Z: si rilegge adesso
        self.scheda_dall_alto.segno_spostato(chiave, dove)

    def _aggiorna_pianta_grande(self, scelta: str | None = None) -> None:
        if (
            self.dall_alto
            and self.pianta_grande is not None
            and shiboken6.isValid(self.pianta_grande)
            and self.analisi is not None
        ):
            scheda = self.scheda_dall_alto  # «Com'è stata» o «Come farla», come la scheda
            scheda.configura(self.pianta_grande.disegno)
            self.pianta_grande.mostra(
                scheda.pianta_mostrata(self.analisi), scelta or scheda.scelta(), scheda.farla
            )

    def _modo_dalla_pianta_grande(self, farla: bool) -> None:
        """L'interruttore «Com'è stata · Come farla» sopra la pianta grande: vale per la scheda e per lei."""
        if self.analisi is None:
            return
        if self.scheda_dall_alto.analisi is not self.analisi:
            self.scheda_dall_alto.aggiorna(self.analisi)
        self.scheda_dall_alto.imposta_modo(farla)
        self._aggiorna_pianta_grande()

    def _foglio_per_il_campo(self) -> Foglio | None:
        """«Foglio per il campo…» in «Come farla»: la ripresa preparata, con le misure per montarla in
        pista."""
        if self.analisi is None:
            return None
        self.scheda_dall_alto.conferma()
        return foglio_della_prova(self.analisi)

    def _salva_la_scena_da_fare(self) -> None:
        """«Salva nella libreria come scena da fare…»: la ripresa preparata in «Come farla», con un nome."""
        if self.analisi is None:
            return
        nome, va = QInputDialog.getText(
            self, "Salva come scena da fare",
            "Il nome della scena: la prova e il posto, senza nomi di atleti.",
            text=f"Da fare: {nome_del_tipo(self.analisi.tipo_analisi)}",
        )  # fmt: skip
        nome = nome.strip()
        if not va or not nome:
            return
        scena = scena_da_fare(self.analisi, nome, nuovo_id(), datetime.now().isoformat(timespec="seconds"))
        try:
            salva_in_libreria(scena, self.cartella_libreria)
        except OSError as errore:
            QMessageBox.warning(self, "Libreria delle scene", f"La scena non si è salvata: {errore}")
            return
        self.statusBar().showMessage(f"«{nome}» è nella libreria delle scene, da fare", 6000)

    def _scegli_oggetto_dal_video(self, chiave: str) -> None:
        """Un clic su un oggetto, sul video: si apre il suo riquadro nella scheda «Oggetti»."""
        if self.scheda_scena.scelto != chiave:
            self.scheda_scena.scegli(chiave)

    def _oggetto_trascinato(self, chiave: str, cosa: str, x: float, y: float, libero: bool) -> None:
        """Un oggetto, o la maniglia di una sua dimensione, trascinato sul video e lasciato."""
        self.scheda_scena.conferma(lascia=True)
        if not lascia_trascinato(self.analisi, chiave, cosa, x, y, libero):
            return
        self._aggiorna()
        self._di_dell_oggetto(chiave)

    def _ritocca_oggetto(self, a_destra: int, in_piu: int) -> None:
        """Alt e una freccia, con la scheda «Oggetti» davanti: l'oggetto scelto di un centimetro verso
        destra o verso sinistra sullo schermo, o la sua dimensione di un passo in più o in meno."""
        if self._posto_della_scena is None or not ha_oggetti(self.analisi) or not self._scena_davanti():
            return
        chiave = self.scheda_scena.scelto
        if chiave is None:
            self.statusBar().showMessage("Prima scegli un oggetto: un clic sul suo nome, o su di lui", 6000)
            return
        self.scheda_scena.conferma(lascia=True)
        lungo = a_destra if self.vista.corsa_verso_destra() else -a_destra
        perche = ritocca_oggetto(self.analisi, chiave, lungo, in_piu)
        if perche:
            nome = nome_di(oggetto_nel_video(self.analisi, chiave))
            self.statusBar().showMessage(f"{nome[:1].upper() + nome[1:]}: {perche}", 8000)
            return
        self._aggiorna()
        self._di_dell_oggetto(chiave)

    def _di_dell_oggetto(self, chiave: str) -> None:
        """In basso, dopo averlo mosso: dove sta e com'è fatto adesso."""
        messo = oggetto_nel_video(self.analisi, chiave)
        nome = nome_di(messo)[:1].upper() + nome_di(messo)[1:]
        self.statusBar().showMessage(
            f"{nome}: {descrivi(messo, self.analisi)} · Ctrl+Z per tornare indietro", 8000
        )

    def _oggetto_fermo(self, perche: str) -> None:
        """Si è provato a trascinare un oggetto che sta dove dice un numero."""
        self.statusBar().showMessage(perche[:1].upper() + perche[1:], 8000)

    def _apri_scheda_scena(self) -> None:
        """Dal collegamento nella scheda del tipo: il passo Scena, sulla scheda Oggetti."""
        schede, posto = self._posto_della_scena
        if schede.isTabVisible(posto):
            schede.setCurrentIndex(posto)
            self._scegli_passo("scena")

    def _prendi_oggetto(self, chiave: str | None) -> None:
        """Prende in mano un oggetto della scena (None: lo lascia): il prossimo clic sul video lo mette."""
        if chiave is not None:
            self._ferma_riproduzione(aggiorna=False)
            if self.vista.strumento != "punti":
                self._scegli_strumento("punti")
            if self.vista.posa is not None:
                self._prendi_sensore(None)
            if self.vista.riferimento_in_mano is not None:
                self.vista.inizia_riferimento(None)
            com_e = oggetto_del_tipo(self.analisi, chiave)
            nome = com_e.nome[:1].upper() + com_e.nome[1:]
            self.statusBar().showMessage(f"{nome}: un clic {com_e.dove} · Esc lascia stare", 15000)
            self.vista.setFocus()  # Esc arriva al video
        elif self.vista.oggetto_in_mano is not None:
            self.statusBar().showMessage("Lasciato com'era", 3000)
        self.vista.inizia_oggetto(chiave)
        self._aggiorna_oggetti()

    def _metti_oggetto(self, chiave: str, x: float, y: float) -> None:
        """Il clic con un oggetto in mano. Se era la prima volta e ne mancano altri, si prende in mano
        il prossimo: la linea e i due blocchi si mettono con tre clic di fila."""
        prima = oggetto_nel_video(self.analisi, chiave)
        era_da_mettere = prima is not None and not prima.messo
        metti_oggetto(self.analisi, chiave, x, y)
        self.vista.inizia_oggetto(None)
        prossimo = prossimo_da_mettere(self.analisi) if era_da_mettere else None
        if prossimo is not None:
            self.scheda_scena.scelto = prossimo.chiave
        self._aggiorna()
        if prossimo is not None:
            self._prendi_oggetto(prossimo.chiave)
            return
        messo = oggetto_nel_video(self.analisi, chiave)
        nome = nome_di(messo)[:1].upper() + nome_di(messo)[1:]
        self.statusBar().showMessage(
            f"{nome}: {descrivi(messo, self.analisi)} · Ctrl+Z per tornare indietro", 8000
        )

    def _mostra_oggetti(self, acceso: bool) -> None:
        self.vista.mostra_oggetti = acceso
        self._aggiorna_anteprime()
        self.vista.update()

    def _scheda_cronometri(self) -> QWidget:
        scheda = QWidget()
        colonna = QVBoxLayout(scheda)
        colonna.addWidget(
            self._testo(
                "Tempi sovrapposti al video, letti dai timestamp dei frame. Partono da un fotogramma "
                "o da un evento e si fermano a un fotogramma, a un evento o mai. "
                "▶ in corsa · ■ fermo · … prima della partenza."
            )
        )
        self.elenco_cronometri = QListWidget()
        self.elenco_cronometri.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.elenco_cronometri.itemDoubleClicked.connect(lambda _voce: self._modifica_cronometro())
        colonna.addWidget(self.elenco_cronometri, 1)
        riga = QHBoxLayout()
        riga.addWidget(self._pulsante("Cronometro da qui", self._cronometro_da_qui))
        riga.addWidget(self._pulsante("Nuovo…", self._nuovo_cronometro))
        colonna.addLayout(riga)
        riga = QHBoxLayout()
        riga.addWidget(self._pulsante("Modifica…", self._modifica_cronometro))
        riga.addWidget(self._pulsante("Togli", self._togli_cronometro))
        colonna.addLayout(riga)
        self._riempi_elenco_cronometri()
        return scheda

    def _sezione_atleta(self) -> QWidget:
        """L'atleta della prova, con la massa per le forze: sta nel passo Prova."""
        sezione = QWidget()
        colonna = QVBoxLayout(sezione)
        colonna.setContentsMargins(0, 0, 0, 0)
        self.testo_atleta = self._testo()
        colonna.addWidget(self.testo_atleta)
        riga = QHBoxLayout()
        riga.addWidget(self._pulsante("Anagrafica…", self._anagrafica))
        self.aggiorna_dati = self._pulsante("Aggiorna dall'anagrafica", self._aggiorna_dati_atleta)
        riga.addWidget(self.aggiorna_dati)
        colonna.addLayout(riga)
        riga = QHBoxLayout()
        riga.addWidget(QLabel("scarpe e abbigliamento"))
        self.scarpe = QDoubleSpinBox()
        self.scarpe.setRange(0, 10)
        self.scarpe.setSingleStep(0.1)
        self.scarpe.setDecimals(2)
        self.scarpe.setSuffix(" kg")
        self.scarpe.setValue(self.analisi.equipaggiamento_kg)
        self.scarpe.setToolTip("Si aggiungono alla massa corporea: l'atleta corre con loro.")
        self.scarpe.editingFinished.connect(lambda: self.analisi.imposta_equipaggiamento(self.scarpe.value()))
        self.scarpe.editingFinished.connect(self._aggiorna)
        riga.addWidget(self.scarpe)
        colonna.addLayout(riga)
        return sezione

    def _scheda_forze(self) -> QWidget:
        scheda = QWidget()
        colonna = QVBoxLayout(scheda)
        colonna.addWidget(QLabel("<b>Forza media di ogni appoggio</b> <i>(dedotta)</i>"))
        self.tabella_forze = QTableWidget(0, 7)
        self.tabella_forze.setHorizontalHeaderLabels(
            ["", "tc ms", "avanti N", "vert. N", "PC", "angolo", "RF"]
        )
        self.tabella_forze.horizontalHeaderItem(4).setToolTip("risultante in pesi corporei")
        self.tabella_forze.horizontalHeaderItem(6).setToolTip("quota orizzontale della forza (RF di Morin)")
        self.tabella_forze.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabella_forze.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabella_forze.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tabella_forze.verticalHeader().setVisible(False)
        self.tabella_forze.cellDoubleClicked.connect(self._vai_all_appoggio)
        colonna.addWidget(self.tabella_forze, 1)
        self.testo_forze = self._testo()
        colonna.addWidget(self.testo_forze)
        riga = QHBoxLayout()
        self.mostra_forza = QCheckBox("freccia sul piede")
        self.mostra_forza.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mostra_forza.setChecked(QSettings().value("vista/forza", True, type=bool))
        self.mostra_forza.toggled.connect(self._mostra_forza_cambiato)
        self.vista.mostra_forza = self.mostra_forza.isChecked()
        riga.addWidget(self.mostra_forza)
        riga.addWidget(self._pulsante("Esporta CSV…", self._esporta_forze))
        colonna.addLayout(riga)
        colonna.addWidget(self._pulsante("Tabella dei passi…", self._passi))
        colonna.addWidget(
            self._testo(
                "<small>Segna contatto e stacco di ogni appoggio, più lo stacco prima del primo e il "
                "contatto dopo l'ultimo. Nei voli tocca il corpo intero in almeno 3 frame (meglio di "
                "più): la forza viene dalla velocità del centro di massa prima e dopo l'appoggio. "
                "Servono la calibrazione del piano di moto e la massa dell'atleta.</small>"
            )
        )
        return scheda

    def _scheda_segnali(self) -> QWidget:
        scheda = QWidget()
        colonna = QVBoxLayout(scheda)
        colonna.addWidget(QLabel("<b>Sensori</b> (IMU, encoder, forza… da file CSV o TXT)"))
        self.elenco_segnali = QListWidget()
        self.elenco_segnali.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.elenco_segnali.setMaximumHeight(90)
        self.elenco_segnali.currentRowChanged.connect(lambda _: self._riempi_canali())
        colonna.addWidget(self.elenco_segnali)
        riga = QHBoxLayout()
        riga.addWidget(self._pulsante("Aggiungi segnale…", self._aggiungi_segnale))
        riga.addWidget(self._pulsante("Togli", self._togli_segnale))
        colonna.addLayout(riga)
        colonna.addWidget(QLabel("Canali da mostrare sotto il video"))
        self.elenco_canali = QListWidget()
        self.elenco_canali.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.elenco_canali.itemChanged.connect(self._canale_cambiato)
        colonna.addWidget(self.elenco_canali, 1)
        riga = QHBoxLayout()
        self.filtro_grafici = QCheckBox("togli le oscillazioni: passa-basso a")
        self.filtro_grafici.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.filtro_grafici.setToolTip(
            "Filtro a fase zero (avanti e indietro): non ritarda i picchi, ma li abbassa e li allarga. Solo "
            "nei grafici: rilevamento degli appoggi, picchi e allineamenti usano sempre i dati grezzi"
        )
        self.taglio_grafici = QSpinBox()
        self.taglio_grafici.setRange(2, 80)
        self.taglio_grafici.setSuffix(" Hz")
        self.taglio_grafici.setValue(round(self.analisi.filtro_grafici_hz or FILTRO_PREDEFINITO_HZ))
        self.filtro_grafici.setChecked(self.analisi.filtro_grafici_hz is not None)
        self.filtro_grafici.toggled.connect(self._filtro_cambiato)
        self.taglio_grafici.valueChanged.connect(self._filtro_cambiato)
        riga.addWidget(self.filtro_grafici)
        riga.addWidget(self.taglio_grafici)
        riga.addStretch(1)
        colonna.addLayout(riga)

        colonna.addWidget(QLabel("<b>Sincronizzazione</b> con un evento comune"))
        colonna.addWidget(
            self._testo(
                "<small>1. Vai al frame dell'evento (lampo del LED, impatto, battito di mani). "
                "2. Clicca lo stesso istante nel segnale (Picco vicino lo affina). 3. Aggancia. "
                "Due eventi lontani permettono di stimare anche la deriva degli orologi.</small>"
            )
        )
        self.testo_punto = self._testo()
        colonna.addWidget(self.testo_punto)
        riga = QHBoxLayout()
        riga.addWidget(self._pulsante("Picco vicino", self._picco_vicino))
        self.descrizione_evento = QLineEdit(proposto("lampo LED"))
        riga.addWidget(self.descrizione_evento, 1)
        colonna.addLayout(riga)
        colonna.addWidget(self._pulsante("Aggancia: frame corrente ↔ punto scelto", self._aggancia))
        self.elenco_coppie = QListWidget()
        self.elenco_coppie.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.elenco_coppie.setMaximumHeight(80)
        colonna.addWidget(self.elenco_coppie)
        colonna.addWidget(self._pulsante("Togli coppia", self._togli_coppia))
        self.testo_sincronizzazione = self._testo()
        colonna.addWidget(self.testo_sincronizzazione)
        riga = QHBoxLayout()
        riga.addWidget(QLabel("A mano:"))
        for testo, ms in (("◀ 10 ms", -10), ("◀ 1 ms", -1), ("1 ms ▶", 1), ("10 ms ▶", 10)):
            pulsante = self._pulsante(testo, lambda _=False, m=ms: self._sposta_segnale_scelto(m))
            pulsante.setToolTip("Fa scorrere la traccia del sensore scelto rispetto al video")
            pulsante.setStyleSheet("padding: 5px 6px")  # i quattro stanno nel pannello stretto
            riga.addWidget(pulsante)
        colonna.addLayout(riga)
        colonna.addWidget(
            self._testo(
                "<small>Oppure trascina la traccia nel grafico, fino a far coincidere un picco con il "
                "cursore del frame o con un evento. Diventa la coppia «a mano».</small>"
            )
        )
        colonna.addWidget(QLabel("<b>Sul video</b>"))
        riga = QHBoxLayout()
        self.pulsante_fotocellule = self._pulsante("Fotocellule…", self._fotocellule)
        self.pulsante_fotocellule.setToolTip("Le porte delle fotocellule e il loro aggancio al video")
        riga.addWidget(self.pulsante_fotocellule)
        riga.addStretch(1)
        colonna.addLayout(riga)
        colonna.addWidget(
            self._testo(
                "<small>I sensori si mettono sul corpo dal video: dal riquadro «Sensori» a sinistra, "
                "o dalla scheda Vettori del passo Analizza.</small>"
            )
        )
        self._riempi_segnali()
        return scheda

    def _sposta_segnale(self, id_sorgente: str, delta_ns: int) -> None:
        self.analisi.sposta_segnale(id_sorgente, delta_ns)
        self._riempi_segnali(id_sorgente)
        self._riempi_sincronizzazione()
        self._aggiorna()

    def _sposta_segnale_scelto(self, millisecondi: int) -> None:
        id_sorgente = self._segnale_scelto()
        if id_sorgente is not None:
            self._sposta_segnale(id_sorgente, millisecondi * 1_000_000)

    def _aggiungi_fotocellule(self) -> None:
        if self.analisi is None:
            QMessageBox.information(self, "Fotocellule", "Apri prima il video della prova.")
            return
        percorso, _ = QFileDialog.getOpenFileName(self, "Aggiungi fotocellule", "", FILTRO_FOTOCELLULE)
        if percorso:
            self.aggiungi_fotocellule(Path(percorso))

    def aggiungi_fotocellule(self, percorso: Path) -> None:
        """Una prova dell'esportazione delle fotocellule: si propone quella con l'ora più vicina alla
        ripresa, poi si apre la finestra per agganciare le porte."""
        try:
            prove = leggi_fotocellule(percorso)
        except (ValueError, OSError) as errore:
            QMessageBox.warning(self, "Fotocellule", str(errore).capitalize() + ".")
            return
        prova = self._scegli_prova(prove, prova_piu_vicina(prove, self.analisi.ora_della_ripresa()))
        if prova is None:
            return
        try:
            _, avvisi = self.analisi.aggiungi_fotocellule(percorso, prova.riga)
        except (ValueError, OSError) as errore:
            QMessageBox.warning(self, "Fotocellule", str(errore).capitalize() + ".")
            return
        self._riempi_segnali()
        self._aggiorna()
        if avvisi:
            QMessageBox.information(self, "Fotocellule", "\n".join(f"• {a}" for a in avvisi))
        self._fotocellule()

    def _scegli_prova(self, prove: list[ProvaFotocellule], proposta: ProvaFotocellule | None):
        if len(prove) == 1:
            return prove[0]
        voci = [
            f"{p.quando:%d/%m %H:%M} · {p.nome} · {p.tempo_totale_s:.3f} s su {p.distanza_m:g} m"
            if p.quando is not None
            else f"riga {p.riga} · {p.nome} · {p.tempo_totale_s:.3f} s su {p.distanza_m:g} m"
            for p in prove
        ]
        testo, ok = QInputDialog.getItem(
            self, "Fotocellule", "La prova di questo video (proposta: la più vicina all'ora della ripresa)",
            voci, prove.index(proposta) if proposta is not None else 0, False,
        )  # fmt: skip
        return prove[voci.index(testo)] if ok else None

    def _fotocellule(self) -> None:
        if self.analisi is None or not self.analisi.fotocellule():
            QMessageBox.information(self, "Fotocellule", "Nessuna fotocellula: File → Aggiungi fotocellule…")
            return

        def cambiato() -> None:
            self._riempi_segnali()
            self._aggiorna()

        if self.dialogo_fotocellule is not None:
            self.dialogo_fotocellule.close()
        self.dialogo_fotocellule = DialogoFotocellule(self.analisi, self._vai, cambiato, self)
        self.dialogo_fotocellule.show()

    # ----------------------------------------------------------------------- frecce e sensori sul corpo

    def _scheda_vettori(self) -> QWidget:
        self.scheda_vettori = SchedaVettori(self.analisi)
        self.scheda_vettori.al_prendi = self._prendi_sensore
        self.scheda_vettori.al_cambia = self._accendi_freccia
        self.scheda_vettori.al_cambiata = self._aggiorna
        self.scheda_vettori.al_mostra = self._mostra_imu_cambiato
        self.scheda_vettori.al_azzera = self._azzera_qui
        self.scheda_vettori.al_da_solo = self._fermo_da_solo
        self.scheda_vettori.al_vai_al_fermo = self._vai_al_fermo
        self.scheda_vettori.al_inverti = self._inverti_sensore
        self.mostra_imu = self.scheda_vettori.mostra
        self.mostra_imu.setChecked(QSettings().value("vista/imu", True, type=bool))
        self.vista.mostra_imu = self.mostra_imu.isChecked()
        return self.scheda_vettori

    # ----------------------------------------------------------------------- il modello dell'atleta

    def _scheda_muscoli(self) -> QWidget:
        self.scheda_muscoli = SchedaMuscoli(self.analisi)
        self.scheda_muscoli.al_calcola = self._calcola_modello
        self.scheda_muscoli.al_ferma = self._ferma_modello
        self.scheda_muscoli.al_scarica = self._scarica_file_del_modello
        self.scheda_muscoli.al_braccia = self._scegli_file_delle_braccia
        self.scheda_muscoli.al_vai = self._vai
        self.scheda_muscoli.al_cambiata = self._aggiorna
        self.scheda_muscoli.al_ingrandisci = self._ingrandisci_muscoli
        self.scheda_muscoli.al_3d = self._aggiorna
        self.scheda_muscoli.al_esporta_3d = self._esporta_3d
        self.scheda_muscoli.al_esporta_video_3d = lambda: self._esporta_video(vista_3d="sola")
        self._motore_alla_scheda()
        if self.lavoro_modello is not None:  # il pannello è stato ricostruito a calcolo in corso
            self.scheda_muscoli.imposta_in_corso(True, *self._avanzamento_del_modello)
        return self.scheda_muscoli

    def _motore_alla_scheda(self) -> None:
        c_e = self.motore_modello is not None
        braccia = bool(getattr(self.motore_modello, "con_le_braccia", False))
        self.scheda_muscoli.imposta_motore(c_e, not c_e and self.python_del_modello, braccia)

    def _mostra_scheda_muscoli(self) -> None:
        """La scheda Muscoli c'è se il modello si può calcolare su questo PC, o se la sessione ne ha già
        uno."""
        if self.scheda_muscoli is None or not hasattr(self, "_posto_dei_muscoli"):
            return
        self._motore_alla_scheda()
        si_vede = (
            self.motore_modello is not None or self.python_del_modello or self.analisi.scheletro is not None
        )
        schede, posto = self._posto_dei_muscoli
        if schede.isTabVisible(posto) != si_vede:
            schede.setTabVisible(posto, si_vede)
        self.scheda_del_tipo.con_il_modello = si_vede  # i suoi numeri dei muscoli, se si possono avere

    # ----------------------------------------------------------------------- la scena su un'altra finestra

    def _stacca_scena(self, stacca: bool) -> None:
        """Il video e il 3D, con gli strumenti, vanno in una finestra a parte (o tornano qui)."""
        if self.analisi is None or stacca == self.scena_staccata:
            return
        if stacca:
            if self.finestra_scena is None:
                self.finestra_scena = FinestraScena(self, self._riporta_scena, self._riproduci)
                self._scorciatoie_nella_scena()
                geometria = QSettings().value("scena/geometria")
                if geometria is not None:
                    self.finestra_scena.restoreGeometry(geometria)
                else:  # la prima volta: su un altro schermo, se c'è
                    altri = [s for s in QApplication.screens() if s is not self.screen()]
                    if altri:
                        self.finestra_scena.setGeometry(altri[0].availableGeometry())
            self.scena_staccata = True
            self._metti_nella_scena()
            self.finestra_scena.show()
            self.statusBar().showMessage(
                "La scena è su un'altra finestra: per riportarla qui chiudila, o premi «Scena a parte»",
                8000,
            )
        else:
            QSettings().setValue("scena/geometria", self.finestra_scena.saveGeometry())
            self.scena_staccata = False
            self.finestra_scena.lascia()
            if self.segnaposto_scena is not None:
                self.segnaposto_scena.setParent(None)
                self.segnaposto_scena.deleteLater()
                self.segnaposto_scena = None
            self._riga_alta.insertWidget(0, self.barra_strumenti)
            self.barra_strumenti.setVisible("strumenti" in aperti())
            self.divisore.insertWidget(0, self.viste)
            self.finestra_scena.hide()
            self._spartisci_il_centro()
        if self.azione_scena.isChecked() != stacca:
            self.azione_scena.blockSignals(True)
            self.azione_scena.setChecked(stacca)
            self.azione_scena.blockSignals(False)
        self._aggiorna_scena()
        self.vista.setFocus()

    def _riporta_scena(self) -> None:
        self._stacca_scena(False)

    def _metti_nella_scena(self) -> None:
        """Gli strumenti e le viste di adesso passano nella finestra della scena; al loro posto, qui,
        resta una riga che dice dove sono."""
        if self.segnaposto_scena is None:
            self.segnaposto_scena = QFrame()
            self.segnaposto_scena.setMinimumHeight(ALTEZZA_SEGNAPOSTO)
            riga = QHBoxLayout(self.segnaposto_scena)
            riga.setContentsMargins(16, 8, 16, 8)
            dove = QLabel("Il video e il 3D sono nella finestra della scena.")
            dove.setProperty("ruolo", "tenue")
            riga.addWidget(dove)
            riga.addWidget(self._pulsante("Riporta qui", self._riporta_scena))
            riga.addStretch(1)
        self.finestra_scena.metti(self.barra_strumenti, self.viste)
        self.barra_strumenti.setVisible("strumenti" in aperti())  # chiusi con F6 restano chiusi
        self.divisore.insertWidget(0, self.segnaposto_scena)
        self._spartisci_il_centro()

    def _scorciatoie_nella_scena(self) -> None:
        """I tasti di sempre (frecce, spazio, Ctrl+S, M…) valgono anche con la finestra della scena
        davanti: ogni scorciatoia di questa finestra ha lì la sua gemella."""
        scena = self.finestra_scena
        for scorciatoia in self.findChildren(QShortcut, options=Qt.FindChildOption.FindDirectChildrenOnly):
            gemella = QShortcut(scorciatoia.key(), scena)
            gemella.activated.connect(lambda s=scorciatoia: s.isEnabled() and s.activated.emit())
        for azione in self.findChildren(QAction):
            if not azione.shortcut().isEmpty():
                scena.addAction(azione)

    def _aggiorna_scena(self) -> None:
        """Nella riga in fondo alla finestra della scena: il fotogramma e il pulsante di riproduzione."""
        if self.finestra_scena is not None and self.scena_staccata:
            self.finestra_scena.posizione.setText(self.posizione.text())
            self.finestra_scena.play.setText(self.pulsante_play.text())

    def _serve_il_3d(self) -> bool:
        """La vista 3D sta accanto al video se è accesa e se c'è una scena da mostrare."""
        return opzioni_3d().accanto and scena_del_modello(self.analisi) is not None

    def _cartella_delle_forme(self) -> Path | None:
        """Dove stanno i file del modello con le forme delle ossa; None se non ci sono (ossa a linee)."""
        cartella = getattr(self.motore_modello, "modello", None) or cartella_modello(self.cartella_opensim)
        return cartella if Path(cartella).is_dir() else None

    def _esporta_3d(self) -> None:
        """Dal pulsante «Esporta per Blender…»: la scena 3D in un file glTF, con quello che la vista 3D
        mostra (le ossa e gli oggetti della scena, se sono accesi; i muscoli scelti, o tutti)."""
        origine = (self.analisi.percorso_sessione or self.analisi.sorgente.percorso).with_suffix("").name
        proposto = percorso_proposto(self.analisi, origine.removesuffix(".tva") + "-3d.glb")
        percorso, _ = QFileDialog.getSaveFileName(
            self, "Esporta la scena 3D", proposto, "glTF binario, per Blender (*.glb)"
        )
        if not percorso:
            return
        percorso = Path(percorso).with_suffix(".glb")
        opzioni = opzioni_3d()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            oggetti = da_esportare(self.analisi) if opzioni.oggetti else ()
            fatto = esporta_scena_3d(
                self.analisi, percorso, self._cartella_delle_forme(), opzioni.tutti, opzioni.ossa, oggetti
            )
        except (ValueError, OSError) as errore:
            QMessageBox.warning(self, "Esporta la scena 3D", str(errore).capitalize() + ".")
            return
        finally:
            QApplication.restoreOverrideCursor()
        senza_ossa = (
            "" if fatto.ossa else " Le forme delle ossa sul PC non ci sono: nel file ci sono solo i muscoli."
        )
        della_scena = f"{fatto.oggetti} oggetti della scena, " if fatto.oggetti else ""
        self.statusBar().showMessage(
            f"Scena 3D salvata in {percorso.name}: {fatto.ossa} ossa, {fatto.muscoli} fasci di muscolo, "
            f"{della_scena}{fatto.fotogrammi} fotogrammi, {fatto.byte / 1e6:.1f} MB.{senza_ossa}",
            10000,
        )

    def _aggiorna_3d(self, leggero: bool = False) -> None:
        """La vista 3D compare e sparisce con la sua scelta e con il modello; se c'è, segue la sessione
        (`leggero`, scorrendo il video: solo il fotogramma). Lo stesso per il modello sopra il video."""
        c_e = self.pannello_3d is not None and self.viste.indexOf(self.pannello_3d) >= 0
        if self._serve_il_3d() != c_e:
            self._disponi_viste()
        elif c_e:
            self.pannello_3d.aggiorna(leggero)
        if not leggero:
            self._segna_pezzi()
        # Il modello sopra il video: le ossa e i muscoli scelti di questo fotogramma, riportati sull'immagine.
        sopra = modello_sul_video(self.analisi) if opzioni_3d().sopra else None
        if sopra is not None or self.vista.modello_sopra is not None:
            self.vista.modello_sopra = sopra
            self.vista.update()

    def _ingrandisci_muscoli(self) -> None:
        """Dal pulsante «Ingrandisci…»: la finestra «Muscoli e angoli», che resta aperta mentre si
        scorre il video."""
        if self.dialogo_muscoli is None or self.dialogo_muscoli.analisi is not self.analisi:
            if self.dialogo_muscoli is not None:
                self.dialogo_muscoli.close()
            self.dialogo_muscoli = DialogoMuscoli(self.analisi, self._vai, self._aggiorna, self)
            self.dialogo_muscoli.grafico.al_passo = self._sposta
        self.dialogo_muscoli.show()
        self._aggiorna_dialogo_muscoli()
        self.dialogo_muscoli.raise_()
        self.dialogo_muscoli.activateWindow()

    def _aggiorna_dialogo_muscoli(self, leggero: bool = False) -> None:
        """La finestra grande segue la sessione; `leggero` (scorrendo): solo la riga sul fotogramma."""
        dialogo = self.dialogo_muscoli
        if dialogo is None or not dialogo.isVisible():
            return
        # Gli appoggi sullo sfondo come sotto il video; se lì non si mostrano, qui quelli segnati.
        fonte = self.grafici.fonte_appoggi
        dialogo.grafico.fonte_appoggi = "eventi" if fonte == "nessuna" else fonte
        dialogo.aggiorna(leggero)

    def _apri_scheda_muscoli(self) -> None:
        """Dal collegamento nella scheda del tipo: la scheda Muscoli, dove il modello si calcola."""
        schede, posto = self._posto_dei_muscoli
        if schede.isTabVisible(posto):
            schede.setCurrentIndex(posto)

    def _calcola_modello(self) -> None:
        """Dal pulsante «Calcola» o «Rifai»: il motore parte in sottofondo, sui punti di questa camera."""
        if self.lavoro_modello is not None or self.motore_modello is None:
            return
        pronta = preparazione(self.analisi)
        richiesta = pronta.richiesta
        if richiesta is None:
            return
        self._camera_del_calcolo, self._calcolo_girato = self.analisi.id_video, pronta.girato
        self._avanzamento_del_modello = (0.0, "parto…")
        self.lavoro_modello = LavoroModello(self.motore_modello, richiesta, self)
        self.lavoro_modello.avanzamento.connect(self._modello_avanza)
        self.lavoro_modello.finito.connect(self._modello_finito)
        self.scheda_muscoli.imposta_in_corso(True, *self._avanzamento_del_modello)
        self.lavoro_modello.avvia()

    def _modello_avanza(self, quanto: float, cosa: str) -> None:
        self._avanzamento_del_modello = (quanto, cosa)
        self.scheda_muscoli.imposta_in_corso(True, quanto, cosa)

    def _ferma_modello(self) -> None:
        if self.scarico_del_modello is not None:
            self.scarico_del_modello.ferma()
        if self.costruzione_completo is not None:
            self.costruzione_completo.ferma()
        if self.lavoro_modello is not None:
            self.lavoro_modello.ferma()

    def _modello_finito(self, risposta: object, errore: str) -> None:
        scena = self.lavoro_modello.scena if self.lavoro_modello is not None else None
        self.lavoro_modello = None
        self.scheda_muscoli.imposta_in_corso(False)
        if risposta is not None:
            camera = self._camera_del_calcolo
            if camera not in self.analisi.video_della_sessione:
                camera = self.analisi.id_video
            metti_risultato(self.analisi, risposta, camera, scena, self._calcolo_girato)
            self.statusBar().showMessage(
                "Modello dell'atleta calcolato: i muscoli scelti sono nei grafici sotto il video", 8000
            )
        elif errore:
            self.scheda_muscoli.imposta_errore("Il calcolo non è riuscito: " + errore)
            self.statusBar().showMessage("Il calcolo del modello non è riuscito", 8000)
        else:
            self.statusBar().showMessage("Calcolo del modello fermato", 5000)
        self._aggiorna()

    def _scarica_file_del_modello(self) -> None:
        """La prima volta: chiede se scaricare i file del modello, e li scarica solo con un sì."""
        if self.scarico_del_modello is not None or self.lavoro_modello is not None:
            return
        if not self._chiedi_i_file_del_modello():
            return
        self.scarico_del_modello = ScaricaFileDelModello(self.cartella_opensim, self)
        self.scarico_del_modello.avanzamento.connect(self._file_del_modello_in_arrivo)
        self.scarico_del_modello.finito.connect(self._file_del_modello_arrivati)
        self.scheda_muscoli.imposta_in_corso(True, 0.0, "scarico i file del modello…")
        self.scarico_del_modello.avvia()

    def _chiedi_i_file_del_modello(self) -> bool:
        """Dice che cosa si scarica, da dove, quanto pesa e dove finisce; scarica solo con un sì."""
        domanda = QMessageBox(self)
        domanda.setWindowTitle("Modello dell'atleta")
        domanda.setTextFormat(Qt.TextFormat.RichText)
        domanda.setText(descrivi_file_del_modello(self.cartella_opensim))
        scarica = domanda.addButton("Scarica", QMessageBox.ButtonRole.AcceptRole)
        domanda.addButton("Non adesso", QMessageBox.ButtonRole.RejectRole)
        domanda.exec()
        return domanda.clickedButton() is scarica

    def _file_del_modello_in_arrivo(self, arrivati: int, in_tutto: int) -> None:
        self.scheda_muscoli.imposta_in_corso(
            True,
            arrivati / max(in_tutto, 1),
            f"scarico i file del modello… {arrivati / 1e6:.0f} di {in_tutto / 1e6:.0f} MB",
        )

    def _file_del_modello_arrivati(self, errore: str) -> None:
        self.scarico_del_modello = None
        self.scheda_muscoli.imposta_in_corso(False)
        if errore == "fermato":
            self.statusBar().showMessage(
                "Scaricamento fermato: i file del modello non sono stati installati", 8000
            )
        elif errore:
            self.scheda_muscoli.imposta_errore(errore)
        else:
            self.motore_modello = trova_motore(self.cartella_opensim)
            self._motore_alla_scheda()
            self.statusBar().showMessage("File del modello installati: adesso si può calcolare", 8000)
        self._aggiorna()

    def _scegli_file_delle_braccia(self) -> None:
        """Il file di MoBL-ARMS scaricato da SimTK: dopo un sì, il modello completo si costruisce sul PC, in
        sottofondo, e i calcoli successivi hanno anche i muscoli delle braccia."""
        motore = self.motore_modello
        if motore is None or not hasattr(motore, "comando_completo"):
            return
        if self.costruzione_completo is not None or self.lavoro_modello is not None:
            return
        scaricati = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        file, _ = QFileDialog.getOpenFileName(
            self, "Il file delle braccia (MoBL-ARMS, da SimTK)", scaricati, "Archivi zip (*.zip)"
        )
        if not file:
            return
        archivio = Path(file)
        domanda = QMessageBox(self)
        domanda.setWindowTitle("Le braccia con i muscoli")
        domanda.setTextFormat(Qt.TextFormat.RichText)
        domanda.setText(descrivi_file_delle_braccia(archivio, self.cartella_opensim))
        costruisci = domanda.addButton("Costruisci il modello completo", QMessageBox.ButtonRole.AcceptRole)
        domanda.addButton("Non adesso", QMessageBox.ButtonRole.RejectRole)
        domanda.exec()
        if domanda.clickedButton() is not costruisci:
            return
        comando = motore.comando_completo(self.cartella_opensim or cartella_opensim(), archivio)
        self.costruzione_completo = CostruisciModelloCompleto(comando, motore.ambiente(), self)
        self.costruzione_completo.avanzamento.connect(
            lambda quanto, cosa: self.scheda_muscoli.imposta_in_corso(True, quanto, cosa)
        )
        self.costruzione_completo.finito.connect(self._modello_completo_costruito)
        self.scheda_muscoli.imposta_in_corso(True, 0.0, "costruisco il modello completo…")
        self.costruzione_completo.avvia()

    def _modello_completo_costruito(self, errore: str) -> None:
        self.costruzione_completo = None
        self.scheda_muscoli.imposta_in_corso(False)
        if errore == "fermato":
            self.statusBar().showMessage("Fermato: il modello completo non è stato costruito", 8000)
        elif errore:
            self.scheda_muscoli.imposta_errore("Il modello completo non è stato costruito: " + errore)
        else:
            self.motore_modello = trova_motore(self.cartella_opensim)
            self._motore_alla_scheda()
            self.statusBar().showMessage(
                "Modello completo pronto: i prossimi calcoli hanno anche i muscoli delle braccia", 10000
            )
        self._aggiorna()

    def _mostra_imu_cambiato(self, attivo: bool) -> None:
        QSettings().setValue("vista/imu", attivo)
        self.vista.mostra_imu = attivo
        if self.vassoio is not None:
            self._aggiorna_vettori()
        self.vista.update()

    def _accendi_freccia(self, chi: str, tipo: str, accesa: bool) -> None:
        self.analisi.accendi_freccia(chi, tipo, accesa)
        self._aggiorna()

    def _apri_riquadro(self, chi: str) -> None:
        """Clic su un punto, sul centro di massa o su un sensore: il riquadro delle sue frecce."""
        self.riquadro_punto.apri(chi)
        self.vista.sistema_riquadro()
        self.vista.update()

    def _chiudi_riquadro(self) -> None:
        self.riquadro_punto.hide()
        self.vista.update()

    def _prendi_sensore(self, id_sorgente: str | None) -> None:
        """Prende in mano un sensore (None: lo lascia): il prossimo clic sul video lo mette sul corpo."""
        if id_sorgente is not None:
            self._ferma_riproduzione(aggiorna=False)
            if self.vista.strumento != "punti":
                self._scegli_strumento("punti")
            sensore = self.analisi.sensore_sul_corpo(id_sorgente)
            self.statusBar().showMessage(
                f"IMU {sensore.nome}: un clic sul video dove si vede il sensore · Esc lascia stare", 10000
            )
        elif self.vista.posa is not None:
            self.statusBar().showMessage("Sensore lasciato dov'era", 3000)
        self.vista.inizia_posa(id_sorgente)
        self.scheda_vettori.in_mano = id_sorgente
        self._aggiorna_vettori()

    def _metti_sensore(self, id_sorgente: str, x: float, y: float) -> None:
        try:
            self.analisi.metti_sensore(id_sorgente, x, y)
        except ValueError as errore:
            self.statusBar().showMessage(str(errore).capitalize(), 8000)
            return
        self.vista.inizia_posa(None)
        self.scheda_vettori.in_mano = None
        sensore = self.analisi.sensore_sul_corpo(id_sorgente)
        self._aggiorna()
        self._apri_riquadro(sensore.chi)
        self.statusBar().showMessage(
            f"IMU {sensore.nome}: {sensore.dove()} · Ctrl+Z per tornare indietro", 8000
        )

    def _asse_del_sensore(self, id_sorgente: str, asse: str | None) -> None:
        self.analisi.imposta_asse_del_sensore(id_sorgente, asse)
        self._aggiorna()

    def _azzera_qui(self) -> None:
        """Il reset dato dal coach: nel fotogramma corrente l'atleta è fermo in piedi."""
        self._ferma_riproduzione(aggiorna=False)
        analisi = self.analisi
        esito = analisi.azzera_qui()
        self._aggiorna()
        fermi = [analisi.sensore_sul_corpo(s).nome for s, fermo in esito.items() if fermo]
        mossi = [analisi.sensore_sul_corpo(s).nome for s, fermo in esito.items() if not fermo]
        if not esito:
            messaggio = "Qui non ci sono sensori con il giroscopio da azzerare"
        elif mossi:
            presi = ", ".join(fermi) if fermi else "nessuno"
            messaggio = (
                f"Reset qui: lo prendono {presi} · in questo momento si muovono, e restano senza: "
                f"{', '.join(mossi)} · Ctrl+Z per tornare indietro"
            )
        else:
            messaggio = (
                "Sensori azzerati qui: da adesso «fermo in piedi» è questo · Ctrl+Z per tornare indietro"
            )
        self.statusBar().showMessage(messaggio, 10000)

    def _fermo_da_solo(self) -> None:
        self.analisi.fermo_da_solo()
        self._aggiorna()
        self.statusBar().showMessage("Il fermo è di nuovo quello trovato dal programma", 6000)

    def _vai_al_fermo(self) -> None:
        indice = self.analisi.indice_del_fermo()
        if indice is not None:
            self._vai(indice)
            self.statusBar().showMessage(
                "Il fermo dei sensori: qui l'atleta deve essere fermo, in piedi", 8000
            )

    def _inverti_sensore(self, id_sorgente: str) -> None:
        self.analisi.inverti_sensore(id_sorgente)
        self._aggiorna()
        sensore = self.analisi.sensore_sul_corpo(id_sorgente)
        self.statusBar().showMessage(
            f"IMU {sensore.nome}: avanti e dietro scambiati · Ctrl+Z per tornare indietro", 8000
        )

    def _mostra_grafici(self) -> None:
        """I grafici sotto il video ci sono se c'è qualcosa da disegnarci: un sensore, un canale
        scelto, la curva di una freccia accesa, i muscoli del modello. Le fotocellule non hanno grafico:
        si vedono come traccia sotto la linea del tempo e sul video."""
        ci_sono = self._ci_sono_grafici()
        si_vedono = ci_sono and "grafici" in aperti()
        compaiono = si_vedono and self.grafici.isHidden()
        self.grafici.setVisible(si_vedono)
        if compaiono:
            self._spartisci_il_centro()
        azione = self.azioni_pezzi["grafici"]
        azione.blockSignals(True)
        azione.setChecked(si_vedono)
        azione.blockSignals(False)
        azione.setEnabled(ci_sono)
        azione.setToolTip(
            "Grafici sotto il video (F3)"
            if ci_sono
            else "Grafici sotto il video (F3): compaiono con un sensore, un canale, una freccia o i muscoli"
        )

    def _ci_sono_grafici(self) -> bool:
        """C'è qualcosa da disegnare nei grafici sotto il video (anche se sono chiusi)."""
        analisi = self.analisi
        return (
            any(not analisi.e_fotocellula(s.id) for s in analisi.sorgenti_segnale)
            or bool(analisi.canali_visibili())
            or bool(analisi.corsie_dei_vettori())
            or bool(corsie_dei_muscoli(analisi))
        )

    def _spartisci_il_centro(self) -> None:
        """Quanto posto hanno il video e i grafici sotto: un terzo ai grafici, il resto al video. Con la
        scena su un'altra finestra il posto è tutto dei grafici, meno una riga che lo dice."""
        altezza = sum(self.divisore.sizes())
        sotto = [i for i in range(1, self.divisore.count()) if not self.divisore.widget(i).isHidden()]
        if altezza <= 0 or not sotto:
            return
        alto = ALTEZZA_SEGNAPOSTO if self.scena_staccata else altezza - altezza // 3
        misure = [0] * self.divisore.count()
        misure[0] = alto
        for i in sotto:
            misure[i] = (altezza - alto) // len(sotto)
        self.divisore.setSizes(misure)

    def _aggiorna_vettori(self) -> None:
        """Il vassoio dei sensori, il riquadro aperto sul video e la scheda Vettori."""
        if self.vassoio is None or self.scheda_vettori is None:
            return
        self._mostra_grafici()
        sul_video = self.mostra_imu.isChecked() and self.vista.strumento == "punti"
        self.vassoio.aggiorna(sul_video and self._passo_corrente() in ("sincronizza", "segna", "analizza"))
        if self.riquadro_punto.isVisible():
            self.riquadro_punto.aggiorna()
            self.vista.sistema_riquadro()
        if self.scheda_vettori.isVisible():  # i valori di tutti i punti in elenco: solo se si guardano
            self.scheda_vettori.aggiorna()
        self._mostra_scheda_muscoli()
        if self.scheda_muscoli is not None and self.scheda_muscoli.isVisible():
            self.scheda_muscoli.aggiorna()
        self._aggiorna_dialogo_muscoli()
        self._aggiorna_3d()

    # ----------------------------------------------------------------------- azioni

    def _scorri(self, indice: int) -> None:
        """Va al frame mentre si scorre a mano: subito il video, il resto appena ci si ferma."""
        self._vai(indice, rimanda=True)

    def _aggiorna_dopo_lo_scorrimento(self) -> None:
        if self.analisi is not None:
            self._aggiorna()

    def _vai(self, indice: int, leggero: bool = False, rimanda: bool = False) -> None:
        """Va al frame. `leggero` (in riproduzione): solo video, cursore e grafici, il resto alla pausa.
        `rimanda` (scorrendo a mano): lo stesso, e il resto appena ci si ferma."""
        if self.analisi is None:
            return
        if not leggero:
            self._ferma_riproduzione(aggiorna=False)  # navigare a mano ferma la riproduzione
            if not self._cambio_per_anteprima:
                self._ferma_anteprima()
        indice = self.analisi.vai(indice)
        if self.cursore.value() != indice:
            self.cursore.blockSignals(True)
            self.cursore.setValue(indice)
            self.cursore.blockSignals(False)
        self._marker = None
        self.vista.marker = []
        self.decodificatore.richiedi(indice, scorrendo=rimanda)
        self._aggiorna_anteprime(scorrendo=rimanda)
        self._sincronizza_b(scorrendo=rimanda)
        if leggero or rimanda:
            self._aggiorna_posizione()
            self._aggiorna_indicatore()
            self._aggiorna_barra_corpo()
            self._aggiorna_lo_scheletro()  # «in questo fotogramma»
            if self.riquadro_punto.isVisible():  # il riquadro segue il suo punto, con i valori del frame
                self.riquadro_punto.aggiorna()
                self.vista.sistema_riquadro()
            self.vista.update()
            self.grafici.update()
            self._aggiorna_dialogo_muscoli(leggero=True)
            self._aggiorna_3d(leggero=True)
            self.pannello_montaggio.traccia.update()  # la testina
            self.pannello_ritaglio.corsie.update()
            if rimanda:
                self.timer_aggiorna.start()
        else:
            self._aggiorna()

    # ----------------------------------------------------------------------- camere

    def _riempi_camere(self) -> None:
        camere = self.analisi.video_della_sessione
        self.scelta_camera.clear()
        for id_video in camere:
            avviso = "" if self.analisi.camera_sincronizzata(id_video) else " ⚠"
            self.scelta_camera.addItem(f"{self.analisi.nome_camera(id_video)}{avviso}", id_video)
        self.scelta_camera.setCurrentIndex(camere.index(self.analisi.id_video))
        for widget in (
            self.scelta_camera, self.pulsante_camere, self.scelta_disposizione,
            getattr(self, "pulsante_passaggio", None),
        ):  # fmt: skip
            if widget is not None:  # il pannello si crea dopo la riga del cursore
                widget.setVisible(len(camere) > 1)
        self.cursore.imposta_tracce(self.analisi.tracce_camere())

    def _mostra_camera(self, id_video: str) -> None:
        """Passa a un'altra camera allo stesso istante: si ricostruiscono vista, decodifica e pannello."""
        if self.analisi is None or id_video == self.analisi.id_video:
            return
        self._ferma_riproduzione(aggiorna=False)
        scheda = self._scheda_del_passo()
        self.analisi.scegli_video(id_video)
        self.carica(self.analisi)
        pagina = self.pagine.currentWidget()
        if isinstance(pagina, QTabWidget):
            pagina.setCurrentIndex(scheda)
        if self.dialogo_camere is not None:
            self.dialogo_camere.aggiorna()

    def _vai_istante(self, id_video: str, secondi_sessione: float) -> None:
        """Alla camera e all'istante (s del tempo della sessione) di una riga delle serie unite."""
        self._mostra_camera(id_video)
        self._vai(self.analisi.indice_dai_secondi_sessione(secondi_sessione))

    def _aggiungi_video(self) -> None:
        if self.analisi is None:
            self._apri_video()
            return
        percorso, _ = QFileDialog.getOpenFileName(self, "Aggiungi video alla sessione", "", FILTRO_VIDEO)
        percorso = porta_sul_computer(self, Path(percorso)) if percorso else None
        if percorso:
            self.aggiungi_video(Path(percorso))

    def aggiungi_video(self, percorso: Path) -> None:
        """Un'altra camera nella sessione. Se le viste erano una sola si affiancano: si vedono tutte e due."""
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            id_video = self.analisi.aggiungi_video(percorso)
        except (ValueError, OSError) as errore:
            QMessageBox.warning(self, "Aggiungi video", str(errore).capitalize() + ".")
            return
        finally:
            QApplication.restoreOverrideCursor()
        if QSettings().value("vista/disposizione", "una") == "una":
            QSettings().setValue("vista/disposizione", "affiancate")
        self._metti_la_camera_della_scena(id_video)
        self._mostra_camera(id_video)
        self._camere()

    def _camere(self) -> None:
        if self.dialogo_camere is None:
            self.dialogo_camere = DialogoCamere(self)
        self.dialogo_camere.aggiorna()
        self.dialogo_camere.show()
        self.dialogo_camere.raise_()

    def _altre_camere_cambiato(self, attivo: bool) -> None:
        QSettings().setValue("vista/altre_camere", attivo)
        self.vista.mostra_altre_camere = attivo
        self.vista.update()

    # ----------------------------------------------------------------------- riproduzione

    def _riproduci(self) -> None:
        if self.analisi is None or self.riproduzione is None:
            return
        self._ferma_anteprima()  # lo spazio riproduce il video, non il montaggio
        if self.riproduzione.attiva:
            self._ferma_riproduzione()
            return
        self.riproduzione.avvia(self.analisi.indice, self.orologio())
        for decodificatore in self._decodificatori():
            decodificatore.solo_proxy(True)
        self.timer_riproduzione.start()
        self.pulsante_play.setText("⏸")
        self._aggiorna_posizione()

    def _passo_riproduzione(self) -> None:
        if self.riproduzione is None or not self.riproduzione.attiva:
            self.timer_riproduzione.stop()
            return
        indice, finita = self.riproduzione.frame(self.orologio())
        if indice != self.analisi.indice:
            self._vai(indice, leggero=True)
        if finita:
            self._ferma_riproduzione()

    def _ferma_riproduzione(self, aggiorna: bool = True) -> None:
        if self.riproduzione is None or (
            not self.riproduzione.attiva and not self.timer_riproduzione.isActive()
        ):
            return
        self.riproduzione.ferma()
        self.timer_riproduzione.stop()
        for decodificatore in self._decodificatori():
            decodificatore.solo_proxy(False)
        self.pulsante_play.setText("▶")
        if aggiorna:
            self._aggiorna()

    def _velocita_cambiata(self, _indice: int) -> None:
        velocita = float(self.scelta_velocita.currentData())
        QSettings().setValue("riproduzione/velocita", velocita)
        self.riproduzione.cambia_velocita(velocita, self.analisi.indice, self.orologio())
        self._aggiorna_posizione()

    def _ciclo_cambiato(self, attivo: bool) -> None:
        self.riproduzione.ciclo = attivo
        self._aggiorna_tratto()

    def _segna_tratto(self, inizio: bool) -> None:
        r = self.riproduzione
        if inizio:
            r.segna_tratto(self.analisi.indice, r.fine)
        else:
            r.segna_tratto(r.inizio, self.analisi.indice)
        self.ciclo.setChecked(True)
        self._aggiorna_tratto()

    def _tratto_intero(self) -> None:
        self.riproduzione.segna_tratto(None, None)
        self._aggiorna_tratto()

    def _aggiorna_tratto(self) -> None:
        r = self.riproduzione
        intero = r.inizio == 0 and r.fine is None
        testo = "tutto" if intero else f"{r.inizio + 1}-{r.ultimo + 1}"
        self.testo_tratto.setText(f"<small>{testo}</small>")
        self.testo_tratto.setEnabled(r.ciclo)

    def _aggiorna_posizione(self) -> None:
        analisi = self.analisi
        tempo = f"{analisi.tempo_ms():9.3f} ms dal primo frame"
        testo = f"frame {analisi.indice + 1} / {analisi.n_frame}   ·   {tempo}"
        if len(analisi.video_della_sessione) > 1:
            sessione = float(analisi.secondi_sessione(analisi.tempo_master_ns())) * 1000
            avviso = "" if analisi.camera_sincronizzata(analisi.id_video) else " (provvisorio)"
            testo += f"   ·   sessione {sessione:.1f} ms{avviso}"
        if self.riproduzione is not None and self.riproduzione.attiva:
            velocita = ETICHETTE_VELOCITA[self.riproduzione.velocita]
            testo += f"   ·   ▶ {velocita} ({self.riproduzione.frame_al_secondo():.0f} frame/s)"
        self.posizione.setText(testo)
        self._aggiorna_scena()

    def _sposta(self, passo: int) -> None:
        if self.analisi is not None:
            self._vai(self.analisi.indice + passo, rimanda=True)

    def _tap(self, x: float, y: float, nascosto: bool = False) -> None:
        self._ferma_riproduzione(aggiorna=False)
        self.pannello_montaggio.scelto_ora = False  # ora si lavora sul video: Canc è dei punti
        marker = None
        if not nascosto and self.aggancia_marker.isChecked() and self._marker:
            marker = vicino(self._marker, (x, y), self.vista.raggio_in_immagine(AGGANCIO_A_SCHERMO_PX))
        self.analisi.tocca(x, y, nascosto=nascosto, marker=marker)
        self._dopo_un_tap_del_piede()
        self._aggiorna()

    # ----------------------------------------------------------------------- marker

    def _marker_pronti(self, indice: int, rilevamenti: list[Rilevamento]) -> None:
        if indice != self.analisi.indice:
            return  # arrivati tardi, per un frame già lasciato
        self._marker = rilevamenti
        self.vista.marker = rilevamenti
        self._aggiorna_testo_marker()
        self.vista.update()

    def _aggiorna_testo_marker(self) -> None:
        definizioni = self.analisi.definizioni_marker
        if not definizioni:
            testo = "nessun marker definito"
        elif self._marker is None:
            testo = "cerco i marker nel frame…"
        else:
            conteggi = {d.nome: 0 for d in definizioni}
            for rilevamento in self._marker:
                conteggi[rilevamento.definizione] = conteggi.get(rilevamento.definizione, 0) + 1
            testo = "nel frame: " + ", ".join(f"«{n}» {c}" for n, c in conteggi.items())
        self.testo_marker.setText(f"<small>{testo}</small>")

    def _prova_marker(self, definizioni: list[DefinizioneMarker]) -> list[Rilevamento] | None:
        """I marker nel frame corrente con definizioni non ancora salvate, per la finestra dei marker."""
        if not self.vista.tap_possibile:
            return None
        return rileva(rgb_originale(self.vista.immagine, self.vista.quarti), definizioni)

    def _definisci_marker(self) -> None:
        if DialogoMarker(self.analisi, self._prova_marker, self).exec():
            self._marker_cambiati()

    def _marker_cambiati(self) -> None:
        self._marker = None
        self.vista.marker = []
        self.decodificatore.imposta_marker(self.analisi.definizioni_marker)
        self._aggiorna()

    def _mostra_marker_cambiato(self, attivo: bool) -> None:
        QSettings().setValue("vista/marker", attivo)
        self.vista.mostra_marker = attivo
        self.vista.update()

    def _riconosci_aruco(self) -> None:
        if self.riconoscimento is not None or self.inseguimento is not None:
            return
        if not self.analisi.ci_sono_aruco_associati:
            self.testo_inseguimento.setText(
                "<small>Associa almeno un codice ArUco a un punto (Marker…), poi riprova.</small>"
            )
            return
        lavoro = partial(
            lambda lettore, annulla, avanzamento, definizioni, indici: riconosci_aruco(
                lettore, definizioni, indici, annulla=annulla, avanzamento=avanzamento
            ),
            definizioni=self.analisi.definizioni_marker,
            indici=list(range(self.analisi.n_frame)),
        )
        self.riconoscimento = LavoroSulVideo(self.analisi.sorgente.percorso, self.analisi.video, lavoro, self)
        n_frame = self.analisi.n_frame
        self.riconoscimento.avanzamento.connect(
            lambda i: self.testo_inseguimento.setText(
                f"<small>riconosco gli ArUco… frame {i + 1} / {n_frame}</small>"
            )
        )
        self.riconoscimento.finito.connect(self._riconoscimento_finito)
        self.riconoscimento.avvia()
        self.testo_inseguimento.setText("<small>riconosco gli ArUco…</small>")

    def _riconoscimento_finito(self, esito) -> None:
        self.riconoscimento = None
        if isinstance(esito, str):
            self.testo_inseguimento.setText(f"<small>riconoscimento non riuscito: {esito}</small>")
            return
        registrati = self.analisi.applica_riconoscimento(esito.punti, esito.metodi)
        righe = [f"«{punto}»: {n} frame" for punto, n in registrati.items()] or [
            "nessun codice associato trovato"
        ]
        if esito.codici_liberi:
            righe.append("codici senza punto: " + ", ".join(map(str, sorted(esito.codici_liberi))))
        if esito.doppi:
            righe.append(f"{esito.doppi} volte un codice compariva due volte: scartato")
        if esito.motivo_fine == "fermato":
            righe.append("fermato prima della fine")
        self.testo_inseguimento.setText("<small>ArUco: " + "; ".join(righe) + "</small>")
        self._aggiorna()

    # ----------------------------------------------------------------------- punti del corpo

    def _rete_cambiata(self, rete: str) -> None:
        """Il coach ha scelto un'altra rete nella riga «Rete»: vale dal prossimo «Riconosci»."""
        self.statusBar().showMessage(
            f"Da adesso «Riconosci» usa {nome_da_mostrare(rete)}: i punti che ci sono restano della rete di "
            "prima finché non riconosci di nuovo",
            8000,
        )
        if self.dialogo_pagella is not None and self.dialogo_pagella.isVisible():
            self.dialogo_pagella.aggiorna()

    def _riconosci_corpo(self, scelta: SceltaCorpo) -> None:
        """Dal pulsante «Riconosci»: la rete sulle camere scelte, in sottofondo."""
        if self.lavoro_corpo is not None or self.scarico_modelli is not None or not scelta.camere:
            return
        if self.dialogo_pagella is not None and self.dialogo_pagella.scarico is not None:
            self.statusBar().showMessage(
                "La pagella sta scaricando le reti: «Riconosci» quando ha finito", 8000
            )
            return
        if self.crea_stimatore_corpo is None:
            mancanti = modelli_mancanti(self.cartella_modelli, (modello_in_uso(), MODELLO_PERSONE))
            if mancanti:
                self._scarica_modelli(mancanti, scelta)
                return
        cartella, rete = self.cartella_modelli, rete_in_uso()  # la stessa per tutte le camere
        crea = self.crea_stimatore_corpo or (lambda: stimatore_della_rete(rete, cartella))
        self.lavoro_corpo = LavoroCorpo(self.analisi, scelta, crea, self)
        self.lavoro_corpo.stato.connect(self._stato_del_corpo)
        self.lavoro_corpo.camera_finita.connect(self._corpo_camera_finita)
        self.lavoro_corpo.da_scegliere.connect(self._atleta_da_scegliere)
        self.lavoro_corpo.finito.connect(self._corpo_finito)
        self.scheda_corpo.imposta_in_corso(True)
        self.lavoro_corpo.avvia()

    def _scarica_modelli(self, mancanti: list, scelta: SceltaCorpo) -> None:
        """La prima volta: chiede se scaricare i modelli della rete, li scarica e poi riconosce."""
        if not self._chiedi_di_scaricare(mancanti):
            return
        self._scelta_in_attesa = scelta
        self.scarico_modelli = ScaricaModelli(mancanti, self.cartella_modelli, self)
        self.scarico_modelli.avanzamento.connect(self._modelli_in_arrivo)
        self.scarico_modelli.finito.connect(self._modelli_arrivati)
        self.scheda_corpo.imposta_in_corso(True, "scarico i modelli…")
        self.scarico_modelli.avvia()

    def _chiedi_di_scaricare(self, mancanti: list) -> bool:
        """Dice che cosa si scarica, da dove, quanto pesa e dove finisce; scarica solo con un sì."""
        domanda = QMessageBox(self)
        domanda.setWindowTitle("Riconosci i punti del corpo")
        domanda.setTextFormat(Qt.TextFormat.RichText)
        domanda.setText(descrivi_modelli(mancanti, self.cartella_modelli))
        scarica = domanda.addButton("Scarica", QMessageBox.ButtonRole.AcceptRole)
        domanda.addButton("Non adesso", QMessageBox.ButtonRole.RejectRole)
        domanda.exec()
        return domanda.clickedButton() is scarica

    def _modelli_in_arrivo(self, arrivati: int, in_tutto: int) -> None:
        self.scheda_corpo.imposta_in_corso(
            True, f"scarico i modelli… {arrivati / 1e6:.0f} di {in_tutto / 1e6:.0f} MB"
        )

    def _modelli_arrivati(self, errore: str) -> None:
        self.scarico_modelli = None
        self.scheda_corpo.imposta_in_corso(False)
        if errore == "fermato":
            self.statusBar().showMessage("Scaricamento fermato: i modelli non sono stati installati", 8000)
        elif errore:
            QMessageBox.warning(self, "Riconosci i punti del corpo", errore)
        else:
            self._riconosci_corpo(self._scelta_in_attesa)

    def _ferma_corpo(self) -> None:
        if self.scarico_modelli is not None:
            self.scarico_modelli.ferma()
        if self.lavoro_corpo is not None:
            # Prima la scritta: se la rete aspettava la scelta dell'atleta, fermarla la chiude subito.
            self.scheda_corpo.imposta_in_corso(True, "mi fermo…")
            self.lavoro_corpo.ferma()

    # ----------------------------------------------------------------------- chi è l'atleta

    def _atleta_da_scegliere(self, id_video: str, indice: int, persone) -> None:
        """La rete si è fermata: in quel frame le persone sono più di una e nessuno ha detto chi è
        l'atleta. Si va lì, le si contorna e lo si chiede."""
        if self.analisi is None or id_video not in self.analisi.video_della_sessione:
            return
        self._ferma_riproduzione(aggiorna=False)
        self._ferma_anteprima()
        self.scelta_atleta = (id_video, indice, persone)
        self._vai_alla_scelta_atleta()
        self._mostra_scelta_atleta()
        self.statusBar().showMessage(
            "Nel video c'è più di una persona: clicca sull'atleta, o trascina un riquadro attorno a lui"
        )

    def _indica_atleta(self) -> None:
        """«Indica sul video…»: in questo fotogramma il coach trascina un riquadro attorno all'atleta."""
        if self.analisi is None or self.lavoro_corpo is not None:
            return
        self._ferma_riproduzione(aggiorna=False)
        self.scelta_atleta = (self.analisi.id_video, self.analisi.indice, None)
        self._mostra_scelta_atleta()
        self.vista.setFocus()

    def _mostra_scelta_atleta(self) -> None:
        """Mette la vista in attesa della scelta, anche dopo che la finestra si è ricostruita."""
        scelta = self.scelta_atleta
        if scelta is None or self.analisi is None:
            return
        if scelta[0] == self.analisi.id_video:
            self.vista.inizia_scelta_atleta(scelta[1], scelta[2])
        if self.lavoro_corpo is not None and self.lavoro_corpo.in_attesa is not None:
            self.scheda_corpo.imposta_in_corso(True, "aspetto: dimmi chi è l'atleta, sul video")
        self._aggiorna_barra_corpo()

    def _vai_alla_scelta_atleta(self) -> None:
        if self.scelta_atleta is None:
            return
        id_video, indice, _ = self.scelta_atleta
        if id_video != self.analisi.id_video:
            self._mostra_camera(id_video)
        self._vai(indice)

    def _fine_scelta_atleta(self) -> None:
        self.scelta_atleta = None
        self.vista.fine_scelta_atleta()
        self._aggiorna_barra_corpo()

    def _atleta_scelto(self, riquadro: tuple[float, float, float, float]) -> None:
        """Il coach ha cliccato su una persona o ha trascinato un riquadro: l'atleta è lì."""
        scelta = self.scelta_atleta
        if scelta is None or scelta[0] != self.analisi.id_video:
            return
        self.analisi.indica_atleta(riquadro, scelta[1])
        in_attesa = self.lavoro_corpo is not None and self.lavoro_corpo.in_attesa is not None
        self._fine_scelta_atleta()
        if in_attesa:
            self.statusBar().showMessage("Seguo l'atleta che hai indicato", 5000)
            self.scheda_corpo.imposta_in_corso(True, "riparto…")
            self.lavoro_corpo.riprendi()
        else:
            self.statusBar().showMessage(
                f"Atleta indicato al fotogramma {scelta[1] + 1}: «Riconosci» lo segue da qui, in avanti "
                "e all'indietro",
                9000,
            )
        self._aggiorna()

    def _annulla_scelta_atleta(self) -> None:
        if self.scelta_atleta is None:
            return
        self._fine_scelta_atleta()
        if self.lavoro_corpo is not None and self.lavoro_corpo.in_attesa is not None:
            self._ferma_corpo()  # senza sapere chi è l'atleta la rete non va avanti
        else:
            self.statusBar().showMessage("Nessuna indicazione: l'atleta resta com'era", 4000)

    def _togli_atleta_indicato(self) -> None:
        self.analisi.togli_atleta_indicato()
        self.statusBar().showMessage("Indicazioni tolte: se vede più persone, il programma lo chiede", 5000)
        self._aggiorna()

    def _stato_del_corpo(self, testo: str) -> None:
        if self.lavoro_corpo is not None and not self.lavoro_corpo.fermato:
            self.scheda_corpo.imposta_in_corso(True, testo)

    def _corpo_camera_finita(self, id_video: str, riepilogo) -> None:
        """Una camera è fatta: i suoi punti sono già nella sessione, si vedono subito; lo scheletro, se è
        scelto, si adatta appena la rete ha finito (`_segui_lo_scheletro`)."""
        if isinstance(riepilogo, str):
            self._errore(f"riconoscimento del corpo non riuscito: {riepilogo}")
        self._aggiorna()

    def _corpo_finito(self) -> None:
        lavoro, self.lavoro_corpo = self.lavoro_corpo, None
        self.scheda_corpo.imposta_in_corso(False)
        if self.scelta_atleta is not None and self.scelta_atleta[2] is not None:
            self._fine_scelta_atleta()  # la domanda era della rete, che si è fermata
        if lavoro is None:
            return
        righe, persi = [], False
        for id_video, riepilogo in lavoro.riepiloghi.items():
            if isinstance(riepilogo, str) or id_video not in self.analisi.video_della_sessione:
                continue
            nome = self.analisi.nome_camera(id_video).split(" · ")[0]
            riga = f"{nome}: {migliaia(riepilogo.fotogrammi)} fotogrammi"
            if not riepilogo.fotogrammi:
                riga = f"{nome}: nessun atleta trovato in {migliaia(riepilogo.guardati)} fotogrammi"
            elif riepilogo.fotogrammi < riepilogo.guardati:
                riga += f" su {migliaia(riepilogo.guardati)} (negli altri l'atleta non c'è)"
            if riepilogo.dubbi == 1:
                riga += ", un tratto da controllare"
            elif riepilogo.dubbi:
                riga += f", {riepilogo.dubbi} tratti da controllare"
            if riepilogo.persi:
                persi = True
                riga += (
                    f", atleta perso in {migliaia(riepilogo.persi)} fotogrammi "
                    f"(dal {migliaia(riepilogo.primo_perso + 1)})"
                )
            righe.append(riga)
        if lavoro.fermato:
            righe.append("fermato prima della fine")
        if persi:
            righe.append("dove manca, «Indica sul video…» sull'atleta e rifai quel tratto")
        self.statusBar().showMessage(
            "Punti del corpo · " + "; ".join(righe or ["nessun punto trovato"]), 12000
        )
        lavoro.deleteLater()
        self._aggiorna()

    def _modo_scheletro_cambiato(self, modo: str) -> None:
        """«Sul video»: solo lo scheletro, solo la rete, tutti e due."""
        self.vista.modo_scheletro = modo
        self.vista.update()
        for anteprima in self.anteprime.values():
            anteprima.modo_scheletro = modo
            anteprima.update()

    # ----------------------------------------------------------------------- lo scheletro

    def _segui_lo_scheletro(self) -> None:
        """Dopo ogni aggiornamento: se lo scheletro di una camera è da rifare (dopo «Riconosci», una tua
        correzione, un annulla, un evento) e lo si vuole da solo, si rifà poco dopo, in un altro thread. Mai
        mentre la rete lavora: alla fine."""
        if self.analisi is None:
            return
        self.analisi.togli_gli_scheletri_senza_rete()
        if not QSettings().value(CHIAVE_SCHELETRO, True, type=bool):
            return
        if self.lavoro_corpo is not None or self.lavoro_scheletro is not None:
            return  # alla fine di quello in corso si guarda di nuovo
        if self._da_rifare() is not None and not self.timer_scheletro.isActive():
            self.timer_scheletro.start()

    def _da_rifare(self) -> str | None:
        """La camera il cui scheletro è da rifare: prima quella che si guarda."""
        analisi = self.analisi
        camere = [analisi.id_video] + [v for v in analisi.video_della_sessione if v != analisi.id_video]
        return next((v for v in camere if analisi.scheletro_da_rifare(v)), None)

    def _adatta_lo_scheletro_ora(self, id_video: str | None = None) -> None:
        if self.analisi is None or self.lavoro_scheletro is not None:
            return
        id_video = id_video or self._da_rifare()
        dati = None if id_video is None else self.analisi.dati_per_lo_scheletro(id_video)
        if dati is None:
            return
        self.lavoro_scheletro = LavoroScheletro(dati, self)
        self.lavoro_scheletro.finito.connect(self._scheletro_finito)
        self.lavoro_scheletro.avvia()
        self._aggiorna_lo_scheletro()

    def _scheletro_finito(self, dati, esito) -> None:
        lavoro, self.lavoro_scheletro = self.lavoro_scheletro, None
        if lavoro is not None:
            lavoro.deleteLater()
        if self.analisi is None:
            return
        richiesto, self._scheletro_richiesto = self._scheletro_richiesto, None
        if isinstance(esito, Exception):
            self.analisi.scheletro_non_riuscito(dati)  # con questi punti non si riprova
            self._errore(f"lo scheletro non si è potuto adattare: {esito}")
        elif self.analisi.scrivi_lo_scheletro(dati, esito) and richiesto is None:
            self._aggiorna()
            return
        if richiesto is not None and richiesto in self.analisi.video_della_sessione:
            self._adatta_lo_scheletro_ora(richiesto)
            return
        self._aggiorna_lo_scheletro()
        self._segui_lo_scheletro()  # nel frattempo è cambiato qualcosa: si rifà

    def _rifai_lo_scheletro(self) -> None:
        """«Rifai lo scheletro»: adesso, sulla camera che si guarda, anche se si pensa che sia già fatto."""
        if self.analisi is None:
            return
        if self.lavoro_scheletro is not None:
            self._scheletro_richiesto = self.analisi.id_video
            return
        self.timer_scheletro.stop()
        self._adatta_lo_scheletro_ora(self.analisi.id_video)

    def _aggiorna_lo_scheletro(self) -> None:
        """Il riquadro «Scheletro» e le corsie degli arti sotto la linea del tempo."""
        analisi = self.analisi
        self.cursore.imposta_arti(analisi.corsie_degli_arti())
        lunghezze = analisi.lunghezze_dello_scheletro()
        if self.lavoro_scheletro is not None:
            stato = "sto adattando…"
        elif analisi.corpo_riconosciuto() is None:
            stato = ""
        elif lunghezze:
            stato = (
                "da rifare"
                if analisi.scheletro_da_rifare()
                else f"adattato · {migliaia(analisi.n_frame)} fotogrammi"
            )
        else:
            stato = "non ancora adattato"
        testo = ""
        pezzi = analisi.pezzi_dello_scheletro() if lunghezze else None
        if pezzi is not None:
            misure, unita = pezzi
            testo = "dalla ripresa: " + " · ".join(
                f"{nome} {valore * 100:.1f} cm".replace(".", ",")
                if unita == "m"
                else f"{nome} {valore:.0f} px"
                for nome, valore in misure.items()
            )
        qui = ""
        if lunghezze and not analisi.scheletro_da_rifare():
            dedotti, lontani = analisi.scheletro_nel_frame_a_parole()
            righe = []
            if dedotti:
                righe.append(
                    f"{', '.join(dedotti)}: dedott{'o' if len(dedotti) == 1 else 'i'}, dal prima al dopo"
                )
            for punto, distanza in lontani:
                righe.append(f"{punto}: la rete lo mette a {distanza:.0f} px dallo scheletro")
            if righe:
                qui = "<small><b>In questo fotogramma</b><br>" + "<br>".join(righe) + "</small>"
        self.scheda_corpo.aggiorna_scheletro(stato, testo, qui, analisi.corpo_riconosciuto() is not None)

    # ----------------------------------------------------------------------- il piede a due pezzi

    def _dopo_un_tap_del_piede(self) -> None:
        """Il coach ha messo il metatarso o la punta in un fotogramma di un appoggio di quel piede. Nel giro
        degli appoggi vale subito per tutto l'appoggio (e si passa alla punta); altrimenti lo si chiede. Non
        mentre si segnano i fotogrammi di prova della pagella: lì conta il fotogramma, non l'appoggio."""
        analisi = self.analisi
        punto = analisi.punto_corrente
        base, _, lato = punto.rpartition(" ")
        self.domanda_a_terra = None
        if base not in ("metatarso", "punta") or lato not in ("dx", "sx") or self.in_prova:
            return
        appoggio = analisi.appoggio_nel_frame(lato=lato)
        dove = next((p for p in analisi.punti_nel_frame() if p.punto == punto), None)
        if appoggio is None or dove is None:
            return
        xy = (dove.x, dove.y)
        if appoggio == self._appoggio_corrente():
            analisi.metti_a_terra(punto, appoggio, xy, analisi.indice)
            if base == "metatarso" and not analisi._del_coach_nell_appoggio(appoggio.punta, appoggio).all():
                self._scegli_il_punto(appoggio.punta)
            return
        if appoggio.primo < appoggio.ultimo:
            self.domanda_a_terra = (analisi.id_video, punto, analisi.indice, appoggio, xy)

    def _domanda_valida(self) -> bool:
        """La domanda vale finché si resta lì (stessa camera, stesso fotogramma) e il punto è ancora il tap
        del coach dove l'ha messo: dopo un annulla o un Canc non c'è più niente da mettere a terra."""
        domanda, analisi = self.domanda_a_terra, self.analisi
        if domanda is None or analisi is None:
            return False
        id_video, punto, indice, appoggio, xy = domanda
        if (
            id_video != analisi.id_video
            or indice != analisi.indice
            or appoggio not in analisi.appoggi_dei_piedi()
        ):
            return False
        if indice not in set(analisi._frame_del_coach(punto, solo_a_mano=True).tolist()):
            return False
        dove = next((p for p in analisi.punti_nel_frame() if p.punto == punto), None)
        return dove is not None and abs(dove.x - xy[0]) < 1e-6 and abs(dove.y - xy[1]) < 1e-6

    def _risposta_a_terra(self, per_tutto: bool) -> None:
        valida = self._domanda_valida()
        domanda, self.domanda_a_terra = self.domanda_a_terra, None
        if valida and per_tutto:
            _, punto, indice, appoggio, xy = domanda
            quanti = self.analisi.metti_a_terra(punto, appoggio, xy, indice)
            self.statusBar().showMessage(
                f"«{punto}» fermo a terra in tutto l'appoggio: {quanti + 1} fotogrammi (Ctrl+Z annulla)", 6000
            )
        self._aggiorna()

    def _scegli_il_punto(self, punto: str) -> None:
        """Il punto che il prossimo clic mette, nell'elenco e nella sessione, senza messaggi."""
        if punto not in self.analisi.tutti_i_punti:
            return
        riga = self.analisi.tutti_i_punti.index(punto)
        if self.elenco_punti.currentRow() == riga:
            self._punto_scelto(riga)  # la riga è già quella: il segnale non arriva
        else:
            self.elenco_punti.setCurrentRow(riga)

    def _aggiorna_il_piede(self) -> None:
        """Nella scheda Punti: gli appoggi, quali sono corretti, le lunghezze del piede. Prima toglie i punti
        fermi a terra rimasti fuori dagli appoggi (gli eventi sono cambiati)."""
        analisi = self.analisi
        tolti = analisi.togli_gli_orfani_a_terra()
        if tolti:
            self.statusBar().showMessage(
                f"Tolti {tolti} punti fermi a terra rimasti fuori dagli appoggi (gli eventi sono cambiati)",
                8000,
            )
        righe = [
            (a.numero, a.lato, a.primo, a.ultimo, "fatto" if fatto else "da fare")
            for a, fatto in analisi.stato_degli_appoggi()
        ]
        parti = []
        for lato in ("dx", "sx"):
            misure = analisi.lunghezze_del_piede(lato)
            if misure is None:
                continue
            piede, dita, unita = misure
            scritte = [
                f"{v * 100:.1f} cm".replace(".", ",") if unita == "m" else f"{v:.0f} px"
                for v in (piede, dita)
            ]
            parti.append(f"{lato}: tallone-metatarso {scritte[0]}, metatarso-punta {scritte[1]}")
        testo = "; ".join(parti) if parti else "Le lunghezze dei due pezzi arrivano dagli appoggi corretti."
        atleta = analisi.atleta
        dok = None if atleta is None else atleta.valida("lunghezza del piede", analisi.data_ripresa)
        if dok is not None:
            testo += f" · piede in anagrafica (scalzo): {dok.valore * 100:.1f} cm".replace(".", ",")
        self.scheda_corpo.aggiorna_piede(righe, testo)

    def _giro_degli_appoggi(self) -> None:
        """«Un appoggio dopo l'altro»: dal primo appoggio non ancora corretto, ingrandito sul piede."""
        stati = self.analisi.stato_degli_appoggi()
        if not stati:
            self.statusBar().showMessage(
                "Servono gli appoggi: segna contatti e stacchi nella scheda Eventi, o aggiungi gli IMU "
                "dei piedi",
                8000,
            )
            return
        primo = next((a for a, fatto in stati if not fatto), stati[0][0])
        self._vai_all_appoggio_del_piede(primo.numero)

    def _vai_all_appoggio_del_piede(self, numero: int) -> None:
        """A metà dell'appoggio, con il video ingrandito sul piede e il metatarso pronto da mettere."""
        analisi = self.analisi
        appoggi = analisi.appoggi_dei_piedi()
        if not 0 <= numero < len(appoggi):
            return
        appoggio = appoggi[numero]
        if self._prima_del_giro is None:  # si entra nel giro: si ricorda com'era il video
            vista = self.vista
            self._prima_del_giro = (vista.inquadratura.centro, vista.inquadratura.zoom, vista.segui)
            vista.imposta_segui(False)  # seguirebbe il centro di massa, e il piede uscirebbe dal video
        self.in_prova = False
        self.giro_appoggi = (analisi.id_video, appoggio.lato, appoggio.primo)
        self.domanda_a_terra = None
        self._ferma_riproduzione(aggiorna=False)
        self._apri_i_punti()
        self._vai((appoggio.primo + appoggio.ultimo) // 2)
        fatto_m = analisi._del_coach_nell_appoggio(appoggio.metatarso, appoggio).all()
        self._scegli_il_punto(appoggio.punta if fatto_m else appoggio.metatarso)
        presenti = {p.punto: (p.x, p.y) for p in analisi.punti_nel_frame()}
        centro = next(
            (
                presenti[n]
                for n in (appoggio.metatarso, f"caviglia {appoggio.lato}", f"tallone {appoggio.lato}")
                if n in presenti
            ),
            None,
        )
        if centro is not None:
            self.vista.inquadra(*centro, ZOOM_SUL_PIEDE)
        self._aggiorna_barra_corpo()
        self.vista.update()

    def _appoggio_corrente(self) -> AppoggioDelPiede | None:
        """L'appoggio del giro: quello del suo lato che contiene il fotogramma da cui partiva (gli eventi
        possono averlo spostato), nella stessa camera."""
        if self.giro_appoggi is None or self.analisi is None:
            return None
        id_video, lato, primo = self.giro_appoggi
        if id_video != self.analisi.id_video:
            return None
        suoi = [a for a in self.analisi.appoggi_dei_piedi() if a.lato == lato]
        return next((a for a in suoi if a.primo <= primo <= a.ultimo), None)

    def _proposta_a_schermo(self) -> dict[str, tuple[float, float]] | None:
        """Per la vista: nel giro, dentro l'appoggio, la proposta per i punti non ancora messi dal coach."""
        appoggio = self._appoggio_corrente()
        analisi = self.analisi
        if appoggio is None or not appoggio.primo <= analisi.indice <= appoggio.ultimo:
            return None
        proposta = analisi.proposta_per_l_appoggio(appoggio) or {}
        return {
            punto: xy
            for punto, xy in proposta.items()
            if not analisi._del_coach_nell_appoggio(punto, appoggio).all()
        } or None

    def _mostra_il_giro_degli_appoggi(self) -> None:
        analisi = self.analisi
        appoggio = self._appoggio_corrente()
        quanti = len(analisi.appoggi_dei_piedi())
        if analisi.appoggio_corretto(appoggio):
            stato = "fatto"
        elif analisi.proposta_per_l_appoggio(appoggio) is not None:
            stato = "proposta"
        else:
            stato = "da fare"
        self.barra_corpo.mostra_giro_appoggi(
            appoggio.numero, quanti, appoggio.lato, appoggio.primo, appoggio.ultimo, stato,
            appoggio.numero > 0, appoggio.numero < quanti - 1,
        )  # fmt: skip
        self._invio_del_piede = "giro"

    def _appoggio_va_bene(self) -> None:
        """«Va bene»: la proposta, se c'è, diventa del coach nell'appoggio (i suoi punti messi a mano
        restano); poi il prossimo appoggio."""
        analisi = self.analisi
        appoggio = self._appoggio_corrente()
        if appoggio is None:
            return
        if not analisi.appoggio_corretto(appoggio) and not analisi.accetta_la_proposta(appoggio):
            return
        quanti = len(analisi.appoggi_dei_piedi())
        if appoggio.numero + 1 < quanti:
            self._vai_all_appoggio_del_piede(appoggio.numero + 1)
        else:
            self._scegli_il_punto(analisi.punto_corrente)
            self.statusBar().showMessage("Era l'ultimo appoggio: «Fine» per uscire dal giro", 6000)
            self._aggiorna()

    def _appoggio_accanto(self, verso: int) -> None:
        appoggio = self._appoggio_corrente()
        if appoggio is not None:
            self._vai_all_appoggio_del_piede(appoggio.numero + verso)

    def _fine_appoggi(self) -> None:
        self._chiudi_il_giro()
        self._aggiorna_barra_corpo()
        self.vista.update()

    def _chiudi_il_giro(self) -> None:
        """Fine del giro, comunque finisca: video torna inquadrato com'era, e «segui l'atleta» com'era."""
        self.giro_appoggi = None
        prima, self._prima_del_giro = self._prima_del_giro, None
        if prima is None:
            return
        centro, zoom, segui = prima
        vista = self.vista
        if vista.immagine is not None:
            vista.inquadratura.centro = centro
            vista.inquadratura.imposta_zoom(zoom, (vista.immagine.width(), vista.immagine.height()))
            vista._zoom_cambiato()
        vista.imposta_segui(segui)

    # ----------------------------------------------------------------------- la pagella della rete

    def _apri_pagella(self) -> None:
        """La finestra della pagella: resta aperta mentre si va da un fotogramma all'altro."""
        if self.analisi is None:
            return
        if self.dialogo_pagella is None:
            self.dialogo_pagella = DialogoPagella(
                self.analisi, self.cartella_modelli, self.crea_stimatore_pagella, self
            )
            self.dialogo_pagella.al_vai = self._vai_al_fotogramma_di_prova
            self.dialogo_pagella.al_prova = self._segna_le_prove
            self.dialogo_pagella.al_cambio = self._pagella_cambiata
            self.dialogo_pagella.scarico_altrove = lambda: self.scarico_modelli is not None
        self.dialogo_pagella.aggiorna(forza=True)
        self.dialogo_pagella.show()
        self.dialogo_pagella.raise_()
        self.dialogo_pagella.activateWindow()

    def _pagella_cambiata(self) -> None:
        """Dalla pagella: i fotogrammi di prova, le croci sul video o la rete in uso. Si aggiorna tutto
        quello che li mostra: la scheda Punti, la barra sopra il video, il video."""
        self._aggiorna()
        self.vista.update()

    def _apri_i_punti(self) -> None:
        """Il passo Segna, la scheda Punti, lo strumento dei punti: dove si segnano i fotogrammi di prova."""
        if self._passo_corrente() != "segna":
            self._scegli_passo("segna")
        pagina = self.pagine.currentWidget()
        if isinstance(pagina, QTabWidget) and pagina.count() > 1:
            pagina.setCurrentIndex(1)
        if self.vista.strumento != "punti":
            self._scegli_strumento("punti")

    def _segna_le_prove(self) -> None:
        """«Fotogrammi di prova»: la prima volta li sceglie; poi porta al primo non ancora segnato (o al
        primo), con sopra il video la loro barra."""
        analisi = self.analisi
        if analisi is None:
            return
        if not analisi.fotogrammi_di_prova():
            analisi.aggiungi_fotogrammi_di_prova()
        prova = analisi.fotogrammi_di_prova()
        if not prova:
            return
        segnati = analisi.punti_tuoi_di_prova()
        self._chiudi_il_giro()
        self.in_prova = True
        self._ferma_riproduzione(aggiorna=False)
        self._apri_i_punti()
        self._vai(next((i for i in prova if i not in segnati), prova[0]))
        self._aggiorna_barra_corpo()
        self.vista.update()
        self.statusBar().showMessage(
            "Fotogrammi di prova: segna a mano i punti che vuoi controllare; poi «Pagella…» li confronta con "
            "la rete",
            9000,
        )

    def _vai_alla_prova(self, verso: int) -> None:
        prova = self.analisi.fotogrammi_di_prova()
        if verso > 0:
            dove = next((i for i in prova if i > self.analisi.indice), None)
        else:
            dove = next((i for i in reversed(prova) if i < self.analisi.indice), None)
        if dove is not None:
            self._vai(dove)

    def _vai_al_fotogramma_di_prova(self, indice: int) -> None:
        """Dalla pagella, un fotogramma in cui la rete sbaglia: ci si va, con le croci accese. Si guarda, non
        si segna più alla cieca: la barra dei fotogrammi di prova se ne va."""
        self.in_prova = False
        self._ferma_riproduzione(aggiorna=False)
        self._apri_i_punti()
        self._vai(indice)
        self.vista.update()

    def _mostra_rete_in_prova(self, visibile: bool) -> None:
        QSettings().setValue(CHIAVE_MOSTRA_RETE, bool(visibile))
        self._aggiorna_barra_corpo()
        self.vista.update()

    def _fine_prova(self) -> None:
        self.in_prova = False
        self._aggiorna_barra_corpo()
        self.vista.update()

    def _rete_nascosta(self) -> bool:
        """Nei fotogrammi di prova, mentre il coach li segna (passo Segna, strumento dei punti), i punti
        della rete non si vedono."""
        analisi = self.analisi
        return (
            self.in_prova
            and not rete_visibile_in_prova()
            and analisi is not None
            and self._passo_corrente() == "segna"
            and self.vista.strumento == "punti"
            and analisi.indice in analisi.fotogrammi_di_prova()
        )

    def _rete_accanto(self):
        """Per la vista: nel fotogramma di prova, la rete della colonna scelta accanto ai punti del coach.
        Solo con la pagella aperta, e mai mentre si segna alla cieca."""
        analisi, dialogo = self.analisi, self.dialogo_pagella
        if (
            analisi is None
            or dialogo is None
            or not dialogo.isVisible()
            or not croci_accese()
            or self._rete_nascosta()
            or analisi.indice not in analisi.fotogrammi_di_prova()
        ):
            return None
        rete = dialogo.rete_scelta
        reti = analisi.reti_di_prova()
        if rete not in reti and rete != DELLO_SCHELETRO:
            rete = rete_in_uso() if rete_in_uso() in reti else next(iter(reti), None)
        accanto = [] if rete is None else analisi.rete_accanto(rete)
        return (accanto, analisi.pagella().unita) if accanto else None

    def _aggiorna_barra_corpo(self) -> None:
        """Sopra il video: il tratto da controllare di questo frame con le sue risposte; altrimenti,
        dove ci sono punti della rete, la legenda. Solo mentre si segnano i punti."""
        self._invio_del_piede = None  # prima di tutto: Invio non deve restare al piede di prima
        analisi, barra = self.analisi, self.barra_corpo
        if barra is None:
            return
        scelta = self.scelta_atleta
        if scelta is not None:  # la domanda su chi è l'atleta viene prima di tutto, in ogni passo
            stessa = scelta[0] == analisi.id_video
            dove = f"al fotogramma {scelta[1] + 1}"
            if not stessa:
                dove = f"su {analisi.nome_camera(scelta[0]).split(' · ')[0]}, {dove}"
            persone = 0 if scelta[2] is None else len(scelta[2])
            barra.mostra_scelta(persone, stessa and analisi.indice == scelta[1], dove)
            for scorciatoia in self.scorciatoie_dubbio:
                scorciatoia.setEnabled(False)
            self._aggiorna_invio()
            return
        segna = self._passo_corrente() == "segna" and self.vista.strumento == "punti"
        fermo = not self.timer_riproduzione.isActive() and self._anteprima is None
        if not self._domanda_valida():
            self.domanda_a_terra = None  # altrove, un'altra camera, un annulla: la risposta è «solo qui»
        if self.giro_appoggi is not None and self._appoggio_corrente() is None:
            self._chiudi_il_giro()  # l'appoggio non c'è più (eventi tolti, un'altra camera)
        domanda = self.domanda_a_terra
        if segna and fermo and (domanda is not None or self.giro_appoggi is not None):
            for scorciatoia in self.scorciatoie_dubbio:
                scorciatoia.setEnabled(False)
            if domanda is not None:
                _, punto, _, appoggio, _ = domanda
                barra.mostra_domanda_a_terra(punto, appoggio.primo, appoggio.ultimo)
                self._invio_del_piede = "domanda"
            else:
                self._mostra_il_giro_degli_appoggi()
            self._aggiorna_invio()
            return
        if self.in_prova and segna:  # i fotogrammi di prova vengono prima dei tratti da controllare
            for scorciatoia in self.scorciatoie_dubbio:
                scorciatoia.setEnabled(False)
            self._aggiorna_invio()
            prova = analisi.fotogrammi_di_prova()
            numero = prova.index(analisi.indice) + 1 if analisi.indice in prova else None
            barra.mostra_prova(
                numero,
                len(prova),
                len(analisi.punti_tuoi_di_prova()),
                any(i < analisi.indice for i in prova),
                any(i > analisi.indice for i in prova),
                rete_visibile_in_prova(),
            )
            return
        qui = analisi.dubbio_nel_frame() if segna and fermo else None
        for scorciatoia in self.scorciatoie_dubbio:
            scorciatoia.setEnabled(qui is not None)
        self._aggiorna_invio()
        if qui is not None:
            aperti = sum(d.aperto for d in analisi.dubbi())
            barra.mostra_dubbio(qui, aperti, analisi.dubbio_accanto(1) is not None)
        elif segna and fermo and any(p.origine == ORIGINE_RETE for p in analisi.punti_nel_frame()):
            barra.mostra_legenda()
        else:
            barra.hide()

    def _lista_da_segnare(self) -> bool:
        """Si vede la lista degli eventi del tipo (passo Segna, scheda Eventi) e manca ancora qualcosa."""
        lista = getattr(self, "lista_del_tipo", None)
        if lista is None or self.analisi is None or lista.prossimo is None:
            return False
        return self._passo_corrente() == "segna" and self._scheda_del_passo() == 0

    def _aggiorna_invio(self) -> None:
        """Invio risponde a un tratto da controllare; se non ce n'è uno segna il prossimo evento della
        lista del tipo. Fuori da questi due casi il tasto è libero."""
        dubbio = self.scorciatoie_dubbio[0].isEnabled()
        for scorciatoia in self.scorciatoie_dubbio[1:3]:
            scorciatoia.setEnabled(dubbio or self._lista_da_segnare() or self._invio_del_piede is not None)

    def _invio(self) -> None:
        if self._invio_del_piede == "domanda":
            self._risposta_a_terra(True)
        elif self.scorciatoie_dubbio[0].isEnabled():
            self._dubbio_va_bene()
        elif self._invio_del_piede == "giro" and not self.vista._tracciato and not self._lista_da_segnare():
            if self.barra_corpo.appoggio_va_bene.isEnabled():
                self._appoggio_va_bene()
        elif self.vista._tracciato:
            self.vista.finisci_tracciato()  # un disegno a metà viene prima: Invio lo finisce, come sempre
        elif self._lista_da_segnare():
            self._segna_evento_del_tipo(self.lista_del_tipo.prossimo)

    def _segna_evento_del_tipo(self, evento: EventoDelTipo) -> None:
        """Dalla lista del tipo: l'evento, nel fotogramma in cui si è."""
        self.analisi.aggiungi_evento(evento.etichette[0])
        self._aggiorna()
        self.statusBar().showMessage(f"Segnato: {evento.nome} al frame {self.analisi.indice + 1}", 4000)

    def _vai_al_dubbio(self, verso: int) -> None:
        dubbio = self.analisi.dubbio_accanto(verso)
        if dubbio is None:
            self.statusBar().showMessage("nessun altro tratto da controllare in questa direzione", 4000)
            return
        self._vai(dubbio.dubbio.primo)

    def _dubbio_va_bene(self) -> None:
        """«Va bene così»: il tratto è controllato, e si passa al prossimo."""
        qui = self.analisi.dubbio_nel_frame() if self.analisi is not None else None
        if qui is None:
            return
        self.analisi.dubbio_va_bene(qui.numero)
        prossimo = self.analisi.dubbio_accanto(1)
        if prossimo is not None:
            self._vai(prossimo.dubbio.primo)
            return
        self._aggiorna()
        if not any(d.aperto for d in self.analisi.dubbi()):
            self.statusBar().showMessage("Hai guardato tutti i tratti che non tornavano", 6000)

    def _scambia_dubbio(self) -> None:
        """«Scambia dx e sx»: nel tratto i punti della rete cambiano lato. Si resta qui, a vedere."""
        qui = self.analisi.dubbio_nel_frame() if self.analisi is not None else None
        if qui is None or not qui.coppie:
            return
        passati = self.analisi.scambia_lati(qui.numero)
        self._aggiorna()
        self.statusBar().showMessage(
            f"Destra e sinistra scambiate dal {qui.dubbio.primo + 1} al {qui.dubbio.ultimo + 1} "
            f"({passati} punti) · Ctrl+Z per tornare indietro",
            8000,
        )

    def _dubbio_nascosto(self) -> None:
        """«È nascosto»: nel tratto i punti della rete restano, ma come stimati."""
        qui = self.analisi.dubbio_nel_frame() if self.analisi is not None else None
        if qui is None:
            return
        cambiati = self.analisi.dubbio_nascosto(qui.numero)
        self._aggiorna()
        self.statusBar().showMessage(
            f"Dal {qui.dubbio.primo + 1} al {qui.dubbio.ultimo + 1}: {cambiati} punti segnati come stimati "
            "· Ctrl+Z per tornare indietro",
            8000,
        )

    def _visualizzazione_cambiata(self, *_: object) -> None:
        mostra = self.mostra_centro.isChecked()
        self.vista.mostra_centro_di_massa = mostra
        self.vista.mostra_verticale_centro_di_massa = self.mostra_verticale.isChecked()
        impostazioni = QSettings()
        impostazioni.setValue("vista/centro_di_massa", mostra)
        impostazioni.setValue("vista/verticale_centro_di_massa", self.mostra_verticale.isChecked())
        self.azione_verticale.setChecked(self.mostra_verticale.isChecked())
        self.vista.update()

    def _modello_scelto(self, indice: int) -> None:
        self.analisi.scegli_modello(self.scelta_modello.itemData(indice))
        self._aggiorna()

    def _cancella_punto(self) -> None:
        """Canc: il pezzo del montaggio, se è l'ultima cosa scelta; poi il disegno scelto, se c'è;
        altrimenti il punto scelto in questo frame."""
        pannello = self.pannello_montaggio if self.analisi is not None else None
        if pannello is not None and pannello.isVisible() and pannello.scelto_ora:
            self._comando_montaggio("togli")
        elif self.vista is not None and self.vista.selezionato is not None:
            self._togli_disegno(self.vista.selezionato)
        elif self.analisi is not None and self.analisi.cancella():
            self._aggiorna()

    def _scegli_punto(self, punto: str) -> None:
        """Clic su un punto del frame: diventa il punto corrente, come sceglierlo nell'elenco."""
        self.pannello_montaggio.scelto_ora = False  # Canc toglie il punto, non un pezzo del montaggio
        if punto in self.analisi.tutti_i_punti:
            self.elenco_punti.setCurrentRow(self.analisi.tutti_i_punti.index(punto))
            self.statusBar().showMessage(
                f"«{punto}»: trascinalo per spostarlo, Canc per toglierlo da questo frame", 5000
            )

    def _sposta_punto(self, punto: str, x: float, y: float) -> None:
        """Punto trascinato: è un nuovo tap del coach in questo frame."""
        self._scegli_punto(punto)
        self._tap(x, y)

    # ----------------------------------------------------------------------- momenti chiave

    def _momento_chiave(self) -> None:
        """Un evento con l'etichetta che si vuole, nel frame corrente: un segno sulla linea del tempo."""
        if self.analisi is None:
            return
        usate = [e for _, e in self.analisi.eventi() if e not in ETICHETTE_EVENTI]
        proposte = list(dict.fromkeys(["momento chiave", *reversed(usate)]))
        domanda = f"Etichetta del frame {self.analisi.indice + 1} (per esempio: sparo, 10 m):"
        etichetta, ok = QInputDialog.getItem(self, "Momento chiave", domanda, proposte, 0, True)
        if ok and etichetta.strip():
            self._evento(etichetta.strip())

    def _vai_al_segno(self, verso: int) -> None:
        """Al frame con eventi più vicino, avanti o indietro (Ctrl+→, Ctrl+←)."""
        if self.analisi is None:
            return
        segni = self.cursore.segni()
        adesso = self.analisi.indice
        candidati = sorted(i for i in segni if (i > adesso if verso > 0 else i < adesso))
        if not candidati:
            self.statusBar().showMessage("nessun altro evento in questa direzione", 3000)
            return
        arrivo = candidati[0] if verso > 0 else candidati[-1]
        self._vai(arrivo)
        self.statusBar().showMessage(f"frame {arrivo + 1}: " + ", ".join(segni[arrivo]), 4000)

    # ----------------------------------------------------------------------- immagine

    def _salva_immagine(self, con_disegni: bool = True) -> None:
        """Il frame a piena risoluzione, con punti, misure e cronometri come a schermo, oppure senza."""
        if self.analisi is None:
            return
        immagine = self.vista.immagine_da_salvare(con_disegni)
        if immagine is None:
            QMessageBox.information(
                self, "Salva immagine",
                "Aspetta che il frame originale sia caricato (indicatore ORIGINALE), poi riprova.",
            )  # fmt: skip
            return
        cartella = Path(QSettings().value("cartelle/immagini", str(Path.home()), type=str))
        nome = f"{Path(self.analisi.sorgente.percorso).stem}_frame{self.analisi.indice + 1:05d}"
        nome += ".png" if con_disegni else "_senza_disegni.png"
        percorso, _ = QFileDialog.getSaveFileName(
            self, "Salva immagine", str(cartella / nome), "PNG (*.png);;JPEG (*.jpg *.jpeg)"
        )
        if not percorso:
            return
        percorso = Path(percorso)
        if percorso.suffix.lower() not in (".png", ".jpg", ".jpeg"):
            percorso = percorso.with_suffix(".png")
        qualita = 95 if percorso.suffix.lower() in (".jpg", ".jpeg") else -1
        if not immagine.save(str(percorso), quality=qualita):
            QMessageBox.warning(self, "Salva immagine", f"Non riesco a scrivere {percorso}.")
            return
        QSettings().setValue("cartelle/immagini", str(percorso.parent))
        self.statusBar().showMessage(
            f"Immagine salvata ({immagine.width()}×{immagine.height()}): {percorso}", 6000
        )

    def _punto_scelto(self, riga: int) -> None:
        if self.analisi is not None and 0 <= riga < len(self.analisi.tutti_i_punti):
            punto = self.analisi.tutti_i_punti[riga]
            self.analisi.punto_corrente = punto
            guida = self.analisi.vocabolario_di(punto).guida.get(punto, "—")
            self.guida.setText(f"Dove si tocca: <i>{guida}</i>")
            self.vista.update()

    def _riempi_elenco_punti(self) -> None:
        self.elenco_punti.blockSignals(True)
        self.elenco_punti.clear()
        for punto in self.analisi.tutti_i_punti:
            voce = QListWidgetItem(punto)
            voce.setToolTip(self.analisi.vocabolario_di(punto).guida.get(punto, ""))
            self.elenco_punti.addItem(voce)
        self.elenco_punti.blockSignals(False)

    def _riempi_elenco_misure(self) -> None:
        """Tutte le misure del video per zona del corpo, con il valore nel frame (— se non esiste in questo
        frame) e l'occhio che le mette sul video."""
        selezionata = self._misura_selezionata()
        valori = {m.chiave: m for m in self.analisi.misure_nel_frame()}
        righe = []
        for chiave in self.analisi.nomi_misure():
            ricetta = self.analisi.sessione.misure[self.analisi.nome_misura(chiave)]
            libera = chiave.startswith("misura: ")
            m = valori.get(chiave)
            regola = self.analisi.visibilita(f"misura:{chiave}")
            righe.append(
                RigaMisura(
                    chiave, ("✎ " if libera else "") + chiave.removeprefix("misura: "),
                    "—" if m is None else formatta_valore(m), regola.durata is not Durata.MAI, libera,
                    f"{convenzione(ricetta)}" + ("" if m is None else f"\n{m.provenienza}")
                    + f"\nvisibilità: {regola.descrizione()}",
                )
            )  # fmt: skip
        self.elenco_misure.mostra(righe, selezionata)
        self.vista.misura_scelta = self._misura_selezionata()
        indice = self.posto_del_riquadro.findData(self.analisi.posto_del_riquadro)
        self.posto_del_riquadro.setCurrentIndex(max(indice, 0))
        self.quelli_del_tipo.setEnabled(bool(self.analisi.angoli_del_tipo()))
        in_attesa = self.analisi.misure_senza_orientamento()
        self.testo_in_attesa.setText(
            f"<i>{in_attesa} misure attendono il verso di corsa</i>" if in_attesa else ""
        )

    def _misura_selezionata(self) -> str | None:
        return self.elenco_misure.chiave_scelta() if hasattr(self, "elenco_misure") else None

    def _occhio_della_misura(self, chiave: str, acceso: bool) -> None:
        """L'occhio di una riga dell'elenco: la misura sul video, o via."""
        self.analisi.metti_sul_video(chiave, acceso)
        self._aggiorna()

    def _cose_sul_video(self) -> list[tuple[str, str, QColor]]:
        """Tutto quello che è acceso sul video e può avere una regola: chiave, nome a schermo, colore. Le
        misure, il centro di massa e la sua verticale, le frecce, la forza del piede, i disegni."""
        analisi = self.analisi
        cose = [
            (
                chiave,
                chiave.removeprefix(PREFISSO_LIBERA),
                angoli.colore(chiave, chiave.startswith(PREFISSO_LIBERA)),
            )
            for chiave in analisi.nomi_misure()
            if analisi.misura_sul_video(chiave)
        ]
        if analisi.c_e_il_centro_di_massa():
            if self.mostra_centro.isChecked():
                cose.append((COSA_CENTRO, "centro di massa", COLORE_CENTRO_DI_MASSA))
            if self.mostra_verticale.isChecked():
                cose.append((COSA_VERTICALE, "verticale del centro di massa", COLORE_VERTICALE))
        for chi, tipi in analisi.frecce_accese().items():
            cose += [
                (cosa_freccia(chi, tipo), f"{FRECCE[tipo]} · {analisi.nome_di(chi)}", COLORI_FRECCE[tipo])
                for tipo in tipi
                if tipo not in ANGOLI_DEL_SENSORE
            ]
        if self.vista.mostra_forza and analisi.ci_sono_forze():
            cose.append((COSA_FORZA, "forza dell'appoggio, sul piede", COLORE_FORZA))
        cose += [
            (cosa_disegno(d.id), self.nome_del_disegno(d), QColor(d.stile.colore)) for d in analisi.disegni()
        ]
        return cose

    def _aggiorna_corsie(self) -> None:
        """Nella linea del tempo: la corsia delle immagini chiave, se ci sono eventi, e una corsia per ogni
        cosa sul video con quando si vede."""
        analisi = self.analisi
        corsie = []
        for chiave, nome, colore in self._cose_sul_video():
            quando = analisi.quando(chiave)
            id_disegno = disegno_della_cosa(chiave)
            corsie.append(
                CorsiaMisura(
                    chiave,
                    colore.name(),
                    quando.modo,
                    tuple(analisi.intervalli_della_cosa(chiave) or ()),
                    nome=nome,
                    regola=analisi.testo_del_quando(chiave),
                    quando=quando,
                    solo_aperta=id_disegno is not None and not analisi.ha_una_regola(chiave),
                )
            )
        self.cursore.imposta_corsie(corsie, bool(analisi.eventi()))

    def _regola_cambiata(self, chiave: str, quando: Quando) -> None:
        """Dal riquadro o dalla corsia di una cosa sul video: quando si vede."""
        self.analisi.imposta_quando(chiave, quando)
        self._aggiorna()

    def _stessa_regola(self, chiave: str) -> None:
        quante = self.analisi.lo_stesso_per_le_misure(chiave)
        self._aggiorna()
        self.statusBar().showMessage(
            f"{quante} {'misura cambiata' if quante == 1 else 'misure cambiate'}: «"
            f"{self.analisi.testo_del_quando(chiave)}» · Ctrl+Z per tornare indietro"
            if quante
            else "Le misure accese hanno già questa regola",
            6000,
        )

    def _togli_dal_video(self, chiave: str) -> None:
        """Dal riquadro di una cosa: via dal video. La sua regola resta, per quando si riaccende; un disegno
        si cancella (Ctrl+Z lo rimette)."""
        freccia, id_disegno = freccia_della_cosa(chiave), disegno_della_cosa(chiave)
        casella = {
            COSA_CENTRO: self.mostra_centro,
            COSA_VERTICALE: self.mostra_verticale,
            COSA_FORZA: self.mostra_forza,
        }.get(chiave)
        if casella is not None:
            casella.setChecked(False)
        elif freccia is not None:
            self._accendi_freccia(*freccia, False)
        elif id_disegno is not None:
            self._togli_disegno(id_disegno)
        else:
            self._occhio_della_misura(chiave, False)

    def _accendi_gli_appoggi(self) -> None:
        """«appoggi e voli» in «Cosa vedere», quando non si era scelto da dove prenderli: dagli IMU se ci sono
        solo loro, altrimenti dagli eventi (anche ancora da segnare)."""
        segnati = any(etichetta_standard(e) in ETICHETTE_EVENTI for _, e in self.analisi.eventi())
        dagli_imu = not segnati and bool(self.analisi.fasi_di_appoggio("imu"))
        self._prendi_gli_appoggi("imu" if dagli_imu else "eventi")

    def _prendi_gli_appoggi(self, fonte: str) -> None:
        self.fonte_appoggi.setCurrentIndex(max(self.fonte_appoggi.findData(fonte), 0))

    def _scambia_nella_fascia(self, indice: int) -> None:
        self.analisi.scambia_nella_fascia(indice)
        self._aggiorna()

    def _fascia_tutti(self, quali: str) -> None:
        self.analisi.metti_nella_fascia(quali)
        self._aggiorna()

    def _misura_scelta(self, chiave: str | None) -> None:
        self.vista.misura_scelta = chiave
        self.vista.update()

    def _quelli_del_tipo(self) -> None:
        self.analisi.solo_quelli_del_tipo()
        self._aggiorna()

    def _nessuna_sul_video(self) -> None:
        self.analisi.nessuna_sul_video()
        self._aggiorna()

    def _posto_del_riquadro(self, indice: int) -> None:
        self.analisi.imposta_posto_del_riquadro(self.posto_del_riquadro.itemData(indice))
        self._aggiorna()

    def _visibilita(self, chiave: str, oggetto: str) -> None:
        dialogo = DialogoVisibilita(oggetto, self.analisi.visibilita(chiave), self._etichette_eventi(), self)
        if dialogo.exec() == DialogoVisibilita.DialogCode.Accepted:
            self.analisi.imposta_visibilita(chiave, dialogo.regola)
            self._aggiorna()

    # ----------------------------------------------------------------------- la libreria delle scene

    def _scena_scelta(self) -> str | None:
        """La scena scelta nella pagina iniziale, se il video si apre da lì."""
        pagina = self.centralWidget()
        return pagina.scena() if isinstance(pagina, Benvenuto) else None

    def _metti_la_scena(self, analisi: Analisi, id_scena: str | None) -> tuple[str, list[str]] | None:
        """Mette nella prova nuova la scena scelta, prima di costruire la finestra: è il punto di partenza."""
        if id_scena is None:
            return None
        try:
            scena = leggi_dalla_libreria(id_scena, self.cartella_libreria)
        except (OSError, ValueError, KeyError, TypeError) as errore:
            QMessageBox.warning(self, "Libreria delle scene", f"Non riesco a leggere la scena: {errore}")
            return None
        avvisi = usa_la_scena(analisi, scena)
        with suppress(OSError):
            salva_in_libreria(
                scena.usata_adesso(datetime.now().isoformat(timespec="seconds")), self.cartella_libreria
            )
        return scena.nome, avvisi

    def _apri_il_carica(self) -> None:
        """«Carica» in cima al passo Scena: le scene di questo tipo, un altro lavoro, la libreria intera."""
        usata = scena_usata(self.analisi)
        RiquadroCarica(
            self, self.analisi.tipo_analisi,
            elenca_la_libreria(self.cartella_libreria, self.analisi.tipo_analisi),
            lambda scena: self._carica_la_scena(scena), self._scena_da_un_altro_lavoro,
            self._libreria_delle_scene, None if usata is None else usata[0],
        ).apri_sotto(self.riga_scena.carica)  # fmt: skip

    def _scena_da_un_altro_lavoro(self) -> None:
        dialogo = DialogoCaricaScena(self.analisi, self.cartella_libreria, self)
        if dialogo.exec() and dialogo.scena is not None:
            self._carica_la_scena(dialogo.scena, dialogo.parti, dialogo.altro_lavoro)

    def _carica_la_scena(
        self, scena: ScenaDellaLibreria, parti: frozenset[str] = PARTI, altro_lavoro: bool = False
    ) -> None:
        """Mette nella prova aperta una scena, tutta o in parte. Ctrl+Z la toglie."""
        self._ferma_riproduzione(aggiorna=False)
        self.vista.inizia_riferimento(None)  # quello che si aveva in mano era della scena di prima
        self.vista.inizia_oggetto(None)
        self._ricalibrando = False
        avvisi = usa_la_scena(self.analisi, scena, parti=parti, altro_lavoro=altro_lavoro)
        if not altro_lavoro:
            with suppress(OSError):
                salva_in_libreria(
                    scena.usata_adesso(datetime.now().isoformat(timespec="seconds")), self.cartella_libreria
                )
        self._aggiorna()
        self._registra_storia()
        self._dopo_la_scena((scena.nome, avvisi), con_la_camera=PARTE_CAMERA in parti)

    def _salva_questa_scena(self) -> None:
        """«Salva…» in cima al passo Scena: la scena della prova va nella libreria, e la prova da adesso è di
        quella scena (una camera aggiunta dopo la ritrova, la riga dice il nome)."""
        scena = salva_la_scena(self, self.analisi, self.cartella_libreria)
        if scena is None:
            return
        self._ancora_da_fare.pop(scena.id, None)
        segna_la_scena(self.analisi, scena)
        self._aggiorna()
        self._registra_storia()
        self.statusBar().showMessage(f"«{scena.nome}» è nella libreria delle scene", 6000)

    def _dopo_la_scena(self, usata: tuple[str, list[str]] | None, con_la_camera: bool = True) -> None:
        """Dopo una scena messa nella prova: la griglia e la striscia sul video, e quello che non si è
        fatto."""
        if usata is None:
            return
        nome, avvisi = usata
        if not con_la_camera:
            self.statusBar().showMessage(f"Presa una parte di «{nome}» · Ctrl+Z la toglie", 8000)
        elif self.analisi is not None and scena_usata_da_fare(self.analisi):
            self._scena_va_bene()  # la striscia di una scena usata prima se ne va
            self.statusBar().showMessage(
                f"Scena da fare «{nome}»: nel passo Scena metti i riferimenti sul video, uno dopo l'altro",
                10000,
            )  # niente da verificare: i clic non ci sono ancora
        elif self.analisi is not None and not qualche_camera_calibrata(self.analisi):
            self._scena_va_bene()  # il video è di un'altra grandezza: ci sono i metri, la griglia no
            self.statusBar().showMessage(f"Scena «{nome}»: metti i riferimenti sul video", 10000)
        else:
            self._scena_da_verificare = nome
            self._mostra_verifica_della_scena()
        if avvisi:
            QMessageBox.information(self, "Scena caricata", "\n".join(f"• {a}" for a in avvisi))

    def _mostra_verifica_della_scena(self) -> None:
        if self.analisi is None or not hasattr(self, "barra_scena"):
            return
        if self._scena_da_verificare is not None and scena_usata(self.analisi) is None:
            self._scena_da_verificare = None  # la scena se n'è andata (Ctrl+Z): niente da controllare
        if self._scena_da_verificare is None:
            self.barra_scena.hide()
            return
        self.vista.mostra_griglia = True  # la griglia di verifica, senza cambiare la scelta del coach
        self.barra_scena.mostra(self._scena_da_verificare, scena_di_un_altro_lavoro(self.analisi))
        self.vista.update()

    def _scena_va_bene(self) -> None:
        self._scena_da_verificare = None
        self.barra_scena.hide()
        self.vista.mostra_griglia = self.mostra_griglia.isChecked()
        self.vista.update()

    def _ricalibra_la_scena(self) -> None:
        """La camera si è mossa: i clic di questa camera si tolgono (riferimenti e oggetti: i metri restano) e
        i riferimenti si rimettono sul video, uno dopo l'altro, nel passo Scena: prima il piano della corsa,
        poi il terreno."""
        self._scena_da_verificare = None
        self.barra_scena.hide()
        tolti = togli_i_clic_della_camera(self.analisi)
        self.vista.mostra_griglia = self.mostra_griglia.isChecked()
        self._scegli_passo("scena")
        if self._posto_della_scena is not None:
            self._posto_della_scena[0].setCurrentIndex(0)  # «Camera e piani»
        self.scheda_piani.scegli_piano(Piano.MOTO)
        self._ricalibrando = True
        self._oggetti_da_rimettere = tolti
        self._aggiorna()
        self._prendi_riferimento(prossimo_riferimento(self.analisi, Piano.MOTO))

    def _metti_la_camera_della_scena(self, id_video: str) -> None:
        """Una camera aggiunta a una prova che viene da una scena della libreria: prende la sua camera, nello
        stesso ordine, se la scena ce l'ha."""
        usata = scena_usata(self.analisi)
        if usata is None:
            return
        try:
            scena = leggi_dalla_libreria(usata[0], self.cartella_libreria)
        except (OSError, ValueError, KeyError, TypeError):
            return  # la scena non c'è più nella libreria: la camera si calibra a mano
        numero = self.analisi.video_della_sessione.index(id_video)
        if numero >= len(scena.camere):
            return
        avvisi = usa_la_scena(self.analisi, scena, solo=numero)
        self._scena_da_verificare = scena.nome
        if avvisi:
            self.statusBar().showMessage(" · ".join(avvisi), 15000)

    def _prepara(self, modifica: ScenaDellaLibreria | None) -> ScenaDellaLibreria | None:
        """«Prepara la ripresa»: una scena da fare, senza video (`tva_app.prepara`)."""
        pagina = self.centralWidget()
        if modifica is not None:
            tipo = modifica.tipo
        elif self.analisi is not None:
            tipo = self.analisi.tipo_analisi
        else:
            tipo = pagina.tipo() if isinstance(pagina, Benvenuto) else tipo_per_le_nuove()
        salvata = apri_prepara(
            self, tipo, self.cartella_libreria, lambda: ottiche_della_libreria(self.cartella_dispositivi),
            lambda tipo_: elenca_la_libreria(self.cartella_libreria, tipo_), modifica,
        )  # fmt: skip
        if salvata is not None:
            self._ancora_da_fare.pop(salvata.id, None)
            if isinstance(pagina, Benvenuto):
                pagina.scegli(pagina.tipo(), ricorda=False)  # la scena nuova fra quelle del tipo
            self.statusBar().showMessage(f"«{salvata.nome}» è nella libreria delle scene, da fare", 6000)
        return salvata

    def _mostra_da_completare(self) -> None:
        """La striscia «aggiornarla con i clic?» per una prova che viene da una scena da fare, quando il passo
        Scena ha il ✓."""
        barra = getattr(self, "barra_da_completare", None)
        if barra is None or self.analisi is None:
            return
        usata = scena_usata(self.analisi)
        da_mostrare = (
            usata is not None
            and usata[0] not in self._da_completare_chieste
            and scena_usata_da_fare(self.analisi)
            and scena_pronta(self.analisi)
            and self._scena_ancora_da_fare(usata[0])
        )
        # isHidden e non isVisible: con «Video · Dall'alto» il video non si vede, ma la striscia resta sua
        if da_mostrare and barra.isHidden():
            barra.mostra(usata[1])
        elif not da_mostrare and not barra.isHidden():
            barra.hide()

    def _scena_ancora_da_fare(self, id_scena: str) -> bool:
        if id_scena not in self._ancora_da_fare:
            try:
                scena = leggi_dalla_libreria(id_scena, self.cartella_libreria)
                self._ancora_da_fare[id_scena] = scena.da_fare
            except (OSError, ValueError, KeyError, TypeError):
                self._ancora_da_fare[id_scena] = False  # non c'è più nella libreria
        return self._ancora_da_fare[id_scena]

    def _completa_la_scena(self) -> None:
        usata = scena_usata(self.analisi)
        self.barra_da_completare.hide()
        if usata is None or not scena_pronta(self.analisi):
            return  # intanto un clic è stato tolto: la striscia tornerà a calibrazione fatta
        try:
            vecchia = leggi_dalla_libreria(usata[0], self.cartella_libreria)
            if not vecchia.da_fare:
                self._ancora_da_fare[usata[0]] = False
                return
            salva_in_libreria(
                scena_completata(self.analisi, vecchia, datetime.now().isoformat(timespec="seconds")),
                self.cartella_libreria,
            )
        except (OSError, ValueError, KeyError, TypeError) as errore:
            self._ancora_da_fare.pop(usata[0], None)  # si rilegge: forse non c'è più
            QMessageBox.warning(self, "Libreria delle scene", f"La scena non si è aggiornata: {errore}")
            return
        self._da_completare_chieste.add(usata[0])  # la risposta conta solo se la scena si è aggiornata
        self._ancora_da_fare[usata[0]] = False
        self.statusBar().showMessage(
            f"«{usata[1]}» ha i clic di questa prova: per i ragazzi dopo si parte calibrati", 8000
        )

    def _non_completare_la_scena(self) -> None:
        usata = scena_usata(self.analisi)
        if usata is not None:
            self._da_completare_chieste.add(usata[0])
        self.barra_da_completare.hide()

    def _libreria_delle_scene(self) -> None:
        dialogo = DialogoLibreriaScene(self.cartella_libreria, self.analisi, self, prepara=self._prepara)
        dialogo.exec()
        self._ancora_da_fare.clear()  # una scena tolta, rinominata o preparata: si rilegge
        pagina = self.centralWidget()
        if self.analisi is None:
            if isinstance(pagina, Benvenuto):
                pagina.scegli(pagina.tipo(), ricorda=False)  # le scene del tipo, come sono adesso
            return
        if dialogo.usata is not None:
            self._aggiorna()
            self._registra_storia()  # Ctrl+Z la toglie
            self._dopo_la_scena(dialogo.usata)
        else:
            self._aggiorna()

    def _profili_ottici(self) -> None:
        DialogoProfiliOttici(self.cartella_dispositivi, self.analisi, self).exec()
        if self.analisi is not None:
            self._aggiorna()

    def _griglia_cambiata(self, attiva: bool) -> None:
        QSettings().setValue("vista/griglia", attiva)
        self.vista.mostra_griglia = attiva
        self.vista.update()

    def _visibilita_misura(self) -> None:
        chiave = self._misura_selezionata()
        if chiave is None:
            QMessageBox.information(self, "Visibilità", "Scegli una misura nell'elenco.")
            return
        self._visibilita(f"misura:{chiave}", chiave.removeprefix("misura: "))

    def _nuovo_punto_libero(self) -> None:
        dialogo = DialogoPuntoLibero(self)
        if dialogo.exec() != DialogoPuntoLibero.DialogCode.Accepted:
            return
        try:
            self.analisi.aggiungi_punto_libero(
                dialogo.nome.text(), fisso=dialogo.fisso.isChecked(), descrizione=dialogo.descrizione.text()
            )
        except ValueError as errore:
            QMessageBox.warning(self, "Punto libero", str(errore))
            return
        self._riempi_elenco_punti()
        self.elenco_punti.setCurrentRow(len(self.analisi.tutti_i_punti) - 1)
        self._aggiorna()

    def _nuova_misura(self) -> None:
        dialogo = DialogoMisura(self.analisi.tutti_i_punti, self)
        if dialogo.exec() != DialogoMisura.DialogCode.Accepted:
            return
        try:
            self.analisi.aggiungi_misura_libera(
                dialogo.nome_scelto, dialogo.tipo_scelto, dialogo.punti_scelti, dialogo.piano.currentData()
            )
        except (ValueError, KeyError) as errore:
            QMessageBox.warning(self, "Nuova misura", str(errore))
            return
        self._riempi_elenco_misure()
        self._aggiorna()

    def _togli_misura(self) -> None:
        chiave = self._misura_selezionata()
        if chiave is None or not chiave.startswith("misura: "):
            QMessageBox.information(self, "Togli", "Si possono togliere solo le misure libere (✎).")
            return
        self.analisi.rimuovi_misura_libera(chiave.removeprefix("misura: "))
        self._aggiorna()

    def _tabella(self) -> None:
        nomi = self.analisi.nomi_misure()
        if not nomi:
            QMessageBox.information(self, "Tabella", "Nessuna misura ancora definita.")
            return
        dialogo = DialogoSerie(self.analisi, nomi, self._vai, self, self._vai_istante)
        if (chiave := self._misura_selezionata()) is not None:
            dialogo.scelta.setCurrentText(chiave)
        dialogo.show()

    def _cambia_punto(self, passo: int) -> None:
        if self.analisi is not None:
            riga = (self.elenco_punti.currentRow() + passo) % self.elenco_punti.count()
            self.elenco_punti.setCurrentRow(riga)

    def _zoom_cambiato(self, zoom: float) -> None:
        self.statusBar().showMessage(
            f"zoom {zoom:.1f}×  (Ctrl+rotella, due dita sul trackpad o + e −; per spostare l'immagine"
            " tieni giù la barra spaziatrice e trascina, o usa il tasto destro; 0 per tornare all'intero)",
            4000,
        )

    def _evento(self, etichetta: str) -> None:
        self.analisi.aggiungi_evento(etichetta)
        self._aggiorna()

    def _etichette_eventi(self) -> list[str]:
        return list(dict.fromkeys([*ETICHETTE_EVENTI, *(e for _, e in self.analisi.eventi())]))

    def _cronometro_scelto(self) -> str | None:
        voce = self.elenco_cronometri.currentItem()
        return None if voce is None else voce.data(Qt.ItemDataRole.UserRole)

    def _cronometro_da_qui(self) -> None:
        self.analisi.cronometro_da_qui()
        self._aggiorna()

    def _nuovo_cronometro(self) -> None:
        if DialogoCronometro(self.analisi, self._etichette_eventi(), None, self).exec():
            self._aggiorna()

    def _modifica_cronometro(self) -> None:
        nome = self._cronometro_scelto()
        cronometro = next((c for c in self.analisi.cronometri if c.nome == nome), None)
        if cronometro is None:
            QMessageBox.information(self, "Cronometri", "Scegli un cronometro nell'elenco.")
            return
        if DialogoCronometro(self.analisi, self._etichette_eventi(), cronometro, self).exec():
            self._aggiorna()

    def _togli_cronometro(self) -> None:
        nome = self._cronometro_scelto()
        if nome is not None:
            self.analisi.rimuovi_cronometro(nome)
            self._aggiorna()

    def _riempi_elenco_cronometri(self) -> None:
        """Ogni cronometro con la sua definizione e quello che segna in questo frame."""
        scelto = self._cronometro_scelto()
        letture = {c.nome: lettura for c, lettura in self.analisi.cronometri_da_mostrare()}
        self.elenco_cronometri.clear()
        for cronometro in self.analisi.cronometri:
            lettura = letture.get(cronometro.nome)
            segna = "—" if lettura is None else f"{SIMBOLI[lettura.stato]} {lettura.testo}"
            voce = QListWidgetItem(
                f"{cronometro.nome}: {segna}\n   {self.analisi.descrivi_cronometro(cronometro)}"
            )
            voce.setData(Qt.ItemDataRole.UserRole, cronometro.nome)
            self.elenco_cronometri.addItem(voce)
            if cronometro.nome == scelto:
                self.elenco_cronometri.setCurrentItem(voce)

    # ----------------------------------------------------------------------- segnali

    def _segnale_scelto(self) -> str | None:
        voce = self.elenco_segnali.currentItem()
        return None if voce is None else voce.data(Qt.ItemDataRole.UserRole)

    def _aggiungi_segnale(self) -> None:
        if self.analisi is None:
            return
        percorso, _ = QFileDialog.getOpenFileName(self, "Aggiungi segnale", "", FILTRO_SEGNALI)
        if not percorso:
            return
        if Path(percorso).suffix.lower() == ".wplay":
            # Formato binario noto: niente mappa delle colonne da confermare.
            try:
                risultato = importa_wplay(Path(percorso), self.analisi.nuovo_id_segnale(Path(percorso)))
            except (OSError, ValueError) as errore:
                QMessageBox.warning(self, "Aggiungi segnale", f"Registrazione non leggibile: {errore}")
                return
            self.segnale_importato(risultato)
            return
        try:
            dialogo = DialogoImportaSegnale(
                Path(percorso), self.analisi.nuovo_id_segnale(Path(percorso)), self.cartella_profili, self
            )
        except (OSError, ValueError, UnicodeError) as errore:
            QMessageBox.warning(self, "Aggiungi segnale", f"File non leggibile: {errore}")
            return
        if dialogo.exec():
            self.segnale_importato(dialogo.risultato)

    def segnale_importato(self, risultato) -> None:
        self.analisi.aggiungi_segnale(risultato.sorgente)
        self._riempi_segnali(risultato.sorgente.id)
        self._aggiorna()
        if risultato.avvisi:
            QMessageBox.information(
                self, "Segnale importato", "\n".join(f"• {avviso}" for avviso in risultato.avvisi)
            )

    def _togli_segnale(self) -> None:
        id_sorgente = self._segnale_scelto()
        if id_sorgente is None:
            return
        self.analisi.rimuovi_segnale(id_sorgente)
        if self.grafici.punto_scelto and self.grafici.punto_scelto[0] == id_sorgente:
            self.grafici.punto_scelto = None
        self._riempi_segnali()
        self._aggiorna()

    def _riempi_segnali(self, scegli: str | None = None) -> None:
        scelto = scegli or self._segnale_scelto()
        self.elenco_segnali.blockSignals(True)
        self.elenco_segnali.clear()
        for sorgente in self.analisi.sorgenti_segnale:
            segnale = self.analisi.segnale(sorgente.id)
            frequenza = segnale.frequenza_misurata_hz
            testo = f"{sorgente.id} — {len(segnale.canali)} canali" + (
                f", {frequenza:.0f} Hz" if frequenza else ""
            )
            if sorgente.dispositivo is not None:
                testo += f", {sorgente.dispositivo.valore}"
            if not self.analisi.sincronizzato(sorgente.id):
                testo = "⚠ " + testo
            voce = QListWidgetItem(testo)
            voce.setData(Qt.ItemDataRole.UserRole, sorgente.id)
            voce.setToolTip(f"{sorgente.percorso}\norologio: {sorgente.orologio}")
            self.elenco_segnali.addItem(voce)
            if sorgente.id == scelto:
                self.elenco_segnali.setCurrentItem(voce)
        if self.elenco_segnali.currentRow() < 0 and self.elenco_segnali.count():
            self.elenco_segnali.setCurrentRow(0)
        self.elenco_segnali.blockSignals(False)
        self._mostra_grafici()
        self._riempi_canali()

    def _riempi_canali(self) -> None:
        id_sorgente = self._segnale_scelto()
        self.elenco_canali.blockSignals(True)
        self.elenco_canali.clear()
        if id_sorgente is not None:
            visibili = {i for s, i in self.analisi.canali_visibili() if s == id_sorgente}
            for indice, canale in enumerate(self.analisi.canali_del_segnale(id_sorgente)):
                testo = f"{canale.etichetta} · {canale.grandezza}"
                if canale == CANALE_MODULO:
                    testo += " (modulo dei tre assi, calcolato)"
                voce = QListWidgetItem(testo)
                voce.setData(Qt.ItemDataRole.UserRole, canale.nome)
                voce.setFlags(voce.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                voce.setCheckState(Qt.CheckState.Checked if indice in visibili else Qt.CheckState.Unchecked)
                self.elenco_canali.addItem(voce)
        self.elenco_canali.blockSignals(False)
        self._riempi_sincronizzazione()

    def _filtro_cambiato(self, *_) -> None:
        taglio = float(self.taglio_grafici.value()) if self.filtro_grafici.isChecked() else None
        self.analisi.imposta_filtro_grafici(taglio)
        self.grafici.update()
        self._aggiorna_titolo()

    def _canale_cambiato(self, voce: QListWidgetItem) -> None:
        id_sorgente = self._segnale_scelto()
        if id_sorgente is not None:
            visibile = voce.checkState() == Qt.CheckState.Checked
            self.analisi.mostra_canale(id_sorgente, voce.data(Qt.ItemDataRole.UserRole), visibile)
            self.grafici.update()
            self._aggiorna_titolo()

    def _punto_scelto_nel_segnale(self) -> None:
        id_sorgente, _ = self.grafici.punto_scelto
        if id_sorgente != self._segnale_scelto():
            self._riempi_segnali(id_sorgente)
        self._riempi_sincronizzazione()

    def _picco_vicino(self) -> None:
        if self.grafici.punto_scelto is None:
            return
        id_sorgente, t_locale = self.grafici.punto_scelto
        picco = self.analisi.picco_vicino(id_sorgente, t_locale, self.grafici.canali_della_corsia_scelta())
        self.grafici.punto_scelto = (id_sorgente, picco)
        self.grafici.update()
        self._riempi_sincronizzazione()

    def _aggancia(self) -> None:
        if self.grafici.punto_scelto is None:
            self.testo_sincronizzazione.setText("<i>Clicca prima l'istante dell'evento nel segnale.</i>")
            return
        id_sorgente, t_locale = self.grafici.punto_scelto
        che_cosa = scritto(self.descrizione_evento.text(), "lampo LED")
        self.analisi.aggiungi_coppia(id_sorgente, t_locale, self.analisi.indice, che_cosa)
        self.grafici.punto_scelto = None
        self._riempi_segnali(id_sorgente)
        self._aggiorna()

    def _togli_coppia(self) -> None:
        id_sorgente, riga = self._segnale_scelto(), self.elenco_coppie.currentRow()
        if id_sorgente is not None and riga >= 0:
            self.analisi.rimuovi_coppia(id_sorgente, riga)
            self._riempi_segnali(id_sorgente)
            self._aggiorna()

    def _riempi_sincronizzazione(self) -> None:
        id_sorgente = self._segnale_scelto()
        punto = self.grafici.punto_scelto
        if punto is None:
            self.testo_punto.setText("<small>punto scelto nel segnale: nessuno</small>")
        else:
            master, _ = self.analisi.sessione.in_master(punto[0], punto[1])
            secondi = float(self.analisi.secondi_dal_primo_frame(master))
            self.testo_punto.setText(
                f"<small>punto scelto in «{punto[0]}»: {secondi * 1000:.1f} ms (tempi attuali)</small>"
            )
        self.elenco_coppie.clear()
        if id_sorgente is None:
            self.testo_sincronizzazione.setText("")
            return
        for coppia in self.analisi.coppie_sincronizzazione(id_sorgente):
            frame = int(np.argmin(np.abs(self.analisi.video.tempi_ns - coppia.t_riferimento_ns)))
            self.elenco_coppie.addItem(f"frame {frame + 1} ↔ {coppia.metodo.removeprefix('evento comune: ')}")
        self.testo_sincronizzazione.setText(
            f"<small>{self.analisi.descrivi_sincronizzazione(id_sorgente)}</small>"
        )

    # ----------------------------------------------------------------------- atleta e forze

    def _anagrafica(self) -> None:
        if self.analisi is None:
            return
        dialogo = DialogoAnagrafica(self.analisi.cartella_atleti, self.analisi.sessione.atleta, self)
        dialogo.exec()
        self.analisi.atleta_cambiato()
        if dialogo.scelto is not None:
            self.analisi.scegli_atleta(dialogo.scelto)
        self._aggiorna()

    def _aggiorna_dati_atleta(self) -> None:
        self.analisi.copia_dati_atleta()
        self._aggiorna()

    def _mostra_forza_cambiato(self, attivo: bool) -> None:
        QSettings().setValue("vista/forza", attivo)
        self.vista.mostra_forza = attivo
        self._aggiorna_corsie()
        self.vista.update()

    def _vai_all_appoggio(self, riga: int, _colonna: int) -> None:
        voce = self.tabella_forze.item(riga, 0)
        if voce is not None:
            self._vai_al_frame(*voce.data(Qt.ItemDataRole.UserRole))

    def _vai_al_frame(self, id_video: str, indice: int) -> None:
        """Al frame di una camera (per esempio quello del contatto di un appoggio)."""
        self._mostra_camera(id_video)
        self._vai(indice)

    def _appoggi_cambiati(self) -> None:
        """Da dove prendere gli appoggi da mostrare, e se scrivere la fase sul video."""
        fonte = self.fonte_appoggi.currentData()
        QSettings().setValue("vista/appoggi", fonte)
        QSettings().setValue("vista/fase", self.mostra_fase.isChecked())
        self.mostra_fase.setEnabled(fonte != "nessuna")
        self.cursore.imposta_fonte_appoggi(fonte)
        self.grafici.fonte_appoggi = fonte
        self.vista.fonte_appoggi = fonte
        self.vista.mostra_fase = self.mostra_fase.isChecked() and fonte != "nessuna"
        for widget in (self.grafici, self.vista):
            widget.update()
        self._aggiorna_dialogo_muscoli(leggero=True)

    def _appoggi_imu(self) -> None:
        def cambiato() -> None:
            self._riempi_sincronizzazione()
            self._aggiorna()

        self.dialogo_appoggi_imu = DialogoAppoggiImu(self.analisi, self._vai, cambiato, self)
        self.dialogo_appoggi_imu.show()

    def _passi(self) -> None:
        DialogoPassi(self.analisi, self._vai_al_frame, self).show()

    def _esporta_forze(self) -> None:
        percorso, _ = QFileDialog.getSaveFileName(
            self, "Forze per appoggio", percorso_proposto(self.analisi, "forze.csv"), "CSV (*.csv)"
        )
        if not percorso:
            return
        try:
            righe = scrivi_o_avvisa(
                self, "Forze per appoggio", lambda: self.analisi.esporta_forze_csv(Path(percorso))
            )
        except ValueError as errore:
            QMessageBox.warning(self, "Forze", str(errore).capitalize() + ".")
            return
        if righe is not None:
            self.statusBar().showMessage(f"{righe} appoggi esportati in {percorso}", 5000)

    def _riempi_forze(self) -> None:
        analisi = self.analisi
        atleta = analisi.atleta
        if analisi.sessione.atleta is None:
            testo = "nessun atleta per questa sessione"
        elif atleta is None:
            testo = "atleta non trovato nell'anagrafica di questo computer"
        else:
            testo = f"<b>{atleta.nome}</b>"
        for grandezza in ("massa", "statura"):
            misura = analisi.dato_atleta(grandezza)
            testo += f"<br>{grandezza}: " + (misura.descrizione() if misura else "<i>non registrata</i>")
        superati = analisi.dati_atleta_superati()
        if superati:
            testo += f"<br><i>in anagrafica c'è un valore diverso per: {', '.join(superati)}</i>"
        self.testo_atleta.setText(testo)
        self.aggiorna_dati.setEnabled(bool(superati))
        if abs(self.scarpe.value() - analisi.equipaggiamento_kg) > 1e-9 and not self.scarpe.hasFocus():
            self.scarpe.setValue(analisi.equipaggiamento_kg)
        try:
            forze = analisi.forze()
        except ValueError as errore:
            self.tabella_forze.setRowCount(0)
            self.testo_forze.setText(f"<i>{errore}</i>")
            return
        adesso = float(analisi.secondi_sessione(analisi.tempo_master_ns()))
        self.tabella_forze.setRowCount(len(forze.appoggi))
        in_corso = None
        for riga, a in enumerate(forze.appoggi):
            piu_meno = [
                f" ±{i:.0f}" if i is not None else ""
                for i in (a.incertezza_avanti_n, a.incertezza_verticale_n)
            ]
            valori = (
                a.lato, f"{a.durata_s * 1000:.0f}", f"{a.forza_avanti_n:.0f}{piu_meno[0]}",
                f"{a.forza_verticale_n:.0f}{piu_meno[1]}", f"{a.in_pesi_corporei:.2f}",
                f"{a.angolo_gradi:+.1f}°", f"{100 * a.rapporto_forze:.0f}%",
            )  # fmt: skip
            for colonna, testo_cella in enumerate(valori):
                voce = QTableWidgetItem(testo_cella)
                voce.setData(Qt.ItemDataRole.UserRole, a.contatto)
                self.tabella_forze.setItem(riga, colonna, voce)
            if a.t_contatto_s <= adesso < a.t_stacco_s:
                in_corso = riga
        # Dal modello di selezione: selectRow() dipende dai tasti premuti (Maiusc estenderebbe).
        selezione = self.tabella_forze.selectionModel()
        selezione.clearSelection()
        if in_corso is not None:
            selezione.select(
                self.tabella_forze.model().index(in_corso, 0),
                QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows,
            )
        self.tabella_forze.resizeColumnsToContents()
        righe = []
        if forze.g_misurata is not None:
            righe.append(
                f"controllo: in volo g = {forze.g_misurata:.2f} ± {forze.sigma_g:.2f} m/s² (atteso {G})"
            )
        if forze.sigma_posizione_m is not None:
            righe.append(f"rumore del centro di massa: {forze.sigma_posizione_m * 1000:.1f} mm")
        righe += [f"⚠ {avviso}" for avviso in forze.avvisi]
        self.testo_forze.setText("<small>" + "<br>".join(righe) + "</small>")

    def _togli_eventi(self) -> None:
        if self.analisi.cancella_eventi_nel_frame():
            self._aggiorna()

    def _immagine_pronta(self, indice: int, immagine: QImage, tipo: str) -> None:
        # Un frame vecchio arrivato in ritardo non deve coprire quello corrente.
        if indice == self.analisi.indice or self.vista.immagine is None:
            self.vista.mostra(indice, immagine, tipo)
            self._aggiorna_indicatore()

    def _proxy_pronto(self, percorso: Path) -> None:
        if self.decodificatore is None:  # il proxy è arrivato dopo che la sessione si è chiusa
            return
        self.stato_proxy.setText("Proxy pronto")
        self.decodificatore.usa_proxy(percorso)

    def _errore(self, messaggio: str) -> None:
        self.statusBar().showMessage(messaggio, 10000)

    # ----------------------------------------------------------------------- aggiornamento

    def _aggiorna(self) -> None:
        self.timer_aggiorna.stop()  # quello rimandato dallo scorrimento si fa adesso
        analisi = self.analisi
        if self._scena_da_verificare is not None and scena_usata(analisi) is None:
            self._scena_va_bene()  # Ctrl+Z ha tolto la scena: la striscia e la griglia forzata se ne vanno
        self._mostra_da_completare()
        self._aggiorna_posizione()
        self.cursore.update()  # i segni degli eventi sulla linea del tempo
        # Sincronizzazioni, eventi e camere aggiunte o tolte cambiano tracce e viste accanto.
        self.cursore.imposta_tracce(analisi.tracce_camere())
        self.cursore.imposta_fotocellule(analisi.tracce_fotocellule())
        self._aggiorna_corsie()
        if self.dialogo_fotocellule is not None and self.dialogo_fotocellule.isVisible():
            self.dialogo_fotocellule.aggiorna()
        if self.dialogo_pagella is not None and self.dialogo_pagella.isVisible():
            self.dialogo_pagella.aggiorna()
        self._aggiorna_anteprime()
        presenti = {p.punto for p in analisi.punti_nel_frame()}
        if self.elenco_punti.count() != len(analisi.tutti_i_punti):
            self._riempi_elenco_punti()  # punti aggiunti altrove, per esempio dalla calibrazione
        in_dubbio: dict[str, int] = {}
        for dubbio in analisi.dubbi():
            for nome in dubbio.nomi if dubbio.aperto else ():
                in_dubbio[nome] = in_dubbio.get(nome, 0) + 1
        for riga, punto in enumerate(analisi.tutti_i_punti):
            riepilogo = analisi.riepilogo_del_punto(punto)
            voce = self.elenco_punti.item(riga)
            voce.setText(testo_del_punto(punto, riepilogo, punto in presenti, in_dubbio.get(punto, 0)))
            voce.setData(RUOLO_RIEPILOGO, (riepilogo, analisi.n_frame))
        self.cursore.imposta_corpo(analisi.striscia_del_corpo())
        fermo = analisi.fermo_dei_sensori()
        self.cursore.imposta_fermo(
            None if fermo is None else tuple(float(s) for s in analisi.secondi_sessione(np.array(fermo)))
        )
        self.scheda_corpo.aggiorna()
        self._aggiorna_il_piede()
        self._aggiorna_lo_scheletro()
        self._segui_lo_scheletro()
        self._aggiorna_barra_corpo()
        self._aggiorna_vettori()
        self._riempi_elenco_misure()
        self._riempi_elenco_cronometri()
        self._riempi_forze()
        self.scheda_piani.in_mano = self.vista.riferimento_in_mano
        self.scheda_piani.aggiorna(analisi)
        if self.scheda_dall_alto.isVisible():
            self.scheda_dall_alto.aggiorna(analisi)  # la pianta si rifà solo quando la si guarda
        self._aggiorna_pianta_grande()
        self._aggiorna_metri()
        centro = analisi.centro_di_massa_nel_frame()
        mancanti = analisi.punti_mancanti_al_modello()
        if centro is not None:
            self.testo_centro_di_massa.setText(f"nel frame <i>({centro.provenienza})</i>")
        elif mancanti:
            self.testo_centro_di_massa.setText("mancano: " + ", ".join(mancanti))
        else:
            self.testo_centro_di_massa.setText("nessun modello scelto")
        self.lista_del_tipo.aggiorna(analisi)
        self.scheda_del_tipo.aggiorna(analisi)
        self._aggiorna_invio()
        self._aggiorna_oggetti()
        soli = analisi.eventi_fuori_dalle_fasce()

        def manca_il_compagno(indice: int, etichetta: str) -> str:
            if not soli.get((indice, etichetta)):
                return ""
            quale = "lo stacco" if etichetta_standard(etichetta).startswith("contatto") else "il contatto"
            return f" · <span style='color:{ARANCIONE}'>manca {quale}: non conta come appoggio</span>"

        self.testo_eventi.setText(
            "<br>".join(
                ("▶ " if i == analisi.indice else "")
                + f"frame {i + 1} · {analisi.tempo_ms(i):.1f} ms · {e}"
                + manca_il_compagno(i, e)
                for i, e in analisi.eventi()
            )
            or "nessuno"
        )
        disaccordo = analisi.eventi_in_disaccordo() if len(analisi.video_della_sessione) > 1 else []
        self.testo_disaccordo.setText(
            "<b>⚠ Camere in disaccordo</b> (correggi l'evento sbagliato; intanto vale la camera più "
            "veloce):<br>" + "<br>".join(f"• {r}" for r in disaccordo)
            if disaccordo
            else ""
        )
        self.testo_disaccordo.setVisible(bool(disaccordo))
        self._aggiorna_testo_marker()
        self._riempi_prova()
        self._riempi_disegni()
        if self.confronto is not None:
            self._riempi_confronto()
        if self.pannello_montaggio.isVisible():
            self.pannello_montaggio.aggiorna()
        self._aggiorna_ritaglio()
        self.vista.sistema_opzioni()
        self.grafici.update()
        self._aggiorna_indicatore()
        self._aggiorna_titolo()
        self._aggiorna_passi()
        self.vista.update()

    def _aggiorna_indicatore(self) -> None:
        vista = self.vista
        tipo = (
            vista.tipo_immagine
            if vista is not None and vista.indice_immagine == self.analisi.indice
            else None
        )
        if tipo == self._indicatore_mostrato:
            return
        self._indicatore_mostrato = tipo
        testo, colore = STILE_INDICATORE[tipo]
        self.indicatore.setText(f"  {testo}  ")
        self.indicatore.setStyleSheet(
            f"background:{colore}; color:white; font-weight:bold; border-radius:3px"
        )

    def _aggiorna_titolo(self) -> None:
        if self.analisi is None:
            self.setWindowTitle(Dato(NOME_E_VERSIONE))
            self.etichetta_sessione.setVisible(False)
            self.pulsante_tipo.setVisible(False)
            return
        nome = (
            self.analisi.percorso_sessione.name if self.analisi.percorso_sessione else "sessione non salvata"
        )
        self.setWindowTitle(f"{'• ' if self.analisi.modificata else ''}{nome} — {NOME_E_VERSIONE}")
        # Il pallino della sessione: verde salvata, arancione con modifiche da salvare.
        colore, stato = (
            (ARANCIONE, "modifiche da salvare") if self.analisi.modificata else (VERDE_FATTO, "salvata")
        )
        self.etichetta_sessione.mostra(nome if self.analisi.percorso_sessione else proposto(nome), colore)
        self.etichetta_sessione.setToolTip(f"{self.analisi.sorgente.percorso.name} · sessione {stato}")
        self.etichetta_sessione.setVisible(True)
        tipo = self.analisi.tipo_analisi
        self.pulsante_tipo.setText(nome_del_tipo(tipo))
        self.pulsante_tipo.setToolTip(
            f"{nome_del_tipo(tipo)}: il tipo di analisi di questa sessione, un clic per cambiarlo"
        )
        if self.pulsante_tipo.property("disegnato") != tipo:
            self.pulsante_tipo.setProperty("disegnato", tipo)
            figura = f"tipo_{tipo}" if f"tipo_{tipo}" in ICONE else "tipo_libera"
            self.pulsante_tipo.setIcon(icona(figura, ARANCIONE_CHIARO))  # quando il nome non ci sta
        self.pulsante_tipo.setProperty("col_tipo", "no" if tipo == ANALISI_LIBERA else "si")
        ridisegna(self.pulsante_tipo)
        for chiave, azione in self.azioni_tipo.items():
            azione.setChecked(chiave == tipo)
        self.pulsante_tipo.setVisible(True)
        self.barra_alta.adatta()

    # ----------------------------------------------------------------------- file

    def _apri_video(self) -> None:
        percorso, _ = QFileDialog.getOpenFileName(self, "Apri video", "", FILTRO_VIDEO)
        percorso = porta_sul_computer(self, Path(percorso)) if percorso else None
        if not percorso:
            return
        if self.analisi is not None:  # con una sessione aperta: un'altra camera, o una sessione nuova?
            scelta = self._come_aprire(Path(percorso))
            if scelta is None:
                return
            if scelta == "aggiungi":
                self.aggiungi_video(Path(percorso))
                return
        if self._conferma_chiusura():
            self.apri_video(Path(percorso), chiedi=True)

    def _come_aprire(self, percorso: Path) -> str | None:
        """«aggiungi» alla sessione aperta, «nuova» sessione, None: annullato."""
        scatola = QMessageBox(
            QMessageBox.Icon.Question, "Apri video",
            f"«{percorso.name}»: aggiungerlo a questa sessione come un'altra camera, o aprirlo da solo in "
            "una sessione nuova (questa si chiude)?",
            parent=self,
        )  # fmt: skip
        aggiungi = scatola.addButton("Aggiungi alla sessione", QMessageBox.ButtonRole.AcceptRole)
        nuova = scatola.addButton("Sessione nuova", QMessageBox.ButtonRole.DestructiveRole)
        scatola.addButton(QMessageBox.StandardButton.Cancel)
        scatola.setDefaultButton(aggiungi)
        scatola.exec()
        premuto = scatola.clickedButton()
        return "aggiungi" if premuto is aggiungi else "nuova" if premuto is nuova else None

    def apri_video(self, percorso: Path, chiedi: bool = True) -> None:
        """Apre il video; se accanto c'è la registrazione di Tekna-Cam Lab, propone i suoi sensori."""
        registrazione = registrazione_accanto(percorso)
        if registrazione is not None:
            risposta = QMessageBox.StandardButton.Yes
            if chiedi:
                risposta = QMessageBox.question(
                    self, "Sensori della prova",
                    "Accanto al video c'è la registrazione di Tekna-Cam Lab con gli IMU della prova.\n"
                    "Caricarli insieme? Sono sullo stesso orologio del video, ma il Bluetooth li porta\n"
                    "in ritardo (fino a 0,2 s): dopo vanno allineati.",
                )  # fmt: skip
            if risposta == QMessageBox.StandardButton.Yes:
                self.apri_registrazione_lab(registrazione)
                return
        scelta = self._scena_scelta()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            analisi = Analisi.da_video(percorso)
        finally:
            QApplication.restoreOverrideCursor()
        analisi.sessione.tipo_analisi = tipo_per_le_nuove()
        usata = self._metti_la_scena(analisi, scelta)
        self.carica(analisi)
        self._dopo_la_scena(usata)

    def _scegli_registrazione_lab(self) -> None:
        if not self._conferma_chiusura():
            return
        percorso, _ = QFileDialog.getOpenFileName(self, "Apri registrazione Tekna-Cam Lab", "", FILTRO_LAB)
        if percorso and not registrazione_dal_telefono(self, Path(percorso)):
            self.apri_registrazione_lab(Path(percorso))

    def apri_registrazione_lab(self, percorso: Path) -> None:
        """Video e IMU di una prova di Tekna-Cam Lab, agganciati sullo stesso orologio."""
        scelta = self._scena_scelta()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            analisi, avvisi = Analisi.da_registrazione_lab(percorso)
        except (ValueError, OSError) as errore:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Registrazione Tekna-Cam Lab", f"Non riesco ad aprirla: {errore}")
            return
        QApplication.restoreOverrideCursor()
        analisi.sessione.tipo_analisi = tipo_per_le_nuove()
        usata = self._metti_la_scena(analisi, scelta)
        self.carica(analisi)
        self._dopo_la_scena(usata)
        self._riempi_segnali(None)
        self._aggiorna()
        if avvisi:
            QMessageBox.information(
                self, "Registrazione Tekna-Cam Lab", "\n".join(f"• {avviso}" for avviso in avvisi)
            )

    def _apri_sessione(self) -> None:
        if not self._conferma_chiusura():
            return
        percorso, _ = QFileDialog.getOpenFileName(self, "Apri sessione", "", FILTRO_SESSIONE)
        if percorso:
            self.apri_sessione_da_file(Path(percorso))

    def _salva(self) -> bool:
        if self.analisi is None:
            return False
        self._conferma_ripresa()
        if self.analisi.percorso_sessione is None:
            return self._salva_con_nome()
        if not self._scrivi_la_sessione(None):
            return False
        self._dopo_il_salvataggio()
        self.statusBar().showMessage(f"Salvata in {self.analisi.percorso_sessione}", 5000)
        return True

    def _scrivi_la_sessione(self, percorso: Path | None) -> bool:
        """Scrive la sessione; se non riesce lo dice e risponde False: chi stava chiudendo non chiude.
        Succede con una cartella dove non si può scrivere, un disco pieno, o su Windows quando un altro
        programma tiene occupato il file (`tva_io.scrittura`)."""
        try:
            self.analisi.salva(percorso)
        except OSError as errore:
            dove = percorso or self.analisi.percorso_sessione
            QMessageBox.warning(
                self,
                "Salva la sessione",
                f"La sessione non si è salvata in\n{dove}\n\n{errore}\n\n"
                "Le modifiche sono ancora qui: riprova, o usa «Salva sessione con nome…» in un'altra "
                "cartella.",
            )
            return False
        ricorda_il_lavoro(self.analisi.percorso_sessione)
        return True

    def _dopo_il_salvataggio(self) -> None:
        """Salvando, gli appoggi segnati a mano entrano nella taratura: gli stacchi dei sensori possono
        spostarsi di qualche millesimo, e chi li mostra si aggiorna."""
        self._aggiorna_titolo()
        self._aggiorna()
        appoggi = getattr(self, "dialogo_appoggi_imu", None)  # c'è solo dopo averla aperta una volta
        if appoggi is not None and appoggi.isVisible():
            appoggi.aggiorna()

    def _salva_con_nome(self) -> bool:
        if self.analisi is None:
            return False
        self._conferma_ripresa()
        video = self.analisi.sorgente.percorso
        # Accanto al video; ma non nella cartella dei file provvisori (un video preso dal telefono col cavo).
        cartella = documenti() if cartella_provvisoria(video.parent) else video.parent
        proposto = str(cartella / video.with_suffix(".tva.json").name)
        percorso, _ = QFileDialog.getSaveFileName(self, "Salva sessione", proposto, FILTRO_SESSIONE)
        if not percorso:
            return False
        if not percorso.endswith(".tva.json"):
            percorso += ".tva.json"
        if not self._scrivi_la_sessione(Path(percorso)):
            return False
        self._dopo_il_salvataggio()
        return True

    def _conferma_chiusura(self) -> bool:
        self._conferma_ripresa()
        if self.analisi is None or not self.analisi.modificata:
            return True
        scelta = QMessageBox.question(
            self, "Modifiche non salvate", "Salvare la sessione prima di chiuderla?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
        )  # fmt: skip
        if scelta == QMessageBox.StandardButton.Save:
            return self._salva()
        return scelta == QMessageBox.StandardButton.Discard

    def _segui(self, avanti: bool) -> None:
        if self.inseguimento is not None or self.riconoscimento is not None:
            return
        try:
            xy = self.analisi.seme_inseguimento()
        except ValueError as errore:
            self.testo_inseguimento.setText(str(errore))
            return
        fino_a = self.analisi.limite_inseguimento(avanti)
        if fino_a == self.analisi.indice:
            self.testo_inseguimento.setText("niente da seguire: il frame accanto ha già un tuo tap")
            return
        self._punto_seguito = self.analisi.punto_corrente
        lavoro = partial(
            lambda lettore, annulla, avanzamento, partenza, marker_possibili: insegui(
                lettore, partenza, xy, fino_a,
                marker_possibili=marker_possibili, annulla=annulla, avanzamento=avanzamento,
            ),
            partenza=self.analisi.indice,
            marker_possibili=self.analisi.definizioni_marker,
        )  # fmt: skip
        self.inseguimento = LavoroSulVideo(self.analisi.sorgente.percorso, self.analisi.video, lavoro, self)
        self.inseguimento.avanzamento.connect(
            lambda i: self.testo_inseguimento.setText(f"seguo «{self._punto_seguito}»… frame {i + 1}")
        )
        self.inseguimento.finito.connect(self._inseguimento_finito)
        self.inseguimento.avvia()
        self.testo_inseguimento.setText(f"seguo «{self._punto_seguito}»…")

    def _passaggio(self) -> None:
        if self.inseguimento is not None or self.riconoscimento is not None:
            return
        try:
            passaggi, note = self.analisi.passaggi()
        except ValueError as errore:
            self.testo_inseguimento.setText(f"<small>{errore}</small>")
            return
        if not passaggi:
            self.testo_inseguimento.setText(
                "<small>" + ("; ".join(note) or "nessun punto seguito nelle altre camere") + "</small>"
            )
            return
        self._note_passaggio = note
        lavoro = partial(
            lambda lettore, annulla, avanzamento, passaggi, definizioni: passa_di_camera(
                lettore, passaggi, definizioni=definizioni, annulla=annulla, avanzamento=avanzamento
            ),
            passaggi=passaggi,
            definizioni=self.analisi.definizioni_marker,
        )
        self.inseguimento = LavoroSulVideo(self.analisi.sorgente.percorso, self.analisi.video, lavoro, self)
        self.inseguimento.avanzamento.connect(
            lambda i: self.testo_inseguimento.setText(
                f"<small>riprendo dalle altre camere… frame {i + 1}</small>"
            )
        )
        self.inseguimento.finito.connect(self._passaggio_finito)
        self.inseguimento.avvia()
        nomi = ", ".join(f"«{p.punto}»" for p in passaggi)
        self.testo_inseguimento.setText(f"<small>riprendo dalle altre camere: {nomi}…</small>")

    def _passaggio_finito(self, esiti) -> None:
        self.inseguimento = None
        if isinstance(esiti, str):
            self.testo_inseguimento.setText(f"<small>passaggio non riuscito: {esiti}</small>")
            return
        righe = self.analisi.applica_passaggi(esiti) + self._note_passaggio
        self.testo_inseguimento.setText("<small>" + "<br>".join(righe) + "</small>")
        self._aggiorna()

    def _ferma_inseguimento(self) -> None:
        for lavoro in (self.inseguimento, self.riconoscimento):
            if lavoro is not None:
                lavoro.ferma()

    def _inseguimento_finito(self, esito) -> None:
        self.inseguimento = None
        if isinstance(esito, str):
            self.testo_inseguimento.setText(f"inseguimento non riuscito: {esito}")
            return
        registrati = self.analisi.applica_inseguimento(
            self._punto_seguito, esito.indici, esito.xy, esito.metodo
        )
        self.testo_inseguimento.setText(
            f"«{self._punto_seguito}»: {registrati} frame seguiti; {esito.motivo_fine}"
        )
        self._aggiorna()

    def _chiudi_lavori(self, anche_il_corpo: bool = True) -> None:
        """Ferma quello che lavora sul video prima di ricostruire la finestra. La rete che riconosce
        il corpo non dipende dalla finestra: si ferma solo se cambia la prova o si chiude."""
        self.timer_riproduzione.stop()
        self.timer_aggiorna.stop()
        if anche_il_corpo:
            if self.dialogo_pagella is not None:
                self.dialogo_pagella.ferma(abbandona=True)
            if self.lavoro_corpo is not None:
                self.lavoro_corpo.ferma(abbandona=True)
                self.lavoro_corpo.attendi()
                self.lavoro_corpo = None
            if self.scarico_modelli is not None:
                self.scarico_modelli.ferma()
                self.scarico_modelli.attendi()
                self.scarico_modelli = None
            if self.lavoro_modello is not None:  # il modello è di quella prova: non serve più
                self.lavoro_modello.finito.disconnect(self._modello_finito)
                self.lavoro_modello.ferma()
                self.lavoro_modello.attendi()
                self.lavoro_modello = None
            if self.scarico_del_modello is not None:
                self.scarico_del_modello.ferma()
                self.scarico_del_modello.attendi()
                self.scarico_del_modello = None
            if self.costruzione_completo is not None:
                self.costruzione_completo.finito.disconnect(self._modello_completo_costruito)
                self.costruzione_completo.ferma()
                self.costruzione_completo.attendi()
                self.costruzione_completo = None
        for lavoro in (self.inseguimento, self.riconoscimento):
            if lavoro is not None:
                lavoro.ferma()
                lavoro.attendi()
        self.inseguimento = self.riconoscimento = None
        if self.generatore is not None:
            self.generatore.annulla()
            self.generatore = None
        if self.decodificatore is not None:
            self.decodificatore.chiudi()
            self.decodificatore = None
        self._chiudi_anteprime()
        self.vista_b = None  # la vista B sta nel centro che si ricostruisce; il suo decodificatore resta

    def closeEvent(self, evento: QCloseEvent) -> None:
        try:
            chiudi = self._conferma_chiusura()
        except Exception:
            # Qualunque errore mentre si salva: la finestra resta aperta, con il lavoro dentro (un evento
            # di chiusura lasciato a metà vale come accettato, e la finestra si chiuderebbe).
            evento.ignore()
            raise
        if not chiudi:
            evento.ignore()
            return
        if self.scena_staccata:  # la finestra della scena si chiude con questa
            self._stacca_scena(False)
        self._chiudi_lavori()
        evento.accept()
