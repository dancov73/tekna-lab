"""Il frame a schermo, con punti e angoli disegnati sopra, e il tap.

Un punto si riconosce da come è disegnato: pieno e arancione se l'ha segnato il coach, un anello
azzurro se l'ha trovato un algoritmo (inseguimento, ArUco, la rete che riconosce il corpo), tratteggiato
se è stimato perché nascosto o incerto, giallo se sta in un tratto da controllare. I punti della rete
sono tanti: restano senza nome finché non li si sceglie (il nome si legge passandoci sopra), e li
unisce uno scheletro sottile, verde a destra e rosso a sinistra come gli appoggi.

Con più camere, le altre si possono vedere accanto nello stesso istante (`Anteprima`): si guardano,
non si toccano; un clic su una la rende la camera su cui si lavora.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable

import numpy as np
from PySide6.QtCore import QEvent, QObject, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPixmap,
    QPolygonF,
    QShortcut,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QMenu,
    QToolButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from tva_app import angoli
from tva_app.colori import (
    COLORE_AUTOMATICO,
    COLORE_DA_CONTROLLARE,
    COLORE_SENSORE,
    COLORE_STIMATO,
    COLORE_TUO,
    COLORI_FRECCE,
    COLORI_MUSCOLI,
    colore_lato,
)
from tva_app.controllo import (
    CENTRO_DI_MASSA,
    METRI_PER_PESO_CORPOREO,
    MISURE_CON_SEGNO,
    ORIGINE_RETE,
    ORIGINE_SCHELETRO,
    ORIGINE_TUA,
    PREFISSO_IMU,
    PUNTI_DEL_PIEDE,
    Accanto,
    Analisi,
    MisuraNelFrame,
    PuntoNelFrame,
)
from tva_app.cronometri import COLORI, Angolo, Stato, riga_a_schermo
from tva_app.decodifica import ORIGINALE
from tva_app.disegni import (
    PER_CHIAVE,
    TOLLERANZA_PX,
    OpzioniDisegno,
    disegna,
    disegna_maniglie,
    disegna_nel_frame,
    distanza_dal_disegno,
    semplifica,
)
from tva_app.geometria import Adattamento, Inquadratura, a_schermo, da_schermo, dimensioni_a_schermo
from tva_app.oggetti import POSTO, OggettoDaDisegnare
from tva_app.oggetti import anteprima as anteprima_oggetto
from tva_app.oggetti import da_disegnare as oggetti_da_disegnare
from tva_app.oggetti import fermo as oggetto_fermo
from tva_app.oggetti import trascinato as oggetto_trascinato
from tva_app.pannelli import scritta_sul_video, strato_del_punto
from tva_app.quando import COSA_CENTRO, COSA_FORZA, COSA_VERTICALE
from tva_app.riferimento_qui import INGRANDIMENTO_DELLA_LENTE, SchedaRiferimento
from tva_app.tema import icona, ridisegna
from tva_core import Operazione, Piano, Provenienza
from tva_core.disegni import MISURE, VERTICI_FISSI, Stile, TipoDisegno
from tva_core.disegni import formatta as formatta_disegno

COLORE_SELEZIONATO = QColor(0, 220, 255)
RAGGIO_PUNTO, RAGGIO_PUNTO_DELLA_RETE = 5.0, 4.0
RAGGIO_ARTICOLAZIONE = 3.5
"""Le articolazioni dello scheletro: più piccole dei punti, che restano leggibili sopra."""
PUNTI_DEL_NOME, PUNTI_DEL_NOME_MINIMI = 9.0, 6.5
"""I nomi dei punti sul video, in punti tipografici: interi con il video a grandezza vera o più grande, più
piccoli quando il video è rimpicciolito, fino al minimo. Richiesta dell'utente del 15/12/2026: con le scritte
di Windows al 150% il video si vede al 63% e i nomi, grandi come prima, coprivano l'atleta."""
OSSA_DELLO_SCHELETRO = (
    ("spalla", "gomito"), ("gomito", "polso"), ("spalla", "anca"), ("anca", "ginocchio"),
    ("ginocchio", "caviglia"), ("caviglia", "tallone"), ("tallone", "metatarso"), ("metatarso", "caviglia"),
    ("metatarso", "punta"),
)  # fmt: skip
"""I pezzi dello scheletro che si adatta al video, per lato: le braccia, le gambe, il piede a due pezzi."""
MODI_DELLO_SCHELETRO = ("scheletro", "rete", "tutti")
"""Che cosa si vede sul video, dove c'è lo scheletro: solo lui, solo la rete (come prima), tutti e due."""
OPACITA_RIEMPIMENTO = 120
"""Un punto del coach è pieno ma lascia vedere che cosa c'è sotto."""
COLORE_ANGOLO = QColor(120, 255, 120)
COLORE_VERTICALE = QColor(200, 200, 255)
COLORE_CENTRO_DI_MASSA = QColor(255, 80, 220)
COLORE_LIBERA = QColor(255, 140, 60)
COLORE_MARKER = QColor(0, 255, 170)
COLORE_FORZA = QColor(255, 70, 70)
COLORE_ALTRE_CAMERE = QColor(200, 130, 255)
COLORE_FOTOCELLULE = QColor(255, 90, 200)
LATO_SENSORE = 12.0
"""Il quadratino di un sensore sul corpo, in pixel dello schermo."""
MEZZA_BARRETTA = 24.0
"""Metà della barretta che mostra l'inclinazione di un sensore, in pixel dello schermo."""
OPACITA_TENUTO = 0.4
"""Gli oggetti mostrati da un frame precedente sono sbiaditi: non sono dati di questo frame."""
SCALA_PIXEL_NITIDI = 3.0
"""Oltre questo ingrandimento l'immagine si mostra a pixel nitidi: si vede dove cade il tap."""
PASSO_ZOOM = 1.1
"""Di quanto ingrandisce uno scatto della rotella (con Ctrl): a passi piccoli. Con il trackpad lo scatto
arriva a pezzi e lo zoom segue le dita."""
PASSO_ZOOM_TASTI = 1.25
"""Di quanto ingrandiscono i tasti + e − e i pulsanti accanto alla percentuale."""
RAGGIO_PRESA_PX = 9.0
"""Un clic entro questa distanza (sullo schermo) da un punto del frame lo prende: un clic lo
sceglie come punto corrente, un trascinamento lo sposta."""
SOGLIA_TRASCINAMENTO_PX = 3.0
RIQUADRO_MINIMO_PX = 12.0
"""Un riquadro attorno all'atleta più piccolo di così, in pixel del video, è un clic sbagliato."""
COLORE_ATLETA = QColor(255, 153, 0)
COLORE_OGGETTO, COLORE_OGGETTO_SCELTO = QColor(255, 153, 0), QColor(255, 217, 160)
"""Gli oggetti della scena: arancioni; più chiaro quello scelto, o quello che si sta mettendo."""
QUOTA_DELLA_LINEA = 0.3
"""Senza calibrazione la linea è un tratto verticale lungo questa parte dell'altezza del video."""
RAGGIO_LENTE_OGGETTO, INGRANDIMENTO_LENTE_OGGETTO, SCARTO_LENTE_OGGETTO = 70.0, 4.0, 36.0
"""Mentre si trascina un oggetto della scena, la lente accanto al punto che si porta: il raggio sullo
schermo, quante volte ingrandisce il video com'è a schermo, e quanto sta lontana dal punto."""
SCATTO_ROTELLA = 120
OPACITA_VELO_RIFLETTORE = 150
"""Quanto scurisce il riflettore fuori dal cerchio (0-255)."""
ZOOM_LENTE = 2.0
COLONNE_GRIGLIA = 12
"""La griglia senza calibrazione: tante colonne, righe con lo stesso passo."""
SOGLIA_CLIC_PX = 6.0
"""Con uno strumento di disegno: premere e lasciare entro questa distanza è un clic (il vertice dopo
si mette con un altro clic); più in là è un trascinamento (il rilascio mette il vertice dopo)."""
COLORE_AGGANCIO = QColor(79, 179, 240)
"""Uno scatto della rotella (angleDelta). Il touchpad manda frazioni: si sommano fino allo scatto."""


def _lunghezza(vettore: QPointF) -> float:
    return math.hypot(vettore.x(), vettore.y())


def _versore(vettore: QPointF) -> QPointF:
    lunghezza = _lunghezza(vettore)
    return vettore / lunghezza if lunghezza > 1e-9 else QPointF(1.0, 0.0)


def _con_il_nome(misura: MisuraNelFrame, valore: str) -> str:
    """Le misure tue portano il nome accanto al numero: non hanno un posto fisso sul corpo."""
    return f"{misura.nome}: {valore}" if misura.libera else valore


def passi_della_rotella(evento: QWheelEvent, accumulo: float) -> tuple[int, float]:
    """Quanti frame (giù = avanti) e l'avanzo da tenere per il prossimo evento. Maiusc: dieci frame.

    Con Maiusc alcuni sistemi mandano la rotella come orizzontale: vale anche quella."""
    delta = evento.angleDelta().y() or evento.angleDelta().x()
    accumulo += delta
    scatti = int(accumulo / SCATTO_ROTELLA)
    accumulo -= scatti * SCATTO_ROTELLA
    moltiplicatore = 10 if evento.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
    return -scatti * moltiplicatore, accumulo


class Vista(QWidget):
    def __init__(self, analisi: Analisi, quarti: int, al_tap: Callable[[float, float, bool], None]):
        super().__init__()
        self.analisi, self.quarti, self.al_tap = analisi, quarti, al_tap
        self.immagine: QImage | None = None
        self.indice_immagine: int | None = None
        self.tipo_immagine: str | None = None
        self.inquadratura = Inquadratura()
        self.mostra_griglia = False
        self.spenti: set[str] = set()
        """Gli strati spenti sopra il video («Sul video»): si spengono a schermo e nelle esportazioni,
        senza toccare le scelte delle schede."""
        self.pulsante_sul_video: QToolButton | None = None
        self.al_punti_spenti: Callable[[str], None] | None = None
        self.accanto_di: Callable[[], tuple[list[Accanto], str] | None] | None = None
        """La pagella della rete: nel fotogramma di prova a schermo, i punti della rete accanto a quelli del
        coach e l'unità degli errori («m» o «px»); None se le croci sono spente o non ce ne sono."""
        self.proposta_di: Callable[[], dict[str, tuple[float, float]] | None] | None = None
        """Il giro degli appoggi: metatarso e punta proposti per l'appoggio a schermo, da confermare."""
        self.rete_nascosta_di: Callable[[], bool] | None = None
        """Vero quando i punti della rete non si mostrano: nei fotogrammi di prova, mentre il coach segna."""
        self.segui = False
        """«Segui l'atleta»: con lo zoom, a ogni fotogramma l'atleta torna al centro della vista."""
        self.mano_di_passaggio = False
        """La barra spaziatrice è tenuta giù: il tasto sinistro trascina l'immagine, come la Mano."""
        self.mano_usata = False
        """Mentre la barra spaziatrice era giù l'immagine si è trascinata: lasciandola non si riproduce."""
        self._cursore_prima = Qt.CursorShape.CrossCursor
        self.misura_scelta: str | None = None
        """La misura scelta nell'elenco della scheda Misure: sul video si disegna più spessa."""
        self.con_il_riquadro = True
        """Il riquadro dei numeri delle misure accese: non nelle anteprime delle altre camere, piccole."""
        self._angolo_del_riquadro = "alto_sinistra"
        """Dove sta il riquadro dei numeri quando il suo posto è «dove l'atleta non c'è»."""
        """Griglia metrica del piano calibrato, per verificare la calibrazione a occhio."""
        self.mostra_centro_di_massa = True
        self.mostra_verticale_centro_di_massa = False
        """Linea verticale per il centro di massa: dove sta il piede rispetto a lui."""
        self.marker: list = []
        """Marker rilevati nell'originale del frame corrente (li imposta la finestra)."""
        self.mostra_marker = True
        self.mostra_scheletro = True
        """I segmenti fra i punti del corpo, dove li ha trovati la rete."""
        self.modo_scheletro = "tutti"
        """Dove c'è lo scheletro che si adatta al video: «scheletro», «rete» o «tutti»."""
        self.modello_sopra = None
        """Il modello dell'atleta riportato su questo fotogramma (`tva_app.modello.ModelloSulVideo`), da
        disegnare sopra il video per vedere se combacia; None: non si disegna. Lo imposta la finestra."""
        self.barra_corpo: QFrame | None = None
        self.barra_scena: QFrame | None = None
        """In alto a sinistra: la scena della libreria appena messa, da controllare con la griglia."""
        self.barra_da_completare: QFrame | None = None
        """Lì stesso: la scena da fare da aggiornare con i clic della prova calibrata."""
        """Sopra il video: il tratto da controllare con le sue risposte, o la legenda dei punti."""
        self.mostra_forza = True
        self.mostra_altre_camere = True
        self.mostra_imu = True
        """Le frecce accese sui punti (velocità, accelerazione, forza) e i sensori sul corpo."""
        self.posa: str | None = None
        """Il sensore che si sta mettendo sul corpo: il prossimo clic sul video lo lega a un segmento."""
        self._dove_posa: QPointF | None = None
        self.al_metti_sensore: Callable[[str, float, float], None] | None = None
        """Clic con un sensore in mano: la sorgente e il punto nel frame codificato."""
        self.al_lascia_posa: Callable[[], None] | None = None
        self.mostra_oggetti = True
        """Gli oggetti della scena (la linea, i blocchi) sopra il video."""
        self.oggetto_scelto: str | None = None
        """L'oggetto di cui è aperto il riquadro nella scheda «Oggetti»: più chiaro, con il nome."""
        self.oggetto_in_mano: str | None = None
        """L'oggetto che si sta mettendo: il prossimo clic sul video è il suo punto di riferimento."""
        self._dove_oggetto: QPointF | None = None
        self.al_metti_oggetto: Callable[[str, float, float], None] | None = None
        """Clic con un oggetto in mano: la sua chiave e il punto nel frame codificato."""
        self.al_lascia_oggetto: Callable[[], None] | None = None
        self.oggetti_da_prendere = False
        """Con la scheda «Oggetti» davanti gli oggetti sul video si prendono con il mouse: un clic li
        sceglie, trascinati si spostano, e quello scelto ha la maniglia della sua dimensione."""
        self.solo_scena = False
        """Nel passo Scena: un clic sul video non mette un punto del corpo. Mette il riferimento che si ha
        in mano, o prende un riferimento (un punto fisso) o un oggetto per spostarlo."""
        self.riferimento_in_mano: str | None = None
        """Il riferimento della calibrazione che si sta mettendo: il prossimo clic sul video è il suo."""
        self._dove_riferimento: QPointF | None = None
        self.al_metti_riferimento: Callable[[str, float, float], None] | None = None
        """Clic con un riferimento in mano: il suo nome e il punto nel frame codificato."""
        self.al_lascia_riferimento: Callable[[], None] | None = None
        self.al_sposta_riferimento: Callable[[str, float, float], None] | None = None
        """Un riferimento trascinato e lasciato, nel passo Scena: il suo nome e il punto nel frame
        codificato. Il punto scelto nell'elenco dei punti non cambia."""
        self.al_menu_riferimento: Callable[[tuple[float, float], str | None], None] | None = None
        """Un clic destro fermo sul video, nel passo Scena: il punto nel frame codificato e il riferimento
        messo che c'è sotto (None se non c'è). La finestra apre lì la scheda «Riferimento qui»."""
        self.scheda_riferimento: SchedaRiferimento | None = None
        """La scheda «Riferimento qui» (la crea la finestra): finché è aperta, il clic ha il suo segno."""
        self._destro_a: QPointF | None = None
        """Dove si è premuto il tasto destro; None se poi si è trascinato il video."""
        self.al_scegli_oggetto: Callable[[str], None] | None = None
        """Clic su un oggetto della scena: si apre il suo riquadro."""
        self.al_trascinato_oggetto: Callable[[str, str, float, float, bool], None] | None = None
        """Un oggetto, o la maniglia di una sua dimensione, trascinato e lasciato: la chiave, che cosa si
        è trascinato (`POSTO` o la dimensione), dove nel frame codificato, e se era libero (con Alt)."""
        self.al_oggetto_fermo: Callable[[str], None] | None = None
        """Si è provato a trascinare qualcosa che sta dove dice un numero: il perché, da dire al coach."""
        self._oggetto_preso: tuple[str, str, QPointF, tuple[float, float]] | None = None
        """L'oggetto preso con il mouse: la chiave, che cosa se ne è preso, dove si è premuto e di quanto,
        nel frame, il punto preso sta lontano dal puntatore (trascinando non salta sotto il puntatore)."""
        self._oggetto_trascinato: OggettoDaDisegnare | None = None
        """Mentre lo si trascina: l'oggetto come verrebbe lasciandolo lì, non ancora salvato."""
        self._fermo_detto = False
        self.al_apri: Callable[[str], None] | None = None
        """Clic su un punto, sul centro di massa o su un sensore: si apre il suo riquadro."""
        self.riquadro: QFrame | None = None
        """Il riquadro aperto accanto a un punto, con le sue frecce da accendere."""
        self.vassoio: QFrame | None = None
        """I sensori della sessione, a sinistra sul video: da lì si prendono per metterli sul corpo."""
        self.mostra_fase = False
        """La fase del frame (appoggio dx o sx, volo) sul video, dagli appoggi di `fonte_appoggi`."""
        self.fonte_appoggi = "nessuna"
        self.mostra_fotocellule = True
        """Il tempo delle fotocellule dal via e la porta passata nel frame, in basso a sinistra."""
        """I punti visti dalle altre camere nello stesso istante, riportati qui dalla pista."""
        self.al_cambio_zoom: Callable[[float], None] | None = None
        self.al_scegli: Callable[[str], None] | None = None
        """Clic su un punto del frame: diventa il punto corrente."""
        self.al_sposta: Callable[[str, float, float], None] | None = None
        """Punto trascinato e lasciato: la sua nuova posizione nel frame codificato."""
        self.al_passo: Callable[[int], None] | None = None
        """Rotella: quanti frame avanti (o indietro, se negativo)."""
        self._rotella = 0.0
        self._trascinamento: QPointF | None = None
        self._preso: tuple[str, QPointF] | None = None
        """Il punto preso con il clic e dove si è premuto."""
        self._spostato_a: QPointF | None = None
        self.strumento = "punti"
        """Lo strumento della barra a sinistra: i punti del corpo, scegliere, la mano o un disegno."""
        self.selezionato: str | None = None
        """Il disegno scelto: maniglie sui vertici e opzioni accanto."""
        self.al_disegno_finito: Callable[[TipoDisegno, list, list], None] | None = None
        """Un disegno tracciato: tipo, vertici nel frame codificato, punti del corpo che seguono."""
        self.al_seleziona_disegno: Callable[[str | None], None] | None = None
        self.al_modifica_disegno: Callable[..., None] | None = None
        self.al_togli_disegno: Callable[[str], None] | None = None
        self._tracciato: list[tuple[float, float]] = []
        self._ancore_tracciato: list[str | None] = []
        self._puntatore: tuple[tuple[float, float], str | None] | None = None
        """Dove andrebbe il prossimo vertice, e il punto del corpo a cui si aggancerebbe."""
        self._premuto_a: QPointF | None = None
        self._presa_disegno: tuple[str, int | None, QPointF] | None = None
        """Il disegno preso con lo strumento Seleziona: il vertice (None: tutto il disegno) e dove."""
        self._anteprima_disegno = None
        """Durante il trascinamento: il disegno con i vertici spostati, non ancora salvato."""
        self.scelta_atleta: tuple[int, np.ndarray] | None = None
        """Mentre il coach dice chi è l'atleta: il frame della scelta e le persone trovate lì (righe
        x1, y1, x2, y2 nel frame codificato; nessuna riga, se lo indica a mano con un riquadro)."""
        self.al_atleta_scelto: Callable[[tuple[float, float, float, float]], None] | None = None
        self.al_scelta_annullata: Callable[[], None] | None = None
        self._atleta_sopra: int | None = None
        """La persona sotto il puntatore."""
        self._atleta_premuto: QPointF | None = None
        self._atleta_trascinato: QPointF | None = None
        """Dove si è premuto e fin dove si è trascinato, per il riquadro a mano."""
        self.opzioni: OpzioniDisegno | None = None
        self.comandi: QFrame | None = None
        self.percentuale: QToolButton | None = None
        self.pulsante_segui: QToolButton | None = None
        self.al_cambio_segui: Callable[[bool], None] | None = None
        self.specchio = False
        """Destra e sinistra scambiate a schermo (e nelle esportazioni): i punti restano dove sono."""
        self._specchiata: tuple[int, QImage] | None = None
        self._fotogramma_fisso: QImage | None = None
        """In esportazione: il fotogramma prima dei disegni, da cui legge la lente."""
        self.sovrapposta: QImage | None = None
        """Confronto tra due prove: il fotogramma della prova B, in trasparenza sopra quello di A."""
        self.opacita_sovrapposta = 0.5
        self.etichetta_camera: str | None = None
        """Con più viste: il nome della camera, in alto a destra."""
        self.attiva = False
        """Con più viste: è la camera su cui si lavora (bordo evidenziato)."""
        self.fuori = False
        """L'istante cade fuori dal video di questa camera: si vede il primo o l'ultimo frame, velato."""
        self.setMinimumSize(480, 270)
        self.setMouseTracking(True)  # per cambiare il puntatore sopra i punti
        self.setCursor(Qt.CursorShape.CrossCursor)

    @property
    def tap_possibile(self) -> bool:
        """Il tap si abilita solo quando a schermo c'è l'originale del frame corrente (sessione 02, §2)."""
        return self.tipo_immagine == ORIGINALE and self.indice_immagine == self.analisi.indice

    def mostra(self, indice: int, immagine: QImage, tipo: str) -> None:
        nuovo = indice != self.indice_immagine
        cambia_misura = self.immagine is None or self.immagine.size() != immagine.size()
        self.immagine, self.indice_immagine, self.tipo_immagine = immagine, indice, tipo
        if nuovo and self.segui and indice == self.analisi.indice:
            self.segui_l_atleta()
            self.sistema_opzioni()
            self.sistema_riquadro()
        if cambia_misura:
            self._aggiorna_percentuale()
        self.update()

    def _dimensioni(self) -> tuple[tuple[int, int], tuple[int, int]]:
        return (self.immagine.width(), self.immagine.height()), (self.width(), self.height())

    def _adattamento(self) -> Adattamento | None:
        if self.immagine is None:
            return None
        immagine, widget = self._dimensioni()
        return self.inquadratura.adattamento(*immagine, *widget)

    def raggio_in_immagine(self, pixel_a_schermo: float) -> float:
        """Quanti pixel del video corrispondono a questa distanza sullo schermo, con lo zoom attuale."""
        adattamento = self._adattamento()
        return pixel_a_schermo if adattamento is None else pixel_a_schermo / adattamento.scala

    def azzera_zoom(self) -> None:
        self.inquadratura.azzera()
        self._zoom_cambiato()

    def _zoom_cambiato(self) -> None:
        if self.al_cambio_zoom is not None:
            self.al_cambio_zoom(self.inquadratura.zoom)
        self._aggiorna_percentuale()
        self.update()
        self.sistema_opzioni()

    def event(self, evento: QEvent) -> bool:
        """Le due dita che si allargano o si stringono sul trackpad: lo zoom attorno a dove sono."""
        if (
            evento.type() == QEvent.Type.NativeGesture
            and evento.gestureType() == Qt.NativeGestureType.ZoomNativeGesture
        ):
            if self.immagine is not None and evento.value():
                fattore = max(0.5, min(2.0, 1.0 + evento.value()))
                dove = evento.position()
                self.inquadratura.zooma(fattore, dove.x(), dove.y(), *self._dimensioni())
                self._zoom_cambiato()
            evento.accept()
            return True
        return super().event(evento)

    def zooma_al_centro(self, fattore: float) -> None:
        """Ingrandisce o riduce attorno al centro della vista: i tasti + e −."""
        if self.immagine is None:
            return
        self.inquadratura.zooma(fattore, self.width() / 2, self.height() / 2, *self._dimensioni())
        self._zoom_cambiato()

    def percentuale_di_zoom(self) -> int | None:
        """Quanti pixel dello schermo per cento pixel del video: 100 vuol dire uno a uno."""
        adattamento = self._adattamento()
        return None if adattamento is None else round(adattamento.scala * 100)

    def segui_l_atleta(self) -> None:
        """Con lo zoom, porta l'atleta al centro della vista: il centro di massa, o il punto di mezzo dei
        punti del corpo di questo fotogramma."""
        if self.immagine is None or self.inquadratura.zoom <= 1.0:
            return
        centro = centro_dell_atleta(self.analisi)
        if centro is None:
            return
        x, y = centro
        video = self.analisi.video
        u, v = a_schermo(x, y, video.larghezza, video.altezza, self.quarti)
        if self.specchio:
            u = dimensioni_a_schermo(video.larghezza, video.altezza, self.quarti)[0] - 1 - u
        self.inquadratura.centro = (u, v)
        dimensioni = (self.immagine.width(), self.immagine.height())
        self.inquadratura.imposta_zoom(self.inquadratura.zoom, dimensioni)

    def wheelEvent(self, evento: QWheelEvent) -> None:
        """Rotella: frame avanti e indietro (Maiusc: dieci). Ctrl+rotella: zoom sul puntatore."""
        if evento.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if self.immagine is None or evento.angleDelta().y() == 0:
                return
            fattore = PASSO_ZOOM ** (evento.angleDelta().y() / SCATTO_ROTELLA)
            self.inquadratura.zooma(
                fattore, evento.position().x(), evento.position().y(), *self._dimensioni()
            )
            self._zoom_cambiato()
            return
        passi, self._rotella = passi_della_rotella(evento, self._rotella)
        if passi and self.al_passo is not None:
            self.al_passo(passi)

    def _a_widget(self, adattamento: Adattamento, x: float, y: float) -> QPointF:
        video = self.analisi.video
        u, v = a_schermo(x, y, video.larghezza, video.altezza, self.quarti)
        if self.specchio:
            u = dimensioni_a_schermo(video.larghezza, video.altezza, self.quarti)[0] - 1 - u
        return QPointF(*adattamento.a_widget(u, v))

    def _da_widget(self, adattamento: Adattamento, wx: float, wy: float) -> tuple[float, float]:
        """Dal widget all'immagine ruotata come la dà il video (prima dello specchio)."""
        u, v = adattamento.da_widget(wx, wy)
        if self.specchio:
            video = self.analisi.video
            u = dimensioni_a_schermo(video.larghezza, video.altezza, self.quarti)[0] - 1 - u
        return u, v

    def immagine_mostrata(self) -> QImage | None:
        """Il fotogramma come si vede: specchiato se serve (una volta per fotogramma)."""
        if self._fotogramma_fisso is not None:
            return self._fotogramma_fisso
        if self.immagine is None or not self.specchio:
            return self.immagine
        if self._specchiata is None or self._specchiata[0] != self.immagine.cacheKey():
            self._specchiata = (self.immagine.cacheKey(), self.immagine.mirrored(True, False))
        return self._specchiata[1]

    def zoom_a(self, modo: str) -> None:
        """Lo zoom ai valori fissi: «adatta» (intera), «riempi» (senza bordi), «100» o «200» (un pixel
        del video su uno o due dello schermo)."""
        if self.immagine is None:
            return
        (larghezza, altezza), (larghezza_w, altezza_w) = self._dimensioni()
        base = min(larghezza_w / larghezza, altezza_w / altezza)
        voluta = {
            "adatta": base,
            "riempi": max(larghezza_w / larghezza, altezza_w / altezza),
            "100": 1.0,
            "200": 2.0,
        }
        self.inquadratura.imposta_zoom(voluta[modo] / base, (larghezza, altezza))
        self._zoom_cambiato()

    def paintEvent(self, _evento: QPaintEvent) -> None:
        pittore = QPainter(self)
        self._disegna_frame(pittore)
        self._disegna_cornice(pittore)

    def _disegna_cornice(self, pittore: QPainter) -> None:
        """Con più viste: il velo fuori dal video, il nome della camera, il bordo di quella attiva."""
        pittore.setOpacity(1.0)
        pittore.setBrush(Qt.BrushStyle.NoBrush)
        if self.fuori:
            pittore.fillRect(self.rect(), QColor(0, 0, 0, 150))
            pittore.setPen(QColor(230, 230, 230))
            pittore.setFont(QFont(self.font().family(), 11))
            pittore.drawText(
                self.rect(), Qt.AlignmentFlag.AlignCenter, "questo istante è fuori dal video di questa camera"
            )
        if self.etichetta_camera:
            font = QFont(self.font().family(), 10, QFont.Weight.Bold if self.attiva else QFont.Weight.Normal)
            pittore.setFont(font)
            metrica = QFontMetricsF(font)
            larghezza = metrica.horizontalAdvance(self.etichetta_camera) + 14
            riquadro = QRectF(self.width() - larghezza - 6, 6, larghezza, metrica.height() + 6)
            pittore.setPen(Qt.PenStyle.NoPen)
            pittore.setBrush(QColor(0, 0, 0, 170))
            pittore.drawRoundedRect(riquadro, 4, 4)
            pittore.setBrush(Qt.BrushStyle.NoBrush)
            pittore.setPen(COLORE_SELEZIONATO if self.attiva else QColor(220, 220, 220))
            pittore.drawText(riquadro, Qt.AlignmentFlag.AlignCenter, self.etichetta_camera)
        if self.attiva:
            pittore.setPen(QPen(COLORE_SELEZIONATO, 3))
            pittore.drawRect(QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5))

    def _disegna_frame(self, pittore: QPainter) -> None:
        pittore.fillRect(self.rect(), QColor(24, 24, 24))
        adattamento = self._adattamento()
        if adattamento is None:
            pittore.setPen(QColor(200, 200, 200))
            pittore.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Caricamento del frame…")
            return
        pittore.setRenderHint(QPainter.RenderHint.Antialiasing)
        pittore.setRenderHint(
            QPainter.RenderHint.SmoothPixmapTransform, adattamento.scala < SCALA_PIXEL_NITIDI
        )
        larghezza, altezza = self.immagine.width(), self.immagine.height()
        bersaglio = QRectF(
            adattamento.scostamento_x, adattamento.scostamento_y,
            larghezza * adattamento.scala, altezza * adattamento.scala,
        )  # fmt: skip
        pittore.drawImage(bersaglio, self.immagine_mostrata())
        if self.sovrapposta is not None:
            # B nelle proporzioni sue, al centro dello stesso riquadro di A.
            scala = min(
                bersaglio.width() / self.sovrapposta.width(), bersaglio.height() / self.sovrapposta.height()
            )
            larghezza_b, altezza_b = self.sovrapposta.width() * scala, self.sovrapposta.height() * scala
            riquadro_b = QRectF(
                bersaglio.center().x() - larghezza_b / 2,
                bersaglio.center().y() - altezza_b / 2,
                larghezza_b,
                altezza_b,
            )
            pittore.save()
            pittore.setOpacity(self.opacita_sovrapposta)
            pittore.drawImage(riquadro_b, self.sovrapposta)
            pittore.restore()
        if self.indice_immagine != self.analisi.indice:
            return  # l'immagine è di un altro frame: niente punti sopra, per non ingannare
        # Con lo zoom, la parte a schermo: lì vanno etichette e cronometri.
        self._disegna_sopra(pittore, adattamento, bersaglio, bersaglio.intersected(QRectF(self.rect())))

    def immagine_da_salvare(self, con_disegni: bool = True) -> QImage | None:
        """Il frame originale a piena risoluzione, con sopra quello che si vede a schermo.

        None finché a schermo non c'è l'originale del frame corrente (il proxy è a bassa risoluzione).
        """
        if not self.tap_possibile:
            return None
        risultato = self.immagine_mostrata().convertToFormat(QImage.Format.Format_RGB32)
        if con_disegni:
            self.disegna_su(risultato)
        return risultato

    def disegna_ritaglio(
        self, pittore: QPainter, immagine: QImage, adattamento: Adattamento, bersaglio: QRectF
    ) -> None:
        """Per un video esportato ingrandito: sopra il pezzo di `immagine` (il fotogramma intero, già
        ruotato e specchiato come a schermo) messo in `bersaglio`, quello che si vede nella vista, con le
        scritte e i segni della misura di sempre, non ingranditi con l'immagine."""
        salvata = self.immagine
        self.immagine, self._fotogramma_fisso = immagine, immagine  # la lente legge da qui
        try:
            pittore.save()
            pittore.setClipRect(bersaglio)
            pittore.setRenderHint(QPainter.RenderHint.Antialiasing)
            self._disegna_sopra(pittore, adattamento, bersaglio, bersaglio, esportazione=True)
            pittore.restore()
        finally:
            self.immagine, self._fotogramma_fisso = salvata, None

    def disegna_su(self, immagine: QImage) -> None:
        """Sopra un'immagine a piena risoluzione del frame corrente (ruotata e specchiata come a
        schermo) quello che si vede nella vista: per le immagini e i video esportati."""
        salvata, specchio = self.immagine, self.specchio
        self.immagine = immagine  # alcune parti si misurano sull'immagine
        self._fotogramma_fisso = immagine.copy()  # è già com'è a schermo; la lente legge da qui
        try:
            pittore = QPainter(immagine)
            pittore.setRenderHint(QPainter.RenderHint.Antialiasing)
            intera = QRectF(0, 0, immagine.width(), immagine.height())
            self._disegna_sopra(pittore, Adattamento(1.0, 0.0, 0.0), intera, intera, esportazione=True)
            pittore.end()
        finally:
            self.immagine, self.specchio, self._fotogramma_fisso = salvata, specchio, None

    def _disegna_sopra(
        self,
        pittore: QPainter,
        adattamento: Adattamento,
        bersaglio: QRectF,
        visibile: QRectF,
        esportazione: bool = False,
    ) -> None:
        """Misure, marker, forza, punti, centro di massa, eventi e cronometri sopra il frame.

        Nell'immagine esportata il punto corrente non è evidenziato: è lo stato dell'interfaccia.
        """
        pittore.setFont(QFont(self.font().family(), 9))
        pittore.save()
        pittore.setClipRect(bersaglio)  # rette e riferimenti restano dentro il video
        # Nei fotogrammi di prova, mentre il coach segna, la rete non deve guidarlo: niente di quello che
        # nasce dai suoi punti (misure, disegni agganciati, centro di massa, modello, frecce sui punti).
        cieco = not esportazione and self.rete_nascosta_di is not None and self.rete_nascosta_di()
        if cieco:
            vede = lambda strato: self.si_vede(strato) and strato not in ("misure", "disegni", "centro")  # noqa: E731
        else:
            vede = self.si_vede
        verifica = self.barra_scena is not None and self.barra_scena.isVisible()
        if self.mostra_griglia and (vede("guide") or verifica):  # la griglia di verifica resta
            self._disegna_griglia(pittore, adattamento)
        mostrate = self.analisi.misure_da_mostrare() if vede("misure") else []
        # Scritte e archi in proporzione all'immagine: in un video esportato in 4K si leggono come a schermo.
        scala = max(1.0, min(visibile.width(), visibile.height()) / 720.0)
        for misura in mostrate:
            pittore.setOpacity(OPACITA_TENUTO if misura.tenuta else 1.0)
            self._disegna_misura(pittore, adattamento, misura, esportazione, scala)
        if vede("disegni"):
            self._disegna_disegni(pittore, adattamento, esportazione)
        if self.mostra_oggetti and vede("oggetti"):
            self._disegna_oggetti(pittore, adattamento, esportazione)
        pittore.restore()

        if self.mostra_marker and vede("marker"):
            self._disegna_marker(pittore, adattamento)
        if self.mostra_forza and vede("marker") and self.analisi.si_vede_adesso(COSA_FORZA):
            self._disegna_forza(pittore, adattamento)
        if self.mostra_altre_camere and vede("guide") and len(self.analisi.video_della_sessione) > 1:
            self._disegna_altre_camere(pittore, adattamento)
        if self.modello_sopra is not None and vede("scheletro") and not cieco:
            self._disegna_modello(pittore, adattamento)
        self._disegna_punti(pittore, adattamento, esportazione)
        if not esportazione and vede("punti"):
            self._disegna_la_rete_accanto(pittore, adattamento)
            self._disegna_la_proposta(pittore, adattamento)

        if vede("centro"):
            self._disegna_il_centro_di_massa(pittore, adattamento)

        pittore.setOpacity(1.0)
        if self.mostra_imu and vede("marker") and not cieco:
            self._disegna_barrette(pittore, adattamento)
            self._disegna_sensori(pittore, adattamento, esportazione)
            self._disegna_frecce(pittore, adattamento)
        if self.posa is not None and not esportazione:
            self._disegna_posa(pittore, adattamento)
        if not esportazione:
            self._disegna_atleta(pittore, adattamento)
        if vede("eventi"):
            self._disegna_eventi(pittore, visibile)
        pittore.setOpacity(1.0)
        if self.con_il_riquadro and vede("misure"):
            self._disegna_riquadro_angoli(pittore, adattamento, visibile, mostrate, scala, esportazione)
        pittore.setOpacity(1.0)
        if vede("eventi"):
            self._disegna_cronometri(pittore, visibile, esportazione)
        if self.mostra_fase and vede("eventi"):
            self._disegna_fase(pittore, visibile)
        if not esportazione:
            self._disegna_clic_del_riferimento(pittore, adattamento)
            self._disegna_riferimento_in_mano(pittore, adattamento)
            self._disegna_lente_dell_oggetto(pittore, adattamento)
            self._disegna_lente_del_riferimento(pittore, adattamento)

    def _disegna_modello(self, pittore: QPainter, adattamento: Adattamento) -> None:
        """Il modello sopra l'atleta: le ossa bianche, la testa, i muscoli scelti con il loro colore.
        Ogni linea ha un bordo scuro, per staccare da qualunque sfondo. Tratteggiato se è da rifare."""
        modello = self.modello_sopra
        stile = Qt.PenStyle.DashLine if modello.vecchio else Qt.PenStyle.SolidLine
        tondo = (Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)

        def spezzata(punti: np.ndarray) -> QPolygonF:
            return QPolygonF([self._a_widget(adattamento, float(x), float(y)) for x, y in punti])

        ossa = [spezzata(punti) for punti in modello.ossa]
        for penna in (
            QPen(QColor(0, 0, 0, 150), 5.5, Qt.PenStyle.SolidLine, *tondo),
            QPen(QColor(255, 255, 255), 2.6, stile, *tondo),
        ):
            pittore.setPen(penna)
            pittore.setBrush(Qt.BrushStyle.NoBrush)
            for linea in ossa:
                pittore.drawPolyline(linea)
            if modello.testa is not None:
                x, y, raggio = modello.testa
                centro = self._a_widget(adattamento, x, y)
                bordo = self._a_widget(adattamento, x, y - raggio)
                quanto = math.hypot(bordo.x() - centro.x(), bordo.y() - centro.y())
                pittore.drawEllipse(centro, quanto, quanto)
        pittore.setPen(QPen(QColor(0, 0, 0, 170), 1))
        pittore.setBrush(QColor(255, 255, 255))
        for linea in ossa:  # le articolazioni
            for punto in linea:
                pittore.drawEllipse(punto, 3.2, 3.2)
        for punti, colore in modello.muscoli:
            linea = spezzata(punti)
            pittore.setPen(QPen(QColor(0, 0, 0, 150), 5, Qt.PenStyle.SolidLine, *tondo))
            pittore.drawPolyline(linea)
            pittore.setPen(QPen(COLORI_MUSCOLI[colore % len(COLORI_MUSCOLI)], 2.8, stile, *tondo))
            pittore.drawPolyline(linea)
        pittore.setBrush(Qt.BrushStyle.NoBrush)

    def punti_visibili(self, esportazione: bool = False) -> list[PuntoNelFrame]:
        """I punti del frame da disegnare e da prendere: tutti, ma nei fotogrammi di prova, mentre il coach
        li segna, senza quelli della rete (che non si devono né vedere né prendere per sbaglio) e senza lo
        scheletro, che viene da lei. Dove c'è lo scheletro (e non si guarda solo la rete) al posto dei punti
        della rete ci sono le sue articolazioni: si prendono e si trascinano come i punti."""
        punti = self.analisi.punti_da_mostrare()
        if not esportazione and self.rete_nascosta_di is not None and self.rete_nascosta_di():
            return [p for p in punti if p.origine != ORIGINE_RETE]
        if self.modo_scheletro == "rete":
            return punti
        articolazioni = self.analisi.articolazioni_nel_frame()
        if not articolazioni:
            return punti
        nello_scheletro = set(self.analisi.scheletro_nel_frame())
        della_rete = [p for p in punti if not (p.origine == ORIGINE_RETE and p.punto in nello_scheletro)]
        return della_rete + articolazioni

    def _disegna_la_rete_sullo_scheletro(self, pittore: QPainter, adattamento: Adattamento) -> None:
        """Con «tutti e due»: i punti della rete come croci (azzurre se sicuri, grigie con il voto basso) e,
        quando stanno lontani dallo scheletro, un filo puntinato fino a lui (tavola AT1)."""
        scheletro = self.analisi.scheletro_nel_frame()
        if not scheletro:
            return
        soglia = self.analisi.soglia_lontano() or 0.0
        pittore.save()
        for punto in self.analisi.punti_da_mostrare():
            if punto.origine != ORIGINE_RETE or punto.tenuto:
                continue
            base, _, lato = punto.punto.rpartition(" ")
            nello = f"mignolo {lato}" if base == "metatarso" else punto.punto
            if nello not in scheletro:
                continue
            sicuro = punto.provenienza is Provenienza.MISURATO_AUTOMATICO
            colore = COLORE_AUTOMATICO if sicuro else COLORE_STIMATO
            centro = self._a_widget(adattamento, punto.x, punto.y)
            x, y, _ = scheletro[nello]
            if math.hypot(punto.x - x, punto.y - y) > soglia:
                pittore.setPen(QPen(colore, 1, Qt.PenStyle.DotLine))
                pittore.drawLine(centro, self._a_widget(adattamento, x, y))
            stile = Qt.PenStyle.SolidLine if sicuro else Qt.PenStyle.DashLine
            for penna in (QPen(QColor(0, 0, 0, 200), 3.5), QPen(colore, 1.6, stile)):
                pittore.setPen(penna)
                pittore.drawLine(centro + QPointF(-4, -4), centro + QPointF(4, 4))
                pittore.drawLine(centro + QPointF(-4, 4), centro + QPointF(4, -4))
        pittore.restore()

    def _disegna_le_ossa(self, pittore: QPainter, punti: list[PuntoNelFrame], centro_di) -> bool:
        """I pezzi dello scheletro fra le sue articolazioni (o i punti del coach che ne prendono il posto),
        del colore del lato, tratteggiati dove un capo è dedotto (la cerniera non conta: la rete non la vede
        mai). False se nel fotogramma lo scheletro non c'è."""
        scheletro = self.analisi.scheletro_nel_frame()
        if not scheletro or not self.si_vede("scheletro"):
            return bool(scheletro)
        presenti = {p.punto: p for p in punti if not p.tenuto}
        for lato in ("sx", "dx"):
            colore = QColor(colore_lato(lato))
            for a, b in OSSA_DELLO_SCHELETRO:
                primo, secondo = presenti.get(f"{a} {lato}"), presenti.get(f"{b} {lato}")
                if primo is None or secondo is None:
                    continue
                dedotto = any(
                    p.origine == ORIGINE_SCHELETRO
                    and p.provenienza is Provenienza.DEDOTTO
                    and not p.punto.startswith("metatarso")
                    for p in (primo, secondo)
                )
                pittore.setPen(QPen(QColor(0, 0, 0, 140), 4))
                pittore.drawLine(centro_di(primo), centro_di(secondo))
                pittore.setPen(QPen(colore, 2.2, Qt.PenStyle.DashLine if dedotto else Qt.PenStyle.SolidLine))
                pittore.drawLine(centro_di(primo), centro_di(secondo))
        return True

    def _disegna_la_rete_accanto(self, pittore: QPainter, adattamento: Adattamento) -> None:
        """La pagella della rete sul video: in un fotogramma di prova, per ogni punto segnato dal coach, una
        croce azzurra dove l'ha messo la rete, una linea tratteggiata fino al suo punto e l'errore."""
        dati = self.accanto_di() if self.accanto_di is not None else None
        if not dati:
            return
        accanto, unita = dati
        pittore.save()
        for voce in accanto:
            tuo, rete = self._a_widget(adattamento, *voce.tuo), self._a_widget(adattamento, *voce.rete)
            pittore.setPen(QPen(QColor(255, 255, 255, 220), 1, Qt.PenStyle.DashLine))
            pittore.drawLine(tuo, rete)
            for penna in (QPen(QColor(0, 0, 0, 200), 4), QPen(COLORE_AUTOMATICO, 2)):
                pittore.setPen(penna)
                pittore.drawLine(rete + QPointF(-5, -5), rete + QPointF(5, 5))
                pittore.drawLine(rete + QPointF(-5, 5), rete + QPointF(5, -5))
            if unita == "m":
                testo = f"{voce.distanza * 100:.1f} cm".replace(".", ",")
            else:
                testo = f"{voce.distanza:.1f} px".replace(".", ",")
            # L'errore dalla parte opposta al tuo punto, così non copre né lui né la croce.
            verso = rete - tuo
            lunghezza = math.hypot(verso.x(), verso.y()) or 1.0
            metrica = pittore.fontMetrics()
            larghezza, altezza = metrica.horizontalAdvance(testo) + 8, metrica.height() + 2
            centro = rete + QPointF(verso.x() / lunghezza, verso.y() / lunghezza) * (12 + larghezza / 2)
            riquadro = QRectF(centro.x() - larghezza / 2, centro.y() - altezza / 2, larghezza, altezza)
            pittore.setPen(Qt.PenStyle.NoPen)
            pittore.setBrush(QColor(12, 12, 12, 210))
            pittore.drawRoundedRect(riquadro, 4, 4)
            pittore.setPen(QColor(191, 230, 255))
            pittore.drawText(riquadro, Qt.AlignmentFlag.AlignCenter, testo)
        pittore.restore()

    def _disegna_la_proposta(self, pittore: QPainter, adattamento: Adattamento) -> None:
        """Metatarso e punta proposti per l'appoggio: cerchi arancioni tratteggiati, con il nome."""
        proposta = self.proposta_di() if self.proposta_di is not None else None
        if not proposta:
            return
        pittore.save()
        for nome, (x, y) in proposta.items():
            centro = self._a_widget(adattamento, x, y)
            pittore.setBrush(Qt.BrushStyle.NoBrush)
            pittore.setPen(QPen(QColor(0, 0, 0, 200), 4))
            pittore.drawEllipse(centro, RAGGIO_PUNTO + 2, RAGGIO_PUNTO + 2)
            pittore.setPen(QPen(COLORE_TUO, 2, Qt.PenStyle.DashLine))
            pittore.drawEllipse(centro, RAGGIO_PUNTO + 2, RAGGIO_PUNTO + 2)
            pittore.setPen(COLORE_TUO)
            pittore.drawText(centro + QPointF(RAGGIO_PUNTO + 6, 14), f"{nome} · proposta")
        pittore.restore()

    def inquadra(self, x: float, y: float, zoom: float) -> None:
        """Porta al centro della vista il punto (x, y) del frame codificato, ingrandito almeno di `zoom`."""
        if self.immagine is None:
            return
        video = self.analisi.video
        u, v = a_schermo(x, y, video.larghezza, video.altezza, self.quarti)
        if self.specchio:
            u = dimensioni_a_schermo(video.larghezza, video.altezza, self.quarti)[0] - 1 - u
        self.inquadratura.centro = (u, v)
        dimensioni = (self.immagine.width(), self.immagine.height())
        self.inquadratura.imposta_zoom(max(self.inquadratura.zoom, zoom), dimensioni)
        self._zoom_cambiato()

    def _disegna_punti(self, pittore: QPainter, adattamento: Adattamento, esportazione: bool) -> None:
        """I punti del frame e, dove la rete ha riconosciuto il corpo, lo scheletro che li unisce."""
        pittore.save()
        try:
            self._disegna_i_punti(pittore, adattamento, esportazione)
        finally:
            pittore.restore()

    def _disegna_i_punti(self, pittore: QPainter, adattamento: Adattamento, esportazione: bool) -> None:
        punti = self.punti_visibili(esportazione)
        font = QFont(pittore.font())
        font.setPointSizeF(max(PUNTI_DEL_NOME_MINIMI, PUNTI_DEL_NOME * min(1.0, adattamento.scala)))
        pittore.setFont(font)  # per i nomi

        def centro_di(punto: PuntoNelFrame) -> QPointF:
            if self._preso is not None and self._spostato_a is not None and self._preso[0] == punto.punto:
                return self._spostato_a  # trascinato: si disegna sotto il puntatore
            return self._a_widget(adattamento, punto.x, punto.y)

        con_lo_scheletro = any(p.origine == ORIGINE_SCHELETRO for p in punti)
        if con_lo_scheletro:
            self._disegna_le_ossa(pittore, punti, centro_di)
            if self.modo_scheletro == "tutti" and self.si_vede("punti"):
                self._disegna_la_rete_sullo_scheletro(pittore, adattamento)
        elif self.mostra_scheletro and self.si_vede("scheletro"):
            for primo, secondo, lato in self.analisi.segmenti_dello_scheletro(punti):
                colore = QColor(colore_lato(lato))
                colore.setAlpha(210)
                pittore.setPen(QPen(QColor(0, 0, 0, 120), 3))
                pittore.drawLine(centro_di(primo), centro_di(secondo))
                pittore.setPen(QPen(colore, 1.5))
                pittore.drawLine(centro_di(primo), centro_di(secondo))
        for punto in punti:
            if not self._si_vede_il_punto(punto.fisso):
                continue
            pittore.setOpacity(OPACITA_TENUTO if punto.tenuto else 1.0)
            centro = centro_di(punto)
            selezionato = punto.punto == self.analisi.punto_corrente and not esportazione
            stimato = punto.provenienza is Provenienza.DEDOTTO
            if punto.origine == ORIGINE_SCHELETRO:
                self._disegna_articolazione(pittore, punto, centro, selezionato)
                continue
            della_rete = punto.origine == ORIGINE_RETE
            if punto.da_controllare:
                colore = COLORE_DA_CONTROLLARE
            elif punto.origine == ORIGINE_TUA:
                colore = COLORE_TUO
            else:
                colore = COLORE_STIMATO if stimato else COLORE_AUTOMATICO
            raggio = RAGGIO_PUNTO_DELLA_RETE if della_rete and not selezionato else RAGGIO_PUNTO
            # I punti fissi della scena sono quadrati; i punti del corpo cerchi.
            disegna = pittore.drawRect if punto.fisso else pittore.drawEllipse
            forma = QRectF(centro.x() - raggio, centro.y() - raggio, 2 * raggio, 2 * raggio)
            pittore.setBrush(Qt.BrushStyle.NoBrush)
            pittore.setPen(QPen(QColor(0, 0, 0), 3))
            disegna(forma)
            trascinato = self._preso is not None and self._preso[0] == punto.punto
            if punto.origine == ORIGINE_TUA and not stimato and not trascinato:
                pieno = QColor(colore)
                pieno.setAlpha(OPACITA_RIEMPIMENTO)
                pittore.setBrush(pieno)
            # Un punto stimato (nascosto, o trovato con il voto basso) è tratteggiato: si vede che è dedotto.
            stile = Qt.PenStyle.DotLine if stimato else Qt.PenStyle.SolidLine
            pittore.setPen(QPen(colore, 2.5 if punto.da_controllare else 2, stile))
            disegna(forma)
            pittore.setBrush(Qt.BrushStyle.NoBrush)
            if selezionato:  # il punto da toccare: un anello in più, attorno
                pittore.setPen(QPen(COLORE_SELEZIONATO, 1.5))
                pittore.drawEllipse(centro, raggio + 4, raggio + 4)
            # I punti della rete sono una ventina per frame: il nome solo a quello scelto. Degli altri
            # il lato si legge dallo scheletro, il nome passandoci sopra.
            if not della_rete or selezionato:
                pittore.setPen(COLORE_SELEZIONATO if selezionato else colore)
                pittore.drawText(centro + QPointF(raggio + 4, -6), punto.punto)

    def _disegna_articolazione(
        self, pittore: QPainter, punto: PuntoNelFrame, centro: QPointF, selezionato: bool
    ) -> None:
        """Un'articolazione dello scheletro: piccola, scura dentro, del colore del lato; vuota e tratteggiata
        se è dedotta. Il nome solo se è il punto scelto."""
        colore = QColor(colore_lato(punto.punto.rpartition(" ")[2]))
        dedotto = punto.provenienza is Provenienza.DEDOTTO
        pittore.setPen(QPen(QColor(0, 0, 0), 3))
        pittore.setBrush(Qt.BrushStyle.NoBrush if dedotto else QColor(18, 18, 18))
        pittore.drawEllipse(centro, RAGGIO_ARTICOLAZIONE, RAGGIO_ARTICOLAZIONE)
        pittore.setPen(QPen(colore, 1.6, Qt.PenStyle.DotLine if dedotto else Qt.PenStyle.SolidLine))
        pittore.drawEllipse(centro, RAGGIO_ARTICOLAZIONE, RAGGIO_ARTICOLAZIONE)
        pittore.setBrush(Qt.BrushStyle.NoBrush)
        if selezionato:
            pittore.setPen(QPen(COLORE_SELEZIONATO, 1.5))
            pittore.drawEllipse(centro, RAGGIO_ARTICOLAZIONE + 4, RAGGIO_ARTICOLAZIONE + 4)
            pittore.drawText(centro + QPointF(RAGGIO_ARTICOLAZIONE + 4, -6), punto.punto)

    # ----------------------------------------------------------------------- disegni

    def _disegna_disegni(self, pittore: QPainter, adattamento: Adattamento, esportazione: bool) -> None:
        """I disegni del frame; a schermo anche le maniglie del disegno scelto e quello in corso."""
        a_widget = lambda x, y: self._a_widget(adattamento, x, y)  # noqa: E731
        disegni = []
        for nel_frame in self.analisi.disegni_da_mostrare():
            anteprima = None if esportazione else self._anteprima_disegno
            if anteprima is not None and nel_frame.disegno.id == anteprima.id:
                nel_frame = self.analisi.disegno_nel_frame(anteprima) or nel_frame
            disegni.append(nel_frame)
        self._disegna_riflettori(
            pittore, adattamento, [d for d in disegni if d.disegno.tipo is TipoDisegno.RIFLETTORE]
        )
        for nel_frame in disegni:
            if nel_frame.disegno.tipo is TipoDisegno.LENTE:
                self._disegna_lente(pittore, adattamento, nel_frame)
        for nel_frame in disegni:
            pittore.setOpacity(OPACITA_TENUTO if nel_frame.tenuto else 1.0)
            riferimento = None
            if nel_frame.disegno.tipo is TipoDisegno.INCLINAZIONE:
                riferimento = self._cima_della_verticale(adattamento, *nel_frame.punti)
            punti = disegna_nel_frame(pittore, nel_frame, a_widget, adattamento.scala, riferimento)
            if not esportazione and nel_frame.disegno.id == self.selezionato:
                disegna_maniglie(pittore, punti, nel_frame.disegno.ancore)
        pittore.setOpacity(1.0)
        if not esportazione:
            self._disegna_in_corso(pittore, adattamento)

    def _cerchio(self, adattamento: Adattamento, nel_frame) -> tuple[QPointF, float]:
        centro = self._a_widget(adattamento, *nel_frame.punti[0])
        bordo = self._a_widget(adattamento, *nel_frame.punti[1])
        return centro, math.hypot(bordo.x() - centro.x(), bordo.y() - centro.y())

    def _disegna_riflettori(self, pittore: QPainter, adattamento: Adattamento, riflettori: list) -> None:
        """Un solo velo scuro sull'immagine, con un buco per ogni riflettore del frame."""
        if not riflettori or self.immagine is None:
            return
        larghezza, altezza = (
            self.immagine.width() * adattamento.scala,
            self.immagine.height() * adattamento.scala,
        )
        velo = QPainterPath()
        velo.setFillRule(Qt.FillRule.OddEvenFill)
        velo.addRect(QRectF(adattamento.scostamento_x, adattamento.scostamento_y, larghezza, altezza))
        for nel_frame in riflettori:
            centro, raggio = self._cerchio(adattamento, nel_frame)
            velo.addEllipse(centro, raggio, raggio)
        pittore.save()
        pittore.setPen(Qt.PenStyle.NoPen)
        pittore.setBrush(QColor(0, 0, 0, OPACITA_VELO_RIFLETTORE))
        pittore.drawPath(velo)
        pittore.restore()

    def _disegna_lente(self, pittore: QPainter, adattamento: Adattamento, nel_frame) -> None:
        """Dentro il cerchio, l'immagine sotto di lui ingrandita (si legge da una copia: in esportazione
        si disegna sulla stessa immagine)."""
        immagine = self.immagine_mostrata()
        if immagine is None:
            return
        centro, raggio = self._cerchio(adattamento, nel_frame)
        if raggio < 3:
            return
        lato = 2 * raggio / ZOOM_LENTE / adattamento.scala  # in pixel dell'immagine
        u = (centro.x() - adattamento.scostamento_x) / adattamento.scala - lato / 2
        v = (centro.y() - adattamento.scostamento_y) / adattamento.scala - lato / 2
        sorgente = immagine.copy(QRect(round(u), round(v), max(round(lato), 1), max(round(lato), 1)))
        cerchio = QPainterPath()
        cerchio.addEllipse(centro, raggio, raggio)
        pittore.save()
        pittore.setClipPath(cerchio, Qt.ClipOperation.IntersectClip)
        pittore.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)  # pixel nitidi
        pittore.drawImage(QRectF(centro.x() - raggio, centro.y() - raggio, 2 * raggio, 2 * raggio), sorgente)
        pittore.restore()

    def _disegna_in_corso(self, pittore: QPainter, adattamento: Adattamento) -> None:
        """Il disegno che si sta tracciando, fino al puntatore, e l'aggancio a un punto del corpo."""
        tipo = self._tipo_in_corso
        if tipo is None:
            return
        punti, ancore = list(self._tracciato), list(self._ancore_tracciato)
        if self._puntatore is not None and tipo is not TipoDisegno.MATITA and punti:
            punti.append(self._puntatore[0])
            ancore.append(self._puntatore[1])
        a_schermo_ = [self._a_widget(adattamento, x, y) for x, y in punti]
        attesi = VERTICI_FISSI.get(tipo)
        stile = Stile(spessore=self.analisi.spessore_predefinito())
        pittore.save()
        pittore.setOpacity(0.85)
        if len(punti) >= max(2, attesi or 2) and (attesi is None or len(punti) == attesi):
            valore = None
            if tipo in MISURE:
                valore_ = self.analisi.valore_disegno(tipo, punti, ancore)
                valore = None if valore_ is None else formatta_disegno(valore_, stile.decimali)
            riferimento = None
            if tipo is TipoDisegno.INCLINAZIONE:
                riferimento = self._cima_della_verticale(adattamento, *punti)
            disegna(pittore, tipo, a_schermo_, stile, adattamento.scala, "", valore, riferimento)
        elif len(punti) >= 2:
            pittore.setPen(QPen(QColor(stile.colore), 2, Qt.PenStyle.DashLine))
            for a, b in itertools.pairwise(a_schermo_):
                pittore.drawLine(a, b)
        if self._puntatore is not None and self._puntatore[1] is not None:
            centro = self._a_widget(adattamento, *self._puntatore[0])
            pittore.setOpacity(1.0)
            pittore.setPen(QPen(COLORE_AGGANCIO, 2))
            pittore.setBrush(Qt.BrushStyle.NoBrush)
            pittore.drawEllipse(centro, 11, 11)
            pittore.drawText(centro + QPointF(14, 18), f"segue {self._puntatore[1]}")
        pittore.restore()

    def _cima_della_verticale(
        self, adattamento: Adattamento, basso: tuple[float, float], alto: tuple[float, float]
    ) -> QPointF:
        """Per l'angolo con la verticale: la verticale da `basso`, lunga come il segmento. Quella vera
        con il piano di moto calibrato, altrimenti quella dello schermo."""
        lunghezza = math.hypot(alto[0] - basso[0], alto[1] - basso[1])
        su = self._direzione(*basso, "su") if self.analisi.calibrazione(Piano.MOTO) is not None else None
        if su is None:
            video = self.analisi.video
            u, v = a_schermo(*basso, video.larghezza, video.altezza, self.quarti)
            x, y = da_schermo(u, v - lunghezza, video.larghezza, video.altezza, self.quarti)
        else:
            x, y = basso[0] + su[0] * lunghezza, basso[1] + su[1] * lunghezza
        return self._a_widget(adattamento, x, y)

    @property
    def _tipo_in_corso(self) -> TipoDisegno | None:
        strumento = PER_CHIAVE.get(self.strumento)
        return None if strumento is None else strumento.tipo

    @property
    def _frame_corrente(self) -> bool:
        """A schermo c'è il frame corrente (anche dal proxy): si può disegnare."""
        return self.immagine is not None and self.indice_immagine == self.analisi.indice

    def imposta_strumento(self, chiave: str) -> None:
        self.annulla_tracciato()
        self.strumento = chiave
        if chiave != "seleziona" and self._tipo_in_corso is None:
            self.scegli_disegno(None)
        forma = {"seleziona": Qt.CursorShape.ArrowCursor, "mano": Qt.CursorShape.OpenHandCursor}
        self.setCursor(forma.get(chiave, Qt.CursorShape.CrossCursor))

    def si_vede(self, strato: str) -> bool:
        """Lo strato sopra il video è acceso in «Sul video»."""
        return strato not in self.spenti

    def _si_vede_il_punto(self, fisso: bool) -> bool:
        """I punti della scena vanno con le guide: accanto alla domanda «la scena va bene?» si vedono sempre,
        come la griglia."""
        verifica = self.barra_scena is not None and self.barra_scena.isVisible()
        return self.si_vede(strato_del_punto(fisso)) or (fisso and verifica)

    def _punti_spenti(self, strato: str) -> None:
        if self.al_punti_spenti is not None:
            self.al_punti_spenti(strato)

    def imposta_spenti(self, spenti: set[str]) -> None:
        self.spenti = set(spenti)
        if "disegni" in self.spenti and self.selezionato is not None:
            self.scegli_disegno(None)  # un disegno che non si vede non resta scelto (Canc lo toglierebbe)
        if self.pulsante_sul_video is not None:
            self.pulsante_sul_video.setText(scritta_sul_video(self.spenti))
            self.pulsante_sul_video.setProperty("spento", bool(self.spenti))
            ridisegna(self.pulsante_sul_video)
            self.pulsante_sul_video.adjustSize()
            self._sistema_sul_video()
        self.update()

    def crea_sul_video(self, menu: QMenu) -> None:
        """In alto a destra sul video: il pulsante «Sul video ▾», con il menu degli strati."""
        pulsante = QToolButton(self)
        pulsante.setObjectName("sul_video")
        pulsante.setMenu(menu)
        pulsante.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        pulsante.setToolTip(
            "Che cosa si vede sopra il video: spegne e riaccende punti, misure, disegni… (O: tutto). "
            "Le scelte nelle schede restano come sono"
        )
        pulsante.setStyleSheet(
            "QToolButton#sul_video { background: rgba(23,23,23,0.88); border: 1px solid #333;"
            " border-radius: 9px; padding: 4px 10px; color: #EDEDED; }"
            "QToolButton#sul_video:hover { background: #2C2C2C; }"
            "QToolButton#sul_video::menu-indicator { image: none; width: 0; }"
            'QToolButton#sul_video[spento="true"] { color: #FF9900; border-color: #FF9900; }'
        )
        self.pulsante_sul_video = pulsante
        self.imposta_spenti(self.spenti)
        pulsante.show()

    def _sistema_sul_video(self) -> None:
        """In alto a destra; con più viste, sotto il nome della camera."""
        if self.pulsante_sul_video is not None:
            alto = 34 if self.etichetta_camera else 12
            self.pulsante_sul_video.move(self.width() - self.pulsante_sul_video.width() - 12, alto)

    def tieni_la_mano(self, acceso: bool) -> None:
        """La barra spaziatrice tenuta giù: finché resta giù il tasto sinistro trascina l'immagine."""
        if acceso == self.mano_di_passaggio:
            return
        self.mano_di_passaggio = acceso
        if acceso:
            self.mano_usata = False
            self._cursore_prima = self.cursor().shape()
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            return
        self.setCursor(self._cursore_prima)

    def annulla_tracciato(self) -> None:
        self._tracciato, self._ancore_tracciato, self._premuto_a = [], [], None
        self.update()

    def finisci_tracciato(self) -> None:
        """Polilinea e freccia curva: il disegno finisce con i vertici messi fin qui."""
        tipo = self._tipo_in_corso
        if tipo is None or len(self._tracciato) < (VERTICI_FISSI.get(tipo) or 2):
            return
        punti, ancore = list(self._tracciato), list(self._ancore_tracciato)
        if tipo is TipoDisegno.MATITA:
            punti = semplifica(punti, self.raggio_in_immagine(1.5))
            ancore = [None] * len(punti)
        self.annulla_tracciato()
        if self.al_disegno_finito is not None:
            self.al_disegno_finito(tipo, punti, ancore)

    def scegli_disegno(self, id_disegno: str | None) -> None:
        if id_disegno != self.selezionato:
            self.selezionato = id_disegno
            if self.al_seleziona_disegno is not None:
                self.al_seleziona_disegno(id_disegno)
        self.sistema_opzioni()
        self.update()

    def _disegni_a_schermo(self) -> list[tuple[object, list[QPointF]]]:
        adattamento = self._adattamento()
        if adattamento is None or not self._frame_corrente or not self.si_vede("disegni"):
            return []
        return [
            (n, [self._a_widget(adattamento, x, y) for x, y in n.punti])
            for n in self.analisi.disegni_da_mostrare()
        ]

    def sistema_opzioni(self) -> None:
        """Il riquadro delle opzioni accanto al disegno scelto, se il disegno si vede in questo frame. E la
        scheda «Riferimento qui» accanto al suo clic: tutte e due seguono il video che si sposta."""
        self.sistema_scheda_riferimento()
        if self.selezionato is not None and self.selezionato not in self.analisi.sessione.disegni:
            self.selezionato = None
        if self.selezionato is None:
            if self.opzioni is not None:
                self.opzioni.hide()
            return
        trovato = next((x for x in self._disegni_a_schermo() if x[0].disegno.id == self.selezionato), None)
        if trovato is None:
            if self.opzioni is not None:
                self.opzioni.hide()
            return
        if self.opzioni is None:
            self.opzioni = OpzioniDisegno(self.analisi, self)
            self.opzioni.al_cambia = lambda id_, **m: (
                self.al_modifica_disegno and self.al_modifica_disegno(id_, **m)
            )
            self.opzioni.al_togli = lambda id_: self.al_togli_disegno and self.al_togli_disegno(id_)
        nel_frame, punti = trovato
        self.opzioni.mostra_per(nel_frame)
        riquadro = QPolygonF(punti).boundingRect()
        larghezza, altezza = self.opzioni.width(), self.opzioni.sizeHint().height()
        x = riquadro.right() + 18
        if x + larghezza > self.width() - 8:
            x = riquadro.left() - 18 - larghezza
        x = min(max(x, 8), max(self.width() - larghezza - 8, 8))
        y = min(max(riquadro.top(), 8), max(self.height() - altezza - 8, 8))
        self.opzioni.move(round(x), round(y))
        self.opzioni.show()
        self.opzioni.raise_()

    def _nel_frame(self, posizione: QPointF, dentro: bool = True) -> tuple[float, float] | None:
        """Dal widget al frame codificato; None fuori dall'immagine (se `dentro`)."""
        adattamento = self._adattamento()
        if adattamento is None:
            return None
        u, v = self._da_widget(adattamento, posizione.x(), posizione.y())
        video = self.analisi.video
        larghezza, altezza = dimensioni_a_schermo(video.larghezza, video.altezza, self.quarti)
        if dentro and not (-0.5 <= u <= larghezza - 0.5 and -0.5 <= v <= altezza - 0.5):
            return None
        return da_schermo(u, v, video.larghezza, video.altezza, self.quarti)

    def _dove_va(self, posizione: QPointF, modificatori) -> tuple[tuple[float, float], str | None] | None:
        """Dove va un vertice: sul punto del corpo vicino, che seguirà (con Alt resta libero)."""
        xy = self._nel_frame(posizione)
        if xy is None:
            return None
        if not modificatori & Qt.KeyboardModifier.AltModifier:
            nome = self.punto_sotto(posizione, solo_originale=False)
            if nome is not None:
                punto = next(p for p in self.punti_visibili() if p.punto == nome)
                return (punto.x, punto.y), nome
        return xy, None

    def _premi_per_disegnare(self, evento: QMouseEvent, tipo: TipoDisegno) -> None:
        if not self._frame_corrente:
            return
        dove = self._dove_va(evento.position(), evento.modifiers())
        if dove is None:
            return
        if not self._tracciato:
            self.scegli_disegno(None)  # un disegno nuovo: il riquadro delle opzioni si chiude
            self._premuto_a = evento.position()
        elif tipo is TipoDisegno.MATITA:
            return
        self._tracciato.append(dove[0])
        self._ancore_tracciato.append(dove[1] if tipo is not TipoDisegno.MATITA else None)
        self._puntatore = dove
        attesi = VERTICI_FISSI.get(tipo)
        if attesi is not None and len(self._tracciato) >= attesi:
            self.finisci_tracciato()
        self.update()

    def _lascia_per_disegnare(self, evento: QMouseEvent, tipo: TipoDisegno) -> None:
        if self._premuto_a is None:
            return
        if tipo is TipoDisegno.MATITA:
            self._premuto_a = None
            if len(self._tracciato) >= 2:
                self.finisci_tracciato()
            else:
                self.annulla_tracciato()
            return
        mosso = (
            math.hypot(
                evento.position().x() - self._premuto_a.x(), evento.position().y() - self._premuto_a.y()
            )
            > SOGLIA_CLIC_PX
        )
        self._premuto_a = None
        attesi = VERTICI_FISSI.get(tipo)
        if mosso and attesi is not None and 0 < len(self._tracciato) < attesi:
            dove = self._dove_va(evento.position(), evento.modifiers())
            if dove is not None:
                self._tracciato.append(dove[0])
                self._ancore_tracciato.append(dove[1])
                if len(self._tracciato) >= attesi:
                    self.finisci_tracciato()
        self.update()

    def _premi_per_scegliere(self, evento: QMouseEvent) -> None:
        posizione = evento.position()
        adattamento = self._adattamento()
        visibili = self._disegni_a_schermo()
        for nel_frame, punti in visibili:  # prima le maniglie del disegno scelto
            if nel_frame.disegno.id == self.selezionato:
                for vertice, punto in enumerate(punti):
                    if math.hypot(punto.x() - posizione.x(), punto.y() - posizione.y()) <= RAGGIO_PRESA_PX:
                        self._presa_disegno = (self.selezionato, vertice, posizione)
                        return
        for nel_frame, punti in reversed(visibili):  # l'ultimo disegnato sta sopra
            disegno = nel_frame.disegno
            distanza = distanza_dal_disegno(disegno.tipo, punti, posizione, disegno.stile, adattamento.scala)
            if distanza <= TOLLERANZA_PX:
                self.scegli_disegno(disegno.id)
                self._presa_disegno = (disegno.id, None, posizione)
                return
        self.scegli_disegno(None)

    def _trascina_disegno(self, evento: QMouseEvent) -> None:
        id_disegno, vertice, inizio = self._presa_disegno
        disegno = self.analisi.sessione.disegni[id_disegno]
        if self._anteprima_disegno is None and (
            math.hypot(evento.position().x() - inizio.x(), evento.position().y() - inizio.y())
            <= SOGLIA_TRASCINAMENTO_PX
        ):
            return
        punti = list(disegno.punti)
        ancore = list(disegno.ancore or [None] * len(punti))
        if vertice is not None:
            dove = self._dove_va(evento.position(), evento.modifiers())
            if dove is None:
                return
            punti[vertice], ancore[vertice] = dove
        else:
            da, a = self._nel_frame(inizio, dentro=False), self._nel_frame(evento.position(), dentro=False)
            if da is None or a is None:
                return
            dx, dy = a[0] - da[0], a[1] - da[1]
            punti = [(x + dx, y + dy) if ancore[k] is None else (x, y) for k, (x, y) in enumerate(punti)]
        self._anteprima_disegno = disegno.con(punti=tuple(punti), ancore=tuple(ancore) if any(ancore) else ())
        self.update()

    def _lascia_disegno(self) -> None:
        anteprima, (id_disegno, _vertice, _inizio) = self._anteprima_disegno, self._presa_disegno
        self._presa_disegno = self._anteprima_disegno = None
        if anteprima is not None and self.al_modifica_disegno is not None:
            self.al_modifica_disegno(id_disegno, punti=anteprima.punti, ancore=anteprima.ancore)
        self.sistema_opzioni()
        self.update()

    def keyPressEvent(self, evento: QKeyEvent) -> None:
        """Esc: annulla il disegno in corso o lascia quello scelto. Invio: finisce polilinea e curva."""
        if evento.key() == Qt.Key.Key_Escape and self.scelta_atleta is not None:
            if self.al_scelta_annullata is not None:
                self.al_scelta_annullata()
            return
        if evento.key() == Qt.Key.Key_Escape and self.posa is not None:
            if self.al_lascia_posa is not None:
                self.al_lascia_posa()
            return
        if evento.key() == Qt.Key.Key_Escape and self._oggetto_preso is not None:
            self._oggetto_preso = self._oggetto_trascinato = None  # resta com'era
            sui_punti = self.strumento == "punti"
            self.setCursor(Qt.CursorShape.CrossCursor if sui_punti else Qt.CursorShape.ArrowCursor)
            self.update()
            return
        if evento.key() == Qt.Key.Key_Escape and self.oggetto_in_mano is not None:
            if self.al_lascia_oggetto is not None:
                self.al_lascia_oggetto()
            return
        scheda = self.scheda_riferimento
        if evento.key() == Qt.Key.Key_Escape and scheda is not None and scheda.isVisible():
            scheda.chiudi()
            return
        if evento.key() == Qt.Key.Key_Escape and self.riferimento_in_mano is not None:
            if self.al_lascia_riferimento is not None:
                self.al_lascia_riferimento()
            return
        if evento.key() == Qt.Key.Key_Escape and self.riquadro is not None and self.riquadro.isVisible():
            self.riquadro.hide()
            self.update()
            return
        if evento.key() == Qt.Key.Key_Escape and (self._tracciato or self.selezionato):
            if self._tracciato:
                self.annulla_tracciato()
            else:
                self.scegli_disegno(None)
            return
        if evento.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self._tracciato:
            self.finisci_tracciato()
            return
        super().keyPressEvent(evento)

    def mouseDoubleClickEvent(self, evento: QMouseEvent) -> None:
        """Il doppio clic finisce polilinea e freccia curva: il primo clic ha già messo l'ultimo vertice."""
        if (
            self._tipo_in_corso in (TipoDisegno.POLILINEA, TipoDisegno.FRECCIA_CURVA)
            and len(self._tracciato) >= 2
        ):
            self._premuto_a = None
            self.finisci_tracciato()
            return
        self.mousePressEvent(evento)

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self.sistema_opzioni()
        self._aggiorna_percentuale()
        self._sistema_sul_video()
        if self.comandi is not None:
            self.comandi.adjustSize()
            self.comandi.move(
                self.width() - self.comandi.width() - 12, self.height() - self.comandi.height() - 12
            )
        if self.barra_corpo is not None and self.barra_corpo.isVisible():
            self.barra_corpo.sistema()
        for barra in (self.barra_scena, self.barra_da_completare):
            if barra is not None and barra.isVisible():
                barra.sistema()
        if self.vassoio is not None and self.vassoio.isVisible():
            self.vassoio.sistema()
        self.sistema_riquadro()

    def crea_comandi(
        self, al_ruota: Callable[[], None], al_specchia: Callable[[], None], al_schermo_intero
    ) -> None:
        """In basso a destra sul video: zoom (adatta, riempi, − percentuale +, segui l'atleta), ruota,
        specchia, schermo intero."""
        self.comandi = QFrame(self)
        self.comandi.setObjectName("comandi_vista")
        self.comandi.setStyleSheet(
            "QFrame#comandi_vista { background: rgba(23,23,23,0.88); border: 1px solid #333;"
            " border-radius: 10px; }"
            "QFrame#comandi_vista QToolButton { background: transparent; border: 0; border-radius: 7px;"
            " padding: 4px 8px; }"
            "QFrame#comandi_vista QToolButton:hover { background: #2C2C2C; }"
        )
        riga = QHBoxLayout(self.comandi)
        riga.setContentsMargins(4, 4, 4, 4)
        riga.setSpacing(2)

        def pulsante_di_testo(testo: str, spiegazione: str, azione: Callable[[], None]) -> QToolButton:
            pulsante = QToolButton()
            pulsante.setText(testo)
            pulsante.setToolTip(spiegazione)
            pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            pulsante.clicked.connect(lambda _=False: azione())
            riga.addWidget(pulsante)
            return pulsante

        pulsante_di_testo("Adatta", "L'immagine intera (0)", lambda: self.zoom_a("adatta"))
        pulsante_di_testo("Riempi", "Senza bordi: riempie la vista", lambda: self.zoom_a("riempi"))
        pulsante_di_testo("−", "Riduci (tasto −)", lambda: self.zooma_al_centro(1 / PASSO_ZOOM_TASTI))
        self.percentuale = pulsante_di_testo(
            "100%",
            "Quanto è ingrandito il video. Clic: un pixel del video su un pixel dello schermo",
            lambda: self.zoom_a("100"),
        )
        self.percentuale.setMinimumWidth(52)
        pulsante_di_testo("+", "Ingrandisci (tasto +)", lambda: self.zooma_al_centro(PASSO_ZOOM_TASTI))
        self.pulsante_segui = pulsante_di_testo(
            "◎ segui l'atleta",
            "Con lo zoom, a ogni fotogramma l'atleta torna al centro della vista",
            lambda: None,
        )
        self.pulsante_segui.setCheckable(True)
        self.pulsante_segui.setChecked(self.segui)
        self.pulsante_segui.toggled.connect(self.imposta_segui)
        self.comandi.setStyleSheet(
            self.comandi.styleSheet()
            + "QFrame#comandi_vista QToolButton:checked { background: #3A2A10; color: #FF9900; }"
        )
        for nome, spiegazione, azione in (
            ("ruota", "Ruota di 90° (solo a schermo e nelle esportazioni)", al_ruota),
            (
                "specchia",
                "Specchia: destra e sinistra scambiate (solo a schermo e nelle esportazioni)",
                al_specchia,
            ),
            ("schermo_intero", "Schermo intero (F11)", al_schermo_intero),
        ):
            pulsante = QToolButton()
            pulsante.setIcon(icona(nome, lato=18))
            pulsante.setToolTip(spiegazione)
            pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            pulsante.clicked.connect(lambda _=False, a=azione: a())
            riga.addWidget(pulsante)
        self.comandi.show()
        self._aggiorna_percentuale()
        self.resizeEvent(None)

    def imposta_segui(self, acceso: bool) -> None:
        """Accende o spegne «segui l'atleta»; acceso, porta subito l'atleta al centro."""
        if acceso == self.segui:
            return
        self.segui = acceso
        if self.pulsante_segui is not None and self.pulsante_segui.isChecked() != acceso:
            self.pulsante_segui.setChecked(acceso)
        if acceso:
            self.segui_l_atleta()
            self.update()
        if self.al_cambio_segui is not None:
            self.al_cambio_segui(acceso)

    def _aggiorna_percentuale(self) -> None:
        if self.percentuale is None:
            return
        valore = self.percentuale_di_zoom()
        testo = "—" if valore is None else f"{valore}%"
        if self.percentuale.text() != testo:
            self.percentuale.setText(testo)

    def _disegna_fase(self, pittore: QPainter, visibile: QRectF) -> None:
        """In basso al centro: «appoggio dx · 46/112 ms» o «volo · 72/128 ms»."""
        fase = self.analisi.fase_nel_frame(self.fonte_appoggi)
        if fase is None:
            return
        nome = f"appoggio {fase.lato}" if fase.tipo == "appoggio" else "volo"
        testo = f"{nome} · {fase.trascorso_s * 1000:.0f}/{fase.durata_s * 1000:.0f} ms"
        if fase.fonte == "imu":
            testo += " (IMU)"
        font = QFont(self.font().family(), 13, QFont.Weight.Bold)
        pittore.setFont(font)
        metrica = QFontMetricsF(font)
        larghezza, altezza = metrica.horizontalAdvance(testo) + 20, metrica.height() + 8
        riquadro = QRectF(
            visibile.center().x() - larghezza / 2, visibile.bottom() - altezza - 10, larghezza, altezza
        )
        colore = QColor(colore_lato(fase.lato))
        fondo = QColor(colore)
        fondo.setAlpha(200)
        pittore.setPen(QPen(QColor(0, 0, 0, 160), 1))
        pittore.setBrush(fondo if fase.tipo == "appoggio" else QColor(40, 40, 46, 200))
        pittore.drawRoundedRect(riquadro, 5, 5)
        pittore.setBrush(Qt.BrushStyle.NoBrush)
        pittore.setPen(QColor(255, 255, 255))
        pittore.drawText(riquadro, Qt.AlignmentFlag.AlignCenter, testo)

    def _disegna_eventi(self, pittore: QPainter, immagine: QRectF) -> None:
        """Le etichette degli eventi, in alto a sinistra sul video."""
        pittore.setFont(QFont(self.font().family(), 12, QFont.Weight.Bold))
        for n, (etichetta, tenuto) in enumerate(self.analisi.eventi_da_mostrare()):
            pittore.setOpacity(OPACITA_TENUTO if tenuto else 1.0)
            posizione = immagine.topLeft() + QPointF(12, 26 + 22 * n)
            pittore.setPen(QPen(QColor(0, 0, 0), 1))
            pittore.drawText(posizione + QPointF(1, 1), etichetta)
            pittore.setPen(QPen(QColor(255, 255, 255), 1))
            pittore.drawText(posizione, etichetta)

    def _disegna_altre_camere(self, pittore: QPainter, adattamento: Adattamento) -> None:
        """Cerchi tratteggiati dove le altre camere vedono i punti: guida al tap e verifica a occhio."""
        camere = self.analisi.video_della_sessione
        for punto, x, y, camera in self.analisi.punti_altre_camere():
            centro = self._a_widget(adattamento, x, y)
            pittore.setPen(QPen(QColor(0, 0, 0), 3))
            pittore.drawEllipse(centro, 8, 8)
            pittore.setPen(QPen(COLORE_ALTRE_CAMERE, 1.5, Qt.PenStyle.DashLine))
            pittore.drawEllipse(centro, 8, 8)
            pittore.drawText(centro + QPointF(10, 14), f"{punto} · cam {camere.index(camera) + 1}")

    def _disegna_forza(self, pittore: QPainter, adattamento: Adattamento) -> None:
        """La forza media dell'appoggio in corso: una freccia dal piede, nel piano di moto."""
        risultato = self.analisi.forza_nel_frame()
        calibrazione = self.analisi.calibrazione(Piano.MOTO)
        if risultato is None or calibrazione is None:
            return
        appoggio, piede = risultato
        scala = METRI_PER_PESO_CORPOREO / (appoggio.massa_kg * 9.81)
        piede_m = calibrazione.in_metri([piede])[0]
        punta_m = piede_m + np.array([appoggio.forza_avanti_n, appoggio.forza_verticale_n]) * scala
        inizio = self._a_widget(adattamento, *piede)
        fine = self._a_widget(adattamento, *calibrazione.in_pixel([punta_m])[0])
        direzione = fine - inizio
        lunghezza = max(float(np.hypot(direzione.x(), direzione.y())), 1e-9)
        versore = direzione / lunghezza
        normale = QPointF(-versore.y(), versore.x())
        punta_sinistra = fine - versore * 14 + normale * 6
        punta_destra = fine - versore * 14 - normale * 6
        for penna in (QPen(QColor(0, 0, 0), 5), QPen(COLORE_FORZA, 3)):
            pittore.setPen(penna)
            pittore.drawLine(inizio, fine)
            pittore.drawLine(fine, punta_sinistra)
            pittore.drawLine(fine, punta_destra)
        etichetta = " · ".join(
            (
                f"{appoggio.in_pesi_corporei:.2f} PC",
                f"{appoggio.risultante_n:.0f} N",
                f"{appoggio.angolo_gradi:+.0f}°",
            )
        )
        pittore.setFont(QFont(self.font().family(), 10, QFont.Weight.Bold))
        pittore.setPen(QPen(QColor(0, 0, 0), 1))
        pittore.drawText(fine + QPointF(9, -7), etichetta)  # ombra: si legge su ogni sfondo
        pittore.setPen(QPen(COLORE_FORZA, 1))
        pittore.drawText(fine + QPointF(8, -8), etichetta)

    def _disegna_frecce(self, pittore: QPainter, adattamento: Adattamento) -> None:
        """Le frecce accese: velocità, accelerazione dal video e dal sensore, forza sul centro di massa."""
        pittore.setFont(QFont(self.font().family(), 9, QFont.Weight.Bold))
        for freccia in self.analisi.frecce_nel_frame():
            colore = COLORI_FRECCE[freccia.tipo]
            inizio = self._a_widget(adattamento, freccia.x, freccia.y)
            fine = self._a_widget(adattamento, freccia.punta_x, freccia.punta_y)
            direzione = fine - inizio
            lunghezza = float(np.hypot(direzione.x(), direzione.y()))
            if lunghezza > 1:
                versore = direzione / lunghezza
                normale = QPointF(-versore.y(), versore.x())
                testa = min(11.0, 0.6 * lunghezza)
                for penna in (QPen(QColor(0, 0, 0), 5), QPen(colore, 3)):
                    pittore.setPen(penna)
                    pittore.drawLine(inizio, fine)
                    pittore.drawLine(fine, fine - versore * testa + normale * testa / 2)
                    pittore.drawLine(fine, fine - versore * testa - normale * testa / 2)
            if freccia.testo:
                # Il numero oltre la punta, dalla parte verso cui la freccia va.
                dove = fine + QPointF(7 if direzione.x() >= 0 else -7, 4)
                larghezza = pittore.fontMetrics().horizontalAdvance(freccia.testo)
                if direzione.x() < 0:
                    dove -= QPointF(larghezza, 0)
                pittore.setPen(QPen(QColor(0, 0, 0), 1))
                pittore.drawText(dove + QPointF(1, 1), freccia.testo)  # ombra: si legge su ogni sfondo
                pittore.setPen(QPen(colore.lighter(125), 1))
                pittore.drawText(dove, freccia.testo)

    def _disegna_barrette(self, pittore: QPainter, adattamento: Adattamento) -> None:
        """L'inclinazione dei sensori allineati: una barretta sul quadratino, girata come il sensore.
        Se il reset è buono resta parallela al pezzo di corpo; tratteggiata e gialla se è incerto."""
        pittore.setFont(QFont(self.font().family(), 9, QFont.Weight.Bold))
        for barretta in self.analisi.barrette_nel_frame():
            centro = self._a_widget(adattamento, barretta.x, barretta.y)
            lontano = self._a_widget(
                adattamento, barretta.x + 100 * barretta.dx, barretta.y + 100 * barretta.dy
            )
            verso = lontano - centro
            lunga = math.hypot(verso.x(), verso.y())
            if lunga < 1e-6:
                continue
            versore = verso / lunga
            inizio, fine = centro - versore * MEZZA_BARRETTA, centro + versore * MEZZA_BARRETTA
            colore = COLORE_DA_CONTROLLARE if barretta.incerta else COLORI_FRECCE["inc"]
            stile = Qt.PenStyle.DotLine if barretta.incerta else Qt.PenStyle.SolidLine
            pittore.setPen(QPen(QColor(0, 0, 0), 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            pittore.drawLine(inizio, fine)
            pittore.setPen(QPen(colore, 4.5, stile, Qt.PenCapStyle.RoundCap))
            pittore.drawLine(inizio, fine)
            if barretta.testo:
                testo = barretta.testo + (" ?" if barretta.incerta else "")
                dove = fine + QPointF(7 if versore.x() >= 0 else -7, 4)
                if versore.x() < 0:
                    dove -= QPointF(pittore.fontMetrics().horizontalAdvance(testo), 0)
                pittore.setPen(QPen(QColor(0, 0, 0), 1))
                pittore.drawText(dove + QPointF(1, 1), testo)  # ombra: si legge su ogni sfondo
                pittore.setPen(QPen(colore.lighter(125), 1))
                pittore.drawText(dove, testo)

    def _disegna_sensori(self, pittore: QPainter, adattamento: Adattamento, esportazione: bool) -> None:
        """Un quadratino dove sta ogni sensore sul corpo; tratteggiato se il posto è solo proposto."""
        mezzo = LATO_SENSORE / 2
        aperto = self.riquadro.chi if self.riquadro is not None and self.riquadro.isVisible() else None
        pittore.setFont(QFont(self.font().family(), 9))
        for sensore, x, y in self.analisi.sensori_nel_frame():
            centro = self._a_widget(adattamento, x, y)
            forma = QRectF(centro.x() - mezzo, centro.y() - mezzo, LATO_SENSORE, LATO_SENSORE)
            pittore.setBrush(QColor(23, 23, 23, 210))
            pittore.setPen(QPen(QColor(0, 0, 0), 4))
            pittore.drawRoundedRect(forma, 3, 3)
            stile = Qt.PenStyle.DotLine if sensore.proposto else Qt.PenStyle.SolidLine
            pittore.setPen(QPen(COLORE_SENSORE, 2, stile))
            pittore.drawRoundedRect(forma, 3, 3)
            pittore.setBrush(Qt.BrushStyle.NoBrush)
            if sensore.chi == aperto and not esportazione:
                pittore.setPen(QPen(COLORE_SELEZIONATO, 1.5))
                pittore.drawRoundedRect(forma.adjusted(-4, -4, 4, 4), 5, 5)
                pittore.setPen(COLORE_SENSORE.lighter(125))
                pittore.drawText(centro + QPointF(mezzo + 6, mezzo + 12), f"IMU {sensore.nome}")

    def _disegna_posa(self, pittore: QPainter, adattamento: Adattamento) -> None:
        """Con un sensore in mano: il segmento a cui si legherebbe, e il sensore sotto il puntatore."""
        if self._dove_posa is None or not self._frame_corrente:
            return
        nel_frame = self._nel_frame(self._dove_posa)
        if nel_frame is None:
            return
        ancora = self.analisi.ancora_sotto(*nel_frame)
        testo = "qui non ci sono punti del corpo"
        if ancora is not None:
            punti = {p.punto: p for p in self.analisi.punti_nel_frame()}
            a, b = punti[ancora.a], punti[ancora.b]
            pittore.setPen(QPen(COLORE_DA_CONTROLLARE, 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            pittore.drawLine(self._a_widget(adattamento, a.x, a.y), self._a_widget(adattamento, b.x, b.y))
            testo = ancora.descrizione()
        mezzo = LATO_SENSORE / 2
        forma = QRectF(self._dove_posa.x() - mezzo, self._dove_posa.y() - mezzo, LATO_SENSORE, LATO_SENSORE)
        pittore.setBrush(QColor(46, 40, 16, 220))
        pittore.setPen(QPen(COLORE_DA_CONTROLLARE, 2, Qt.PenStyle.DashLine))
        pittore.drawRoundedRect(forma, 3, 3)
        pittore.setBrush(Qt.BrushStyle.NoBrush)
        sensore = self.analisi.sensore_sul_corpo(self.posa)
        testo = f"IMU {sensore.nome if sensore is not None else self.posa} · {testo}"
        pittore.setFont(QFont(self.font().family(), 10))
        dove = self._dove_posa + QPointF(14, -10)
        pittore.setPen(QPen(QColor(0, 0, 0), 1))
        pittore.drawText(dove + QPointF(1, 1), testo)
        pittore.setPen(QColor(247, 227, 161))
        pittore.drawText(dove, testo)

    # ----------------------------------------------------------------------- oggetti della scena

    def _disegna_oggetti(self, pittore: QPainter, adattamento: Adattamento, esportazione: bool) -> None:
        """La linea, i blocchi: con il piano della corsa calibrato la loro forma, in prospettiva;
        altrimenti un segno. Quello che si sta mettendo segue il puntatore, e il suo posto di prima
        sbiadisce; lo stesso per quello che si trascina. Con la scheda «Oggetti» davanti quello scelto ha
        le sue maniglie."""
        in_mano = None if esportazione else self.oggetto_in_mano
        portato = None if esportazione else self._oggetto_trascinato
        si_prendono = not esportazione and self.oggetti_da_prendere and in_mano is None
        scritte: list[QRectF] = []
        for oggetto in oggetti_da_disegnare(self.analisi):
            # Di quello che si sta trascinando resta, sbiadito, dov'era: senza la scritta, che è di prima.
            dove_era = portato is not None and oggetto.chiave == portato.chiave
            altrove = oggetto.chiave == in_mano or dove_era
            pittore.setOpacity(OPACITA_TENUTO if altrove else 1.0)
            scelto = not esportazione and oggetto.chiave == self.oggetto_scelto
            scelto = scelto and in_mano is None and not altrove
            self._disegna_oggetto(pittore, adattamento, oggetto, scelto, None if dove_era else scritte)
            if scelto and si_prendono:
                self._disegna_maniglie_dell_oggetto(pittore, adattamento, oggetto)
        pittore.setOpacity(1.0)
        if portato is not None:  # quello che si sta trascinando, dove verrebbe lasciandolo adesso
            self._disegna_oggetto(pittore, adattamento, portato, True, scritte)
            self._disegna_maniglie_dell_oggetto(pittore, adattamento, portato)
        if in_mano is None or self._dove_oggetto is None or not self._frame_corrente:
            return
        nel_frame = self._nel_frame(self._dove_oggetto)
        if nel_frame is not None:
            sotto = anteprima_oggetto(self.analisi, in_mano, *nel_frame)
            self._disegna_oggetto(pittore, adattamento, sotto, True, scritte)

    def _disegna_oggetto(
        self,
        pittore: QPainter,
        adattamento: Adattamento,
        oggetto: OggettoDaDisegnare,
        scelto: bool,
        scritte: list[QRectF] | None,
    ) -> None:
        """Ogni linea ha un bordo scuro, per staccare da qualunque sfondo. Tratteggiata la linea di
        partenza (è la verticale sopra di lei) e la forma di cui non si è detta una dimensione. Un
        oggetto largo, se la camera nello spazio c'è, si disegna anche con i suoi bordi in prospettiva.
        `scritte`: dove stanno le scritte già messe; una nuova che ne coprirebbe una scende di una riga.
        None: senza scritta."""
        colore = COLORE_OGGETTO_SCELTO if scelto else COLORE_OGGETTO
        tondo = (Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        centro = self._a_widget(adattamento, *oggetto.posto)
        contorno = oggetto.contorno
        if contorno is None and oggetto.forma == "linea":
            su = self._direzione(*oggetto.posto, "su")
            if su is not None:  # senza calibrazione: la verticale dichiarata, lunga quanto serve a vederla
                lunga = QUOTA_DELLA_LINEA * min(self.analisi.video.larghezza, self.analisi.video.altezza)
                contorno = np.array([oggetto.posto, np.add(oggetto.posto, su * lunga)])
        cima = centro
        tratteggio = oggetto.forma == "linea" or oggetto.a_occhio
        stile = Qt.PenStyle.DashLine if tratteggio else Qt.PenStyle.SolidLine
        pittore.setBrush(Qt.BrushStyle.NoBrush)
        # Con la camera nello spazio: la sua larghezza, in prospettiva. Sono bordi veri, a tratto pieno.
        dei_bordi = Qt.PenStyle.DashLine if oggetto.a_occhio else Qt.PenStyle.SolidLine
        for bordo in oggetto.bordi:
            spezzata = QPolygonF([self._a_widget(adattamento, float(x), float(y)) for x, y in bordo])
            pittore.setPen(QPen(QColor(0, 0, 0, 150), 4.0, Qt.PenStyle.SolidLine, *tondo))
            pittore.drawPolyline(spezzata)
            pittore.setPen(QPen(colore, 2.2 if scelto else 1.7, dei_bordi, *tondo))
            pittore.drawPolyline(spezzata)
        if contorno is not None:
            linea = QPolygonF([self._a_widget(adattamento, float(x), float(y)) for x, y in contorno])
            cima = linea.last()
        if contorno is not None and not (oggetto.bordi and oggetto.forma == "ostacolo"):
            # Di fianco, sul piano della corsa. Di un ostacolo già disegnato largo sarebbe un doppione.
            chiusa = len(contorno) > 2 and bool(np.allclose(contorno[0], contorno[-1]))
            pittore.setPen(QPen(QColor(0, 0, 0, 150), 4.5, Qt.PenStyle.SolidLine, *tondo))
            pittore.drawPolyline(linea)
            pittore.setPen(QPen(colore, 2.6 if scelto else 2.0, stile, *tondo))
            if chiusa:
                pittore.setBrush(QColor(colore.red(), colore.green(), colore.blue(), 55))
                pittore.drawPolygon(linea)
            else:
                pittore.drawPolyline(linea)
        # Il punto di riferimento: dove si è fatto clic, o dove dice il numero.
        pittore.setPen(QPen(QColor(0, 0, 0, 170), 1))
        pittore.setBrush(colore)
        if contorno is None:  # solo un segno: un rombo, per non confonderlo con un punto del corpo
            lato = 6.0
            rombo = [QPointF(0, -lato), QPointF(lato, 0), QPointF(0, lato), QPointF(-lato, 0)]
            pittore.drawPolygon(QPolygonF([centro + vertice for vertice in rombo]))
        else:
            pittore.drawEllipse(centro, 3.2, 3.2)
        pittore.setBrush(Qt.BrushStyle.NoBrush)
        testo = " · ".join(parte for parte in (oggetto.nome if scelto else "", oggetto.etichetta) if parte)
        if scelto and oggetto.forma in ("linea", "asse"):  # la loro scritta è già il nome, più corto
            testo = oggetto.nome
        if not testo or scritte is None:
            return
        pittore.setFont(QFont(self.font().family(), 9))
        metrica = pittore.fontMetrics()
        in_cima = oggetto.forma in ("linea", "ostacolo")  # la scritta in cima, o sotto il piede
        dove = cima + QPointF(7, 4) if in_cima else centro + QPointF(-12, 17)
        posto = QRectF(
            dove.x(), dove.y() - metrica.ascent(), metrica.horizontalAdvance(testo), metrica.height()
        )
        while any(posto.intersects(altra) for altra in scritte):
            posto.translate(0, metrica.height())
        scritte.append(posto)
        dove = QPointF(posto.left(), posto.top() + metrica.ascent())
        pittore.setPen(QColor(0, 0, 0))
        pittore.drawText(dove + QPointF(1, 1), testo)
        pittore.setPen(COLORE_OGGETTO_SCELTO)
        pittore.drawText(dove, testo)

    def _disegna_maniglie_dell_oggetto(
        self, pittore: QPainter, adattamento: Adattamento, oggetto: OggettoDaDisegnare
    ) -> None:
        """Dell'oggetto scelto: un quadratino sul punto di riferimento, da cui si prende per spostarlo, e
        un tondo sulla maniglia della sua dimensione. Grigi se stanno dove dice un numero: non si
        trascinano."""
        pittore.save()
        pittore.setOpacity(1.0)
        pittore.setBrush(QColor(23, 23, 23))
        chiaro, spento = QColor(255, 255, 255), QColor(150, 150, 150)
        centro = self._a_widget(adattamento, *oggetto.posto)
        pittore.setPen(QPen(spento if oggetto.fermo else chiaro, 1.4))
        pittore.drawRect(QRectF(centro.x() - 4.5, centro.y() - 4.5, 9, 9))
        if oggetto.maniglia is not None:
            pittore.setPen(QPen(spento if oggetto.maniglia_ferma else chiaro, 1.4))
            pittore.drawEllipse(self._a_widget(adattamento, *oggetto.maniglia), 5.5, 5.5)
        pittore.restore()

    def _oggetto_sotto(self, posizione: QPointF) -> tuple[str, str, tuple[float, float]] | None:
        """L'oggetto della scena sotto il puntatore, che cosa se ne prende e dove sta nel frame quel
        punto: la maniglia della dimensione di quello scelto, o il punto di riferimento. Solo con la
        scheda «Oggetti» davanti e l'originale del frame a schermo."""
        adattamento = self._adattamento()
        si_vede = self.mostra_oggetti and self.si_vede("oggetti")
        pronta = self.oggetti_da_prendere and si_vede and self.tap_possibile
        if adattamento is None or not pronta or self.oggetto_in_mano is not None:
            return None

        def lontano(x: float, y: float) -> float:
            punto = self._a_widget(adattamento, float(x), float(y))
            return math.hypot(punto.x() - posizione.x(), punto.y() - posizione.y())

        oggetti = oggetti_da_disegnare(self.analisi)
        for oggetto in oggetti:  # prima la maniglia di quello scelto: sta sopra la sua forma
            scelto = oggetto.chiave == self.oggetto_scelto and oggetto.maniglia is not None
            if scelto and lontano(*oggetto.maniglia) <= RAGGIO_PRESA_PX:
                return oggetto.chiave, oggetto.dimensione, oggetto.maniglia
        vicini = []
        for ordine, oggetto in enumerate(oggetti):
            quanto = lontano(*oggetto.posto)
            if quanto > RAGGIO_PRESA_PX:  # non sul punto di riferimento: lungo la sua forma
                quanto = self._lontano_dalla_forma(adattamento, oggetto, posizione)
                if quanto > TOLLERANZA_PX:
                    continue
            vicini.append((oggetto.chiave != self.oggetto_scelto, quanto, ordine, oggetto))
        if not vicini:
            return None
        oggetto = min(vicini, key=lambda vicino: vicino[:3])[3]
        return oggetto.chiave, POSTO, oggetto.posto

    def _lontano_dalla_forma(
        self, adattamento: Adattamento, oggetto: OggettoDaDisegnare, posizione: QPointF
    ) -> float:
        """Quanti pixel dello schermo separano il puntatore dalle linee di un oggetto; zero dentro una
        forma chiusa, come il blocco."""
        spezzate = [linea for linea in (oggetto.contorno, *oggetto.bordi) if linea is not None]
        quanto = math.inf
        for spezzata in spezzate:
            punti = [self._a_widget(adattamento, float(x), float(y)) for x, y in spezzata]
            chiusa = len(spezzata) > 2 and bool(np.allclose(spezzata[0], spezzata[-1]))
            if chiusa and QPolygonF(punti).containsPoint(posizione, Qt.FillRule.OddEvenFill):
                return 0.0
            for a, b in itertools.pairwise(punti):
                lungo, alto = b.x() - a.x(), b.y() - a.y()
                quadrato = lungo * lungo + alto * alto
                quota = 0.0
                if quadrato > 0:
                    quota = ((posizione.x() - a.x()) * lungo + (posizione.y() - a.y()) * alto) / quadrato
                quota = min(max(quota, 0.0), 1.0)
                quanto = min(
                    quanto,
                    math.hypot(posizione.x() - a.x() - quota * lungo, posizione.y() - a.y() - quota * alto),
                )
        return quanto

    def _prendi_oggetto_sotto(
        self, posizione: QPointF, chiave: str, cosa: str, punto: tuple[float, float]
    ) -> None:
        """Il clic su un oggetto lo sceglie; tenendo premuto e muovendo, lo si trascina."""
        nel_frame = self._nel_frame(posizione, dentro=False)
        scarto = (punto[0] - nel_frame[0], punto[1] - nel_frame[1])
        self._oggetto_preso, self._oggetto_trascinato = (chiave, cosa, posizione, scarto), None
        self._fermo_detto = False
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        if chiave != self.oggetto_scelto and self.al_scegli_oggetto is not None:
            self.al_scegli_oggetto(chiave)

    def _dove_portato(self, posizione: QPointF) -> tuple[float, float] | None:
        """Dove sta, nel frame, il punto preso dell'oggetto con il puntatore lì."""
        nel_frame = self._nel_frame(posizione, dentro=False)
        if nel_frame is None or self._oggetto_preso is None:
            return None
        scarto = self._oggetto_preso[3]
        return nel_frame[0] + scarto[0], nel_frame[1] + scarto[1]

    def _trascina_oggetto(self, evento: QMouseEvent) -> None:
        chiave, cosa, inizio, _scarto = self._oggetto_preso
        fermi = math.hypot(evento.position().x() - inizio.x(), evento.position().y() - inizio.y())
        if self._oggetto_trascinato is None and fermi <= SOGLIA_TRASCINAMENTO_PX:
            return
        perche = oggetto_fermo(self.analisi, chiave, cosa)
        if perche:  # sta dove dice un numero: non si muove, e lo si dice una volta
            if not self._fermo_detto and self.al_oggetto_fermo is not None:
                self.al_oggetto_fermo(perche)
            self._fermo_detto = True
            return
        dove = self._dove_portato(evento.position())
        if dove is None:
            return
        libero = bool(evento.modifiers() & Qt.KeyboardModifier.AltModifier)
        portato = oggetto_trascinato(self.analisi, chiave, cosa, *dove, libero)
        if portato is not None:
            self._oggetto_trascinato = portato
            self.update()

    def _lascia_oggetto_preso(self, evento: QMouseEvent) -> None:
        chiave, cosa, _inizio, _scarto = self._oggetto_preso
        dove = self._dove_portato(evento.position()) if self._oggetto_trascinato is not None else None
        self._oggetto_preso = self._oggetto_trascinato = None
        sui_punti = self.strumento == "punti"  # lì il puntatore sopra un oggetto è la mano aperta
        self.setCursor(Qt.CursorShape.OpenHandCursor if sui_punti else Qt.CursorShape.ArrowCursor)
        if dove is not None and self.al_trascinato_oggetto is not None:
            libero = bool(evento.modifiers() & Qt.KeyboardModifier.AltModifier)
            self.al_trascinato_oggetto(chiave, cosa, *dove, libero)
        self.update()

    def _disegna_lente_dell_oggetto(self, pittore: QPainter, adattamento: Adattamento) -> None:
        """Mentre si trascina un oggetto: accanto, una lente con il video ingrandito attorno al punto che
        si sta portando (il punto di riferimento, o la maniglia), la forma dell'oggetto e un mirino. È lì
        che conta la precisione."""
        portato = self._oggetto_trascinato
        if portato is None or self._oggetto_preso is None:
            return
        punto = portato.posto if self._oggetto_preso[1] == POSTO else portato.maniglia
        if punto is None:
            return
        forme = [spezzata for spezzata in (portato.contorno, *portato.bordi) if spezzata is not None]
        self._disegna_lente_sul_punto(pittore, adattamento, self._a_widget(adattamento, *punto), forme)

    def _disegna_lente_del_riferimento(self, pittore: QPainter, adattamento: Adattamento) -> None:
        """Mentre si trascina un riferimento della calibrazione (un punto fisso) o del piede: la lente."""
        if self._preso is None or self._spostato_a is None:
            return
        nome = self._preso[0]
        del_piede = nome.rsplit(" ", 1)[0] in PUNTI_DEL_PIEDE and nome.endswith((" dx", " sx"))
        if nome in self.analisi.vocabolario_liberi.fissi or del_piede:  # dove conta il centimetro
            self._disegna_lente_sul_punto(pittore, adattamento, self._spostato_a, [])

    def _disegna_lente_sul_punto(
        self, pittore: QPainter, adattamento: Adattamento, qui: QPointF, forme: list[np.ndarray]
    ) -> None:
        """Accanto al punto `qui` (sullo schermo): una lente con il video ingrandito attorno a lui, le
        `forme` (spezzate nel frame codificato) ingrandite come il video e un mirino al centro."""
        immagine = self.immagine_mostrata()
        if immagine is None:
            return
        raggio, volte = RAGGIO_LENTE_OGGETTO, INGRANDIMENTO_LENTE_OGGETTO
        distante = raggio + SCARTO_LENTE_OGGETTO
        # In alto a sinistra del punto; dove non c'è posto, dall'altra parte.
        x = qui.x() - distante if qui.x() - distante - raggio >= 0 else qui.x() + distante
        y = qui.y() - distante if qui.y() - distante - raggio >= 0 else qui.y() + distante
        centro = QPointF(x, y)
        lato = 2 * raggio / volte / adattamento.scala  # in pixel dell'immagine
        sorgente = QRectF(
            (qui.x() - adattamento.scostamento_x) / adattamento.scala - lato / 2,
            (qui.y() - adattamento.scostamento_y) / adattamento.scala - lato / 2,
            lato,
            lato,
        )
        cerchio = QPainterPath()
        cerchio.addEllipse(centro, raggio, raggio)
        tondo = (Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        pittore.save()
        pittore.setOpacity(1.0)
        pittore.setClipPath(cerchio)
        pittore.fillPath(cerchio, QColor(24, 24, 24))
        pittore.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)  # pixel nitidi
        pittore.drawImage(QRectF(x - raggio, y - raggio, 2 * raggio, 2 * raggio), immagine, sorgente)
        pittore.setBrush(Qt.BrushStyle.NoBrush)
        for spezzata in forme:  # la forma, ingrandita come il video
            punti = [self._a_widget(adattamento, float(a), float(b)) for a, b in spezzata]
            linea = QPolygonF([centro + (p - qui) * volte for p in punti])
            pittore.setPen(QPen(QColor(0, 0, 0, 150), 3.6, Qt.PenStyle.SolidLine, *tondo))
            pittore.drawPolyline(linea)
            pittore.setPen(QPen(COLORE_OGGETTO_SCELTO, 1.6, Qt.PenStyle.SolidLine, *tondo))
            pittore.drawPolyline(linea)
        for avanti, in_alto in ((1, 0), (-1, 0), (0, 1), (0, -1)):  # il mirino, aperto al centro
            da = centro + QPointF(avanti * 7, in_alto * 7)
            a = centro + QPointF(avanti * raggio, in_alto * raggio)
            pittore.setPen(QPen(QColor(0, 0, 0, 170), 2.4))
            pittore.drawLine(da, a)
            pittore.setPen(QPen(QColor(255, 255, 255), 1.0))
            pittore.drawLine(da, a)
        pittore.restore()
        pittore.setBrush(Qt.BrushStyle.NoBrush)
        pittore.setPen(QPen(QColor(0, 0, 0, 170), 4.0))
        pittore.drawEllipse(centro, raggio, raggio)
        pittore.setPen(QPen(QColor(237, 237, 237), 1.8))
        pittore.drawEllipse(centro, raggio, raggio)

    def corsa_verso_destra(self) -> bool:
        """Sullo schermo il verso di corsa del piano calibrato va verso destra (com'è il video adesso:
        girato, allo specchio). Vero anche quando non si può dire."""
        calibrazione, adattamento = self.analisi.calibrazione(Piano.MOTO), self._adattamento()
        if calibrazione is None or adattamento is None:
            return True
        video = self.analisi.video
        in_mezzo = calibrazione.in_metri([(video.larghezza / 2, video.altezza / 2)])[0]
        avanti = calibrazione.in_pixel([(in_mezzo[0] + 0.1, in_mezzo[1])])[0]
        qui = self._a_widget(adattamento, video.larghezza / 2, video.altezza / 2)
        return self._a_widget(adattamento, float(avanti[0]), float(avanti[1])).x() >= qui.x()

    def _disegna_riferimento_in_mano(self, pittore: QPainter, adattamento: Adattamento) -> None:
        """Il riferimento che si sta mettendo segue il puntatore: un quadratino tratteggiato e il nome."""
        if self.riferimento_in_mano is None or self._dove_riferimento is None or not self._frame_corrente:
            return
        if self._nel_frame(self._dove_riferimento) is None:
            return
        qui = self._dove_riferimento
        pittore.save()
        pittore.setOpacity(1.0)
        pittore.setBrush(Qt.BrushStyle.NoBrush)
        quadrato = QRectF(qui.x() - 6, qui.y() - 6, 12, 12)
        pittore.setPen(QPen(QColor(0, 0, 0, 170), 3.0))
        pittore.drawRect(quadrato)
        pittore.setPen(QPen(COLORE_OGGETTO_SCELTO, 1.4, Qt.PenStyle.DashLine))
        pittore.drawRect(quadrato)
        pittore.setFont(QFont(self.font().family(), 9))
        dove = qui + QPointF(10, -9)
        pittore.setPen(QColor(0, 0, 0))
        pittore.drawText(dove + QPointF(1, 1), self.riferimento_in_mano)
        pittore.setPen(COLORE_OGGETTO_SCELTO)
        pittore.drawText(dove, self.riferimento_in_mano)
        pittore.restore()

    def inizia_riferimento(self, nome: str | None) -> None:
        """Prende in mano un riferimento della calibrazione (None: lo lascia): il prossimo clic sul video
        lo mette."""
        self.riferimento_in_mano, self._dove_riferimento = nome, None
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.update()

    def lascia_riferimento(self, posizione: QPointF) -> bool:
        """Mette il riferimento in mano dove sta il puntatore. Falso se lì il video non c'è."""
        nel_frame = self._nel_frame(posizione) if self.tap_possibile else None
        if self.riferimento_in_mano is None or nel_frame is None or self.al_metti_riferimento is None:
            return False
        self.al_metti_riferimento(self.riferimento_in_mano, *nel_frame)
        return True

    def inizia_oggetto(self, chiave: str | None) -> None:
        """Prende in mano un oggetto della scena (None: lo lascia): il prossimo clic sul video lo mette."""
        self.oggetto_in_mano, self._dove_oggetto = chiave, None
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.update()

    def lascia_oggetto(self, posizione: QPointF) -> bool:
        """Mette l'oggetto in mano dove sta il puntatore. Falso se lì il video non c'è."""
        nel_frame = self._nel_frame(posizione) if self.tap_possibile else None
        if self.oggetto_in_mano is None or nel_frame is None or self.al_metti_oggetto is None:
            return False
        self.al_metti_oggetto(self.oggetto_in_mano, *nel_frame)
        return True

    # ----------------------------------------------------------------------- chi è l'atleta

    def inizia_scelta_atleta(self, indice: int, persone: np.ndarray | None) -> None:
        """Il coach deve dire chi è l'atleta nel frame `indice`: un clic su una delle persone trovate,
        o un riquadro trascinato attorno a lui (senza persone, solo il riquadro)."""
        vuoto = np.empty((0, 4))
        self.scelta_atleta = (indice, vuoto if persone is None else np.asarray(persone, float)[:, :4])
        self._atleta_sopra = self._atleta_premuto = self._atleta_trascinato = None
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.update()

    def fine_scelta_atleta(self) -> None:
        self.scelta_atleta = None
        self._atleta_sopra = self._atleta_premuto = self._atleta_trascinato = None
        self.update()

    def _riquadro_a_widget(self, adattamento: Adattamento, riquadro: np.ndarray) -> QRectF:
        """Un riquadro del frame codificato (x1, y1, x2, y2) a schermo, anche con il video ruotato."""
        a = self._a_widget(adattamento, float(riquadro[0]), float(riquadro[1]))
        b = self._a_widget(adattamento, float(riquadro[2]), float(riquadro[3]))
        return QRectF(a, b).normalized()

    def _persona_sotto(self, posizione: QPointF) -> int | None:
        """La persona il cui riquadro contiene il puntatore; fra più di una, la più piccola."""
        adattamento = self._adattamento()
        if self.scelta_atleta is None or adattamento is None:
            return None
        sotto = [
            (forma.width() * forma.height(), n)
            for n, riquadro in enumerate(self.scelta_atleta[1])
            if (forma := self._riquadro_a_widget(adattamento, riquadro)).contains(posizione)
        ]
        return min(sotto)[1] if sotto else None

    def _sceglie_qui(self) -> bool:
        """Si sta scegliendo l'atleta e a schermo c'è il frame della scelta."""
        return (
            self.scelta_atleta is not None
            and self._frame_corrente
            and self.analisi.indice == self.scelta_atleta[0]
        )

    def _disegna_atleta(self, pittore: QPainter, adattamento: Adattamento) -> None:
        """Mentre si sceglie: le persone trovate, contornate e numerate, quella sotto il puntatore in
        arancione, e il riquadro che si sta trascinando. Altrimenti, nel frame in cui il coach ha
        indicato l'atleta, il suo riquadro."""
        pittore.save()
        pittore.setFont(QFont(self.font().family(), 10, QFont.Weight.DemiBold))
        pittore.setBrush(Qt.BrushStyle.NoBrush)
        if self._sceglie_qui():
            for n, riquadro in enumerate(self.scelta_atleta[1]):
                forma = self._riquadro_a_widget(adattamento, riquadro)
                sopra = n == self._atleta_sopra and self._atleta_trascinato is None
                colore = COLORE_ATLETA if sopra else QColor(255, 255, 255)
                if sopra:
                    pittore.fillRect(forma, QColor(255, 153, 0, 30))
                pittore.setPen(
                    QPen(colore, 3 if sopra else 2, Qt.PenStyle.SolidLine if sopra else Qt.PenStyle.DashLine)
                )
                pittore.drawRect(forma)
                self._cartellino(pittore, forma, str(n + 1), colore)
            if self._atleta_premuto is not None and self._atleta_trascinato is not None:
                forma = QRectF(self._atleta_premuto, self._atleta_trascinato).normalized()
                pittore.fillRect(forma, QColor(255, 153, 0, 30))
                pittore.setPen(QPen(COLORE_ATLETA, 3))
                pittore.drawRect(forma)
                self._cartellino(pittore, forma, "atleta", COLORE_ATLETA)
        elif self.scelta_atleta is None and self.strumento == "punti" and self._frame_corrente:
            indicato = self.analisi.atleta_indicato().get(self.analisi.indice)
            if indicato is not None:
                forma = self._riquadro_a_widget(adattamento, indicato)
                pittore.setPen(QPen(COLORE_ATLETA, 2, Qt.PenStyle.DashLine))
                pittore.drawRect(forma)
                self._cartellino(pittore, forma, "atleta indicato", COLORE_ATLETA)
        pittore.restore()

    @staticmethod
    def _cartellino(pittore: QPainter, forma: QRectF, testo: str, colore: QColor) -> None:
        """Il nome di un riquadro, appena sopra il suo angolo in alto a sinistra."""
        larghezza = pittore.fontMetrics().horizontalAdvance(testo) + 14
        cartellino = QRectF(forma.left(), forma.top() - 22, larghezza, 20)
        pittore.fillRect(cartellino, colore)
        pittore.setPen(QColor(23, 23, 23))
        pittore.drawText(cartellino, Qt.AlignmentFlag.AlignCenter, testo)

    def _premi_per_l_atleta(self, evento: QMouseEvent) -> None:
        if self._sceglie_qui() and self._nel_frame(evento.position()) is not None:
            self._atleta_premuto, self._atleta_trascinato = evento.position(), None

    def _muovi_per_l_atleta(self, evento: QMouseEvent) -> None:
        if self._atleta_premuto is not None:
            dove = evento.position()
            lontano = math.hypot(dove.x() - self._atleta_premuto.x(), dove.y() - self._atleta_premuto.y())
            if self._atleta_trascinato is not None or lontano > SOGLIA_TRASCINAMENTO_PX:
                self._atleta_trascinato = dove
        else:
            self._atleta_sopra = self._persona_sotto(evento.position()) if self._sceglie_qui() else None
            sopra = self._atleta_sopra is not None
            self.setCursor(Qt.CursorShape.PointingHandCursor if sopra else Qt.CursorShape.CrossCursor)
        self.update()

    def _lascia_per_l_atleta(self, evento: QMouseEvent) -> None:
        """Un riquadro trascinato è l'atleta; un clic su una persona, quella persona."""
        premuto, trascinato = self._atleta_premuto, self._atleta_trascinato
        self._atleta_premuto = self._atleta_trascinato = None
        self.update()
        if premuto is None or not self._sceglie_qui() or self.al_atleta_scelto is None:
            return
        if trascinato is not None:
            a, b = self._nel_frame(premuto, dentro=False), self._nel_frame(trascinato, dentro=False)
            video = self.analisi.video
            x = sorted(float(np.clip(v, 0, video.larghezza - 1)) for v in (a[0], b[0]))
            y = sorted(float(np.clip(v, 0, video.altezza - 1)) for v in (a[1], b[1]))
            if x[1] - x[0] >= RIQUADRO_MINIMO_PX and y[1] - y[0] >= RIQUADRO_MINIMO_PX:
                self.al_atleta_scelto((x[0], y[0], x[1], y[1]))
            return
        sotto = self._persona_sotto(evento.position())
        if sotto is not None:
            self.al_atleta_scelto(tuple(float(v) for v in self.scelta_atleta[1][sotto]))

    def inizia_posa(self, id_sorgente: str | None) -> None:
        """Prende in mano un sensore (None: lo lascia): il prossimo clic sul video lo mette sul corpo."""
        self.posa, self._dove_posa = id_sorgente, None
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.update()

    def muovi_posa(self, posizione: QPointF) -> None:
        """Il sensore in mano segue il puntatore (anche mentre lo si trascina dal vassoio)."""
        self._dove_posa = posizione
        self.update()

    def lascia_posa(self, posizione: QPointF) -> bool:
        """Mette il sensore in mano dove sta il puntatore. Falso se lì il video non c'è."""
        nel_frame = self._nel_frame(posizione) if self.tap_possibile else None
        if self.posa is None or nel_frame is None or self.al_metti_sensore is None:
            return False
        self.al_metti_sensore(self.posa, *nel_frame)
        return True

    def nome_sotto(self, posizione: QPointF) -> str | None:
        """Per il suggerimento: il nome del sensore o «centro di massa» sotto il puntatore."""
        cosa = self.cosa_sotto(posizione)
        return None if cosa is None else self.analisi.nome_di(cosa)

    def cosa_sotto(self, posizione: QPointF) -> str | None:
        """Il sensore o il centro di massa sotto il puntatore: «imu:<sorgente>», «centro di massa»."""
        adattamento = self._adattamento()
        if adattamento is None or not self._frame_corrente:
            return None
        vicini = []
        sensori = self.analisi.sensori_nel_frame() if self.mostra_imu and self.si_vede("marker") else []
        for sensore, x, y in sensori:
            centro = self._a_widget(adattamento, x, y)
            vicini.append((math.hypot(centro.x() - posizione.x(), centro.y() - posizione.y()), sensore.chi))
        con_il_centro = self.mostra_centro_di_massa and self.si_vede("centro")
        con_il_centro = con_il_centro and self.analisi.si_vede_adesso(COSA_CENTRO)
        centro_di_massa = self.analisi.centro_di_massa_nel_frame() if con_il_centro else None
        if centro_di_massa is not None:
            centro = self._a_widget(adattamento, centro_di_massa.x, centro_di_massa.y)
            distanza = math.hypot(centro.x() - posizione.x(), centro.y() - posizione.y())
            vicini.append((distanza, CENTRO_DI_MASSA))
        vicini = [v for v in vicini if v[0] <= RAGGIO_PRESA_PX]
        return min(vicini)[1] if vicini else None

    def dove_sta(self, chi: str) -> QPointF | None:
        """Dove sta a schermo, in questo frame, un punto, il centro di massa o un sensore."""
        adattamento = self._adattamento()
        if adattamento is None:
            return None
        if chi == CENTRO_DI_MASSA:
            centro = self.analisi.centro_di_massa_nel_frame()
            return None if centro is None else self._a_widget(adattamento, centro.x, centro.y)
        if chi.startswith(PREFISSO_IMU):
            dove = self.analisi.posizione_del_sensore(chi.removeprefix(PREFISSO_IMU))
            return None if dove is None else self._a_widget(adattamento, *dove)
        punto = next((p for p in self.analisi.punti_nel_frame() if p.punto == chi), None)
        return None if punto is None else self._a_widget(adattamento, punto.x, punto.y)

    def sistema_riquadro(self) -> None:
        """Il riquadro aperto accanto al suo punto; se in questo frame il punto non c'è, in alto a
        sinistra."""
        riquadro = self.riquadro
        if riquadro is None or not riquadro.isVisible():
            return
        larghezza, altezza = riquadro.width(), riquadro.sizeHint().height()
        dove = self.dove_sta(riquadro.chi)
        if dove is None:
            x, y = 12.0, 64.0
        else:
            x = dove.x() - larghezza - 22
            if x < 8:
                x = dove.x() + 22
            y = dove.y() + 18
            if y + altezza > self.height() - 8:
                y = dove.y() - altezza - 18
        x = min(max(x, 8), max(self.width() - larghezza - 8, 8))
        y = min(max(y, 8), max(self.height() - altezza - 8, 8))
        riquadro.move(round(x), round(y))
        riquadro.raise_()

    def _disegna_marker(self, pittore: QPainter, adattamento: Adattamento) -> None:
        """Un anello tratteggiato attorno a ogni marker rilevato; per gli ArUco, codice e punto."""
        for marker in self.marker:
            centro = self._a_widget(adattamento, *marker.xy)
            raggio = (np.sqrt(marker.area / np.pi) + 3) * adattamento.scala
            pittore.setPen(QPen(QColor(0, 0, 0), 3))
            pittore.drawEllipse(centro, raggio, raggio)
            pittore.setPen(QPen(COLORE_MARKER, 1.5, Qt.PenStyle.DashLine))
            pittore.drawEllipse(centro, raggio, raggio)
            if marker.codice is not None:
                etichetta = f"#{marker.codice}" + (f" {marker.punto}" if marker.punto else "")
                pittore.drawText(centro + QPointF(raggio + 3, raggio), etichetta)

    def _spazio_del_pulsante(self, visibile: QRectF, esportazione: bool) -> float:
        """Quanto scendere, in alto a destra, per non finire sotto il pulsante «Sul video»."""
        chip = self.pulsante_sul_video
        if esportazione or chip is None or not chip.isVisible():
            return 0.0
        return max(0.0, chip.geometry().bottom() + 4 - visibile.top())

    def _disegna_cronometri(self, pittore: QPainter, visibile: QRectF, esportazione: bool = False) -> None:
        """I cronometri negli angoli della parte visibile del video, uno sotto l'altro."""
        font = QFont(self.font().family(), 13, QFont.Weight.Bold)
        pittore.setFont(font)
        metrica = QFontMetricsF(font)
        altezza_riga = metrica.height() + 8
        righe: dict[Angolo, int] = dict.fromkeys(Angolo, 0)
        # In alto a sinistra ci sono già le etichette degli eventi: si parte sotto di loro.
        righe[Angolo.ALTO_SINISTRA] = len(self.analisi.eventi_da_mostrare())
        for cronometro, lettura in self.analisi.cronometri_da_mostrare():
            riga = riga_a_schermo(cronometro, lettura)
            larghezza = metrica.horizontalAdvance(riga) + 14
            n = righe[cronometro.angolo]
            righe[cronometro.angolo] += 1
            sinistra = cronometro.angolo in (Angolo.ALTO_SINISTRA, Angolo.BASSO_SINISTRA)
            alto = cronometro.angolo in (Angolo.ALTO_SINISTRA, Angolo.ALTO_DESTRA)
            x = visibile.left() + 8 if sinistra else visibile.right() - 8 - larghezza
            in_alto_a_destra = cronometro.angolo is Angolo.ALTO_DESTRA
            sotto_il_pulsante = self._spazio_del_pulsante(visibile, esportazione) if in_alto_a_destra else 0.0
            y = (
                visibile.top() + 8 + sotto_il_pulsante + n * altezza_riga
                if alto
                else visibile.bottom() - 8 - (n + 1) * altezza_riga
            )
            riquadro = QRectF(x, y, larghezza, altezza_riga - 4)
            colore = QColor(COLORI.get(cronometro.colore, "#ffffff"))
            pittore.setPen(QPen(colore, 1.5) if lettura.stato is Stato.FERMO else Qt.PenStyle.NoPen)
            pittore.setBrush(QColor(0, 0, 0, 170))
            pittore.drawRoundedRect(riquadro, 4, 4)
            pittore.setBrush(Qt.BrushStyle.NoBrush)
            pittore.setPen(QPen(colore if lettura.stato is not Stato.PRIMA else colore.darker(140), 1))
            pittore.drawText(riquadro, Qt.AlignmentFlag.AlignCenter, riga)
        if not self.mostra_fotocellule:
            return
        for lettura in self.analisi.fotocellule_nel_frame():
            riga = f"fotocellule  {lettura.tempo_s:.3f} s" + ("" if lettura.sincronizzata else "  ⚠")
            if lettura.porta is not None:  # il primo frame dopo il passaggio
                riga += f"   porta {lettura.porta.nome}: {lettura.porta.tempo_s:.3f} s"
            larghezza = metrica.horizontalAdvance(riga) + 14
            n = righe[Angolo.BASSO_SINISTRA]
            righe[Angolo.BASSO_SINISTRA] += 1
            riquadro = QRectF(
                visibile.left() + 8,
                visibile.bottom() - 8 - (n + 1) * altezza_riga,
                larghezza,
                altezza_riga - 4,
            )
            pittore.setPen(QPen(COLORE_FOTOCELLULE, 2) if lettura.porta is not None else Qt.PenStyle.NoPen)
            pittore.setBrush(QColor(0, 0, 0, 170))
            pittore.drawRoundedRect(riquadro, 4, 4)
            pittore.setBrush(Qt.BrushStyle.NoBrush)
            pittore.setPen(COLORE_FOTOCELLULE)
            pittore.drawText(riquadro, Qt.AlignmentFlag.AlignCenter, riga)

    def _disegna_griglia(self, pittore: QPainter, adattamento: Adattamento) -> None:
        """Linee ogni 0,5 m (ogni metro con i numeri) sui piani calibrati, attorno ai riferimenti.
        Senza calibrazione, una griglia regolare sull'immagine, per allineare a occhio."""
        if self.analisi.calibrazione(Piano.MOTO) is None and self.analisi.calibrazione(Piano.TERRENO) is None:
            self._disegna_griglia_semplice(pittore, adattamento)
            return
        for piano, colore in ((Piano.MOTO, QColor(80, 220, 255)), (Piano.TERRENO, QColor(255, 230, 80))):
            calibrazione = self.analisi.calibrazione(piano)
            if calibrazione is None:
                continue
            reali = np.array([r.reale for r in calibrazione.ricetta.riferimenti])
            x0, y0 = np.floor(reali.min(axis=0) * 2) / 2 - 0.5
            x1, y1 = np.ceil(reali.max(axis=0) * 2) / 2 + 0.5
            for valore in np.arange(x0, x1 + 1e-9, 0.5):
                self._linea_del_piano(
                    pittore, adattamento, calibrazione, [(valore, y0), (valore, y1)], colore, valore
                )
            for valore in np.arange(y0, y1 + 1e-9, 0.5):
                self._linea_del_piano(
                    pittore, adattamento, calibrazione, [(x0, valore), (x1, valore)], colore, valore
                )

    def _disegna_griglia_semplice(self, pittore: QPainter, adattamento: Adattamento) -> None:
        if self.immagine is None:
            return
        larghezza, altezza = self.immagine.width(), self.immagine.height()
        passo = larghezza / COLONNE_GRIGLIA
        pittore.save()
        pittore.setPen(QPen(QColor(255, 255, 255, 70), 1))
        for k in range(1, COLONNE_GRIGLIA):
            x, _ = adattamento.a_widget(k * passo - 0.5, 0)
            pittore.drawLine(
                QPointF(x, adattamento.scostamento_y),
                QPointF(x, adattamento.scostamento_y + altezza * adattamento.scala),
            )
        for k in range(1, math.ceil(altezza / passo)):
            _, y = adattamento.a_widget(0, k * passo - 0.5)
            pittore.drawLine(
                QPointF(adattamento.scostamento_x, y),
                QPointF(adattamento.scostamento_x + larghezza * adattamento.scala, y),
            )
        pittore.restore()

    def _linea_del_piano(
        self, pittore, adattamento, calibrazione, estremi, colore: QColor, valore: float
    ) -> None:
        # Si segmenta la linea: con la prospettiva resta dritta, ma un estremo può finire dietro la camera.
        reali = np.linspace(estremi[0], estremi[1], 40)
        pixel = calibrazione.in_pixel(reali)
        intero = abs(valore - round(valore)) < 1e-9
        pittore.setPen(
            QPen(colore, 1.5 if intero else 0.7, Qt.PenStyle.SolidLine if intero else Qt.PenStyle.DotLine)
        )
        punti = [self._a_widget(adattamento, x, y) for x, y in pixel]
        for a, b in itertools.pairwise(punti):
            pittore.drawLine(a, b)
        if intero:
            pittore.drawText(punti[0] + QPointF(3, -3), f"{valore:g} m")

    def _direzione(self, x: float, y: float, verso: str, calibrata: bool = True) -> np.ndarray | None:
        """Versore nel frame codificato della direzione vera ("su", "giu", "avanti") nel punto (x, y).

        Con il piano di moto calibrato segue la prospettiva, che cambia da punto a punto;
        altrimenti usa l'orientamento dichiarato. None se non c'è né l'uno né l'altro.
        """
        calibrazione = self.analisi.calibrazione(Piano.MOTO) if calibrata else None
        if calibrazione is not None:
            passo = {"su": (0.0, 0.1), "giu": (0.0, -0.1), "avanti": (0.1, 0.0)}[verso]
            vicino = calibrazione.in_pixel([calibrazione.in_metri([[x, y]])[0] + passo])[0]
            direzione = vicino - (x, y)
            return direzione / max(float(np.hypot(*direzione)), 1e-9)
        if self.analisi.orientamento is None:
            return None
        avanti, su = self.analisi.orientamento.assi(self.analisi.video.rotazione_gradi)
        return {"su": su, "giu": -su, "avanti": avanti}[verso]

    def _disegna_il_centro_di_massa(self, pittore: QPainter, adattamento: Adattamento) -> None:
        """Il punto e la sua verticale: due cose, ognuna accesa o spenta e con la sua regola."""
        adesso = self.analisi.si_vede_adesso
        verticale = self.mostra_verticale_centro_di_massa and adesso(COSA_VERTICALE)
        punto = self.mostra_centro_di_massa and adesso(COSA_CENTRO)
        centro = self.analisi.centro_di_massa_da_mostrare() if verticale or punto else None
        if centro is None:
            return
        pittore.setOpacity(OPACITA_TENUTO if centro.tenuto else 1.0)
        if verticale:
            self._disegna_verticale(pittore, adattamento, centro.x, centro.y)
        if not punto:
            return
        c = self._a_widget(adattamento, centro.x, centro.y)
        stimato = centro.provenienza is Provenienza.DEDOTTO
        pittore.setPen(
            QPen(COLORE_CENTRO_DI_MASSA, 2, Qt.PenStyle.DotLine if stimato else Qt.PenStyle.SolidLine)
        )
        pittore.setBrush(Qt.BrushStyle.NoBrush)
        pittore.drawEllipse(c, 8, 8)
        pittore.drawLine(c - QPointF(12, 0), c + QPointF(12, 0))
        pittore.drawLine(c - QPointF(0, 12), c + QPointF(0, 12))
        pittore.drawText(c + QPointF(11, 16), "CM")

    def _disegna_verticale(self, pittore: QPainter, adattamento: Adattamento, x: float, y: float) -> None:
        """La verticale vera per (x, y), da un bordo all'altro dell'immagine."""
        su = self._direzione(x, y, "su")
        if su is None:
            return
        lunghezza = float(np.hypot(self.analisi.video.larghezza, self.analisi.video.altezza))
        alto = self._a_widget(adattamento, x + su[0] * lunghezza, y + su[1] * lunghezza)
        basso = self._a_widget(adattamento, x - su[0] * lunghezza, y - su[1] * lunghezza)
        immagine = QRectF(
            adattamento.scostamento_x,
            adattamento.scostamento_y,
            self.immagine.width() * adattamento.scala,
            self.immagine.height() * adattamento.scala,
        )
        pittore.save()
        pittore.setClipRect(immagine)  # la linea resta dentro il video
        pittore.setPen(QPen(COLORE_CENTRO_DI_MASSA, 2, Qt.PenStyle.DashLine))
        pittore.drawLine(alto, basso)
        pittore.restore()

    def _disegna_misura(
        self,
        pittore: QPainter,
        adattamento: Adattamento,
        misura: MisuraNelFrame,
        esportazione: bool = False,
        scala: float = 1.0,
    ) -> None:
        """La misura sul video: i segmenti, per gli angoli l'arco fra le due direzioni e, per le
        inclinazioni, il riferimento tratteggiato (la verticale o l'orizzontale vera), e il valore in una
        pastiglia scura nel colore della misura. La misura scelta nell'elenco si disegna più spessa."""
        operazione = misura.ricetta.operazione
        punti = [self._a_widget(adattamento, x, y) for x, y in misura.punti]
        tinta = angoli.colore(misura.nome, misura.libera)
        # La misura scelta è lo stato dell'interfaccia: nelle immagini esportate non si accende.
        scelta = not esportazione and misura.chiave is not None and misura.chiave == self.misura_scelta
        spessore = (3.2 if scelta else 2.0) * scala
        pittore.setPen(QPen(tinta, spessore))
        raggio = (26.0 if scelta else 22.0) * scala
        vertice: QPointF | None = None
        direzioni: tuple[QPointF, QPointF] | None = None
        segmento: tuple[QPointF, QPointF] | None = None
        """Il segmento misurato rispetto a un riferimento: il numero va a metà, di lato."""
        etichetta_in: QPointF | None = None
        tratteggio = QPen(COLORE_VERTICALE, 1.2 * scala, Qt.PenStyle.DashLine)
        if operazione is Operazione.ANGOLO:
            a, b, c = punti
            pittore.drawLine(a, b)
            pittore.drawLine(b, c)
            vertice, direzioni = b, (_versore(a - b), _versore(c - b))
        elif operazione in (Operazione.ANGOLO_TRA_SEGMENTI, Operazione.ANGOLO_CON_SEGNO):
            p1, p2, p3, p4 = punti
            if operazione is Operazione.ANGOLO_CON_SEGNO:
                # Dalla linea del primo segmento, prolungata oltre il vertice, al secondo (l'anca dal busto).
                pittore.drawLine(p1, p2)
                pittore.drawLine(p3, p4)
                prima = _versore(p2 - p1)
                pittore.setPen(tratteggio)
                pittore.drawLine(p3, p3 + prima * _lunghezza(p4 - p3))
                vertice, direzioni, segmento = p3, (prima, _versore(p4 - p3)), (p3, p4)
            else:
                pittore.drawLine(p1, p2)
                pittore.drawLine(p3, p4)
                seconda = _versore(p4 - p3)
                if _lunghezza(p3 - p1) > 2:  # partono da punti diversi: il secondo si riporta sul primo
                    pittore.setPen(tratteggio)
                    pittore.drawLine(p1, p1 + seconda * _lunghezza(p4 - p3))
                vertice, direzioni = p1, (_versore(p2 - p1), seconda)
        elif operazione is Operazione.DISTANZA:
            pittore.drawLine(punti[0], punti[1])
            # Un segmento "solo disegno" non ha etichetta: è un riferimento visivo.
            etichetta_in = None if misura.ricetta.parametri.get("solo_disegno") else (punti[0] + punti[1]) / 2
        elif operazione is Operazione.DISTANZA_PUNTO_RETTA:
            etichetta_in = self._disegna_punto_retta(pittore, adattamento, misura, tinta)
        elif operazione in (Operazione.DISTANZA_IN_AVANTI, Operazione.DISTANZA_IN_ALTO):
            pittore.setPen(QPen(tinta, 1.4, Qt.PenStyle.DotLine))
            pittore.drawLine(punti[0], punti[1])
            etichetta_in = (punti[0] + punti[1]) / 2
        elif (
            operazione is Operazione.INCLINAZIONE
            and (
                riferimento := self._direzione(
                    *misura.punti[0], misura.ricetta.parametri["riferimento"], misura.piano == str(Piano.MOTO)
                )
            )
            is not None
        ):
            # Il segmento e, tratteggiato, il riferimento (verticale o orizzontale) della stessa lunghezza.
            if misura.ricetta.ingredienti[-1].endswith(CENTRO_DI_MASSA):  # la retta fino al centro di massa
                pittore.setPen(QPen(tinta, spessore - 0.6, Qt.PenStyle.DashLine))
            pittore.drawLine(punti[0], punti[1])
            (x1, y1), (x2, y2) = misura.punti
            lunghezza = float(np.hypot(x2 - x1, y2 - y1))
            fine = self._a_widget(
                adattamento, x1 + riferimento[0] * lunghezza, y1 + riferimento[1] * lunghezza
            )
            pittore.setPen(tratteggio)
            pittore.drawLine(punti[0], fine)
            vertice, direzioni = punti[0], (_versore(fine - punti[0]), _versore(punti[1] - punti[0]))
            if not misura.ricetta.ingredienti[-1].endswith(CENTRO_DI_MASSA):  # lunga: il numero sta al piede
                segmento = (punti[0], punti[1])
        testo = angoli.valore_breve(misura.valore, misura.unita, operazione in MISURE_CON_SEGNO)
        if vertice is not None and direzioni is not None:
            pittore.setPen(QPen(tinta, (2.4 if scelta else 1.8) * scala))
            pittore.setBrush(Qt.BrushStyle.NoBrush)
            mezzo = angoli.arco(pittore, vertice, *direzioni, raggio)
            if operazione is Operazione.ANGOLO:
                # Fuori dall'angolo, dalla parte opposta dell'arco: davanti al ginocchio c'è posto.
                etichetta = vertice - mezzo * (raggio + 6 * scala)
            elif segmento is not None:
                # A metà del segmento, sempre dallo stesso lato (a destra di chi va dal primo punto al
                # secondo): non salta di là quando il segmento passa per la verticale. Vicino all'arco ci
                # sono il centro di massa e le altre articolazioni.
                lungo = _versore(segmento[1] - segmento[0])
                etichetta = (segmento[0] + segmento[1]) / 2 + QPointF(-lungo.y(), lungo.x()) * 18 * scala
            else:
                # Oltre l'arco e di lato: un angolo piccolo non copre le due righe.
                normale = QPointF(-mezzo.y(), mezzo.x())
                etichetta = vertice + mezzo * (raggio + 14 * scala) + normale * 16 * scala
            pixel = round(12 * scala)
            angoli.pastiglia(pittore, etichetta, _con_il_nome(misura, testo), tinta, scelta, pixel)
            return
        if etichetta_in is None:
            return
        angoli.pastiglia(
            pittore, etichetta_in + QPointF(0, -14 * scala), _con_il_nome(misura, testo), tinta, scelta,
            round(12 * scala),
        )  # fmt: skip

    def _disegna_riquadro_angoli(
        self,
        pittore: QPainter,
        adattamento: Adattamento,
        visibile: QRectF,
        mostrate: list[MisuraNelFrame],
        scala: float,
        esportazione: bool = False,
    ) -> None:
        """I numeri grandi delle misure sul video, in un angolo: si leggono anche fra tanti archi."""
        righe = [
            angoli.RigaDelRiquadro(
                f"✎ {misura.nome}" if misura.libera else angoli.nome_breve(misura.nome),
                angoli.valore_breve(
                    misura.valore, misura.unita, misura.ricetta.operazione in MISURE_CON_SEGNO
                ),
                angoli.colore(misura.nome, misura.libera),
                misura.tenuta,
            )
            # Le misure tue per prime: se le righe sono troppe, restano loro.
            for misura in sorted(
                mostrate,
                key=lambda m: (not m.libera, angoli.GRUPPI.index(angoli.gruppo(m.nome, m.libera)), m.nome),
            )
            if not misura.ricetta.parametri.get("solo_disegno")
        ]
        # In basso, sopra la fase (appoggio o volo), che sta in basso al centro.
        sotto = 46.0 if self.mostra_fase and self.analisi.fase_nel_frame(self.fonte_appoggi) else 0.0
        if not righe:
            return
        posto = self.analisi.posto_del_riquadro
        if posto == "libero":
            posto = self._angolo_libero(pittore, adattamento, visibile, righe, scala, sotto, esportazione)
        if posto == "alto_destra":
            visibile = visibile.adjusted(0, self._spazio_del_pulsante(visibile, esportazione), 0, 0)
        angoli.disegna_riquadro(pittore, visibile, righe, posto, scala, sotto)

    def _angolo_libero(
        self,
        pittore: QPainter,
        adattamento: Adattamento,
        visibile: QRectF,
        righe: list[angoli.RigaDelRiquadro],
        scala: float,
        sotto: float,
        esportazione: bool,
    ) -> str:
        """L'angolo del video dove il riquadro copre meno punti dell'atleta e, se può, non va sopra gli
        eventi, i cronometri e le fotocellule. Resta dov'era finché lì non copre niente: non salta da un
        angolo all'altro a ogni fotogramma."""
        punti = [
            self._a_widget(adattamento, punto.x, punto.y)
            for punto in self.punti_visibili(esportazione)
            if not punto.fisso  # i riferimenti della scena non sono l'atleta
        ]
        occupati = {cronometro.angolo.name.lower() for cronometro, _ in self.analisi.cronometri_da_mostrare()}
        if self.analisi.eventi_da_mostrare():
            occupati.add("alto_sinistra")
        if self.mostra_fotocellule and self.analisi.fotocellule_nel_frame():
            occupati.add("basso_sinistra")
        aria = 10 * scala  # un po' di posto intorno: gli archi e i numeri stanno vicino ai punti

        def costo(posto: str) -> float:
            dentro = visibile
            if posto == "alto_destra":
                dentro = visibile.adjusted(0, self._spazio_del_pulsante(visibile, esportazione), 0, 0)
            rettangolo = angoli.rettangolo_del_riquadro(pittore, dentro, righe, posto, scala, sotto)
            rettangolo = rettangolo.adjusted(-aria, -aria, aria, aria)
            coperti = sum(1 for punto in punti if rettangolo.contains(punto))
            return coperti + (0.5 if posto in occupati else 0.0)

        costi = {posto: costo(posto) for posto in angoli.ANGOLI_DEL_RIQUADRO}
        if costi.get(self._angolo_del_riquadro, 1.0) == 0.0:
            return self._angolo_del_riquadro
        scelto = min(angoli.ANGOLI_DEL_RIQUADRO, key=lambda posto: costi[posto])
        self._angolo_del_riquadro = scelto
        return scelto

    def _disegna_punto_retta(
        self, pittore: QPainter, adattamento: Adattamento, misura: MisuraNelFrame, colore: QColor
    ) -> QPointF:
        """La retta per A e B, tratteggiata, e il segmento perpendicolare da P."""
        p, a, b = (np.array(punto) for punto in misura.punti)
        direzione = (b - a) / max(float(np.hypot(*(b - a))), 1e-9)
        piede = a + direzione * float((p - a) @ direzione)
        lunghezza = float(np.hypot(self.analisi.video.larghezza, self.analisi.video.altezza))
        pittore.setPen(QPen(colore, 1, Qt.PenStyle.DashLine))
        pittore.drawLine(
            self._a_widget(adattamento, *(a - direzione * lunghezza)),
            self._a_widget(adattamento, *(a + direzione * lunghezza)),
        )
        pittore.setPen(QPen(colore, 2))
        inizio, fine = self._a_widget(adattamento, *p), self._a_widget(adattamento, *piede)
        pittore.drawLine(inizio, fine)
        return (inizio + fine) / 2

    def _riferimento_sotto(self, posizione: QPointF, anche_spento: bool = False) -> str | None:
        """Il riferimento della calibrazione (un punto fisso) sotto il puntatore, se c'è; `anche_spento`:
        pure con il suo strato spento."""
        fissi = set(self.analisi.vocabolario_liberi.fissi)
        adattamento = self._adattamento()
        if adattamento is None or not self.tap_possibile or not fissi:
            return None
        if not (anche_spento or self._si_vede_il_punto(True)):
            return None
        vicini = []
        for punto in self.analisi.punti_da_mostrare():
            if punto.punto in fissi:
                centro = self._a_widget(adattamento, punto.x, punto.y)
                distanza = math.hypot(centro.x() - posizione.x(), centro.y() - posizione.y())
                if distanza <= RAGGIO_PRESA_PX:
                    vicini.append((distanza, punto.punto))
        return min(vicini)[1] if vicini else None

    def punto_sotto(self, posizione: QPointF, solo_originale: bool = True) -> str | None:
        """Il punto di questo frame sotto il puntatore (non quelli tenuti da frame precedenti)."""
        adattamento = self._adattamento()
        pronto = self.tap_possibile if solo_originale else self._frame_corrente
        if adattamento is None or not pronto:
            return None
        vicini = []
        for punto in self.punti_visibili():
            if punto.tenuto or not self._si_vede_il_punto(punto.fisso):
                continue
            centro = self._a_widget(adattamento, punto.x, punto.y)
            distanza = math.hypot(centro.x() - posizione.x(), centro.y() - posizione.y())
            if distanza <= RAGGIO_PRESA_PX:
                vicini.append((distanza, punto.punto))
        return min(vicini)[1] if vicini else None

    def mousePressEvent(self, evento: QMouseEvent) -> None:
        self.setFocus()  # Esc e Invio per i disegni
        scheda = self.scheda_riferimento
        if scheda is not None and scheda.isVisible() and evento.button() == Qt.MouseButton.LeftButton:
            scheda.chiudi()  # come un menu: un clic fuori la chiude, e basta
            return
        con_la_mano = self.strumento == "mano" or self.mano_di_passaggio
        if evento.button() in (Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton) or (
            evento.button() == Qt.MouseButton.LeftButton and con_la_mano
        ):
            self._trascinamento = evento.position()  # trascinare l'immagine ingrandita
            if evento.button() == Qt.MouseButton.RightButton:
                self._destro_a = evento.position()  # fermo, è un clic: la scheda «Riferimento qui»
            self.mano_usata = self.mano_usata or self.mano_di_passaggio
            return
        if self.scelta_atleta is not None:  # finché si sceglie l'atleta il clic serve a quello
            if evento.button() == Qt.MouseButton.LeftButton:
                self._premi_per_l_atleta(evento)
            return
        if evento.button() == Qt.MouseButton.LeftButton and self.strumento == "seleziona":
            sotto = self._oggetto_sotto(evento.position())
            if sotto is not None:  # con la scheda «Oggetti» davanti: un oggetto della scena
                self._prendi_oggetto_sotto(evento.position(), *sotto)
            elif self._frame_corrente:
                self._premi_per_scegliere(evento)
            return
        tipo = self._tipo_in_corso
        if tipo is not None:
            if evento.button() == Qt.MouseButton.LeftButton:
                self._premi_per_disegnare(evento, tipo)
            return
        adattamento = self._adattamento()
        if adattamento is None or evento.button() != Qt.MouseButton.LeftButton or not self.tap_possibile:
            return
        if self.posa is not None:  # con un sensore in mano il clic lo mette sul corpo
            self.lascia_posa(evento.position())
            return
        if self.oggetto_in_mano is not None:  # con un oggetto della scena in mano il clic lo mette lì
            self.lascia_oggetto(evento.position())
            return
        if self.riferimento_in_mano is not None and not self._si_vede_il_punto(True):
            self._punti_spenti("guide")  # un riferimento non si mette dove non si vede
            return
        if self.riferimento_in_mano is not None:  # con un riferimento in mano il clic lo mette lì
            self.lascia_riferimento(evento.position())
            return
        if self.solo_scena:  # nel passo Scena: si prendono solo riferimenti e oggetti, per spostarli
            sotto = self._oggetto_sotto(evento.position())
            preso = self._riferimento_sotto(evento.position()) if sotto is None else None
            if sotto is not None:
                self._prendi_oggetto_sotto(evento.position(), *sotto)
            elif preso is None and self._riferimento_sotto(evento.position(), anche_spento=True) is not None:
                self._punti_spenti("guide")  # c'è, ma con lo strato spento non si vede
            elif preso is not None:
                self._preso, self._spostato_a = (preso, evento.position()), None
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        # Sopra un punto il clic lo prende (per sceglierlo o trascinarlo). Con Ctrl si tocca lo
        # stesso, per mettere il punto corrente proprio lì; con Maiusc è un punto nascosto.
        modificatori = evento.modifiers()
        if not modificatori & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
            sotto = self._oggetto_sotto(evento.position())
            if sotto is not None:  # con la scheda «Oggetti» davanti: un oggetto della scena
                self._prendi_oggetto_sotto(evento.position(), *sotto)
                return
            cosa = self.cosa_sotto(evento.position())
            if cosa is not None:  # un sensore o il centro di massa: si apre il suo riquadro
                if self.al_apri is not None:
                    self.al_apri(cosa)
                return
        if not modificatori & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
            preso = self.punto_sotto(evento.position())
            if preso is not None:
                self._preso, self._spostato_a = (preso, evento.position()), None
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                return
        strato = strato_del_punto(self.analisi.punto_corrente in self.analisi.vocabolario_liberi.fissi)
        if not self.si_vede(strato):  # non si mettono punti che non si vedono
            self._punti_spenti(strato)
            return
        u, v = self._da_widget(adattamento, evento.position().x(), evento.position().y())
        video = self.analisi.video
        larghezza, altezza = dimensioni_a_schermo(video.larghezza, video.altezza, self.quarti)
        if not (-0.5 <= u <= larghezza - 0.5 and -0.5 <= v <= altezza - 0.5):
            return  # fuori dall'immagine
        nascosto = bool(evento.modifiers() & Qt.KeyboardModifier.ShiftModifier)  # Maiusc+clic
        self.al_tap(*da_schermo(u, v, video.larghezza, video.altezza, self.quarti), nascosto)

    def mouseMoveEvent(self, evento: QMouseEvent) -> None:
        if self.mano_di_passaggio and self._trascinamento is None:  # barra spaziatrice giù: la mano
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            return
        if self.scelta_atleta is not None and self._trascinamento is None:
            self._muovi_per_l_atleta(evento)
            return
        if self._presa_disegno is not None:
            self._trascina_disegno(evento)
            return
        tipo = self._tipo_in_corso
        if tipo is not None and self._trascinamento is None:
            dove = self._dove_va(evento.position(), evento.modifiers()) if self._frame_corrente else None
            if tipo is TipoDisegno.MATITA and self._premuto_a is not None and dove is not None:
                ultimo = self._a_widget(self._adattamento(), *self._tracciato[-1])
                if math.hypot(ultimo.x() - evento.position().x(), ultimo.y() - evento.position().y()) > 2:
                    self._tracciato.append(dove[0])
                    self._ancore_tracciato.append(None)
            self._puntatore = dove
            self.update()
            return
        if self._preso is not None:
            inizio = self._preso[1]
            if (
                self._spostato_a is not None
                or math.hypot(evento.position().x() - inizio.x(), evento.position().y() - inizio.y())
                > SOGLIA_TRASCINAMENTO_PX
            ):
                self._spostato_a = evento.position()
                self.update()
            return
        if self._oggetto_preso is not None:
            self._trascina_oggetto(evento)
            return
        if self.posa is not None:
            self.muovi_posa(evento.position())
            return
        if self.oggetto_in_mano is not None and self._trascinamento is None:
            self._dove_oggetto = evento.position()  # l'oggetto in mano segue il puntatore
            self.update()
            return
        if self.riferimento_in_mano is not None and self._trascinamento is None:
            self._dove_riferimento = evento.position()  # il riferimento in mano segue il puntatore
            self.update()
            return
        if self._trascinamento is None:
            if self.strumento == "punti":
                if self._oggetto_sotto(evento.position()) is not None:  # un oggetto che si può prendere
                    self.setCursor(Qt.CursorShape.OpenHandCursor)
                    QToolTip.hideText()
                    return
                if self.solo_scena:  # nel passo Scena si prendono solo i riferimenti
                    sopra = self._riferimento_sotto(evento.position())
                    self.setCursor(Qt.CursorShape.OpenHandCursor if sopra else Qt.CursorShape.CrossCursor)
                    return
                sopra = self.punto_sotto(evento.position()) or self.nome_sotto(evento.position())
                self.setCursor(Qt.CursorShape.OpenHandCursor if sopra else Qt.CursorShape.CrossCursor)
                # I punti della rete non hanno il nome accanto: lo si legge passandoci sopra.
                if sopra is not None:
                    QToolTip.showText(evento.globalPosition().toPoint(), sopra, self)
                else:
                    QToolTip.hideText()
            return
        if self._destro_a is not None:
            andato = evento.position() - self._destro_a
            if math.hypot(andato.x(), andato.y()) > SOGLIA_CLIC_PX:
                self._destro_a = None  # si trascina il video: lasciando non si apre niente
        if self.immagine is None:
            return
        spostamento = evento.position() - self._trascinamento
        self._trascinamento = evento.position()
        if self.segui and self.inquadratura.zoom > 1.0 and not spostamento.isNull():
            self.imposta_segui(False)  # chi sposta a mano decide lui dove guardare
        self.inquadratura.sposta(spostamento.x(), spostamento.y(), *self._dimensioni())
        self.update()
        self.sistema_opzioni()

    def mouseReleaseEvent(self, evento: QMouseEvent) -> None:
        if evento.button() == Qt.MouseButton.LeftButton and self._trascinamento is not None:
            self._trascinamento = None  # la Mano, o la barra spaziatrice: con qualunque strumento
            return
        if evento.button() == Qt.MouseButton.LeftButton and self.scelta_atleta is not None:
            if self.strumento != "mano":
                self._lascia_per_l_atleta(evento)
            return
        if evento.button() == Qt.MouseButton.LeftButton and self._presa_disegno is not None:
            self._lascia_disegno()
            return
        tipo = self._tipo_in_corso
        if evento.button() == Qt.MouseButton.LeftButton and tipo is not None:
            self._lascia_per_disegnare(evento, tipo)
            return
        if evento.button() == Qt.MouseButton.LeftButton and self.strumento == "mano":
            return
        if evento.button() == Qt.MouseButton.LeftButton and self._oggetto_preso is not None:
            self._lascia_oggetto_preso(evento)
            return
        if evento.button() == Qt.MouseButton.LeftButton and self._preso is not None:
            punto, arrivo = self._preso[0], self._spostato_a
            self._preso = self._spostato_a = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            adattamento = self._adattamento()
            if arrivo is None or adattamento is None:
                if self.al_scegli is not None and not self.solo_scena:
                    self.al_scegli(punto)
                if self.al_apri is not None and not self.solo_scena:
                    self.al_apri(punto)  # un clic senza trascinare: il riquadro delle sue frecce
            else:
                u, v = self._da_widget(adattamento, arrivo.x(), arrivo.y())
                video = self.analisi.video
                larghezza, altezza = dimensioni_a_schermo(video.larghezza, video.altezza, self.quarti)
                dentro = -0.5 <= u <= larghezza - 0.5 and -0.5 <= v <= altezza - 0.5
                dove = da_schermo(u, v, video.larghezza, video.altezza, self.quarti)
                if dentro and self.solo_scena and self.al_sposta_riferimento is not None:
                    self.al_sposta_riferimento(punto, *dove)
                elif dentro and self.al_sposta is not None and self.tap_possibile:
                    self.al_sposta(punto, *dove)
            self.update()
            return
        if evento.button() in (Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton):
            self._trascinamento = None
            premuto, self._destro_a = self._destro_a, None
            if evento.button() == Qt.MouseButton.RightButton and premuto is not None:
                self._clic_destro(premuto)

    def _clic_destro(self, posizione: QPointF) -> None:
        """Un clic destro fermo: nel passo Scena, la scheda «Riferimento qui». Sopra un riferimento messo la
        scheda è sua, e il punto è il suo; altrove è il punto cliccato."""
        if not self.solo_scena or self.al_menu_riferimento is None or not self.tap_possibile:
            return
        if not self._si_vede_il_punto(True):
            self._punti_spenti("guide")  # un riferimento non si mette dove non si vede
            return
        sotto = self._riferimento_sotto(posizione)
        punto = next((p for p in self.analisi.punti_da_mostrare() if p.punto == sotto), None)
        dove = (float(punto.x), float(punto.y)) if punto is not None else self._nel_frame(posizione)
        if dove is None:
            return  # fuori dall'immagine
        self.al_menu_riferimento(dove, sotto if punto is not None else None)

    def lente_attorno(self, dove: tuple[float, float], lato: int, volte: float = 4.0) -> QPixmap | None:
        """Il video ingrandito attorno al punto `dove` del frame codificato, `volte` più grande di come si
        vede a schermo, in un quadrato di `lato` pixel con il mirino al centro: la lente della scheda
        «Riferimento qui»."""
        immagine, adattamento = self.immagine_mostrata(), self._adattamento()
        if immagine is None or adattamento is None:
            return None
        qui = self._a_widget(adattamento, *dove)
        pezzo = lato / volte / adattamento.scala  # in pixel dell'immagine
        sorgente = QRectF(
            (qui.x() - adattamento.scostamento_x) / adattamento.scala - pezzo / 2,
            (qui.y() - adattamento.scostamento_y) / adattamento.scala - pezzo / 2,
            pezzo,
            pezzo,
        )
        rapporto = self.devicePixelRatioF()
        lente = QPixmap(round(lato * rapporto), round(lato * rapporto))
        lente.setDevicePixelRatio(rapporto)
        lente.fill(QColor(24, 24, 24))
        pittore = QPainter(lente)
        pittore.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)  # pixel nitidi
        pittore.drawImage(QRectF(0, 0, lato, lato), immagine, sorgente)
        pittore.setRenderHint(QPainter.RenderHint.Antialiasing)
        centro = QPointF(lato / 2, lato / 2)
        for avanti, in_alto in ((1, 0), (-1, 0), (0, 1), (0, -1)):  # il mirino, aperto al centro
            da = centro + QPointF(avanti * 6, in_alto * 6)
            a = centro + QPointF(avanti * lato / 2, in_alto * lato / 2)
            pittore.setPen(QPen(QColor(0, 0, 0, 170), 2.6))
            pittore.drawLine(da, a)
            pittore.setPen(QPen(COLORE_OGGETTO, 1.2))
            pittore.drawLine(da, a)
        pittore.end()
        return lente

    def sistema_scheda_riferimento(self) -> None:
        """La scheda «Riferimento qui» a sinistra del suo clic (a destra, se a sinistra non c'è posto),
        dentro il video, con la lente com'è il video adesso."""
        scheda, adattamento = self.scheda_riferimento, self._adattamento()
        if scheda is None or not scheda.isVisible() or adattamento is None:
            return
        scheda.mostra_lente(self.lente_attorno(scheda.dove, scheda.lente.width(), INGRANDIMENTO_DELLA_LENTE))
        scheda.adjustSize()
        qui = self._a_widget(adattamento, *scheda.dove)
        larghezza, altezza = scheda.width(), scheda.height()
        x = qui.x() - larghezza - 26
        if x < 8:
            x = qui.x() + 26
        y = qui.y() - 40
        x = min(max(x, 8), max(self.width() - larghezza - 8, 8))
        y = min(max(y, 8), max(self.height() - altezza - 8, 8))
        scheda.move(round(x), round(y))
        scheda.raise_()

    def affina_scheda_riferimento(self, dx: float, dy: float, del_video: bool = False) -> None:
        """Il punto della scheda «Riferimento qui» di (dx, dy) sullo schermo: in pixel dello schermo, o
        (`del_video`) del video com'è a schermo, girato e allo specchio. Fuori dall'immagine non va."""
        scheda, adattamento = self.scheda_riferimento, self._adattamento()
        if scheda is None or adattamento is None:
            return
        passo = adattamento.scala if del_video else 1.0
        qui = self._a_widget(adattamento, *scheda.dove) + QPointF(dx * passo, dy * passo)
        nuovo = self._nel_frame(qui)
        if nuovo is None:
            return
        scheda.dove = nuovo
        scheda.mostra_lente(self.lente_attorno(nuovo, scheda.lente.width(), INGRANDIMENTO_DELLA_LENTE))
        self.update()

    def _disegna_clic_del_riferimento(self, pittore: QPainter, adattamento: Adattamento) -> None:
        """Finché la scheda «Riferimento qui» è aperta: un anello con il mirino dove andrà il riferimento."""
        scheda = self.scheda_riferimento
        if scheda is None or not scheda.isVisible():
            return
        qui = self._a_widget(adattamento, *scheda.dove)
        pittore.save()
        pittore.setOpacity(1.0)
        pittore.setBrush(Qt.BrushStyle.NoBrush)
        for colore, spessore in ((QColor(0, 0, 0, 160), 4.0), (COLORE_OGGETTO, 2.0)):
            pittore.setPen(QPen(colore, spessore))
            pittore.drawEllipse(qui, 9, 9)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                pittore.drawLine(qui + QPointF(dx * 5, dy * 5), qui + QPointF(dx * 13, dy * 13))
        pittore.restore()


class Anteprima(Vista):
    """Un'altra camera accanto a quella su cui si lavora, nello stesso istante: si guarda, non si tocca.

    Si disegna come se fosse la camera corrente (`Analisi.in_camera`), con i suoi punti, eventi e
    misure. Un clic la rende la camera su cui lavorare; i pulsanti la fanno scorrere di uno o dieci
    dei suoi frame (sincronizzazione a mano, a vista). Rotella e zoom come sulla vista principale."""

    def __init__(
        self,
        analisi: Analisi,
        id_video: str,
        quarti: int,
        al_attiva: Callable[[str], None],
        al_scorri: Callable[[str, int], None],
    ):
        super().__init__(analisi, quarti, lambda *_: None)
        self.con_il_riquadro = False
        self.id_video, self.al_attiva, self.al_scorri = id_video, al_attiva, al_scorri
        self.indice_anteprima = 0
        self.mostra_marker = self.mostra_forza = self.mostra_altre_camere = False
        self.setMinimumSize(240, 135)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Clic: lavora su questa camera")
        colonna = QVBoxLayout(self)
        colonna.setContentsMargins(6, 6, 6, 6)
        colonna.addStretch(1)
        riga = QHBoxLayout()
        self.pulsanti_scorri: list[QToolButton] = []
        for testo, frame in (("◀◀", -10), ("◀", -1), ("▶", 1), ("▶▶", 10)):
            pulsante = QToolButton()
            pulsante.setText(testo)
            pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            pulsante.setCursor(Qt.CursorShape.ArrowCursor)
            verso = "successivo" if frame > 0 else "precedente"
            quanti = "il frame" if abs(frame) == 1 else f"{abs(frame)} frame"
            pulsante.setToolTip(
                f"Fa scorrere questa camera: nello stesso istante mostra {quanti} {verso}. "
                "È la sincronizzazione a mano, a vista: diventa la coppia «a mano» della camera"
            )
            pulsante.clicked.connect(lambda _=False, f=frame: self.al_scorri(self.id_video, f))
            riga.addWidget(pulsante)
            self.pulsanti_scorri.append(pulsante)
        riga.addStretch(1)
        colonna.addLayout(riga)

    def paintEvent(self, evento: QPaintEvent) -> None:
        with self.analisi.in_camera(self.id_video, self.indice_anteprima):
            super().paintEvent(evento)

    def mousePressEvent(self, evento: QMouseEvent) -> None:
        if evento.button() == Qt.MouseButton.LeftButton and not self.mano_di_passaggio:
            # Dopo l'evento: la finestra ricostruisce le viste, anche questa.
            QTimer.singleShot(0, lambda: self.al_attiva(self.id_video))
            return
        super().mousePressEvent(evento)  # tasto destro o centrale, o con la barra spaziatrice: trascina

    def mouseMoveEvent(self, evento: QMouseEvent) -> None:
        if self._trascinamento is not None:
            super().mouseMoveEvent(evento)


class BarraSpaziatrice(QObject):
    """La barra spaziatrice nelle finestre del programma. Tenuta giù, il tasto sinistro trascina
    l'immagine ingrandita, come la Mano; premuta e lasciata senza trascinare, avvia o ferma la
    riproduzione, come sempre. Nei campi dove si scrive resta uno spazio: la pressione la prende una
    scorciatoia della finestra, che lì non vale.

    Mentre la barra è giù (e solo allora) un filtro su tutto il programma aspetta che la si lasci, e
    nota se intanto si clicca o si usa la rotella: allora lasciandola il video non parte."""

    def __init__(
        self,
        padrone: QWidget,
        finestre: Callable[[], tuple[QWidget, ...]],
        viste: Callable[[], list[Vista]],
        al_lascia: Callable[[], None],
    ):
        super().__init__(padrone)
        self.finestre, self.viste, self.al_lascia = finestre, viste, al_lascia
        self.giu = False
        self.cliccato = False
        self.scorciatoia = QShortcut(QKeySequence("Space"), padrone, self._premuta)
        self.scorciatoia.setAutoRepeat(False)  # tenuta giù non riavvia e riferma il video

    def _premuta(self) -> None:
        if self.giu:
            return
        self.giu, self.cliccato = True, False
        for vista in self.viste():
            vista.tieni_la_mano(True)
        QApplication.instance().installEventFilter(self)

    def eventFilter(self, oggetto: QObject, evento: QEvent) -> bool:
        if not self.giu:
            return False
        tipo = evento.type()
        if tipo in (QEvent.Type.MouseButtonPress, QEvent.Type.Wheel):
            self.cliccato = True  # un clic o la rotella con la barra giù: lasciandola non si riproduce
        elif tipo == QEvent.Type.ApplicationStateChange or (
            tipo == QEvent.Type.WindowDeactivate and oggetto in self.finestre()
        ):
            self._lascia(riproduci=False)  # il rilascio andrà a un'altra finestra: non lo si aspetta
        elif tipo in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease) and evento.key() == Qt.Key.Key_Space:
            if tipo == QEvent.Type.KeyRelease and not evento.isAutoRepeat():  # con o senza Ctrl
                con_altri_tasti = bool(evento.modifiers() & ~Qt.KeyboardModifier.KeypadModifier)
                self._lascia(riproduci=not con_altri_tasti)
            return True  # le ripetute della barra tenuta giù non scrivono e non premono pulsanti
        return False

    def _lascia(self, riproduci: bool) -> None:
        QApplication.instance().removeEventFilter(self)
        self.giu = False
        viste = self.viste()
        usata = self.cliccato or any(vista.mano_usata for vista in viste)
        for vista in viste:
            vista.tieni_la_mano(False)
        if riproduci and not usata:
            self.al_lascia()


def centro_dell_atleta(analisi: Analisi) -> tuple[float, float] | None:
    """Dov'è l'atleta in questo fotogramma, nelle coordinate del video: il centro di massa o, se non c'è, il
    punto di mezzo dei suoi punti (non i riferimenti della scena). None se non c'è niente."""
    centro = analisi.centro_di_massa_nel_frame()
    if centro is not None:
        return centro.x, centro.y
    punti = [p for p in analisi.punti_nel_frame() if not p.fisso]
    if not punti:
        return None
    return float(np.mean([p.x for p in punti])), float(np.mean([p.y for p in punti]))
