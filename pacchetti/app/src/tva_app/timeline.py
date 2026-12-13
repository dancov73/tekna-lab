"""La linea del tempo sotto il video: il frame corrente, gli eventi e i momenti chiave.

Prende il posto del cursore semplice. Ogni evento è un segno sulla linea: contatti in verde,
stacchi in arancione, tutti gli altri (momenti chiave, sparo, 10 m…) in giallo e più alti. Un
clic vicino a un segno porta esattamente al suo frame; passando sopra si legge l'etichetta.

Con gli appoggi da mostrare (scheda Eventi) sotto la linea ci sono due strisce, piede destro e
sinistro: pieno è l'appoggio, vuoto il volo. Dagli IMU le fasce sono tratteggiate; con "entrambi"
ogni striscia è divisa in due, eventi sopra e IMU sotto. Contatti e stacchi allora non sono più
segni sulla linea: sono gli estremi delle fasce.

Dove la rete ha riconosciuto i punti del corpo c'è una striscia in più: azzurra dove i punti ci sono,
grigia dove molti sono stimati, gialla nei tratti ancora da controllare, con un rombo arancione dove un
punto l'ha segnato il coach. Un clic sul giallo porta all'inizio di quel tratto.

Con più camere, in fondo c'è una traccia per camera, sullo stesso tempo: il tratto che copre, i suoi
eventi, ⚠ se non è sincronizzata. Un clic su una traccia passa a quella camera allo stesso istante;
trascinarla la fa scorrere (sincronizzazione a mano). La camera di riferimento non si sposta.

Con le fotocellule, in fondo c'è la loro traccia: il via e le porte («3 m», «5 m»…). Un clic su una
porta porta al primo frame dopo il passaggio; trascinarla fa scorrere le fotocellule.

Sotto ancora, con degli eventi, la corsia delle immagini chiave: un quadratino per evento, pieno se va nella
fascia del video esportato; un clic lo mette o lo toglie, il tasto destro li sceglie tutti insieme. Poi, per
ogni cosa sul video (misure, frecce, disegni, centro di massa e la sua verticale), la sua corsia (tavole AO2
e AU1): le barre dicono quando si vede. Trascinando su una corsia si fa un tratto, o si sposta e si allunga
quello sotto; di una cosa «intorno a un evento» si spostano i bordi, per tutte le volte insieme.

A sinistra, prima del tempo, c'è la colonna dei nomi: in alto «Cosa vedere», che sceglie le righe (quelle
spente spariscono e la barra si abbassa); accanto al nome di ogni cosa sul video, il bottone con la sua
regola, che apre il riquadro per cambiarla (`tva_app.cosa_vedere`).

Trascinando il cursore, i movimenti del mouse arrivati insieme valgono come uno solo (l'ultimo): il
video segue la mano senza restare indietro. Fasce, tracce e segni si disegnano una volta e si tengono
da parte: a ogni frame si ridisegnano solo il tratto percorso e il cursore.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, replace

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetricsF,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
    QPolygonF,
    QWheelEvent,
)
from PySide6.QtWidgets import QMenu, QPushButton, QScrollBar, QSizePolicy, QToolTip, QWidget

from tva_app.colori import (
    COLORE_AUTOMATICO,
    COLORE_DA_CONTROLLARE,
    COLORE_FERMO,
    COLORE_STIMATO,
    COLORE_TUO,
    colore_lato,
)
from tva_app.controllo import (
    ETICHETTE_EVENTI,
    Analisi,
    CorsiaArto,
    FaseAppoggio,
    StrisciaCorpo,
    TracciaCamera,
    TracciaFotocellule,
)
from tva_app.cosa_vedere import CosaVedere, RiquadroQuando, VoceBarra, mostra_sopra
from tva_app.quando import A_TRATTI, INTORNO, MODI_QUANDO_SI_VEDE, SEMPRE, Quando
from tva_app.vista import passi_della_rotella
from tva_core import etichetta_standard

MARGINE_PX = 8
AGGANCIO_SEGNO_PX = 5
"""Un clic entro questa distanza da un segno porta al suo frame."""
COLORE_CONTATTO = QColor(90, 210, 110)
COLORE_STACCO = QColor(255, 150, 60)
COLORE_MOMENTO = QColor(255, 215, 0)
COLORE_CURSORE = QColor(0, 220, 255)
COLORE_FOTOCELLULE = QColor(255, 90, 200)
ALTEZZA_SEMPLICE, ALTEZZA_CON_APPOGGI = 34, 52
ALTEZZA_STRISCIA = 7
ALTEZZA_TRACCIA_CAMERA = 14
ALTEZZA_CORPO = 8
"""La striscia dei punti del corpo riconosciuti."""
ALTEZZA_ARTO = 10
"""La corsia di un arto (tavola AT3): dove lo scheletro è dedotto e dove la rete se ne stacca."""
ROMBI_MASSIMI = 300
"""Oltre tanti frame con punti del coach, sulla striscia del corpo i rombi diventano trattini."""
SOGLIA_SCORRIMENTO_PX = 4
"""Oltre questo spostamento, premere su una traccia di camera è trascinarla, non sceglierla."""


ALTEZZA_CORSIA = 16
CORSIE_MASSIME = 8
"""Le corsie delle cose sul video in vista insieme: le altre scorrono, e la finestra non cresce."""
COLONNA_MASSIMA = 380
"""La colonna dei nomi a sinistra: un quarto della barra, non oltre questi pixel."""
CHIAVE_CORSIE_APERTE = "vista/corsie_aperte"
CHIAVE_NASCOSTE = "vista/barra_nascoste"
CHIAVE_PRIMA = "vista/barra_prima"
RIGHE_DELLA_BARRA = {
    "appoggi": "appoggi e voli",
    "fascia": "immagini chiave",
    "corpo": "punti del corpo riconosciuti",
    "arti": "arti coperti",
    "fermo": "fermo dei sensori",
    "camere": "altre camere",
    "fotocellule": "fotocellule",
    "video": "le cose sul video, una corsia ciascuna",
}
"""Che cosa si può vedere sotto la linea del tempo («Cosa vedere»), dall'alto in basso."""
FONTI = {"eventi": "dagli eventi", "imu": "dagli IMU", "entrambi": "eventi e IMU"}
COLORE_FASCIA = QColor(255, 153, 0)
BORDO_TRATTO_PX = 5
"""Entro questi pixel dal bordo di un tratto, trascinando lo si allunga o accorcia."""


@dataclass(frozen=True)
class CorsiaMisura:
    """Una cosa sul video (una misura, una freccia, un disegno…), nella sua corsia: quando si vede."""

    chiave: str
    colore: str
    modo: str
    """Uno dei modi di `tva_app.quando`."""
    tratti: tuple[tuple[float, float], ...] = ()
    """In secondi della sessione: i tratti, gli appoggi, o i fotogrammi intorno all'evento."""
    nome: str = ""
    """Come si chiama a schermo; vuoto: la chiave."""
    regola: str = ""
    """La regola in poche parole, sul suo bottone."""
    quando: Quando | None = None
    solo_aperta: bool = False
    """Solo con il gruppo aperto: un disegno con soltanto i suoi fotogrammi (ogni disegno nasce così)."""

    @property
    def titolo(self) -> str:
        return self.nome or self.chiave

    @property
    def scritta(self) -> str:
        return f"{self.regola or MODI_QUANDO_SI_VEDE[self.modo]} ▾"


def colore_evento(etichetta: str) -> QColor:
    etichetta = etichetta_standard(etichetta)
    if etichetta.startswith("contatto"):
        return COLORE_CONTATTO
    if etichetta.startswith("stacco"):
        return COLORE_STACCO
    return COLORE_MOMENTO


class Timeline(QWidget):
    valueChanged = Signal(int)

    def __init__(self, analisi: Analisi, parent: QWidget | None = None):
        super().__init__(parent)
        self.analisi = analisi
        self._minimo, self._massimo, self._valore = 0, 0, 0
        self.fonte_appoggi = "nessuna"
        """Gli appoggi da mostrare sotto la linea: "nessuna", "eventi", "imu" o "entrambi"."""
        self.setFixedHeight(ALTEZZA_SEMPLICE)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMouseTracking(True)
        self.setToolTip("")
        self._rotella = 0.0
        self.tracce: list[TracciaCamera] = []
        """Le tracce delle camere, con più di una camera."""
        self.al_scegli_camera: Callable[[str], None] | None = None
        self.al_sposta_camera: Callable[[str, float], None] | None = None
        """Traccia di una camera trascinata: di quanti secondi (positivo, più tardi)."""
        self._presa_camera: tuple[str, float] | None = None
        self._scorrimento_s: float | None = None
        self.corpo: StrisciaCorpo | None = None
        """I punti del corpo riconosciuti nella camera corrente, se la rete ci ha lavorato."""
        self.arti: list[CorsiaArto] = []
        """Gli arti con qualcosa di coperto, una corsia ciascuno, sotto la striscia del corpo."""
        self.fermo: tuple[float, float] | None = None
        """Il fermo in piedi dei sensori (s della sessione): una fascia verde sul binario."""
        self.fotocellule: list[TracciaFotocellule] = []
        self.al_sposta_fotocellule: Callable[[str, float], None] | None = None
        """Traccia delle fotocellule trascinata: di quanti secondi (positivo, più tardi)."""
        self._presa_fotocellule: tuple[str, float] | None = None
        self._x_trascinata: float | None = None
        """Dov'è arrivato il mouse trascinando il cursore: si applica una volta per giro di eventi."""
        self._timer_trascina = QTimer(self)
        self._timer_trascina.setSingleShot(True)
        self._timer_trascina.setInterval(0)
        self._timer_trascina.timeout.connect(self._applica_trascinamento)
        self.corsie: list[CorsiaMisura] = []
        """Le misure sul video, ognuna con la sua corsia."""
        self.corsie_aperte = QSettings().value(CHIAVE_CORSIE_APERTE, False, type=bool)
        """Il gruppo «sul video» aperto: tutte le corsie; chiuso, solo quelle che non sono «sempre»."""
        self._prima_corsia = 0
        """La prima corsia in vista, quando sono troppe."""
        self.scorri = QScrollBar(Qt.Orientation.Vertical, self)
        self.scorri.setFixedWidth(MARGINE_PX)
        self.scorri.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scorri.valueChanged.connect(self._scorri_le_corsie)
        self.scorri.hide()
        self.con_fascia = False
        """C'è la corsia delle immagini chiave (ci sono eventi)."""
        self.nascoste = {c for c in self._ricordate(CHIAVE_NASCOSTE) if c in RIGHE_DELLA_BARRA}
        """Le righe spente da «Cosa vedere»."""
        self._intere: dict = {
            "appoggi": "nessuna", "fascia": False, "corpo": None, "arti": [], "fermo": None, "camere": [],
            "fotocellule": [], "video": [],
        }  # fmt: skip
        """Tutto quello che ci sarebbe da vedere, anche nelle righe spente."""
        self.cosa_vedere = QPushButton("Cosa vedere ▾", self)
        self.cosa_vedere.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.cosa_vedere.setToolTip("Le righe della linea del tempo: quali vedere")
        self.cosa_vedere.clicked.connect(self._apri_cosa_vedere)
        self.riquadro: CosaVedere | RiquadroQuando | None = None
        """Il riquadro aperto adesso: «Cosa vedere» o la regola di una cosa."""
        self.al_accendi_appoggi: Callable[[], None] | None = None
        """«appoggi e voli» acceso da «Cosa vedere» quando non si era ancora scelto da dove prenderli."""
        self.al_fonte_appoggi: Callable[[str], None] | None = None
        """«Com'era»: da dove si prendevano gli appoggi."""
        self.al_regola: Callable[[str, Quando], None] | None = None
        """Una cosa sul video cambia regola."""
        self.al_stessa_regola: Callable[[str], None] | None = None
        """«Lo stesso per tutte le misure»: la regola di questa cosa."""
        self.al_tratti: Callable[[str, list[tuple[float, float]]], None] | None = None
        self.al_togli_dal_video: Callable[[str], None] | None = None
        self.al_fascia: Callable[[int], None] | None = None
        """Un clic su un evento della corsia delle immagini chiave: il suo frame."""
        self.al_fascia_tutti: Callable[[str], None] | None = None
        self._presa_tratto: dict | None = None
        self._premuto_fuori_dal_binario = False
        """Premuto sulla corsia delle immagini chiave, sulla riga del gruppo o su «▾»: niente scorrimento."""
        self._tratti_in_modifica: tuple[str, tuple[tuple[float, float], ...]] | None = None
        self._regola_in_modifica: Quando | None = None
        """Trascinando i bordi di «intorno a»: com'è adesso."""
        self._fondo: tuple[tuple, QPixmap] | None = None
        """Fasce, tracce e segni già disegnati, finché non cambia nulla."""
        self.fondi_disegnati = 0
        """Quante volte si è ridisegnato il fondo (per le misure e i test)."""

    def sizeHint(self) -> QSize:
        return QSize(400, self.height())

    # ------------------------------------------------------------------- cosa si vede nella barra

    @staticmethod
    def _ricordate(chiave: str) -> list[str]:
        return [c for c in QSettings().value(chiave, "", type=str).split(",") if c]

    def _da_vedere(self, riga: str, vuoto):
        """Quello di una riga, o niente se la riga è spenta."""
        return vuoto if riga in self.nascoste else self._intere[riga]

    def _riempi(self) -> None:
        self.fonte_appoggi = self._da_vedere("appoggi", "nessuna")
        self.con_fascia = self._da_vedere("fascia", False)
        self.corpo = self._da_vedere("corpo", None)
        self.arti = self._da_vedere("arti", [])
        self.fermo = self._da_vedere("fermo", None)
        self.tracce = self._da_vedere("camere", [])
        self.fotocellule = self._da_vedere("fotocellule", [])
        self.corsie = self._da_vedere("video", [])
        self._adatta_altezza()

    def _imposta(self, riga: str, valore) -> None:
        self._intere[riga] = valore
        self._riempi()

    def voci_da_vedere(self) -> list[VoceBarra]:
        """Le righe per «Cosa vedere»: il nome, se si vede, se c'è, una nota a destra."""
        intere = self._intere
        segnati = any(etichetta_standard(e) in ETICHETTE_EVENTI for _, e in self.analisi.eventi())
        si_puo = segnati or bool(self.analisi.fasi_di_appoggio("imu"))
        fonte = intere["appoggi"]
        arti, camere, sul_video = len(intere["arti"]), len(intere["camere"]), len(intere["video"])
        note = {
            # Accesi da una prova di prima le strisce ci sono, anche vuote: da qui si devono poter spegnere.
            "appoggi": (si_puo or fonte != "nessuna", FONTI.get(fonte, "") if si_puo else "nessuno segnato"),
            "fascia": (bool(intere["fascia"]), "" if intere["fascia"] else "nessun evento"),
            "corpo": (intere["corpo"] is not None, "" if intere["corpo"] is not None else "non ancora"),
            "arti": (arti > 0, str(arti) if arti else "nessuno"),
            "fermo": (intere["fermo"] is not None, "" if intere["fermo"] is not None else "nessuno"),
            "camere": (camere > 0, str(camere) if camere else "una sola camera"),
            "fotocellule": (bool(intere["fotocellule"]), "" if intere["fotocellule"] else "nessuna"),
            "video": (sul_video > 0, str(sul_video) if sul_video else "nessuna"),
        }
        voci = []
        for riga, nome in RIGHE_DELLA_BARRA.items():
            c_e, nota = note[riga]
            accesa = c_e and riga not in self.nascoste
            if riga == "appoggi":
                accesa = accesa and intere["appoggi"] != "nessuna"
            voci.append(VoceBarra(riga, nome, accesa, c_e, nota))
        altre = [c for c in intere["video"] if not self._anche_chiusa(c)]
        aperte = self.corsie_aperte and sul_video > 0
        c_e = bool(altre) and "video" not in self.nascoste
        nome = "anche quelle «sempre»" + (" e i disegni" if any(c.solo_aperta for c in altre) else "")
        voci.append(VoceBarra("sempre", nome, aperte, c_e, str(len(altre)) if altre else ""))
        return voci

    def mostra_nella_barra(self, riga: str, si: bool) -> None:
        """Un interruttore di «Cosa vedere»."""
        QSettings().remove(CHIAVE_PRIMA)  # una scelta fatta a mano: adesso è questa, com'è
        if riga == "sempre":
            self.apri_le_corsie(si)
            return
        self._imposta_nascoste(self.nascoste - {riga} if si else self.nascoste | {riga})
        if riga == "appoggi" and si and self._intere["appoggi"] == "nessuna" and self.al_accendi_appoggi:
            self.al_accendi_appoggi()

    def _imposta_nascoste(self, nascoste: set[str]) -> None:
        self.nascoste = set(nascoste)
        QSettings().setValue(CHIAVE_NASCOSTE, ",".join(sorted(self.nascoste)))
        self._riempi()

    def tutte_le_righe(self) -> None:
        self._ricorda_com_era()
        self._imposta_nascoste(set())
        self.apri_le_corsie(True)

    def solo_gli_appoggi(self) -> None:
        self._ricorda_com_era()
        self._imposta_nascoste(set(RIGHE_DELLA_BARRA) - {"appoggi"})
        if self._intere["appoggi"] == "nessuna" and self.al_accendi_appoggi:
            self.al_accendi_appoggi()

    def _ricorda_com_era(self) -> None:
        if self.si_puo_com_era():
            return  # premuti uno dopo l'altro, «com'era» è prima del primo
        aperte = ["sempre"] if self.corsie_aperte else []
        fonte = f"fonte:{self._intere['appoggi']}"
        QSettings().setValue(CHIAVE_PRIMA, ",".join([*sorted(self.nascoste), *aperte, fonte]))

    def si_puo_com_era(self) -> bool:
        return bool(self._ricordate(CHIAVE_PRIMA))

    def com_era(self) -> None:
        """Com'era prima di «Tutte» o «Solo gli appoggi»."""
        prima = self._ricordate(CHIAVE_PRIMA)
        if prima:
            QSettings().remove(CHIAVE_PRIMA)
            self._imposta_nascoste(set(prima) & set(RIGHE_DELLA_BARRA))
            self.apri_le_corsie("sempre" in prima)
            fonte = next((v.removeprefix("fonte:") for v in prima if v.startswith("fonte:")), None)
            if fonte is not None and fonte != self._intere["appoggi"] and self.al_fonte_appoggi:
                self.al_fonte_appoggi(fonte)

    def _apri_cosa_vedere(self) -> None:
        self.riquadro = CosaVedere(self)
        mostra_sopra(self.riquadro, self, MARGINE_PX)

    # ------------------------------------------------------------------- quello che c'è

    def imposta_fonte_appoggi(self, fonte: str) -> None:
        self._imposta("appoggi", fonte)

    def imposta_tracce(self, tracce: list[TracciaCamera]) -> None:
        self._imposta("camere", list(tracce) if len(tracce) > 1 else [])

    def imposta_fotocellule(self, tracce: list[TracciaFotocellule]) -> None:
        self._imposta("fotocellule", list(tracce))

    def imposta_corpo(self, striscia: StrisciaCorpo | None) -> None:
        if striscia is not self._intere["corpo"]:
            self._imposta("corpo", striscia)

    def imposta_arti(self, arti: list[CorsiaArto]) -> None:
        if list(arti) != self._intere["arti"]:
            self._imposta("arti", list(arti))

    def _y_arti(self) -> float:
        """Le corsie degli arti: sotto la striscia del corpo."""
        return self._y_corpo() + (ALTEZZA_CORPO + 4 if self.corpo is not None else 0)

    def arto_sotto(self, y: float) -> CorsiaArto | None:
        if not self.arti or y < self._y_arti():
            return None
        n = int((y - self._y_arti()) // (ALTEZZA_ARTO + 2))
        return self.arti[n] if 0 <= n < len(self.arti) else None

    def imposta_fermo(self, fermo: tuple[float, float] | None) -> None:
        if fermo != self._intere["fermo"]:
            self._imposta("fermo", fermo)

    def fermo_sotto(self, x: float, y: float) -> bool:
        """Il puntatore sta sulla fascia del fermo."""
        if self.fermo is None or abs(y - (ALTEZZA_SEMPLICE / 2 + 4)) > 8:
            return False
        return self._x_dai_secondi(self.fermo[0]) - 3 <= x <= self._x_dai_secondi(self.fermo[1]) + 3

    def imposta_corsie(self, corsie: list[CorsiaMisura], con_fascia: bool) -> None:
        if list(corsie) != self._intere["video"] or con_fascia != self._intere["fascia"]:
            self._intere["video"], self._intere["fascia"] = list(corsie), con_fascia
            self._riempi()

    def corsie_mostrate(self) -> list[CorsiaMisura]:
        """Con il gruppo aperto tutte; chiuso, quelle che non si vedono sempre (con i punti messi a mano
        sono accese tutte le misure) e che una regola ce l'hanno (un disegno nasce con i suoi fotogrammi)."""
        return [c for c in self.corsie if self.corsie_aperte or self._anche_chiusa(c)]

    @staticmethod
    def _anche_chiusa(corsia: CorsiaMisura) -> bool:
        return corsia.modo != SEMPRE and not corsia.solo_aperta

    def corsie_in_vista(self) -> list[CorsiaMisura]:
        """Quelle mostrate, non più di tante insieme: le altre scorrono con la barretta a destra o con la
        rotella sui nomi."""
        return self.corsie_mostrate()[self._prima_corsia : self._prima_corsia + CORSIE_MASSIME]

    def _scorri_le_corsie(self, prima: int) -> None:
        self._prima_corsia = prima
        self.update()

    def apri_le_corsie(self, aperte: bool) -> None:
        self.corsie_aperte = aperte
        QSettings().setValue(CHIAVE_CORSIE_APERTE, aperte)
        self._adatta_altezza()

    def _adatta_altezza(self) -> None:
        di_troppo = max(0, len(self.corsie_mostrate()) - CORSIE_MASSIME)
        self._prima_corsia = min(self._prima_corsia, di_troppo)
        self.scorri.setRange(0, di_troppo)
        self.scorri.setPageStep(CORSIE_MASSIME)
        self.scorri.setValue(self._prima_corsia)
        altezza = self._y_corsie() + len(self.corsie_in_vista()) * (ALTEZZA_CORSIA + 2)
        if self.corsie:
            altezza += 2
        self.setFixedHeight(round(altezza))
        self.scorri.setVisible(di_troppo > 0)
        self._metti_la_barretta()
        self.update()

    def _metti_la_barretta(self) -> None:
        y = round(self._y_corsie())
        self.scorri.setGeometry(self.width() - MARGINE_PX, y, MARGINE_PX, max(self.height() - y, 1))

    def _y_gruppo(self) -> float:
        """La riga del gruppo «sul video», sotto la corsia delle immagini chiave."""
        return self._y_fascia() + (ALTEZZA_CORSIA + 2 if self.con_fascia else 0)

    def sul_gruppo(self, y: float) -> bool:
        return bool(self.corsie) and self._y_gruppo() <= y < self._y_gruppo() + ALTEZZA_CORSIA + 2

    def _y_fascia(self) -> float:
        """Dove comincia la corsia delle immagini chiave: sotto le fotocellule."""
        y = self._y_fotocellule()
        return y + (len(self.fotocellule) * (ALTEZZA_TRACCIA_CAMERA + 2) + 2 if self.fotocellule else 0)

    def _y_corsie(self) -> float:
        return self._y_gruppo() + (ALTEZZA_CORSIA + 2 if self.corsie else 0)

    def corsia_sotto(self, y: float) -> CorsiaMisura | None:
        mostrate = self.corsie_in_vista()
        if not mostrate or y < self._y_corsie():
            return None
        n = int((y - self._y_corsie()) // (ALTEZZA_CORSIA + 2))
        return mostrate[n] if 0 <= n < len(mostrate) else None

    def nella_corsia_della_fascia(self, y: float) -> bool:
        return self.con_fascia and self._y_fascia() <= y < self._y_fascia() + ALTEZZA_CORSIA + 2

    @property
    def colonna(self) -> int:
        """Quanto è larga la colonna dei nomi."""
        larga = self.width()
        return round(min(COLONNA_MASSIMA, max(larga * 0.24, min(larga, 700) * 0.3)))

    @property
    def sinistra(self) -> int:
        """Dove comincia il tempo: dopo la colonna dei nomi."""
        return self.colonna + MARGINE_PX

    @property
    def larga(self) -> int:
        """Quanto è largo il tempo."""
        return max(1, self.width() - self.sinistra - MARGINE_PX)

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        pulsante = self.cosa_vedere
        pulsante.adjustSize()
        alto = min(pulsante.height(), ALTEZZA_SEMPLICE - 8)
        largo = min(pulsante.width(), self.colonna - MARGINE_PX)
        pulsante.setGeometry(self.colonna - largo, (ALTEZZA_SEMPLICE - alto) // 2 + 1, largo, alto)
        self._metti_la_barretta()

    def _secondi(self, x: float) -> float:
        """I secondi della sessione sotto un punto della linea."""
        tempi = self.analisi.secondi_dei_frame()
        frazione = min(max((x - self.sinistra) / self.larga, 0.0), 1.0)
        indice = self._minimo + frazione * (self._massimo - self._minimo)
        return float(np.interp(indice, np.arange(len(tempi)), tempi))

    def _carattere(self, pixel: int) -> QFont:
        carattere = QFont(self.font())
        carattere.setPixelSize(pixel)
        return carattere

    def _riquadro_regola(self, corsia: CorsiaMisura, y: float) -> QRectF:
        """Il bottone con la regola, a destra nella colonna dei nomi."""
        testo = QFontMetricsF(self._carattere(10)).horizontalAdvance(corsia.scritta)
        largo = min(testo + 16, self.colonna * 0.55)
        return QRectF(self.colonna - largo, y, largo, ALTEZZA_CORSIA)

    def _tratti_mostrati(self, corsia: CorsiaMisura) -> tuple[tuple[float, float], ...]:
        if self._tratti_in_modifica is not None and self._tratti_in_modifica[0] == corsia.chiave:
            return self._tratti_in_modifica[1]
        return corsia.tratti

    def _y_fotocellule(self) -> float:
        """Dove comincia la traccia delle fotocellule: sotto quelle delle camere."""
        if not self.tracce:
            return self._y_camere()
        return self._y_camere() + len(self.tracce) * (ALTEZZA_TRACCIA_CAMERA + 2) + 2

    def fotocellule_sotto(self, y: float) -> TracciaFotocellule | None:
        if not self.fotocellule or y < self._y_fotocellule():
            return None
        n = int((y - self._y_fotocellule()) // (ALTEZZA_TRACCIA_CAMERA + 2))
        return self.fotocellule[n] if 0 <= n < len(self.fotocellule) else None

    def _porta_vicina(self, traccia: TracciaFotocellule, x: float) -> tuple[float, str] | None:
        vicine = [(abs(self._x_dai_secondi(s) - x), (s, nome)) for s, nome in traccia.porte]
        vicine = [v for v in vicine if v[0] <= AGGANCIO_SEGNO_PX + 2]
        return min(vicine)[1] if vicine else None

    def _y_corpo(self) -> float:
        """Dove sta la striscia dei punti del corpo: sotto la linea e le strisce degli appoggi."""
        righe = self._righe()
        return ALTEZZA_SEMPLICE + (len(righe) * (self._altezza_riga() + 1) + 2 if righe else 0)

    def _y_camere(self) -> float:
        """Dove cominciano le tracce delle camere: sotto la striscia del corpo e le corsie degli arti."""
        return self._y_arti() + (len(self.arti) * (ALTEZZA_ARTO + 2) + 2 if self.arti else 0)

    def dubbio_sotto(self, x: float, y: float) -> tuple[int, int] | None:
        """Il tratto da controllare sotto il puntatore, sulla striscia del corpo."""
        if self.corpo is None or not self._y_corpo() - 2 <= y <= self._y_corpo() + ALTEZZA_CORPO + 2:
            return None
        for primo, ultimo in self.corpo.dubbi:
            if self._x(primo - 0.5) - 3 <= x <= self._x(ultimo + 0.5) + 3:
                return primo, ultimo
        return None

    def camera_sotto(self, y: float) -> TracciaCamera | None:
        if not self.tracce or y < self._y_camere():
            return None
        n = int((y - self._y_camere()) // (ALTEZZA_TRACCIA_CAMERA + 2))
        return self.tracce[n] if 0 <= n < len(self.tracce) else None

    def _secondi_per_pixel(self) -> float:
        tempi = self.analisi.secondi_dei_frame()
        return float(tempi[-1] - tempi[0]) / self.larga

    def _fonti(self) -> list[str]:
        fonti = {"eventi": ["eventi"], "imu": ["imu"], "entrambi": ["eventi", "imu"]}
        return fonti.get(self.fonte_appoggi, [])

    def _righe(self) -> list[tuple[str, str]]:
        """(lato, fonte) delle strisce, dall'alto: destro poi sinistro."""
        return [(lato, fonte) for lato in ("dx", "sx") for fonte in self._fonti()]

    def _altezza_riga(self) -> int:
        return ALTEZZA_STRISCIA if len(self._fonti()) == 1 else 5

    def _y_riga(self, riga: int) -> float:
        return ALTEZZA_SEMPLICE + riga * (self._altezza_riga() + 1)

    # ------------------------------------------------------------------- come un QSlider

    def setRange(self, minimo: int, massimo: int) -> None:
        self._minimo, self._massimo = minimo, max(minimo, massimo)
        self._valore = min(max(self._valore, self._minimo), self._massimo)
        self.update()

    def value(self) -> int:
        return self._valore

    def setValue(self, valore: int) -> None:
        valore = min(max(int(valore), self._minimo), self._massimo)
        if valore != self._valore:
            self._valore = valore
            self.update()
            self.valueChanged.emit(valore)

    # ------------------------------------------------------------------- geometria

    def _x(self, indice: float) -> float:
        larghezza = self.larga
        frazione = (
            0.0 if self._massimo == self._minimo else (indice - self._minimo) / (self._massimo - self._minimo)
        )
        return self.sinistra + frazione * larghezza

    def _x_dai_secondi(self, secondi: float) -> float:
        tempi = self.analisi.secondi_dei_frame()
        return self._x(float(np.interp(secondi, tempi, np.arange(len(tempi)))))

    def _indice(self, x: float) -> int:
        frazione = min(max((x - self.sinistra) / self.larga, 0.0), 1.0)
        return round(self._minimo + frazione * (self._massimo - self._minimo))

    def segni(self) -> dict[int, list[str]]:
        """Frame con eventi e le loro etichette."""
        segni: dict[int, list[str]] = defaultdict(list)
        for indice, etichetta in self.analisi.eventi():
            segni[indice].append(etichetta)
        return dict(segni)

    def segno_vicino(self, x: float) -> int | None:
        """Il frame del segno più vicino entro pochi pixel, se c'è."""
        vicini = [(abs(self._x(i) - x), i) for i in self.segni()]
        vicini = [v for v in vicini if v[0] <= AGGANCIO_SEGNO_PX]
        return min(vicini)[1] if vicini else None

    # ------------------------------------------------------------------- disegno

    def paintEvent(self, _evento: QPaintEvent) -> None:
        pittore = QPainter(self)
        pittore.setRenderHint(QPainter.RenderHint.Antialiasing)
        centro = ALTEZZA_SEMPLICE / 2 + 4
        binario = QRectF(self.sinistra, centro - 3, self.larga, 6)
        pittore.setPen(Qt.PenStyle.NoPen)
        pittore.setBrush(self.palette().mid())
        pittore.drawRoundedRect(binario, 3, 3)
        fatto = QRectF(
            binario.left(), binario.top(), self._x(self._valore) - binario.left(), binario.height()
        )
        pittore.setBrush(self.palette().highlight())
        pittore.drawRoundedRect(fatto, 3, 3)

        stato = self._stato()
        if self._fondo is None or self._fondo[0] != stato:
            self._fondo = (stato, self._disegna_fondo(centro))
            self.fondi_disegnati += 1
        pittore.drawPixmap(0, 0, self._fondo[1])

        x = self._x(self._valore)
        pittore.setPen(QPen(COLORE_CURSORE, 2))
        pittore.drawLine(QPointF(x, 1), QPointF(x, self.height() - 1))
        pittore.setBrush(COLORE_CURSORE)
        pittore.drawPolygon(QPolygonF([QPointF(x - 5, 0), QPointF(x + 5, 0), QPointF(x, 6)]))

    def _stato(self) -> tuple:
        """Tutto ciò da cui dipende il fondo: se è uguale, resta quello già disegnato."""
        return (
            self.analisi.revisione_dei_tempi, self.analisi.id_video, self.width(), self.height(),
            self.devicePixelRatioF(), self._minimo, self._massimo, self.fonte_appoggi,
            tuple(self.tracce), tuple(self.fotocellule), self.corpo, tuple(self.arti), self.fermo,
            self._presa_camera, self._presa_fotocellule, self._scorrimento_s,
            tuple(self.corsie), self.corsie_aperte, self._prima_corsia, self.con_fascia,
            self._tratti_in_modifica,
            None if self.riquadro is None else self.riquadro.chiave,
            tuple(self.analisi.immagini_chiave()) if self.con_fascia else (),
        )  # fmt: skip

    def _disegna_fondo(self, centro: float) -> QPixmap:
        """Fasce degli appoggi, tracce di camere e fotocellule, segni degli eventi: su fondo trasparente,
        sopra il binario e il tratto percorso."""
        scala = self.devicePixelRatioF()
        fondo = QPixmap(round(self.width() * scala), round(self.height() * scala))
        fondo.setDevicePixelRatio(scala)
        fondo.fill(Qt.GlobalColor.transparent)
        pittore = QPainter(fondo)
        pittore.setRenderHint(QPainter.RenderHint.Antialiasing)
        pittore.setFont(self.font())
        if self.fermo is not None:
            x0, x1 = self._x_dai_secondi(self.fermo[0]), self._x_dai_secondi(self.fermo[1])
            fascia = QColor(COLORE_FERMO)
            fascia.setAlpha(190)
            pittore.setPen(Qt.PenStyle.NoPen)
            pittore.setBrush(fascia)
            pittore.drawRoundedRect(QRectF(x0, centro - 6, max(x1 - x0, 3.0), 12), 2, 2)
        self._disegna_colonna(pittore)
        if self.fonte_appoggi != "nessuna":
            self._disegna_appoggi(pittore)
        if self.corpo is not None:
            self._disegna_corpo(pittore)
        if self.arti:
            self._disegna_arti(pittore)
        if self.tracce:
            self._disegna_camere(pittore)
        if self.fotocellule:
            self._disegna_fotocellule(pittore)
        if self.con_fascia:
            self._disegna_fascia(pittore)
        if self.corsie:
            self._disegna_corsie(pittore)
        # Con le fasce accese un contatto o uno stacco è l'estremo della sua fascia. Quello a cui manca il
        # compagno non ha nessuna fascia: il suo segno resta, altrimenti sembrerebbe perso.
        fasce_dagli_eventi = self.fonte_appoggi in ("eventi", "entrambi")
        fuori = self.analisi.eventi_fuori_dalle_fasce() if fasce_dagli_eventi else {}
        for indice, etichette in sorted(self.segni().items()):
            x = self._x(indice)
            for etichetta in etichette:
                # Solo destro e sinistro hanno una fascia: «stacco dal blocco dietro» no, e il segno resta.
                di_un_piede = etichetta_standard(etichetta) in ETICHETTE_EVENTI
                if fasce_dagli_eventi and di_un_piede and (indice, etichetta) not in fuori:
                    continue
                colore = colore_evento(etichetta)
                alto = colore == COLORE_MOMENTO
                pittore.setPen(QPen(colore, 2 if alto else 1.5))
                pittore.drawLine(QPointF(x, centro + 6), QPointF(x, 2 if alto else centro - 7))
        pittore.end()
        return fondo

    def _disegna_appoggi(self, pittore: QPainter) -> None:
        fasi = self.analisi.fasi_di_appoggio(self.fonte_appoggi)
        altezza = self._altezza_riga()
        for riga, (lato, fonte) in enumerate(self._righe()):
            y = self._y_riga(riga)
            colore = colore_lato(lato)
            fondo = QColor(colore)
            fondo.setAlpha(35)
            pittore.setPen(Qt.PenStyle.NoPen)
            pittore.setBrush(fondo)
            pittore.drawRect(QRectF(self.sinistra, y, self.larga, altezza))
            for fase in fasi:
                if fase.lato != lato or fase.fonte != fonte:
                    continue
                x0, x1 = self._x_dai_secondi(fase.inizio_s), self._x_dai_secondi(fase.fine_s)
                rettangolo = QRectF(x0, y, max(x1 - x0, 1.5), altezza)
                if fonte == "imu":  # proposte: tratteggiate (più chiare se incerte)
                    tratteggio = QColor(colore)
                    tratteggio.setAlpha(110 if fase.incerto else 255)
                    pittore.setBrush(QBrush(tratteggio, Qt.BrushStyle.BDiagPattern))
                    pittore.setPen(QPen(tratteggio, 1))
                else:
                    pittore.setBrush(colore)
                    pittore.setPen(Qt.PenStyle.NoPen)
                pittore.drawRect(rettangolo)

    def _disegna_arti(self, pittore: QPainter) -> None:
        """Una corsia per arto (tavola AT3): una riga sottile del colore del lato dove lo scheletro c'è,
        tratteggiata dove è dedotto (la rete non lo vede), arancione dove un punto sicuro della rete è lontano
        dallo scheletro: da guardare."""
        destra = self.width() - MARGINE_PX
        for numero, corsia in enumerate(self.arti):
            y = self._y_arti() + numero * (ALTEZZA_ARTO + 2)
            lato = QColor(colore_lato(corsia.arto.rpartition(" ")[2]))
            primo, ultimo = corsia.presenti
            x0, x1 = max(self._x(primo - 0.5), self.sinistra), min(self._x(ultimo + 0.5), destra)
            pittore.setPen(Qt.PenStyle.NoPen)
            pittore.setBrush(QColor(255, 255, 255, 14))
            pittore.drawRect(QRectF(x0, y, max(x1 - x0, 1.0), ALTEZZA_ARTO))
            linea = QColor(lato)
            linea.setAlpha(140)
            pittore.setBrush(linea)
            pittore.drawRect(QRectF(x0, y + ALTEZZA_ARTO / 2 - 1, max(x1 - x0, 1.0), 2))
            for a, b, stato in corsia.tratti:
                x0, x1 = max(self._x(a - 0.5), self.sinistra), min(self._x(b + 0.5), destra)
                rettangolo = QRectF(x0, y, max(x1 - x0, 1.5), ALTEZZA_ARTO)
                if stato == "dedotto":
                    pittore.setPen(Qt.PenStyle.NoPen)
                    pittore.setBrush(QColor(42, 42, 42))
                    pittore.drawRect(rettangolo)
                    pittore.setBrush(QBrush(QColor(COLORE_STIMATO), Qt.BrushStyle.BDiagPattern))
                    pittore.drawRect(rettangolo)
                else:
                    arancione = QColor(COLORE_TUO)
                    arancione.setAlpha(90)
                    pittore.setBrush(arancione)
                    pittore.setPen(QPen(QColor(COLORE_TUO), 1))
                    pittore.drawRect(rettangolo)

    def _disegna_corpo(self, pittore: QPainter) -> None:
        y = self._y_corpo()
        pittore.setPen(Qt.PenStyle.NoPen)
        pittore.setBrush(QColor(255, 255, 255, 18))
        pittore.drawRect(QRectF(self.sinistra, y, self.larga, ALTEZZA_CORPO))
        for primo, ultimo, incerto in self.corpo.tratti:
            x0, x1 = self._x(primo - 0.5), self._x(ultimo + 0.5)
            x0, x1 = max(x0, self.sinistra), min(x1, self.width() - MARGINE_PX)
            colore = QColor(COLORE_STIMATO if incerto else COLORE_AUTOMATICO)
            colore.setAlpha(150 if incerto else 210)
            pittore.setBrush(colore)
            pittore.drawRect(QRectF(x0, y, max(x1 - x0, 1.0), ALTEZZA_CORPO))
        pittore.setBrush(COLORE_DA_CONTROLLARE)
        for primo, ultimo in self.corpo.dubbi:
            x0, x1 = self._x(primo - 0.5), self._x(ultimo + 0.5)
            larghezza = max(x1 - x0, 3.0)
            pittore.drawRect(QRectF((x0 + x1 - larghezza) / 2, y - 1, larghezza, ALTEZZA_CORPO + 2))
        centro = y + ALTEZZA_CORPO / 2
        if len(self.corpo.tuoi) > ROMBI_MASSIMI:
            pittore.setPen(QPen(COLORE_TUO, 1))
            for indice in self.corpo.tuoi:
                pittore.drawLine(QPointF(self._x(indice), y), QPointF(self._x(indice), y + ALTEZZA_CORPO))
            return
        pittore.setPen(QPen(QColor(0, 0, 0), 1))
        pittore.setBrush(COLORE_TUO)
        for indice in self.corpo.tuoi:
            x = self._x(indice)
            pittore.drawPolygon(
                QPolygonF(
                    [
                        QPointF(x, centro - 4),
                        QPointF(x + 4, centro),
                        QPointF(x, centro + 4),
                        QPointF(x - 4, centro),
                    ]
                )
            )

    def _disegna_camere(self, pittore: QPainter) -> None:
        tempi = self.analisi.secondi_dei_frame()
        t0, t1 = float(tempi[0]), float(tempi[-1])
        pittore.setFont(QFont(self.font().family(), 8))
        for n, traccia in enumerate(self.tracce):
            y = self._y_camere() + n * (ALTEZZA_TRACCIA_CAMERA + 2)
            pittore.setPen(Qt.PenStyle.NoPen)
            pittore.setBrush(QColor(255, 255, 255, 18))
            pittore.drawRect(QRectF(self.sinistra, y, self.larga, ALTEZZA_TRACCIA_CAMERA))
            trascinata = self._presa_camera is not None and self._presa_camera[0] == traccia.id_video
            spostamento = self._scorrimento_s if trascinata and self._scorrimento_s is not None else 0.0
            inizio, fine = traccia.inizio_s + spostamento, traccia.fine_s + spostamento
            attiva = traccia.id_video == self.analisi.id_video
            if attiva:
                colore = QColor(self.palette().highlight().color())
            else:
                colore = QColor(130, 130, 150) if traccia.sincronizzata else QColor(230, 150, 60)
            colore.setAlpha(170)
            x0, x1 = self._x_dai_secondi(max(inizio, t0)), self._x_dai_secondi(min(fine, t1))
            if fine >= t0 and inizio <= t1:
                pittore.setBrush(colore)
                pittore.drawRoundedRect(QRectF(x0, y, max(x1 - x0, 2.0), ALTEZZA_TRACCIA_CAMERA), 3, 3)
            pittore.setBrush(Qt.BrushStyle.NoBrush)
            for secondi, etichetta in traccia.eventi:
                secondi += spostamento
                if t0 <= secondi <= t1:
                    x = self._x_dai_secondi(secondi)
                    pittore.setPen(QPen(colore_evento(etichetta), 1.5))
                    pittore.drawLine(QPointF(x, y + 2), QPointF(x, y + ALTEZZA_TRACCIA_CAMERA - 2))
            testo = "◂ " if inizio < t0 else ""
            if trascinata and self._scorrimento_s is not None:
                testo += f"{self._scorrimento_s * 1000:+.0f} ms "
            if fine > t1:
                testo += "▸"
            if testo:
                sinistra = min(max(x0, self.sinistra), self.width() - MARGINE_PX - 60) + 4
                pittore.setPen(QColor(255, 255, 255))
                pittore.drawText(QPointF(sinistra, y + ALTEZZA_TRACCIA_CAMERA - 3.5), testo)
            if attiva:
                pittore.setPen(QPen(COLORE_CURSORE, 1))
                pittore.drawRect(QRectF(self.sinistra, y, self.larga, ALTEZZA_TRACCIA_CAMERA))

    def _disegna_fotocellule(self, pittore: QPainter) -> None:
        tempi = self.analisi.secondi_dei_frame()
        t0, t1 = float(tempi[0]), float(tempi[-1])
        pittore.setFont(QFont(self.font().family(), 8))
        for n, traccia in enumerate(self.fotocellule):
            y = self._y_fotocellule() + n * (ALTEZZA_TRACCIA_CAMERA + 2)
            fondo = QColor(COLORE_FOTOCELLULE if traccia.sincronizzata else QColor(230, 150, 60))
            fondo.setAlpha(28)
            pittore.setPen(Qt.PenStyle.NoPen)
            pittore.setBrush(fondo)
            pittore.drawRect(QRectF(self.sinistra, y, self.larga, ALTEZZA_TRACCIA_CAMERA))
            pittore.setBrush(Qt.BrushStyle.NoBrush)
            trascinata = (
                self._presa_fotocellule is not None and self._presa_fotocellule[0] == traccia.id_sorgente
            )
            spostamento = self._scorrimento_s if trascinata and self._scorrimento_s is not None else 0.0
            porte = [(s + spostamento, nome) for s, nome in traccia.porte]
            dentro = [(s, nome) for s, nome in porte if t0 <= s <= t1]
            if len(dentro) > 1:  # la corsa, dal via (o dal primo passaggio visibile) all'ultimo
                pittore.setPen(QPen(COLORE_FOTOCELLULE, 2))
                centro = y + ALTEZZA_TRACCIA_CAMERA / 2
                xs = [self._x_dai_secondi(s) for s, _ in dentro]
                pittore.drawLine(QPointF(xs[0], centro), QPointF(xs[-1], centro))
            testo_colore = self.palette().text().color()  # leggibile sul fondo chiaro o scuro
            for s, nome in dentro:
                x = self._x_dai_secondi(s)
                pittore.setPen(QPen(COLORE_FOTOCELLULE, 2))
                pittore.drawLine(QPointF(x, y), QPointF(x, y + ALTEZZA_TRACCIA_CAMERA))
                pittore.setPen(testo_colore)
                etichetta = "via ⚠" if nome == "via" and not traccia.sincronizzata else nome
                pittore.drawText(QPointF(x + 3, y + ALTEZZA_TRACCIA_CAMERA - 3.5), etichetta)
            testo = "◂ " if porte and porte[0][0] < t0 else ""
            if trascinata and self._scorrimento_s is not None:
                testo += f"{self._scorrimento_s * 1000:+.0f} ms "
            if porte and porte[-1][0] > t1:
                testo += "▸"
            if not testo:
                continue
            # Dove c'è posto: prima del via o dopo l'ultima porta.
            larghezza = QFontMetricsF(pittore.font()).horizontalAdvance(testo) + 6
            sinistra = None
            if not dentro or self._x_dai_secondi(dentro[0][0]) > self.sinistra + larghezza:
                sinistra = self.sinistra + 3
            elif self._x_dai_secondi(dentro[-1][0]) + 40 < self.width() - MARGINE_PX - larghezza:
                sinistra = self.width() - MARGINE_PX - larghezza
            if sinistra is not None:
                pittore.setPen(testo_colore)
                pittore.drawText(QPointF(sinistra, y + ALTEZZA_TRACCIA_CAMERA - 3.5), testo)

    def _disegna_fascia(self, pittore: QPainter) -> None:
        """La corsia delle immagini chiave: un quadratino per frame con eventi, pieno se va nella fascia."""
        y = self._y_fascia()
        pittore.setPen(Qt.PenStyle.NoPen)
        pittore.setBrush(QColor(30, 30, 30))
        pittore.drawRect(QRectF(self.sinistra, y, self.larga, ALTEZZA_CORSIA))
        for indice in self.segni():
            x = self._x(indice)
            dentro = self.analisi.nella_fascia(indice)
            pittore.setPen(QPen(COLORE_FASCIA if dentro else QColor(120, 120, 120), 1.2))
            pittore.setBrush(COLORE_FASCIA if dentro else Qt.BrushStyle.NoBrush)
            pittore.drawRect(QRectF(x - 4, y + ALTEZZA_CORSIA / 2 - 4, 8, 8))

    def _disegna_corsie(self, pittore: QPainter) -> None:
        """Le cose sul video: le barre di quando si vedono."""
        tempi = self.analisi.secondi_dei_frame()
        nascoste = len(self.corsie) - len(self.corsie_mostrate())
        if nascoste:
            pittore.setFont(self._carattere(11))
            pittore.setPen(self._testo_tenue())
            pittore.drawText(
                QRectF(self.sinistra, self._y_gruppo(), self.larga, ALTEZZA_CORSIA),
                Qt.AlignmentFlag.AlignVCenter,
                "1 senza riga: clic per vederla"
                if nascoste == 1
                else f"{nascoste} senza riga: clic per vederle",
            )
        for n, corsia in enumerate(self.corsie_in_vista()):
            y = self._y_corsie() + n * (ALTEZZA_CORSIA + 2)
            pittore.setPen(Qt.PenStyle.NoPen)
            pittore.setBrush(QColor(30, 30, 30))
            pittore.drawRect(QRectF(self.sinistra, y, self.larga, ALTEZZA_CORSIA))
            colore = QColor(corsia.colore)
            in_modifica = (
                self._tratti_in_modifica is not None and self._tratti_in_modifica[0] == corsia.chiave
            )
            if corsia.modo == SEMPRE and not in_modifica:
                colore.setAlpha(90)
                pittore.setBrush(colore)
                x0, x1 = self._x_dai_secondi(float(tempi[0])), self._x_dai_secondi(float(tempi[-1]))
                pittore.drawRoundedRect(QRectF(x0, y + 2, max(x1 - x0, 2.0), ALTEZZA_CORSIA - 4), 3, 3)
            else:
                colore.setAlpha(210)
                pittore.setBrush(colore)
                for da, a in self._tratti_mostrati(corsia):
                    if a < tempi[0] or da > tempi[-1]:
                        continue  # un tratto di un'altra camera, fuori da questa: non si disegna (e resta)
                    x0, x1 = self._x_dai_secondi(da), self._x_dai_secondi(a)
                    pittore.drawRoundedRect(QRectF(x0, y + 2, max(x1 - x0, 2.0), ALTEZZA_CORSIA - 4), 3, 3)

    # ------------------------------------------------------------------- la colonna dei nomi

    def _testo_tenue(self) -> QColor:
        tenue = QColor(self.palette().text().color())
        tenue.setAlpha(150)
        return tenue

    def _disegna_colonna(self, pittore: QPainter) -> None:
        """A sinistra il nome di ogni riga; per le cose sul video anche il bottone con la loro regola."""
        chiaro, tenue = self.palette().text().color(), self._testo_tenue()
        fine = self.colonna - 4.0

        def nome(testo: str, y: float, alta: float, colore=chiaro, pixel: int = 11, a: float = fine) -> None:
            carattere = self._carattere(pixel)
            largo = max(0.0, a - MARGINE_PX)
            corto = QFontMetricsF(carattere).elidedText(testo, Qt.TextElideMode.ElideRight, largo)
            pittore.setFont(carattere)
            pittore.setPen(colore)
            pittore.drawText(QRectF(MARGINE_PX, y, largo, alta), Qt.AlignmentFlag.AlignVCenter, corto)

        nome("Linea del tempo", 2, ALTEZZA_SEMPLICE - 2, pixel=12, a=self.cosa_vedere.x() - 6.0)
        righe = self._righe()
        if righe:
            alta = len(righe) * (self._altezza_riga() + 1)
            nome(f"appoggi e voli · {FONTI[self.fonte_appoggi]}", ALTEZZA_SEMPLICE, alta)
        if self.corpo is not None:
            nome("punti riconosciuti", self._y_corpo() - 2, ALTEZZA_CORPO + 4, tenue, 10)
        for n, arto in enumerate(self.arti):
            y = self._y_arti() + n * (ALTEZZA_ARTO + 2)
            nome(arto.arto, y - 1, ALTEZZA_ARTO + 2, colore_lato(arto.arto.rpartition(" ")[2]), 10)
        for n, traccia in enumerate(self.tracce):
            y = self._y_camere() + n * (ALTEZZA_TRACCIA_CAMERA + 2)
            testo = traccia.nome.split(" · ")[0] + (" · riferimento" if traccia.riferimento else "")
            nome(testo + ("" if traccia.sincronizzata else " ⚠"), y, ALTEZZA_TRACCIA_CAMERA)
        for n, traccia in enumerate(self.fotocellule):
            y = self._y_fotocellule() + n * (ALTEZZA_TRACCIA_CAMERA + 2)
            nome("fotocellule" + ("" if traccia.sincronizzata else " ⚠"), y, ALTEZZA_TRACCIA_CAMERA)
        if self.con_fascia:
            nome("immagini chiave", self._y_fascia(), ALTEZZA_CORSIA)
        if not self.corsie:
            return
        quante = f"{len(self.corsie)} {'cosa' if len(self.corsie) == 1 else 'cose'}"
        freccia = "▾" if self.corsie_aperte else "▸"
        nome(f"{freccia} sul video · {quante}", self._y_gruppo(), ALTEZZA_CORSIA, tenue)
        for n, corsia in enumerate(self.corsie_in_vista()):
            y = self._y_corsie() + n * (ALTEZZA_CORSIA + 2)
            bottone = self._riquadro_regola(corsia, y)
            nome(corsia.titolo, y, ALTEZZA_CORSIA, a=bottone.left() - 6)
            aperta = self.riquadro is not None and self.riquadro.chiave == corsia.chiave
            pittore.setPen(QPen(COLORE_FASCIA if aperta else QColor(74, 74, 74), 1))
            pittore.setBrush(QColor(58, 42, 16) if aperta else QColor(36, 36, 36))
            pittore.drawRoundedRect(bottone.adjusted(0.5, 0.5, -0.5, -0.5), 7, 7)
            carattere = self._carattere(10)
            pittore.setFont(carattere)
            pittore.setPen(QColor(255, 217, 160) if aperta else QColor(207, 207, 207))
            dentro = bottone.adjusted(7, 0, -7, 0)
            scritta = QFontMetricsF(carattere).elidedText(
                corsia.scritta, Qt.TextElideMode.ElideMiddle, dentro.width() + 1
            )
            pittore.drawText(dentro, Qt.AlignmentFlag.AlignCenter, scritta)

    def fase_sotto(self, x: float, y: float) -> tuple[FaseAppoggio, tuple[float, float] | None] | None:
        """La fascia di appoggio sotto il puntatore e il volo che la segue, se c'è."""
        righe = self._righe()
        if not righe or y < ALTEZZA_SEMPLICE:
            return None
        riga = int((y - ALTEZZA_SEMPLICE) // (self._altezza_riga() + 1))
        if not 0 <= riga < len(righe):
            return None
        lato, fonte = righe[riga]
        fasi = [f for f in self.analisi.fasi_di_appoggio(self.fonte_appoggi) if f.fonte == fonte]
        for fase in fasi:
            inizio, fine = self._x_dai_secondi(fase.inizio_s), self._x_dai_secondi(fase.fine_s)
            if fase.lato == lato and inizio - 2 <= x <= fine + 2:
                volo = next((v for v in self.analisi.voli(fasi) if abs(v[0] - fase.fine_s) < 1e-9), None)
                return fase, volo
        return None

    # ------------------------------------------------------------------- mouse

    def _porta_a(self, x: float, y: float = 0.0) -> None:
        dubbio = self.dubbio_sotto(x, y)
        if dubbio is not None:  # un clic sul giallo porta dove il tratto comincia
            self.setValue(dubbio[0])
            return
        sotto = self.fase_sotto(x, y)
        if sotto is not None:  # un clic su una fascia porta al suo contatto
            tempi = self.analisi.secondi_dei_frame()
            self.setValue(int(np.searchsorted(tempi, sotto[0].inizio_s - 1e-9)))
            return
        segno = self.segno_vicino(x)
        self.setValue(segno if segno is not None else self._indice(x))

    def _applica_trascinamento(self) -> None:
        if self._x_trascinata is not None:
            x, self._x_trascinata = self._x_trascinata, None
            self.setValue(self._indice(x))

    def wheelEvent(self, evento: QWheelEvent) -> None:
        """Come sul video: frame avanti e indietro, dieci con Maiusc. Sui nomi delle cose sul video, quando
        sono troppe, scorre le loro corsie."""
        passi, self._rotella = passi_della_rotella(evento, self._rotella)
        dove = evento.position()
        if self.scorri.maximum() > 0 and dove.x() < self.colonna and dove.y() >= self._y_gruppo():
            self.scorri.setValue(self._prima_corsia + passi)
        elif passi:
            self.setValue(self._valore + passi)

    def mousePressEvent(self, evento: QMouseEvent) -> None:
        x, y = evento.position().x(), evento.position().y()
        corsia = self.corsia_sotto(y)
        if evento.button() == Qt.MouseButton.RightButton:
            if corsia is not None:
                self._destro_sulla_corsia(corsia, x, evento.globalPosition().toPoint())
            elif self.nella_corsia_della_fascia(y):
                self._menu_della_fascia(evento.globalPosition().toPoint())
            return
        if evento.button() != Qt.MouseButton.LeftButton:
            return
        # Aperto un riquadro alla pressione, il rilascio va a lui: quello che era rimasto preso si lascia qui.
        self._premuto_fuori_dal_binario = False
        self._presa_tratto = self._tratti_in_modifica = self._regola_in_modifica = None
        if x < self.colonna:
            self._premuto_fuori_dal_binario = True  # sui nomi non si scorre il video
            self._clic_sul_nome(y)
            return
        if self.nella_corsia_della_fascia(y):
            self._premuto_fuori_dal_binario = True  # trascinando qui non si sposta la testina
            segno = self.segno_vicino(x)
            if segno is not None and self.al_fascia is not None:
                self.al_fascia(segno)
            return
        if self.sul_gruppo(y):
            self._premuto_fuori_dal_binario = True
            self.apri_le_corsie(not self.corsie_aperte)
            return
        if corsia is not None:
            partenza = list(corsia.tratti) if corsia.modo != SEMPRE else []
            self._presa_tratto = {
                "chiave": corsia.chiave, "x": x, "tratti": partenza, "come": None,
                "regola": corsia.quando if corsia.modo == INTORNO else None,
            }  # fmt: skip
            return
        camera = self.camera_sotto(evento.position().y())
        if camera is not None:
            self._presa_camera, self._scorrimento_s = (camera.id_video, evento.position().x()), None
            return
        fotocellule = self.fotocellule_sotto(evento.position().y())
        if fotocellule is not None:
            self._presa_fotocellule = (fotocellule.id_sorgente, evento.position().x())
            self._scorrimento_s = None
            return
        self._porta_a(evento.position().x(), evento.position().y())

    def mouseReleaseEvent(self, evento: QMouseEvent) -> None:
        if evento.button() == Qt.MouseButton.LeftButton and self._premuto_fuori_dal_binario:
            self._premuto_fuori_dal_binario = False
            return
        if evento.button() == Qt.MouseButton.LeftButton and self._presa_tratto is not None:
            presa, self._presa_tratto = self._presa_tratto, None
            modificati, self._tratti_in_modifica = self._tratti_in_modifica, None
            regola, self._regola_in_modifica = self._regola_in_modifica, None
            if presa["come"] is None:  # un clic, non un trascinamento: si va lì
                self._porta_a(evento.position().x())
            elif presa["regola"] is not None:
                if regola is not None and regola != presa["regola"] and self.al_regola is not None:
                    QTimer.singleShot(0, lambda: self.al_regola(presa["chiave"], regola))
            elif modificati is not None and self.al_tratti is not None:
                chiave, tratti = modificati
                QTimer.singleShot(0, lambda: self.al_tratti(chiave, list(tratti)))
            self.update()
            return
        if evento.button() == Qt.MouseButton.LeftButton and self._x_trascinata is not None:
            self._timer_trascina.stop()
            self._applica_trascinamento()  # l'ultimo movimento ancora in attesa vale subito
        if evento.button() == Qt.MouseButton.LeftButton and self._presa_fotocellule is not None:
            (id_sorgente, x), scorrimento = self._presa_fotocellule, self._scorrimento_s
            self._presa_fotocellule = self._scorrimento_s = None
            self.update()
            if scorrimento is not None and self.al_sposta_fotocellule is not None:
                QTimer.singleShot(0, lambda: self.al_sposta_fotocellule(id_sorgente, scorrimento))
                return
            traccia = next((t for t in self.fotocellule if t.id_sorgente == id_sorgente), None)
            porta = None if traccia is None else self._porta_vicina(traccia, x)
            if porta is not None:  # al primo frame dopo il passaggio
                tempi = self.analisi.secondi_dei_frame()
                self.setValue(int(np.searchsorted(tempi, porta[0] - 1e-9)))
            return
        if evento.button() != Qt.MouseButton.LeftButton or self._presa_camera is None:
            return
        id_video, scorrimento = self._presa_camera[0], self._scorrimento_s
        self._presa_camera = self._scorrimento_s = None
        self.update()
        # Dopo l'evento: scegliere una camera ricostruisce la finestra, anche questa linea.
        if scorrimento is not None and self.al_sposta_camera is not None:
            QTimer.singleShot(0, lambda: self.al_sposta_camera(id_video, scorrimento))
        elif id_video != self.analisi.id_video and self.al_scegli_camera is not None:
            QTimer.singleShot(0, lambda: self.al_scegli_camera(id_video))

    def _testo_camera(self, traccia: TracciaCamera) -> str:
        if traccia.riferimento:
            stato = "riferimento dei tempi: si spostano le altre camere rispetto a lei"
        elif traccia.sincronizzata:
            stato = "sincronizzata · trascina per farla scorrere (sincronizzazione a mano)"
        else:
            stato = "⚠ da sincronizzare: trascinala fino a far coincidere un evento, o usa Camere…"
        azione = "" if traccia.id_video == self.analisi.id_video else "\nclic: lavora su questa camera"
        return f"{traccia.nome}\n{stato}{azione}"

    def mouseMoveEvent(self, evento: QMouseEvent) -> None:
        if self._presa_tratto is not None and evento.buttons() & Qt.MouseButton.LeftButton:
            self._trascina_tratto(evento.position().x())
            return
        if self._premuto_fuori_dal_binario and evento.buttons() & Qt.MouseButton.LeftButton:
            return
        if self._presa_fotocellule is not None and evento.buttons() & Qt.MouseButton.LeftButton:
            spostamento = evento.position().x() - self._presa_fotocellule[1]
            if self._scorrimento_s is not None or abs(spostamento) > SOGLIA_SCORRIMENTO_PX:
                self._scorrimento_s = spostamento * self._secondi_per_pixel()
                self.update()
            return
        if self._presa_camera is not None and evento.buttons() & Qt.MouseButton.LeftButton:
            traccia = next((t for t in self.tracce if t.id_video == self._presa_camera[0]), None)
            spostamento = evento.position().x() - self._presa_camera[1]
            mossa = self._scorrimento_s is not None or abs(spostamento) > SOGLIA_SCORRIMENTO_PX
            if traccia is not None and not traccia.riferimento and mossa:
                self._scorrimento_s = spostamento * self._secondi_per_pixel()
                self.update()
            return
        if evento.buttons() & Qt.MouseButton.LeftButton:
            # Tanti movimenti nello stesso giro di eventi (mouse veloci) valgono come l'ultimo.
            self._x_trascinata = evento.position().x()
            if not self._timer_trascina.isActive():
                self._timer_trascina.start()
            return
        corsia = self.corsia_sotto(evento.position().y())
        if corsia is not None:
            come = (
                "trascina una barra o i suoi bordi: cambia per tutte le volte insieme"
                if corsia.modo == INTORNO
                else "trascina: fa un tratto, o sposta e allunga quello sotto"
            )
            testo = (
                f"{corsia.titolo}: si vede {corsia.scritta.removesuffix(' ▾')}\n{come}\n"
                "clic sul nome o tasto destro: quando si vede, e toglila dal video"
            )
            QToolTip.showText(evento.globalPosition().toPoint(), testo, self)
            return
        if self.nella_corsia_della_fascia(evento.position().y()):
            testo = (
                "immagini chiave: quelle piene vanno nella fascia sotto il video esportato\n"
                "clic su un evento: lo mette o lo toglie · tasto destro: tutti i contatti, i momenti chiave…"
            )
            QToolTip.showText(evento.globalPosition().toPoint(), testo, self)
            return
        camera = self.camera_sotto(evento.position().y())
        if camera is not None:
            QToolTip.showText(evento.globalPosition().toPoint(), self._testo_camera(camera), self)
            return
        fotocellule = self.fotocellule_sotto(evento.position().y())
        if fotocellule is not None:
            stato = (
                "agganciate al video"
                if fotocellule.sincronizzata
                else "⚠ da sincronizzare: aggancia una porta (Segnali → Fotocellule…) o trascina la traccia"
            )
            testo = f"fotocellule · {stato}\nclic su una porta: al passaggio · trascina: falle scorrere"
            QToolTip.showText(evento.globalPosition().toPoint(), testo, self)
            return
        arto = self.arto_sotto(evento.position().y())
        if arto is not None:
            indice = self._indice(evento.position().x())
            stato = next((s for a, b, s in arto.tratti if a <= indice <= b), None)
            dove = {
                "dedotto": "dedotto: la rete non lo vede, lo scheletro va dal prima al dopo",
                "lontano": "la rete lo vede lontano dallo scheletro: da guardare",
            }
            cosa = dove.get(stato, "scheletro e rete d'accordo")
            testo = f"{arto.arto} · {cosa} · fotogramma {indice + 1}\nclic: vai lì"
            QToolTip.showText(evento.globalPosition().toPoint(), testo, self)
            return
        y_corpo = self._y_corpo()
        if self.corpo is not None and y_corpo - 2 <= evento.position().y() <= y_corpo + ALTEZZA_CORPO + 2:
            dubbio = self.dubbio_sotto(evento.position().x(), evento.position().y())
            testo = f"Punti del corpo riconosciuti in automatico ({self.corpo.modello or 'rete'})"
            if dubbio is not None:
                testo += f"\ntratto da controllare, dal {dubbio[0] + 1} al {dubbio[1] + 1} · clic: vai lì"
            elif self.corpo.dubbi:
                testo += f"\n{len(self.corpo.dubbi)} tratti da controllare, in giallo"
            QToolTip.showText(evento.globalPosition().toPoint(), testo, self)
            return
        sotto = self.fase_sotto(evento.position().x(), evento.position().y())
        if sotto is not None:
            fase, volo = sotto
            testo = f"appoggio {fase.lato}: {(fase.fine_s - fase.inizio_s) * 1000:.0f} ms"
            if fase.fonte == "imu":
                testo += " (IMU, incerto)" if fase.incerto else " (IMU)"
            else:
                testo += " (eventi)"
            if volo is not None:
                testo += f" · volo dopo: {(volo[1] - volo[0]) * 1000:.0f} ms"
            QToolTip.showText(evento.globalPosition().toPoint(), testo, self)
            return
        segno = self.segno_vicino(evento.position().x())
        if segno is None and self.fermo_sotto(evento.position().x(), evento.position().y()):
            testo = "fermo in piedi: da qui i sensori si contano dritti · per cambiarlo, «Azzera qui»"
            QToolTip.showText(evento.globalPosition().toPoint(), testo, self)
            return
        if segno is None:
            QToolTip.hideText()
            return
        testo = f"frame {segno + 1}: " + ", ".join(self.segni()[segno])
        QToolTip.showText(evento.globalPosition().toPoint(), testo, self)

    # ------------------------------------------------------------------- le corsie delle misure

    def _trascina_tratto(self, x: float) -> None:
        """Trascinando su una corsia: un tratto nuovo, o quello sotto spostato o allungato."""
        presa = self._presa_tratto
        if presa["come"] is None:
            if abs(x - presa["x"]) <= SOGLIA_SCORRIMENTO_PX:
                return
            presa["come"], presa["quale"] = self._che_cosa_si_prende(presa["x"], x, presa["tratti"])
        if presa["regola"] is not None:
            self._trascina_intorno(presa, x)
            return
        tempi = self.analisi.secondi_dei_frame()
        primo, ultimo = float(tempi[0]), float(tempi[-1])
        partenza, adesso = self._secondi(presa["x"]), self._secondi(x)
        tratti = [tuple(tr) for tr in presa["tratti"]]  # gli altri tratti (anche di altre camere) restano
        if presa["come"] == "nuovo":
            tratti.append((min(partenza, adesso), max(partenza, adesso)))
        else:
            da, a = tratti[presa["quale"]]
            if presa["come"] == "inizio":
                da = min(max(adesso, primo), a - 1e-3)
            elif presa["come"] == "fine":
                a = max(min(adesso, ultimo), da + 1e-3)
            else:
                # Un tratto che sporge già dal video non ci torna dentro da solo.
                spostamento = min(max(adesso - partenza, min(0.0, primo - da)), max(0.0, ultimo - a))
                da, a = da + spostamento, a + spostamento
            tratti[presa["quale"]] = (da, a)
        pronti = tuple(sorted(tr for tr in tratti if tr[1] > tr[0]))
        self._tratti_in_modifica = (presa["chiave"], pronti)
        self.update()

    def _che_cosa_si_prende(
        self, premuto: float, adesso: float, tratti: list[tuple[float, float]]
    ) -> tuple[str, int | None]:
        """Quale tratto, e se l'inizio, la fine o tutto. Di una barra stretta i due bordi sono uno sull'altro:
        decide da che parte si è premuto, o verso dove si tira."""
        tempi = self.analisi.secondi_dei_frame()
        vicini = []
        for n, (da, a) in enumerate(tratti):
            if a < tempi[0] or da > tempi[-1]:
                continue  # di un'altra camera: qui non si prende
            x0 = self._x_dai_secondi(da)
            x1 = max(self._x_dai_secondi(a), x0 + 2.0)
            vicini.append((max(x0 - premuto, premuto - x1, 0.0), n, x0, x1))
        distanza, quale, x0, x1 = min(vicini, default=(np.inf, None, 0.0, 0.0))
        if distanza > BORDO_TRATTO_PX:
            return "nuovo", None
        if x1 - x0 < 2 * BORDO_TRATTO_PX and x0 <= premuto <= x1:
            return ("fine" if adesso > premuto else "inizio"), quale
        dall_inizio, dalla_fine = abs(premuto - x0), abs(premuto - x1)
        if min(dall_inizio, dalla_fine) > BORDO_TRATTO_PX:
            return "sposta", quale
        return ("inizio" if dall_inizio < dalla_fine else "fine"), quale

    def _trascina_intorno(self, presa: dict, x: float) -> None:
        """«Intorno a»: si spostano i bordi in fotogrammi, uguali per tutte le volte che l'evento torna. In un
        punto senza barre non succede niente: la regola non si perde per un trascinamento."""
        regola = presa["regola"]
        passo = self.analisi.passo_della_regola(regola)
        if presa["come"] == "nuovo" or passo <= 0:
            return
        passi = round((self._secondi(x) - self._secondi(presa["x"])) / passo)
        prima, dura = regola.prima, regola.dura
        if presa["come"] == "fine":
            dura = max(1, dura + passi)
        else:
            prima = max(0, prima - passi)
            if presa["come"] == "inizio":  # la fine resta dov'è
                prima = max(prima, regola.prima - regola.dura + 1)
                dura = regola.dura + prima - regola.prima
        self._regola_in_modifica = replace(regola, prima=prima, dura=dura)
        intervalli = self.analisi.intervalli_intorno(self._regola_in_modifica)
        self._tratti_in_modifica = (presa["chiave"], tuple(intervalli))
        self.update()

    def _clic_sul_nome(self, y: float) -> None:
        """Nella colonna dei nomi: la regola di una cosa, il gruppo «sul video», una camera."""
        corsia, camera = self.corsia_sotto(y), self.camera_sotto(y)
        if corsia is not None:
            self.apri_la_regola(corsia)
        elif self.sul_gruppo(y):
            self.apri_le_corsie(not self.corsie_aperte)
        elif camera is not None and camera.id_video != self.analisi.id_video and self.al_scegli_camera:
            id_video = camera.id_video  # dopo l'evento: cambiare camera ricostruisce la finestra
            QTimer.singleShot(0, lambda: self.al_scegli_camera(id_video))

    def apri_la_regola(self, corsia: CorsiaMisura) -> None:
        """Il riquadro «quando si vede» di una cosa, sopra la barra."""
        self.riquadro = RiquadroQuando(self, corsia.chiave, corsia.titolo)
        mostra_sopra(self.riquadro, self, self.colonna - self.riquadro.sizeHint().width() // 2)
        self.update()

    def chiuso_il_riquadro(self, riquadro: QWidget) -> None:
        if riquadro is self.riquadro:
            self.riquadro = None
            self.update()

    def _destro_sulla_corsia(self, corsia: CorsiaMisura, x: float, dove) -> None:
        """Su un tratto «Togli il tratto»; altrove, e sul nome, la regola."""
        sotto = []
        if corsia.modo == A_TRATTI and x >= self.sinistra:
            secondi = self._secondi(x)
            sotto = [tr for tr in corsia.tratti if tr[0] <= secondi <= tr[1]]
        if not sotto:
            self.apri_la_regola(corsia)
            return
        rimasti = [tr for tr in corsia.tratti if tr not in sotto]
        menu = QMenu(self)
        togli = menu.addAction("Togli il tratto")
        togli.setEnabled(bool(rimasti))  # l'ultimo no: per non vederla più c'è «Togli dal video»
        togli.triggered.connect(lambda: self.al_tratti and self.al_tratti(corsia.chiave, rimasti))
        menu.addAction("Quando si vede…").triggered.connect(lambda: self.apri_la_regola(corsia))
        menu.exec(dove)

    def _menu_della_fascia(self, dove) -> None:
        menu = QMenu(self)
        for quali, nome in (
            ("contatti", "Tutti i contatti"),
            ("appoggi", "Tutti i contatti e gli stacchi"),
            ("momenti", "Tutti i momenti chiave"),
            ("nessuno", "Nessuno"),
        ):
            azione = menu.addAction(nome)
            azione.triggered.connect(
                lambda _=False, q=quali: self.al_fascia_tutti and self.al_fascia_tutti(q)
            )
        menu.exec(dove)
