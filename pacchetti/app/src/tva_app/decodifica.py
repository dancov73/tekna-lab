"""Decodifica e proxy in background, per non bloccare l'interfaccia.

Per ogni frame richiesto (sessione 02, §2):
1. se il proxy è pronto, si mostra subito il suo frame (pochi millisecondi);
2. poi si decodifica l'originale, che lo sostituisce: è l'immagine su cui il coach fa il tap.

Conta solo l'ultima richiesta: se il coach si sposta mentre un frame è in lettura, la lettura
si interrompe e si passa al nuovo frame.

Scorrendo in fretta (la linea del tempo trascinata, la rotella, le frecce tenute premute) basta il
proxy: se l'originale chiede di decodificare molti frame dal keyframe, prima si aspetta un attimo che
il coach si fermi. Un passo avanti o pochi frame si leggono subito, e così un salto diretto a un frame.

Gli ultimi frame originali restano in memoria, compresi i precedenti di quello richiesto
decodificati per raggiungerlo: tornare indietro di un frame diventa immediato anche a fine GOP.

Se sono definiti dei marker, dopo l'originale si cercano i marker nel frame, nello stesso thread:
l'immagine arriva subito, i marker qualche millisecondo dopo.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImage

from tva_app.geometria import ruota_immagine
from tva_core import TracciaVideo
from tva_io import LettoreFrame, genera_proxy
from tva_vision import DefinizioneMarker, rileva

PROXY = "proxy"
ORIGINALE = "originale"
MEMORIA_MASSIMA = 256 * 1024 * 1024
"""Byte di frame originali tenuti in memoria: circa 90 frame a 720p."""
MEMORIA_ANTEPRIMA = 48 * 1024 * 1024
"""Per le altre camere accanto: si guardano, non ci si lavora frame per frame."""
FRAME_PRECEDENTI = 30
"""Quanti frame prima di quello richiesto si conservano quando si passa da loro per raggiungerlo."""
ATTESA_ORIGINALE_S = 0.08
"""Con il proxy già a schermo, quanto si aspetta prima di una lettura lunga dell'originale: se intanto
il coach si sposta, quella lettura non parte nemmeno."""
LETTURA_BREVE = 8
"""Fino a questi frame da decodificare l'originale si legge subito, senza aspettare."""


def a_qimage(rgb: np.ndarray) -> QImage:
    altezza, larghezza, _ = rgb.shape
    return QImage(rgb.data, larghezza, altezza, 3 * larghezza, QImage.Format.Format_RGB888).copy()


def rgb_originale(immagine: QImage, quarti: int) -> np.ndarray:
    """L'array RGB del frame codificato, dall'immagine ruotata per lo schermo."""
    altezza, larghezza = immagine.height(), immagine.width()
    righe = np.frombuffer(immagine.constBits(), np.uint8).reshape(altezza, immagine.bytesPerLine())
    rgb = righe[:, : 3 * larghezza].reshape(altezza, larghezza, 3)
    return np.ascontiguousarray(ruota_immagine(rgb, (4 - quarti) % 4))


class Decodificatore(QObject):
    immagine_pronta = Signal(int, QImage, str)
    """Indice del frame, immagine già ruotata per lo schermo, PROXY oppure ORIGINALE."""
    errore = Signal(str)
    marker_pronti = Signal(int, object)
    """Indice del frame e marker rilevati nell'originale (lista di Rilevamento)."""

    def __init__(
        self,
        originale: Path,
        video: TracciaVideo,
        quarti: int,
        parent: QObject | None = None,
        memoria_massima: int = MEMORIA_MASSIMA,
    ):
        super().__init__(parent)
        self._originale, self._video, self._quarti = originale, video, quarti
        self._memoria_massima = memoria_massima
        self._condizione = threading.Condition()
        self._richiesta: int | None = None
        self._scorrendo = False
        """L'ultima richiesta viene da chi sta scorrendo i frame: può arrivarne subito un'altra."""
        self._percorso_proxy: Path | None = None
        self._chiuso = False
        self._servita: int | None = None
        self._solo_proxy = False
        self._definizioni: list[DefinizioneMarker] = []
        self._rilevamenti: dict[int, list] = {}
        self._memoria: OrderedDict[int, QImage] = OrderedDict()
        self._byte_in_memoria = 0
        self.dalla_memoria = 0
        """Frame originali serviti dalla memoria (per le misure e i test)."""
        self._thread = threading.Thread(target=self._ciclo, name="decodifica", daemon=True)
        self._thread.start()

    def _ricorda(self, indice: int, immagine: QImage) -> None:
        if indice in self._memoria:
            self._memoria.move_to_end(indice)
            return
        self._memoria[indice] = immagine
        self._byte_in_memoria += immagine.sizeInBytes()
        while self._byte_in_memoria > self._memoria_massima and len(self._memoria) > 1:
            _, vecchia = self._memoria.popitem(last=False)
            self._byte_in_memoria -= vecchia.sizeInBytes()

    def _immagine(self, frame) -> QImage:
        return a_qimage(ruota_immagine(frame.to_ndarray(format="rgb24"), self._quarti))

    def richiedi(self, indice: int, scorrendo: bool = False) -> None:
        """`scorrendo`: il coach sta scorrendo i frame, una lettura lunga dell'originale può aspettare."""
        with self._condizione:
            self._richiesta, self._scorrendo = indice, scorrendo
            self._condizione.notify()

    def solo_proxy(self, attivo: bool) -> None:
        """In riproduzione basta il proxy: l'originale, che serve al tap, si decodifica alla pausa."""
        with self._condizione:
            self._solo_proxy = attivo
            if not attivo:
                self._servita = None  # il frame corrente va servito di nuovo, questa volta originale
            self._condizione.notify()

    def imposta_marker(self, definizioni: list[DefinizioneMarker]) -> None:
        """Marker da cercare in ogni originale; il frame corrente viene servito di nuovo."""
        with self._condizione:
            self._definizioni = list(definizioni)
            self._rilevamenti = {}
            self._servita = None
            self._condizione.notify()

    def _cerca_marker(self, indice: int, immagine: QImage) -> None:
        definizioni, rilevamenti = self._definizioni, self._rilevamenti
        if not definizioni:
            return
        if indice not in rilevamenti:
            if len(rilevamenti) > 2000:
                rilevamenti.clear()
            rilevamenti[indice] = rileva(rgb_originale(immagine, self._quarti), definizioni)
        self.marker_pronti.emit(indice, rilevamenti[indice])

    def usa_proxy(self, percorso: Path) -> None:
        with self._condizione:
            self._percorso_proxy = percorso
            self._condizione.notify()

    def chiudi(self) -> None:
        with self._condizione:
            self._chiuso = True
            self._condizione.notify()
        self._thread.join(timeout=5)

    def _ciclo(self) -> None:
        try:
            originale = LettoreFrame(self._originale, self._video.pts, self._video.chiave)
        except Exception as eccezione:  # il file può mancare: la sessione si apre dalla cache
            self.errore.emit(f"video non leggibile: {eccezione}")
            return
        proxy: LettoreFrame | None = None
        try:
            while True:
                with self._condizione:
                    while not self._chiuso and (self._richiesta is None or self._richiesta == self._servita):
                        self._condizione.wait()
                    if self._chiuso:
                        return
                    indice, percorso_proxy = self._richiesta, self._percorso_proxy

                def superata(indice: int = indice) -> bool:
                    return self._chiuso or self._richiesta != indice

                if indice in self._memoria:
                    self._memoria.move_to_end(indice)
                    self.dalla_memoria += 1
                    self.immagine_pronta.emit(indice, self._memoria[indice], ORIGINALE)
                    self._servita = indice
                    self._cerca_marker(indice, self._memoria[indice])
                    continue
                if proxy is None and percorso_proxy is not None:
                    proxy = LettoreFrame(percorso_proxy, self._video.pts, solo_intra=True)  # MJPEG
                if proxy is not None:
                    rgb = proxy.rgb(indice, annulla=superata)
                    if rgb is None:
                        continue
                    self.immagine_pronta.emit(indice, a_qimage(ruota_immagine(rgb, self._quarti)), PROXY)
                    if self._solo_proxy:
                        self._servita = indice
                        continue
                    if self._scorrendo and originale.frame_da_decodificare(indice) > LETTURA_BREVE:
                        with self._condizione:
                            self._condizione.wait_for(
                                lambda: superata() or not self._scorrendo, timeout=ATTESA_ORIGINALE_S
                            )
                        if superata():
                            continue

                pts = self._video.pts
                vicini = {
                    int(pts[i]): i
                    for i in range(max(0, indice - FRAME_PRECEDENTI), indice)
                    if i not in self._memoria
                }

                def raccogli(pts_frame: int, frame, vicini: dict[int, int] = vicini) -> None:
                    self._ricorda(vicini[pts_frame], self._immagine(frame))

                frame = originale.frame(
                    indice, annulla=superata, raccogli=raccogli, da_raccogliere=set(vicini)
                )
                if frame is None:
                    continue
                immagine = self._immagine(frame)
                self._ricorda(indice, immagine)
                self.immagine_pronta.emit(indice, immagine, ORIGINALE)
                self._servita = indice
                self._cerca_marker(indice, immagine)
        except Exception as eccezione:
            self.errore.emit(f"errore di decodifica: {eccezione}")
        finally:
            originale.chiudi()
            if proxy is not None:
                proxy.chiudi()


class GeneratoreProxy(QObject):
    avanzamento = Signal(int, int)
    pronto = Signal(Path)
    errore = Signal(str)

    def __init__(
        self,
        originale: Path,
        sha256: str,
        frame: int,
        cartella: Path | None = None,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self._annullato = False
        self._argomenti = (originale, sha256, frame, cartella)
        self._thread = threading.Thread(target=self._genera, name="proxy", daemon=True)

    def avvia(self) -> None:
        self._thread.start()

    def annulla(self) -> None:
        self._annullato = True
        if self._thread.is_alive():
            self._thread.join(timeout=10)

    def _genera(self) -> None:
        originale, sha256, frame, cartella = self._argomenti
        try:
            percorso = genera_proxy(
                originale, sha256, cartella,
                avanzamento=lambda n: self.avanzamento.emit(n, frame) if n % 50 == 0 else None,
                annulla=lambda: self._annullato,
            )  # fmt: skip
        except Exception as eccezione:
            self.errore.emit(f"proxy non generato: {eccezione}")
            return
        if percorso is not None:
            self.pronto.emit(percorso)


type Lavoro = Callable[[LettoreFrame, Callable[[], bool], Callable[[int], None]], object]
"""Riceve il lettore dell'originale, la domanda "fermato?" e il frame raggiunto; dà l'esito."""


class LavoroSulVideo(QObject):
    """Un lavoro lungo sul video originale (inseguimento, riconoscimento), in un thread."""

    avanzamento = Signal(int)
    finito = Signal(object)
    """L'esito del lavoro, oppure un messaggio d'errore (str)."""

    def __init__(self, originale: Path, video: TracciaVideo, lavoro: Lavoro, parent: QObject | None = None):
        super().__init__(parent)
        self._originale, self._video, self._lavoro = originale, video, lavoro
        self._fermato = False
        self._thread = threading.Thread(target=self._esegui, name="lavoro sul video", daemon=True)

    def avvia(self) -> None:
        self._thread.start()

    def ferma(self) -> None:
        self._fermato = True

    def attendi(self, secondi: float = 10) -> None:
        self._thread.join(timeout=secondi)

    def _esegui(self) -> None:
        try:
            with LettoreFrame(self._originale, self._video.pts, self._video.chiave) as lettore:
                esito = self._lavoro(
                    lettore,
                    lambda: self._fermato,
                    lambda i: self.avanzamento.emit(i) if i % 20 == 0 else None,
                )
        except Exception as errore:  # per esempio il video spostato: lo si dice, senza chiudere l'app
            self.finito.emit(str(errore))
            return
        self.finito.emit(esito)
