"""Il montaggio in un video MP4 (H.264): le camere sul tempo della sessione, i disegni come a schermo,
i canali dei sensori.

Ogni fotogramma in uscita è un istante della sessione. Le camere da mostrare vengono dalla
composizione (una, affiancate, una grande e una piccola, griglia); ognuna dà il suo fotogramma di
quell'istante, letto a piena risoluzione dall'originale e ruotato come a schermo. Nel ralenti lo
stesso fotogramma si ripete: niente fotogrammi inventati. Sopra ogni camera si disegna quello che si
vede nella vista, nel suo frame; nei pezzi rallentati o fermi la velocità si scrive in un angolo.

Tutto il video si può rallentare a piacere, dal 2 al 100% (tavola AV1): la velocità si moltiplica per
quella di ogni pezzo del montaggio, che si sceglie là (`tva_app.montaggio`).

I canali dei sensori (quelli scelti per i grafici) stanno in una banda sotto il video, oppure in un
riquadro velato sopra, oppure accanto con i numeri di adesso: un secondo prima e uno dopo l'istante,
sul tempo della sessione, con la testina fissa al centro.

Il video mostra l'atleta: è un dato personale, come i video da cui viene.
"""

from __future__ import annotations

import contextlib
import os
from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

import av
import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSettings, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen, QShowEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from tva_app.colori import colore_lato
from tva_app.controllo import Analisi
from tva_app.decodifica import a_qimage
from tva_app.geometria import Adattamento, a_schermo, dimensioni_a_schermo, ruota_immagine
from tva_app.impostazioni import decimale
from tva_app.salvataggi import nome_libero
from tva_app.tipo import MOMENTI_IN_ARIA
from tva_app.velocita import SceltaVelocita, durata_in_parole, nei_limiti, percento, scritta
from tva_app.vista import Vista, centro_dell_atleta
from tva_core import etichetta_standard
from tva_core.composizione import CameraNelTempo, Inquadratura, inquadratura, riquadri
from tva_core.montaggio import Disposizione, Montaggio, Pezzo, istanti_in_uscita
from tva_io import LettoreFrame

FREQUENZE = (30, 60)
ALTEZZE = ((None, "come l'originale"), (1080, "1080 righe"), (720, "720 righe"))
SENSORI = (
    ("sotto", "in una banda sotto il video"),
    ("sopra", "in un riquadro velato sopra il video"),
    ("accanto", "accanto al video, con i numeri di adesso"),
    ("nessuno", "no"),
)
VISTA_3D = (
    ("niente", "niente"),
    ("accanto", "accanto al video"),
    ("sola", "da sola, senza il video"),
)
COPIATE_DALLA_VISTA = (
    "mostra_griglia", "mostra_centro_di_massa", "mostra_verticale_centro_di_massa", "mostra_forza",
    "mostra_imu", "mostra_fase", "fonte_appoggi", "mostra_fotocellule", "mostra_altre_camere", "spenti",
)  # fmt: skip
"""Le scelte di cosa mostrare che il video esportato prende dalla vista."""
QUALITA_CRF = 18
"""Qualità di x264: 18 è quasi indistinguibile dall'originale."""
COLORI_CANALI = ("#FF9900", "#4FB3F0", "#F2C94C", "#C78BFF", "#46BE64", "#E65050")
FINESTRA_S = 1.0
"""La banda mostra un secondo prima e uno dopo l'istante."""


@dataclass(frozen=True)
class OpzioniVideo:
    fps: int = 30
    altezza_massima: int | None = None
    """None: la risoluzione dell'originale; altrimenti si rimpicciolisce fino a queste righe."""
    disegni: bool = True
    """Disegni, punti, misure, eventi e cronometri come a schermo."""
    velocita_scritta: bool = True
    sensori: str = "sotto"
    """"sotto", "sopra", "accanto" o "nessuno"."""
    vista_3d: str = "niente"
    """La vista 3D del modello: "niente", "accanto" (a destra di tutto) o "sola" (al posto del video)."""
    intero: bool = False
    """Tutto il fotogramma anche se a schermo la vista è ingrandita."""
    fascia: bool = False
    """La fascia delle immagini chiave sotto il video (tavola AO4)."""
    velocita: float = 1.0
    """Di tutto il video (tavola AV1): moltiplica quella di ogni pezzo."""


IMMAGINI_PER_RIGA = 8
"""Fino a tante immagini chiave la fascia è una riga sola; con di più, due righe di caselle più piccole."""
MARGINE_ATLETA = 0.25
"""Nella fascia ogni immagine chiave è ingrandita sull'atleta: i suoi punti più un quarto per parte."""


@dataclass(frozen=True)
class ImmagineChiave:
    """Un evento scelto per la fascia, dove e quando sta."""

    video: str
    frame: int
    secondi: float
    """Il tempo della sessione."""
    etichetta: str


SECONDI_DI_MORBIDEZZA = 0.2
"""Seguendo l'atleta, il centro dell'inquadratura è la media su questo tempo: il video non trema per i
piccoli scarti dei punti (decisione dell'utente del 03/12/2026)."""


@dataclass(frozen=True)
class ZoomDellaVista:
    """Come una vista inquadra la sua camera, per esportare quello che si vede: lo zoom e il centro, o
    «segui l'atleta»."""

    zoom: float
    centro: tuple[float, float] | None = None
    """Il punto dell'immagine a schermo (ruotata e specchiata) al centro; None: il centro dell'immagine."""
    segui: bool = False


def zoom_della_vista(vista: Vista) -> ZoomDellaVista | None:
    """Lo zoom di una vista, se è ingrandita."""
    if vista.inquadratura.zoom <= 1.0:
        return None
    return ZoomDellaVista(vista.inquadratura.zoom, vista.inquadratura.centro, vista.segui)


def descrivi_zoom(zoom: ZoomDellaVista | None) -> str:
    """Per il dialogo: «come a schermo: zoom 2,3×, segue l'atleta»."""
    if zoom is None:
        return ""
    quanto = f"{zoom.zoom:.1f}".replace(".", ",")
    return f"come a schermo: zoom {quanto}×" + (", segue l'atleta" if zoom.segui else "")


def immagini_chiave_nel_montaggio(analisi: Analisi, montaggio: Montaggio) -> list[ImmagineChiave]:
    """Gli eventi scelti per la fascia (`Analisi.immagini_chiave`) che ci sono ancora e cadono nel montaggio,
    in ordine di tempo; gli eventi dello stesso fotogramma sono una immagine sola."""
    trovate: dict[tuple[str, int], list[str]] = {}
    for video, pts, etichetta in analisi.immagini_chiave():
        if video not in analisi.video_della_sessione:
            continue
        with analisi.in_camera(video, 0):
            eventi = {(int(analisi.video.pts[i]), e) for i, e in analisi.eventi()}
            if (pts, etichetta) not in eventi:
                continue  # l'evento non c'è più
            frame = int(np.searchsorted(analisi.video.pts, pts))
        if etichetta_standard(etichetta).split(" ")[0] in MOMENTI_IN_ARIA and frame > 0:
            frame -= 1  # uno stacco è segnato nel primo fotogramma in aria: l'immagine è l'ultimo a terra
        trovate.setdefault((video, frame), []).append(etichetta)
    chiavi = []
    for (video, frame), etichette in trovate.items():
        secondi = float(analisi.secondi_camera(video)[frame])
        if any(p.inizio_s - 1e-6 <= secondi <= p.fine_s + 1e-6 for p in montaggio.pezzi):
            chiavi.append(ImmagineChiave(video, frame, secondi, ", ".join(etichette)))
    return sorted(chiavi, key=lambda c: c.secondi)


DisegnaIl3D = Callable[[int, int, int], QImage]
"""Il modello 3D in un fotogramma della camera del modello, largo e alto quanto si chiede."""


def pari(valore: float) -> int:
    return max(2, round(valore / 2) * 2)


def dimensioni_uscita(larghezza: int, altezza: int, altezza_massima: int | None) -> tuple[int, int]:
    """Le proporzioni dell'originale, al massimo `altezza_massima` righe, in numeri pari (H.264)."""
    scala = 1.0 if altezza_massima is None or altezza <= altezza_massima else altezza_massima / altezza
    return pari(larghezza * scala), pari(altezza * scala)


def scritta_velocita(pezzo: Pezzo) -> str | None:
    if pezzo.fermo:
        return "fermo"
    if pezzo.velocita >= 1.0:
        return None
    return scritta(pezzo.velocita)


def _carattere(pittore: QPainter, pixel: float, grassetto: bool = False) -> None:
    carattere = QFont(pittore.font())
    carattere.setPixelSize(max(9, round(pixel)))
    carattere.setWeight(QFont.Weight.Bold if grassetto else QFont.Weight.Normal)
    pittore.setFont(carattere)


def _pillola(pittore: QPainter, destra: float, alto: float, altezza: float, testo: str) -> None:
    _carattere(pittore, altezza * 0.6, True)
    larghezza = pittore.fontMetrics().horizontalAdvance(testo) + altezza * 0.9
    riquadro = QRectF(destra - larghezza, alto, larghezza, altezza)
    pittore.setPen(Qt.PenStyle.NoPen)
    pittore.setBrush(QColor(23, 23, 23, 210))
    pittore.drawRoundedRect(riquadro, altezza * 0.25, altezza * 0.25)
    pittore.setPen(QColor("#FF9900"))
    pittore.drawText(riquadro, Qt.AlignmentFlag.AlignCenter, testo)


def _in_rgb(immagine: QImage) -> np.ndarray:
    rgb = immagine.convertToFormat(QImage.Format.Format_RGB888)
    righe = np.frombuffer(rgb.constBits(), np.uint8).reshape(rgb.height(), rgb.bytesPerLine())
    # Una copia: la memoria dell'immagine sparisce con lei, e nel ralenti l'array si riusa.
    return righe[:, : 3 * rgb.width()].reshape(rgb.height(), rgb.width(), 3).copy()


@dataclass(frozen=True)
class CanaleDellaBanda:
    id_sorgente: str
    indice: int
    nome: str
    unita: str
    colore: str
    basso: float
    alto: float
    """La scala resta la stessa per tutto il video: la curva non salta da un fotogramma all'altro."""


class Banda:
    """I canali dei sensori attorno a un istante della sessione."""

    def __init__(self, analisi: Analisi, inizio_s: float, fine_s: float, fonte_appoggi: str):
        self.analisi = analisi
        self.canali: list[CanaleDellaBanda] = []
        for n, (id_sorgente, indice) in enumerate(analisi.canali_visibili()):
            canale = analisi.canali_del_segnale(id_sorgente)[indice]
            _tempi, valori = analisi.finestra_segnale_sessione(
                id_sorgente, inizio_s - FINESTRA_S, fine_s + FINESTRA_S
            )
            colonna = valori[:, indice] if valori.ndim == 2 and len(valori) else np.array([0.0, 1.0])
            finiti = colonna[np.isfinite(colonna)]
            basso, alto = np.percentile(finiti, [0.5, 99.5]) if len(finiti) else (0.0, 1.0)
            margine = max(float(alto - basso), 1e-9) * 0.08
            self.canali.append(
                CanaleDellaBanda(
                    id_sorgente, indice, f"{id_sorgente} · {canale.nome}", canale.unita,
                    COLORI_CANALI[n % len(COLORI_CANALI)], float(basso) - margine, float(alto) + margine,
                )
            )  # fmt: skip
        fonte = fonte_appoggi if fonte_appoggi != "nessuna" else "eventi"
        self.fasi = analisi.fasi_di_appoggio(fonte)
        fotocellule = analisi.fotocellule()
        self.porte = analisi.porte(fotocellule[0]) if fotocellule else []
        self.inizio_s, self.fine_s = inizio_s, fine_s

    def valore(self, canale: CanaleDellaBanda, t: float) -> float | None:
        tempi, valori = self.analisi.finestra_segnale_sessione(canale.id_sorgente, t - 0.05, t + 0.05)
        if not len(tempi) or valori.ndim != 2 or t < tempi[0] or t > tempi[-1]:
            return None
        colonna = valori[:, canale.indice]
        buoni = np.isfinite(colonna)
        return float(np.interp(t, tempi[buoni], colonna[buoni])) if np.any(buoni) else None

    def fotocellule(self, t: float) -> str | None:
        """L'ultima porta passata e il suo tempo dal via; dopo il via e prima della prima porta, il via."""
        passate = [p for p in self.porte if p.secondi <= t]
        if not passate:
            return None
        ultima = passate[-1]
        return "via" if ultima.nome == "via" else f"{ultima.nome} · {ultima.tempo_s:.2f} s"

    def fase(self, t: float) -> str:
        for fase in self.fasi:
            if fase.inizio_s <= t <= fase.fine_s:
                return f"appoggio {fase.lato} · {round((t - fase.inizio_s) * 1000)} ms"
        return "volo" if self.fasi else ""

    @staticmethod
    def _x(area: QRectF, s: float, t: float) -> float:
        return area.left() + (s - t + FINESTRA_S) / (2 * FINESTRA_S) * area.width()

    def _fasce(self, pittore: QPainter, area: QRectF, t: float) -> None:
        for fase in self.fasi:
            if fase.fine_s < t - FINESTRA_S or fase.inizio_s > t + FINESTRA_S:
                continue
            colore = QColor(colore_lato(fase.lato))
            colore.setAlpha(34)
            a = max(self._x(area, fase.inizio_s, t), area.left())
            b = min(self._x(area, fase.fine_s, t), area.right())
            pittore.fillRect(QRectF(a, area.top(), b - a, area.height()), colore)

    def _corsia(
        self, pittore: QPainter, area: QRectF, t: float, canale: CanaleDellaBanda, testo: float
    ) -> None:
        tempi, valori = self.analisi.finestra_segnale_sessione(
            canale.id_sorgente, t - FINESTRA_S, t + FINESTRA_S
        )
        if len(tempi) and valori.ndim == 2:
            percorso, aperto = QPainterPath(), False
            scala = area.height() / (canale.alto - canale.basso)
            for s, v in zip(tempi, valori[:, canale.indice], strict=True):
                if not np.isfinite(v):
                    aperto = False  # dati persi: la curva si interrompe
                    continue
                punto = QPointF(self._x(area, s, t), area.bottom() - (v - canale.basso) * scala)
                if aperto:
                    percorso.lineTo(punto)
                else:
                    percorso.moveTo(punto)
                aperto = True
            pittore.save()
            pittore.setClipRect(area)
            pittore.setPen(QPen(QColor(canale.colore), max(1.5, area.height() / 45)))
            pittore.setBrush(Qt.BrushStyle.NoBrush)
            pittore.drawPath(percorso)
            pittore.restore()
        valore = self.valore(canale, t)
        scritta = f"{canale.nome}   {'—' if valore is None else f'{valore:.1f} {canale.unita}'}"
        _carattere(pittore, testo)
        pittore.setPen(QColor(canale.colore))
        pittore.drawText(QPointF(area.left() + testo * 0.4, area.top() + testo * 1.1), scritta)

    def disegna(self, pittore: QPainter, area: QRectF, t: float, velata: bool = False) -> None:
        """Le corsie dei canali una sopra l'altra, la testina al centro, gli appoggi dietro."""
        if velata:
            pittore.setPen(Qt.PenStyle.NoPen)
            pittore.setBrush(QColor(14, 15, 17, 190))
            pittore.drawRoundedRect(area, area.height() * 0.06, area.height() * 0.06)
        else:
            pittore.fillRect(area, QColor(17, 18, 20))
        testo = max(11.0, min(area.height() / 9, area.width() / 60))
        interna = area.adjusted(testo * 0.6, testo * 0.4, -testo * 0.6, -testo * 1.4)
        self._fasce(pittore, interna, t)
        altezza = interna.height() / max(len(self.canali), 1)
        for k, canale in enumerate(self.canali):
            corsia = QRectF(interna.left(), interna.top() + k * altezza, interna.width(), altezza * 0.92)
            self._corsia(pittore, corsia, t, canale, testo)
        centro = interna.center().x()
        pittore.setPen(QPen(QColor(237, 237, 237), max(2.0, testo / 7)))
        pittore.drawLine(QPointF(centro, interna.top()), QPointF(centro, interna.bottom()))
        _carattere(pittore, testo * 0.85)
        pittore.setPen(QColor(150, 150, 150))
        for scarto in (-0.5, 0.5):  # ai bordi le scritte uscirebbero dal fotogramma
            x = centro + scarto / (2 * FINESTRA_S) * interna.width()
            pittore.drawText(
                QPointF(x - testo, interna.bottom() + testo * 1.1),
                f"{'+' if scarto > 0 else '−'}{abs(scarto):g} s",
            )
        destra = QRectF(interna.left(), interna.bottom() + testo * 0.1, interna.width(), testo * 1.3)
        pittore.drawText(destra, Qt.AlignmentFlag.AlignRight, f"{t:.3f} s   {self.fase(t)}")

    def scheda(self, pittore: QPainter, colonna: QRectF, striscia: QRectF, t: float) -> None:
        """Accanto al video: i numeri di adesso e un grafico per canale; sotto, il montaggio intero."""
        pittore.fillRect(colonna, QColor(17, 18, 20))
        testo = max(12.0, colonna.width() / 22)
        _carattere(pittore, testo * 0.9)
        pittore.setPen(QColor(150, 150, 150))
        pittore.drawText(QPointF(colonna.left() + testo, colonna.top() + testo * 1.8), "Adesso")
        righe = [("tempo della sessione", f"{t:.3f} s"), ("fase", self.fase(t) or "—")]
        if self.porte:
            righe.append(("fotocellule", self.fotocellule(t) or "prima del via"))
        for k, (nome, valore) in enumerate(righe):
            y = colonna.top() + testo * (3.6 + 2.2 * k)
            _carattere(pittore, testo * 0.85)
            pittore.setPen(QColor(150, 150, 150))
            pittore.drawText(QPointF(colonna.left() + testo, y), nome)
            _carattere(pittore, testo, True)
            pittore.setPen(QColor(237, 237, 237))
            riga = QRectF(colonna.left(), y - testo, colonna.width() - testo, testo * 1.3)
            pittore.drawText(riga, Qt.AlignmentFlag.AlignRight, valore)
        alto = colonna.top() + testo * (4.3 + 2.2 * len(righe))
        altezza = (colonna.bottom() - alto - testo) / max(len(self.canali), 1)
        for k, canale in enumerate(self.canali):
            riquadro = QRectF(
                colonna.left() + testo * 0.6, alto + k * altezza, colonna.width() - testo * 1.2, altezza * 0.9
            )
            pittore.fillRect(riquadro, QColor(26, 27, 30))
            corsia = riquadro.adjusted(0, testo * 1.6, 0, 0)
            self._fasce(pittore, corsia, t)
            self._corsia(pittore, corsia, t, canale, testo * 0.8)
            pittore.setPen(QPen(QColor(237, 237, 237), 2))
            pittore.drawLine(
                QPointF(corsia.center().x(), corsia.top()), QPointF(corsia.center().x(), corsia.bottom())
            )
        # Sotto il video: gli appoggi del montaggio intero e dove siamo.
        pittore.fillRect(striscia, QColor(11, 11, 12))
        durata = max(self.fine_s - self.inizio_s, 1e-6)
        larghezza = striscia.width() - 2 * testo

        def x(s: float) -> float:
            return striscia.left() + testo + (s - self.inizio_s) / durata * larghezza

        for fase in self.fasi:
            y = striscia.top() + striscia.height() * (0.25 if fase.lato == "sx" else 0.52)
            fascia = QRectF(
                x(fase.inizio_s), y, max(x(fase.fine_s) - x(fase.inizio_s), 1.0), striscia.height() * 0.22
            )
            pittore.fillRect(fascia, colore_lato(fase.lato))
        pittore.setPen(QPen(QColor(237, 237, 237), 3))
        pittore.drawLine(
            QPointF(x(t), striscia.top() + striscia.height() * 0.15),
            QPointF(x(t), striscia.bottom() - striscia.height() * 0.1),
        )


class Esportatore:
    """Legge, compone, disegna e codifica, fotogramma per fotogramma. Si usa dal thread
    dell'interfaccia: i disegni leggono l'analisi, che cambia camera e frame solo per il tempo di un
    fotogramma."""

    def __init__(
        self,
        analisi: Analisi,
        montaggio: Montaggio,
        opzioni: OpzioniVideo,
        modello: Vista | None,
        disegna_il_3d: DisegnaIl3D | None = None,
        camera_del_3d: str | None = None,
        zoom: dict[str, ZoomDellaVista] | None = None,
    ):
        """`disegna_il_3d` disegna il modello nei fotogrammi di `camera_del_3d` (la camera su cui è
        calcolato): senza, niente vista 3D. `zoom`: per camera, come la sua vista la inquadra a schermo (le
        camere che non ci sono escono intere)."""
        montaggio = montaggio.rallentato(opzioni.velocita)
        self.analisi, self.montaggio, self.opzioni = analisi, montaggio, opzioni
        self.scritto: Path | None = None
        """Dove è finito il video dopo `scrivi`: di solito il percorso chiesto."""
        con_il_3d = disegna_il_3d is not None and camera_del_3d is not None
        self.vista_3d = opzioni.vista_3d if con_il_3d else "niente"
        self.disegna_il_3d, self.camera_del_3d = disegna_il_3d, camera_del_3d
        self.camere: dict[str, CameraNelTempo] = {c.id: c for c in analisi.camere_nel_tempo()}
        cambi = analisi.cambi_di_camera(montaggio)
        self.uscite = istanti_in_uscita(montaggio, opzioni.fps)
        camere = list(self.camere.values())
        self.inquadrature: list[Inquadratura] = [
            inquadratura(t, camere, cambi, montaggio.pezzi[i].vista) for i, t in self.uscite
        ]
        self._lettori: dict[str, LettoreFrame] = {}
        self._viste: dict[str, Vista] = {}
        self._quarti: dict[str, int] = {}
        self._ultimo: dict[str, tuple[int, QImage]] = {}
        self._ultimo_grezzo: dict[str, tuple[int, QImage]] = {}
        self._schermo: dict[str, tuple[int, int, int, int]] = {}
        """Per camera: larghezza e altezza del video, e dell'immagine a schermo (ruotata)."""
        self._percorsi: dict[str, tuple[int, np.ndarray]] = {}
        usate = {c for q in self.inquadrature for c in q.camere}
        self.zoom = {} if opzioni.intero else {v: z for v, z in (zoom or {}).items() if v in usate}
        self._modello = modello
        for video in usate:
            self._prepara(video)
        self.immagini_chiave = self._immagini_chiave() if opzioni.fascia else []
        """Quelle che entrano nella fascia, in ordine di tempo."""
        for chiave in self.immagini_chiave:
            self._prepara(chiave.video)
        self._miniature: dict[int, QImage] = {}
        base = self.inquadrature[0].camere[0] if self.inquadrature else next(iter(self.camere))
        with analisi.in_camera(base, 0):
            traccia = analisi.video
        larghezza, altezza = dimensioni_a_schermo(
            traccia.larghezza, traccia.altezza, analisi.quarti_vista(base)
        )
        self.area = dimensioni_uscita(larghezza, altezza, opzioni.altezza_massima)
        """L'area del video: tutta la larghezza del fotogramma esportato."""
        self.sensori = opzioni.sensori if analisi.canali_visibili() else "nessuno"
        inizio = min(p.inizio_s for p in montaggio.pezzi)
        fine = max(p.fine_s for p in montaggio.pezzi)
        fonte = modello.fonte_appoggi if modello is not None else "nessuna"
        self.banda = Banda(analisi, inizio, fine, fonte) if self.sensori != "nessuno" else None
        w, h = self.area
        self.fascia = self._misure_della_fascia(w)
        """(altezza, righe, per riga, larghezza e altezza di una casella, spazio); 0: niente fascia."""
        altezza_fascia = self.fascia[0]
        self.dimensioni = (w, h + altezza_fascia + (pari(h / 3) if self.sensori == "sotto" else 0))
        self.larghezza_3d = pari(min(w, h)) if self.vista_3d == "accanto" else 0
        """Accanto: la vista 3D a destra di tutto, alta quanto il video esportato."""
        self.dimensioni = (self.dimensioni[0] + self.larghezza_3d, self.dimensioni[1])

    def __len__(self) -> int:
        return len(self.uscite)

    def _prepara(self, video: str) -> None:
        """Lettore, misure e vista di una camera (una volta sola)."""
        if video in self._viste:
            return
        analisi = self.analisi
        with analisi.in_camera(video, 0):
            traccia, percorso = analisi.video, analisi.sorgente.percorso
        self._quarti[video] = analisi.quarti_vista(video)
        self._schermo[video] = (
            traccia.larghezza,
            traccia.altezza,
            *dimensioni_a_schermo(traccia.larghezza, traccia.altezza, self._quarti[video]),
        )
        self._lettori[video] = LettoreFrame(percorso, traccia.pts, traccia.chiave)
        vista = Vista(analisi, self._quarti[video], lambda *_: None)
        vista.specchio = analisi.specchio(video)
        vista.mostra_marker = False  # i marker si rilevano solo nel frame a schermo
        if self._modello is not None:
            for nome in COPIATE_DALLA_VISTA:
                setattr(vista, nome, getattr(self._modello, nome))
        self._viste[video] = vista

    # ---- la fascia delle immagini chiave

    def _immagini_chiave(self) -> list[ImmagineChiave]:
        """Le immagini chiave del montaggio; per ognuna la prima uscita in cui arriva nella fascia."""
        chiavi = immagini_chiave_nel_montaggio(self.analisi, self.montaggio)
        chiavi = [c for c in chiavi if c.video in self.camere]
        tempi = np.array([t for _, t in self.uscite]) if self.uscite else np.array([])
        # Alla fine di un pezzo l'ultima uscita è un passo prima: quanto vale, lo dice la velocità del pezzo.
        passi = [0.0 if p.fermo else p.velocita / self.opzioni.fps for p in self.montaggio.pezzi]
        tolleranza = np.array([passi[indice] for indice, _ in self.uscite]) + 1e-6
        self._arrivi = []
        for chiave in chiavi:
            passate = tempi >= chiave.secondi - tolleranza
            self._arrivi.append(int(np.argmax(passate)) if passate.any() else max(0, len(self.uscite) - 1))
        return chiavi

    def _misure_della_fascia(self, larghezza: int) -> tuple[int, int, int, float, float, float]:
        quante = len(self.immagini_chiave)
        if not quante:
            return 0, 0, 0, 0.0, 0.0, 0.0
        righe = 1 if quante <= IMMAGINI_PER_RIGA else 2
        per_riga = max(IMMAGINI_PER_RIGA, -(-quante // righe))
        spazio = max(4.0, larghezza / 160)
        casella_w = (larghezza - spazio * (per_riga + 1)) / per_riga
        casella_h = casella_w * 9 / 16
        scritta = max(12.0, casella_h * 0.16)
        altezza = pari(righe * (casella_h + scritta + spazio) + spazio)
        return altezza, righe, per_riga, casella_w, casella_h, spazio

    def arrivate(self, k: int) -> int:
        """Quante immagini chiave sono già nella fascia all'uscita `k`."""
        return sum(1 for arrivo in getattr(self, "_arrivi", []) if arrivo <= k)

    def _miniatura(self, n: int) -> QImage:
        """L'immagine chiave `n`, ingrandita sull'atleta, con i disegni di quel fotogramma (senza il riquadro
        dei numeri, gli eventi e i cronometri: sono troppo grandi per una casella)."""
        if n in self._miniature:
            return self._miniature[n]
        chiave = self.immagini_chiave[n]
        _, _, _, larghezza, altezza, _ = self.fascia
        w, h = max(2, round(larghezza)), max(2, round(altezza))
        immagine = self._leggi(chiave.video, chiave.frame)
        pezzo = self._attorno_all_atleta(chiave.video, chiave.frame, w / h)
        tela = QImage(w, h, QImage.Format.Format_RGB32)
        tela.fill(QColor(0, 0, 0))
        pittore = QPainter(tela)
        pittore.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        scala = min(w / pezzo.width(), h / pezzo.height())
        bersaglio = QRectF(
            (w - pezzo.width() * scala) / 2, (h - pezzo.height() * scala) / 2,
            pezzo.width() * scala, pezzo.height() * scala,
        )  # fmt: skip
        pittore.drawImage(bersaglio, immagine, pezzo)
        if self.opzioni.disegni:
            vista = self._viste[chiave.video]
            spenti, riquadro = vista.spenti, vista.con_il_riquadro
            vista.spenti, vista.con_il_riquadro = set(spenti) | {"eventi"}, False
            try:
                adattamento = Adattamento(
                    scala, bersaglio.left() - pezzo.left() * scala, bersaglio.top() - pezzo.top() * scala
                )
                with self.analisi.in_camera(chiave.video, chiave.frame):
                    vista.disegna_ritaglio(pittore, immagine, adattamento, bersaglio)
            finally:
                vista.spenti, vista.con_il_riquadro = spenti, riquadro
        pittore.end()
        self._miniature[n] = tela
        return tela

    def _attorno_all_atleta(self, video: str, frame: int, proporzione: float) -> QRectF:
        """Il pezzo dell'immagine a schermo con l'atleta: i suoi punti più `MARGINE_ATLETA` per parte, nelle
        proporzioni della casella, dentro l'immagine; senza punti, tutta l'immagine."""
        larghezza_video, altezza_video, larghezza, altezza = self._schermo[video]
        with self.analisi.in_camera(video, frame):
            punti = [p for p in self.analisi.punti_nel_frame() if not p.fisso]
        if len(punti) < 2:
            return QRectF(0, 0, larghezza, altezza)
        uv = [a_schermo(p.x, p.y, larghezza_video, altezza_video, self._quarti[video]) for p in punti]
        if self._viste[video].specchio:
            uv = [(larghezza - 1 - u, v) for u, v in uv]
        us, vs = [u for u, _ in uv], [v for _, v in uv]
        cx, cy = (min(us) + max(us)) / 2, (min(vs) + max(vs)) / 2
        largo = (max(us) - min(us)) * (1 + 2 * MARGINE_ATLETA)
        alto = (max(vs) - min(vs)) * (1 + 2 * MARGINE_ATLETA)
        alto = max(alto, largo / proporzione, altezza / 6)
        largo = alto * proporzione
        if largo > larghezza or alto > altezza:  # non ci sta nelle proporzioni della casella (un video in
            # verticale): si tiene l'atleta intero, nell'immagine, e la casella gli mette le bande ai lati
            largo = min(larghezza, max(largo, (max(us) - min(us)) * (1 + 2 * MARGINE_ATLETA)))
            alto = min(altezza, (max(vs) - min(vs)) * (1 + 2 * MARGINE_ATLETA))
            largo, alto = max(largo, 2.0), max(alto, 2.0)
        x0 = float(np.clip(cx - largo / 2, 0, larghezza - largo))
        y0 = float(np.clip(cy - alto / 2, 0, altezza - alto))
        return QRectF(x0, y0, largo, alto)

    def _disegna_fascia(self, pittore: QPainter, alto: float, larghezza: float, k: int) -> None:
        """Le caselle della fascia: le immagini chiave già arrivate, con che cos'è e quando; l'ultima arrivata
        con il bordo arancione; le altre, vuote, tratteggiate."""
        altezza, _, per_riga, casella_w, casella_h, spazio = self.fascia
        pittore.fillRect(QRectF(0, alto, larghezza, altezza), QColor(14, 14, 14))
        arrivate = self.arrivate(k)
        scritta = max(12.0, casella_h * 0.16)
        _carattere(pittore, scritta * 0.72)
        for n, chiave in enumerate(self.immagini_chiave):
            riga, colonna = divmod(n, per_riga)
            x = spazio + colonna * (casella_w + spazio)
            y = alto + spazio + riga * (casella_h + scritta + spazio)
            casella = QRectF(x, y, casella_w, casella_h)
            if n >= arrivate:
                pittore.setPen(QPen(QColor(70, 70, 70), 1, Qt.PenStyle.DashLine))
                pittore.setBrush(Qt.BrushStyle.NoBrush)
                pittore.drawRoundedRect(casella, 4, 4)
                continue
            pittore.drawImage(casella, self._miniatura(n))
            if n == arrivate - 1:
                pittore.setPen(QPen(QColor("#FF9900"), max(2.0, casella_h / 50)))
                pittore.setBrush(Qt.BrushStyle.NoBrush)
                pittore.drawRect(casella)
            colori = {"dx": "#FFD9A0", "sx": "#BFE6FF"}  # il colore del lato, come nelle tavole
            pittore.setPen(QColor(colori.get(chiave.etichetta[-2:], "#EDEDED")))
            secondi = f"{chiave.secondi:.2f}".replace(".", ",")
            pittore.drawText(
                QRectF(x, y + casella_h, casella_w, scritta),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                f"{n + 1} · {chiave.etichetta} · {secondi} s",
            )

    def chiudi(self) -> None:
        for lettore in self._lettori.values():
            lettore.chiudi()
        for vista in self._viste.values():
            vista.deleteLater()

    def _leggi(self, video: str, frame: int) -> QImage:
        """Il fotogramma della camera dall'originale, ruotato e specchiato come a schermo, senza disegni."""
        rgb = self._lettori[video].rgb(frame)
        if rgb is None:
            raise RuntimeError(f"fotogramma {frame + 1} di {video} non leggibile")
        immagine = a_qimage(ruota_immagine(rgb, self._quarti[video]))
        if self._viste[video].specchio:
            immagine = immagine.mirrored(True, False)
        return immagine.convertToFormat(QImage.Format.Format_RGB32)

    def _grezzo(self, video: str, frame: int) -> QImage:
        """Come `_leggi`, tenendo l'ultimo di ogni camera (nel ralenti lo stesso fotogramma si ripete)."""
        ultimo = self._ultimo_grezzo.get(video)
        if ultimo is None or ultimo[0] != frame:
            ultimo = (frame, self._leggi(video, frame))
            self._ultimo_grezzo[video] = ultimo
        return ultimo[1]

    def _fotogramma(self, video: str, frame: int) -> QImage:
        """Il fotogramma della camera, ruotato e con i disegni; si tiene l'ultimo di ogni camera."""
        ultimo = self._ultimo.get(video)
        if ultimo is not None and ultimo[0] == frame:
            return ultimo[1]
        immagine = self._leggi(video, frame)
        if self.opzioni.disegni:
            with self.analisi.in_camera(video, frame):
                self._viste[video].disegna_su(immagine)
        self._ultimo[video] = (frame, immagine)
        return immagine

    def ritaglio(self, video: str, frame: int) -> QRectF | None:
        """Il pezzo dell'immagine a schermo che esce nel video, con lo zoom della vista e le proporzioni del
        video, sempre dentro l'immagine; None: tutta l'immagine."""
        zoom = self.zoom.get(video)
        if zoom is None:
            return None
        _, _, larghezza, altezza = self._schermo[video]
        largo, alto = larghezza / zoom.zoom, altezza / zoom.zoom
        if zoom.segui:
            cx, cy = self._centro_seguito(video, frame)
        else:
            cx, cy = zoom.centro if zoom.centro is not None else (larghezza / 2 - 0.5, altezza / 2 - 0.5)
        x0 = float(np.clip(cx + 0.5 - largo / 2, 0.0, larghezza - largo))
        y0 = float(np.clip(cy + 0.5 - alto / 2, 0.0, altezza - alto))
        return QRectF(x0, y0, largo, alto)

    def _centro_seguito(self, video: str, frame: int) -> tuple[float, float]:
        primo, centri = self._percorso(video)
        x, y = centri[int(np.clip(frame - primo, 0, len(centri) - 1))]
        return float(x), float(y)

    def _percorso(self, video: str) -> tuple[int, np.ndarray]:
        """Dove sta l'atleta, nell'immagine a schermo, in ogni fotogramma del tratto esportato di questa
        camera: il suo centro, tenuto dove manca e ammorbidito su `SECONDI_DI_MORBIDEZZA`."""
        if video in self._percorsi:
            return self._percorsi[video]
        camera = self.camere[video]
        usati = [
            camera.frame_al(t)
            for (_, t), q in zip(self.uscite, self.inquadrature, strict=True)
            if video in q.camere
        ]
        secondi = np.asarray(self.analisi.secondi_camera(video), dtype=float)
        durata = float(secondi[-1] - secondi[0]) if len(secondi) > 1 else 0.0
        fps = (len(secondi) - 1) / durata if durata > 0 else 30.0
        mezza = max(1, round(SECONDI_DI_MORBIDEZZA * fps / 2))
        primo = max(0, min(usati, default=0) - mezza)
        ultimo = min(len(secondi) - 1, max(usati, default=0) + mezza)
        larghezza_video, altezza_video, larghezza, altezza = self._schermo[video]
        quarti, specchio = self._quarti[video], self._viste[video].specchio
        centri = np.full((ultimo - primo + 1, 2), np.nan)
        for i, frame in enumerate(range(primo, ultimo + 1)):
            with self.analisi.in_camera(video, frame):
                dove = centro_dell_atleta(self.analisi)
            if dove is not None:
                u, v = a_schermo(dove[0], dove[1], larghezza_video, altezza_video, quarti)
                centri[i] = (larghezza - 1 - u if specchio else u), v
        noti = ~np.isnan(centri[:, 0])
        if not noti.any():
            centri[:] = (larghezza / 2 - 0.5, altezza / 2 - 0.5)
        else:  # dove manca resta dov'era: prima il fotogramma noto prima, all'inizio il primo noto
            indici = np.where(noti, np.arange(len(centri)), -1)
            np.maximum.accumulate(indici, out=indici)
            indici[indici < 0] = int(np.argmax(noti))
            centri = centri[indici]
        nucleo = np.ones(2 * mezza + 1) / (2 * mezza + 1)
        morbidi = np.column_stack(
            [np.convolve(np.pad(centri[:, j], mezza, mode="edge"), nucleo, mode="valid") for j in range(2)]
        )
        self._percorsi[video] = (primo, morbidi)
        return self._percorsi[video]

    def _nome_camera(self, pittore: QPainter, dove: QRectF, video: str, altezza: float) -> None:
        nome = self.analisi.nome_camera(video).split(" · ")[0]
        _carattere(pittore, altezza * 0.6)
        larghezza = pittore.fontMetrics().horizontalAdvance(nome) + altezza * 0.8
        riquadro = QRectF(dove.left() + altezza * 0.3, dove.top() + altezza * 0.3, larghezza, altezza)
        pittore.setPen(Qt.PenStyle.NoPen)
        pittore.setBrush(QColor(23, 23, 23, 200))
        pittore.drawRoundedRect(riquadro, altezza * 0.2, altezza * 0.2)
        pittore.setPen(QColor(237, 237, 237))
        pittore.drawText(riquadro, Qt.AlignmentFlag.AlignCenter, nome)

    def immagine(self, k: int) -> QImage:
        """Il fotogramma `k` del video esportato."""
        indice_pezzo, t = self.uscite[k]
        scena = self.inquadrature[k]
        larghezza, altezza = self.dimensioni
        tela = QImage(larghezza, altezza, QImage.Format.Format_RGB32)
        tela.fill(QColor(0, 0, 0))
        w, h = self.area
        area = QRectF(0, 0, w * 0.75, h * 0.75) if self.sensori == "accanto" else QRectF(0, 0, w, h)
        pittore = QPainter(tela)
        pittore.setRenderHint(QPainter.RenderHint.Antialiasing)
        pittore.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        posti = riquadri(scena.disposizione, len(scena.camere), area.width(), area.height())
        if self.vista_3d == "sola":  # il modello al posto delle camere
            posti = []
            tre_d = self.disegna_il_3d(self._frame_del_3d(t), round(area.width()), round(area.height()))
            pittore.drawImage(area, tre_d)
        for n, (video, (x, y, rw, rh)) in enumerate(zip(scena.camere[: len(posti)], posti, strict=True)):
            frame = self.camere[video].frame_al(t)
            pezzo = self.ritaglio(video, frame)
            if pezzo is None:
                immagine = self._fotogramma(video, frame)
                pezzo = QRectF(0, 0, immagine.width(), immagine.height())
            else:
                immagine = self._grezzo(video, frame)
            scala = min(rw / pezzo.width(), rh / pezzo.height())
            iw, ih = pezzo.width() * scala, pezzo.height() * scala
            bersaglio = QRectF(area.left() + x + (rw - iw) / 2, area.top() + y + (rh - ih) / 2, iw, ih)
            pittore.drawImage(bersaglio, immagine, pezzo)
            if video in self.zoom and self.opzioni.disegni:  # i disegni della misura di sempre, sopra
                adattamento = Adattamento(
                    scala, bersaglio.left() - pezzo.left() * scala, bersaglio.top() - pezzo.top() * scala
                )
                with self.analisi.in_camera(video, frame):
                    self._viste[video].disegna_ritaglio(pittore, immagine, adattamento, bersaglio)
            if scena.disposizione is Disposizione.RIQUADRO and n > 0:
                pittore.setPen(QPen(QColor("#FF9900"), max(2.0, h / 300)))
                pittore.setBrush(Qt.BrushStyle.NoBrush)
                pittore.drawRect(bersaglio)
            if len(scena.camere) > 1:
                self._nome_camera(pittore, bersaglio, video, max(16.0, h / 24))
        testo = scritta_velocita(self.montaggio.pezzi[indice_pezzo])
        if self.opzioni.velocita_scritta and testo is not None:
            alto_pillola = max(18.0, area.height() / 18)
            _pillola(pittore, area.right() - area.height() / 40, area.height() / 40, alto_pillola, testo)
        altezza_fascia = self.fascia[0]
        if altezza_fascia:
            self._disegna_fascia(pittore, h, w, k)
        if self.banda is not None:
            if self.sensori == "sotto":
                self.banda.disegna(pittore, QRectF(0, h + altezza_fascia, w, altezza - h - altezza_fascia), t)
            elif self.sensori == "sopra":
                self.banda.disegna(pittore, QRectF(w * 0.02, h * 0.03, w * 0.96, h * 0.27), t, velata=True)
            else:
                colonna, striscia = QRectF(w * 0.75, 0, w * 0.25, h), QRectF(0, h * 0.75, w * 0.75, h * 0.25)
                self.banda.scheda(pittore, colonna, striscia, t)
        if self.larghezza_3d:
            tre_d = self.disegna_il_3d(self._frame_del_3d(t), self.larghezza_3d, altezza)
            pittore.drawImage(QRectF(larghezza - self.larghezza_3d, 0, self.larghezza_3d, altezza), tre_d)
        pittore.end()
        return tela

    def _chiave(self, k: int) -> object:
        """Fotogrammi in uscita uguali (un fermo, o tutto senza sensori) si compongono una volta sola."""
        indice_pezzo, t = self.uscite[k]
        if self.banda is None or self.montaggio.pezzi[indice_pezzo].fermo:
            frame = tuple(self.camere[c].frame_al(t) for c in self.inquadrature[k].camere)
            if self.vista_3d != "niente":  # il modello è quello di un fotogramma della sua camera
                frame += (self._frame_del_3d(t),)
            return (indice_pezzo, self.inquadrature[k], frame, self.arrivate(k))
        return k

    def _frame_del_3d(self, t: float) -> int:
        return self.camere[self.camera_del_3d].frame_al(t)

    def scrivi(self, percorso: Path, avanzamento: Callable[[int, int], bool] | None = None) -> bool:
        """Scrive il video; False se `avanzamento` (fatti, totale) chiede di fermarsi. Si scrive in un
        file accanto e si rinomina alla fine: un'esportazione interrotta non lascia un video a metà.

        Su Windows un video aperto in un altro programma (il lettore dove il coach lo sta guardando) non si
        può riscrivere. Lo si dice subito, prima di minuti di lavoro; e se il lettore lo apre mentre si
        esporta, il video finito resta accanto con un altro nome, che poi si legge in `scritto`."""
        percorso = Path(percorso)
        self.scritto = None
        if percorso.exists():
            try:
                os.rename(percorso, percorso)  # non cambia niente: riesce solo se nessuno lo tiene aperto
            except PermissionError as errore:
                raise OSError(
                    f"{percorso.name} è aperto in un altro programma: chiudilo, o scegli un altro nome"
                ) from errore
        parziale = percorso.with_name(percorso.name + ".parziale")
        larghezza, altezza = self.dimensioni
        finito = False
        try:
            with av.open(str(parziale), "w", format="mp4") as contenitore:
                stream = contenitore.add_stream("libx264", rate=Fraction(self.opzioni.fps))
                stream.width, stream.height, stream.pix_fmt = larghezza, altezza, "yuv420p"
                stream.options = {"crf": str(QUALITA_CRF), "preset": "medium"}
                stream.time_base = Fraction(1, self.opzioni.fps)
                precedente: tuple[object, np.ndarray] | None = None
                for k in range(len(self.uscite)):
                    chiave = self._chiave(k)
                    if precedente is None or precedente[0] != chiave:
                        precedente = (chiave, _in_rgb(self.immagine(k)))
                    fotogramma = av.VideoFrame.from_ndarray(precedente[1], format="rgb24")
                    fotogramma.pts = k
                    contenitore.mux(stream.encode(fotogramma))
                    if avanzamento is not None and not avanzamento(k + 1, len(self.uscite)):
                        return False
                contenitore.mux(stream.encode(None))
            try:
                parziale.replace(percorso)
                self.scritto = percorso
            except PermissionError:
                libero = nome_libero(percorso)
                parziale.replace(libero)
                self.scritto = libero
            finito = True
            return True
        finally:
            if not finito:
                with contextlib.suppress(FileNotFoundError):
                    parziale.unlink()  # il file a metà scritto qui, mai altri


class DialogoEsportaVideo(QDialog):
    """Le scelte dell'esportazione: frequenza, dimensioni, velocità, sensori, disegni. Si ricordano."""

    def __init__(
        self,
        descrizione: str,
        con_sensori: bool,
        genitore: QWidget | None = None,
        con_il_3d: bool = False,
        vista_3d: str | None = None,
        zoom: str = "",
        immagini_chiave: int = 0,
        montaggio: Montaggio | None = None,
        ripresa_fps: float | None = None,
    ):
        """`zoom`: come la vista inquadra il video, se è ingrandita («come a schermo: zoom 2,3×…»).
        `immagini_chiave`: quante ne sono state scelte per la fascia, nel montaggio. `montaggio` e
        `ripresa_fps` (della camera più veloce): per dire quanto durerà il video e quali fotogrammi veri
        si vedono."""
        super().__init__(genitore)
        self.setWindowTitle("Esporta il video")
        impostazioni = QSettings()
        self.fps = QComboBox()
        for fps in FREQUENZE:
            self.fps.addItem(f"{fps} fotogrammi al secondo", fps)
        self.fps.setCurrentIndex(
            max(self.fps.findData(impostazioni.value("esportazione/fps", 30, type=int)), 0)
        )
        self.dimensioni = QComboBox()
        for altezza, testo in ALTEZZE:
            self.dimensioni.addItem(testo, altezza or 0)
        scelta = impostazioni.value("esportazione/altezza", 0, type=int)
        self.dimensioni.setCurrentIndex(max(self.dimensioni.findData(scelta), 0))
        self.montaggio, self.ripresa_fps = montaggio, ripresa_fps
        self.velocita_video = SceltaVelocita(su_due_righe=True)
        self.velocita_video.imposta(nei_limiti(decimale("esportazione/velocita_video", 1.0)))
        self.durata = QLabel()
        self.durata.setWordWrap(True)
        self.velocita_video.cambiata.connect(self._dilla_durata)
        self.velocita_video.in_corso.connect(self._dilla_durata)
        self.velocita_video.in_scrittura.connect(self._dilla_durata)
        self.fps.currentIndexChanged.connect(lambda _i: self._dilla_durata())
        self.sensori = QComboBox()
        for chiave, testo in SENSORI:
            self.sensori.addItem(testo, chiave)
        sensori = impostazioni.value("esportazione/sensori", "sotto", type=str)
        self.sensori.setCurrentIndex(max(self.sensori.findData(sensori), 0))
        self.sensori.setEnabled(con_sensori)
        self.vista_3d = QComboBox()
        for chiave, testo in VISTA_3D:
            self.vista_3d.addItem(testo, chiave)
        self._3d_proposto = vista_3d is not None
        """Dal pulsante del riquadro Vista 3D: la scelta proposta non diventa quella di sempre."""
        scelta_3d = vista_3d or impostazioni.value("esportazione/vista3d", "niente", type=str)
        self.vista_3d.setCurrentIndex(max(self.vista_3d.findData(scelta_3d), 0) if con_il_3d else 0)
        self.vista_3d.setEnabled(con_il_3d)
        self.vista_3d.setToolTip(
            "Il modello dell'atleta come si vede nella vista 3D, sullo stesso tempo del video"
            if con_il_3d
            else "Prima calcola il modello, nella scheda Muscoli"
        )
        self.fascia = QComboBox()
        self.fascia.addItem("niente", False)
        self.fascia.addItem(f"in una fascia sotto il video ({immagini_chiave})", True)
        self.fascia.setEnabled(immagini_chiave > 0)
        con_fascia = impostazioni.value("esportazione/fascia", True, type=bool)
        self.fascia.setCurrentIndex(1 if immagini_chiave > 0 and con_fascia else 0)
        self.fascia.setToolTip(
            "Le immagini chiave, con i disegni, in fila sotto il video mentre il video continua"
            if immagini_chiave
            else "Scegli le immagini chiave nella linea del tempo, nella corsia «immagini chiave»"
        )
        self.intero = QCheckBox("tutto il fotogramma")
        self.intero.setToolTip("Esporta il video intero, senza cambiare lo zoom dello schermo")
        self.zoom = zoom
        self.disegni = QCheckBox("disegni, punti, misure, eventi e cronometri come a schermo")
        self.disegni.setChecked(impostazioni.value("esportazione/disegni", True, type=bool))
        self.velocita = QCheckBox("scrivi la velocità nell'angolo, dove è rallentato o fermo")
        self.velocita.setChecked(impostazioni.value("esportazione/velocita", True, type=bool))
        modulo = QFormLayout(self)
        modulo.addRow(QLabel(descrizione))
        modulo.addRow("Frequenza", self.fps)
        modulo.addRow("Dimensioni", self.dimensioni)
        velocita = QWidget()
        colonna = QVBoxLayout(velocita)
        colonna.setContentsMargins(0, 0, 0, 0)
        colonna.addWidget(self.velocita_video)
        colonna.addWidget(self.durata)
        self.durata.setVisible(montaggio is not None)
        modulo.addRow("Velocità", velocita)
        self._dilla_durata()
        modulo.addRow("Sensori", self.sensori)
        if not con_sensori:
            modulo.addRow(
                QLabel("<small>Nessun canale scelto per i grafici: il video esce senza sensori.</small>")
            )
        if zoom:
            inquadratura = QWidget()
            riga = QHBoxLayout(inquadratura)
            riga.setContentsMargins(0, 0, 0, 0)
            riga.addWidget(QLabel(zoom), 1)
            riga.addWidget(self.intero)
            modulo.addRow("Inquadratura", inquadratura)
        modulo.addRow("Immagini chiave", self.fascia)
        modulo.addRow("Vista 3D", self.vista_3d)
        modulo.addRow(self.disegni)
        modulo.addRow(self.velocita)
        nota = QLabel(
            "<small>MP4 H.264. Nel ralenti ogni fotogramma vero si ripete: nessun fotogramma inventato. "
            "I sensori sono quelli scelti per i grafici, un secondo prima e uno dopo. "
            "Il video mostra l'atleta: va trattato come i video da cui viene.</small>"
        )
        nota.setWordWrap(True)
        modulo.addRow(nota)
        pulsanti = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        pulsanti.button(QDialogButtonBox.StandardButton.Ok).setText("Scegli il file…")
        pulsanti.accepted.connect(self._ricorda)
        pulsanti.accepted.connect(self.accept)
        pulsanti.rejected.connect(self.reject)
        modulo.addRow(pulsanti)

    def showEvent(self, evento: QShowEvent) -> None:
        super().showEvent(evento)
        self._fai_posto()

    def _fai_posto(self) -> None:
        """Con più righe sotto la velocità il dialogo cresce: il testo che va a capo non lo chiede da sé."""
        if not self.isVisible() or self.durata.isHidden():
            return
        serve = self.durata.heightForWidth(self.durata.width())
        if serve > self.durata.minimumHeight():
            self.durata.setMinimumHeight(serve)
            self.layout().activate()
            self.resize(self.width(), max(self.height(), self.layout().totalHeightForWidth(self.width())))

    def _dilla_durata(self, velocita: float | None = None) -> None:
        """Sotto la velocità: quanto durerà il video, e quali fotogrammi veri si vedono."""
        if self.montaggio is None:
            return
        if velocita is None:
            velocita = self.velocita_video.valore
        adesso = self.montaggio.durata_s
        nuova = self.montaggio.rallentato(velocita).durata_s
        righe = [f"<b>Il video dura {durata_in_parole(nuova)}</b>"]
        if velocita != 1:
            righe[0] += f" invece di {durata_in_parole(adesso)}"
        di_video = [p for p in self.montaggio.pezzi if not p.fermo]
        if velocita != 1 and any(p.velocita != 1 for p in di_video):
            righe.append("I pezzi già rallentati nel montaggio rallentano ancora di altrettanto.")
        if velocita != 1 and len(di_video) < len(self.montaggio.pezzi):
            righe.append("I fermi immagine durano quanto prima.")
        if self.ripresa_fps and di_video:
            # A questa velocità ogni fotogramma ripreso diventa almeno un fotogramma del video.
            tutti = int(self.fps.currentData()) / (self.ripresa_fps * max(p.velocita for p in di_video))
            da = "si vedono tutti" if tutti >= 0.995 else f"dal {percento(tutti)} in giù si vedono tutti"
            righe.append(
                f"Ripreso a {self.ripresa_fps:.0f} fotogrammi al secondo: {da}; più piano ancora, ognuno "
                "resta più a lungo."
            )
        self.durata.setText("<br>".join([righe[0], *(f"<small>{r}</small>" for r in righe[1:])]))
        self._fai_posto()

    def _ricorda(self) -> None:
        self.velocita_video.conferma()
        impostazioni = QSettings()
        impostazioni.setValue("esportazione/velocita_video", self.velocita_video.valore)
        impostazioni.setValue("esportazione/fps", self.fps.currentData())
        impostazioni.setValue("esportazione/altezza", self.dimensioni.currentData())
        impostazioni.setValue("esportazione/sensori", self.sensori.currentData())
        impostazioni.setValue("esportazione/disegni", self.disegni.isChecked())
        impostazioni.setValue("esportazione/velocita", self.velocita.isChecked())
        if self.fascia.isEnabled():
            impostazioni.setValue("esportazione/fascia", bool(self.fascia.currentData()))
        if self.vista_3d.isEnabled() and not self._3d_proposto:
            impostazioni.setValue("esportazione/vista3d", self.vista_3d.currentData())

    def opzioni(self) -> OpzioniVideo:
        return OpzioniVideo(
            fps=int(self.fps.currentData()),
            altezza_massima=int(self.dimensioni.currentData()) or None,
            disegni=self.disegni.isChecked(),
            velocita_scritta=self.velocita.isChecked(),
            sensori=str(self.sensori.currentData()) if self.sensori.isEnabled() else "nessuno",
            vista_3d=str(self.vista_3d.currentData()) if self.vista_3d.isEnabled() else "niente",
            intero=self.intero.isChecked() or not self.zoom,
            fascia=bool(self.fascia.currentData()) and self.fascia.isEnabled(),
            velocita=self.velocita_video.valore,
        )
