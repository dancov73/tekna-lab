"""Il montaggio sul tempo della sessione, sopra la linea del tempo: tutte le tracce sullo stesso orologio.

Dall'alto: i pezzi del montaggio, una corsia per camera (dove riprende, dove si vede nel montaggio, il
cambio di camera da trascinare), i sensori scelti per i grafici, le fotocellule, gli eventi. I tagli
attraversano tutte le corsie e le parti tolte si velano: tagliare un pezzo taglia insieme video,
sensori ed eventi. «Restringi al montaggio» chiude le parti tolte. In fondo «nel video», che è su un altro
tempo, quello del video finito: quanto posto prende ogni pezzo, con la sua velocità.

La velocità del pezzo scelto (tavola AV2) si cambia con i pulsanti, con il cursore o con il numero, dal 2 al
100%, oppure dicendo quanto deve durare nel video.

Si taglia con la lama (o X alla testina), si trascinano i bordi del pezzo scelto, un pezzo si
rallenta, un fermo immagine tiene un istante per qualche secondo, "Togli" chiude il buco. Un clic
porta il video a quell'istante (su una corsia di camera, a quella camera) e sceglie il pezzo che c'è
lì, su qualsiasi corsia: si illumina dall'alto in basso e Canc lo toglie. Il tasto destro apre il menu
del pezzo (togli, tieni solo questo, taglia, fermo immagine, velocità, vista), anche con la lama
accesa; su una parte tolta, "Rimetti".

Il montaggio serve a fare il video da esportare: misure ed eventi non cambiano. Per togliere dal
lavoro l'inizio o la fine di una registrazione c'è il ritaglio delle tracce (`tva_app.ritaglio`).

Il pannello lavora su un `Montaggio` e lo consegna con `al_cambia`; la finestra lo salva nella
sessione.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSignalBlocker, QSize, Qt
from PySide6.QtGui import (
    QActionGroup,
    QBrush,
    QColor,
    QContextMenuEvent,
    QFont,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from tva_app.colori import colore_lato
from tva_app.controllo import Analisi
from tva_app.geometria import penna_sottile, spezzata
from tva_app.tema import icona
from tva_app.velocita import (
    MASSIMA,
    MINIMA,
    NumeroCorto,
    SceltaVelocita,
    durata_in_parole,
    nei_limiti,
    scritta,
)
from tva_core import etichetta_standard
from tva_core.composizione import Ruolo, inquadratura
from tva_core.montaggio import FERMO_PREDEFINITO_S, PEZZO_MINIMO_S, VELOCITA, Disposizione, Montaggio, Vista

ETICHETTE = 150.0
"""La colonna dei nomi delle corsie, a sinistra."""
MARGINE = 10.0
PRESA_PX = 7.0
"""Un clic entro questa distanza dal bordo del pezzo scelto o da un cambio di camera lo prende."""
AGGANCIO_PX = 10.0
"""Con «aggancia agli eventi», tagli, bordi e cambi entro questa distanza da un evento ci cadono sopra."""
SPAZIO_TAGLIO = 6.0
"""Ristretto al montaggio: lo spazio fra due pezzi, dove c'era una parte tolta."""
RIGHELLO, PEZZI, CAMERA, SENSORI, FOTOCELLULE, EVENTI = 18.0, 34.0, 22.0, 40.0, 18.0, 16.0
NEL_VIDEO = 18.0
COLORI_CAMERE = (QColor(79, 127, 168), QColor(122, 95, 168), QColor(80, 150, 130), QColor(170, 120, 70))
COLORI_CANALI = ("#FF9900", "#4FB3F0", "#F2C94C")
ARANCIONE, TESTO, SPENTO = QColor(255, 153, 0), QColor(237, 237, 237), QColor(150, 150, 150)
VISTE = (
    ("automatica", Vista()),
    ("affiancate", Vista(Disposizione.AFFIANCATE)),
    ("griglia", Vista(Disposizione.GRIGLIA)),
)


@dataclass(frozen=True)
class Tratto:
    """Un pezzo della sessione a schermo: da `t0` a `t1` occupa da `x0` a `x1`."""

    t0: float
    t1: float
    x0: float
    x1: float


class TracciaMontaggio(QWidget):
    def __init__(self, pannello: PannelloMontaggio):
        super().__init__()
        self.pannello = pannello
        self.setMouseTracking(True)
        self._presa: tuple[str, object, float] | None = None
        """("bordo-inizio" | "bordo-fine", indice, x) o ("cambio", camera, x)."""
        self._anteprima: Montaggio | None = None
        self.tempo_in_anteprima: float | None = None
        """Mentre gira l'anteprima, a che punto è il video finito: durante un fermo va avanti solo lui."""
        self._tratti: tuple[tuple, list[Tratto]] | None = None
        self._basso = 0.0
        """Dove finiscono le corsie sul tempo della sessione: sotto c'è «nel video», che è su un altro."""
        self._fondo: tuple[tuple, QPixmap] | None = None
        """Le corsie già disegnate, finché non cambia nulla: a ogni fotogramma si muove solo la testina."""
        self.fondi_disegnati = 0
        """Quante volte si sono ridisegnate le corsie (per le misure e i test)."""

    @property
    def analisi(self) -> Analisi:
        return self.pannello.analisi

    @property
    def montaggio(self) -> Montaggio:
        return self._anteprima or self.pannello.montaggio

    # ----------------------------------------------------------------------- corsie

    def corsie(self) -> list[tuple[str, str, float]]:
        """(tipo, chiave, altezza) dall'alto, sotto il righello."""
        corsie = [("pezzi", "", PEZZI)]
        corsie += [("camera", c.id, CAMERA) for c in self.analisi.camere_nel_tempo()]
        if self.analisi.canali_visibili():
            corsie.append(("sensori", "", SENSORI))
        if self.analisi.tracce_fotocellule():
            corsie.append(("fotocellule", "", FOTOCELLULE))
        corsie.append(("eventi", "", EVENTI))
        corsie.append(("video", "", NEL_VIDEO))
        return corsie

    def _y_corsie(self) -> dict[tuple[str, str], tuple[float, float]]:
        y, posti = RIGHELLO + 4, {}
        for tipo, chiave, altezza in self.corsie():
            posti[(tipo, chiave)] = (y, altezza)
            y += altezza + 4
        return posti

    def altezza_necessaria(self) -> int:
        return round(RIGHELLO + 8 + sum(a + 4 for *_, a in self.corsie()))

    def sizeHint(self) -> QSize:
        return QSize(800, self.altezza_necessaria())

    # ----------------------------------------------------------------------- tempo e x

    def estremi(self) -> tuple[float, float]:
        inizio, fine = self.analisi.estremi_sessione()
        pezzi = self.montaggio.pezzi
        return min(inizio, pezzi[0].inizio_s), max(fine, pezzi[-1].fine_s)

    def tratti(self) -> list[Tratto]:
        """Tutta la sessione in un tratto; ristretta, un tratto per pezzo (i fermi non occupano spazio)."""
        montaggio, ristretto = self.montaggio, self.pannello.ristretto.isChecked()
        chiave = (self.analisi.revisione_dei_dati, self.analisi.id_video, self.width(), ristretto, montaggio)
        if self._tratti is None or self._tratti[0] != chiave:
            self._tratti = (chiave, self._calcola_tratti())
        return self._tratti[1]

    def _calcola_tratti(self) -> list[Tratto]:
        x0, x1 = ETICHETTE + MARGINE, max(self.width() - MARGINE, ETICHETTE + MARGINE + 10)
        if not self.pannello.ristretto.isChecked():
            inizio, fine = self.estremi()
            return [Tratto(inizio, max(fine, inizio + 1e-6), x0, x1)]
        tenuti = [(p.inizio_s, p.fine_s) for p in self.montaggio.pezzi if not p.fermo]
        totale = sum(b - a for a, b in tenuti) or 1e-6
        utile = max(x1 - x0 - SPAZIO_TAGLIO * (len(tenuti) - 1), 10.0)
        tratti, x = [], x0
        for a, b in tenuti:
            larghezza = (b - a) / totale * utile
            tratti.append(Tratto(a, b, x, x + larghezza))
            x += larghezza + SPAZIO_TAGLIO
        return tratti

    def x(self, t: float) -> float | None:
        """La x dell'istante; None se, ristretto, l'istante è tolto."""
        tratti = self.tratti()
        for tratto in tratti:
            if tratto.t0 - 1e-9 <= t <= tratto.t1 + 1e-9:
                frazione = (t - tratto.t0) / max(tratto.t1 - tratto.t0, 1e-9)
                return tratto.x0 + frazione * (tratto.x1 - tratto.x0)
        if len(tratti) == 1 and not self.pannello.ristretto.isChecked():
            tratto = tratti[0]
            return tratto.x0 if t < tratto.t0 else tratto.x1
        return None

    def x_di(self, istanti: np.ndarray) -> np.ndarray:
        """Come `x`, per tanti istanti insieme: NaN dove l'istante è tolto."""
        istanti = np.asarray(istanti, dtype=np.float64)
        tratti = self.tratti()
        x = np.full(len(istanti), np.nan)
        for tratto in tratti:
            dentro = np.isnan(x) & (istanti >= tratto.t0 - 1e-9) & (istanti <= tratto.t1 + 1e-9)
            frazione = (istanti[dentro] - tratto.t0) / max(tratto.t1 - tratto.t0, 1e-9)
            x[dentro] = tratto.x0 + frazione * (tratto.x1 - tratto.x0)
        if len(tratti) == 1 and not self.pannello.ristretto.isChecked():
            x[istanti < tratti[0].t0 - 1e-9] = tratti[0].x0
            x[istanti > tratti[0].t1 + 1e-9] = tratti[0].x1
        return x

    def t(self, x: float) -> float:
        def distanza(tratto: Tratto) -> float:
            return 0.0 if tratto.x0 <= x <= tratto.x1 else min(abs(x - tratto.x0), abs(x - tratto.x1))

        vicino = min(self.tratti(), key=distanza)
        frazione = min(max((x - vicino.x0) / max(vicino.x1 - vicino.x0, 1e-9), 0.0), 1.0)
        return vicino.t0 + frazione * (vicino.t1 - vicino.t0)

    def _posti_nel_video(self) -> list[tuple[float, float]]:
        """Per ogni pezzo, da dove a dove sta nella corsia «nel video»."""
        x0, x1 = ETICHETTE + MARGINE, max(self.width() - MARGINE, ETICHETTE + MARGINE + 10)
        montaggio = self.montaggio
        scala = (x1 - x0) / montaggio.durata_s
        return [
            (x0 + inizio * scala, x0 + (inizio + durata) * scala)
            for inizio, durata in zip(montaggio.inizi, montaggio.durate, strict=True)
        ]

    def nel_video(self, x: float) -> tuple[int, float]:
        """Sotto il mouse, nella corsia «nel video»: il pezzo e il tempo della sessione."""
        posti = self._posti_nel_video()
        indice = next((i for i, (_a, b) in enumerate(posti) if x < b), len(posti) - 1)
        (a, b), pezzo = posti[indice], self.montaggio.pezzi[indice]
        frazione = min(max((x - a) / max(b - a, 1e-9), 0.0), 1.0)
        return indice, pezzo.tempo_al(frazione * pezzo.durata_s)

    def _agganciato(self, t: float) -> float:
        """Con «aggancia agli eventi»: l'istante dell'evento vicino, se c'è."""
        x = self.x(t)
        if not self.pannello.aggancia.isChecked() or x is None:
            return t
        vicini = [
            e.t_s
            for e in self.analisi.eventi_uniti()
            if (xe := self.x(e.t_s)) is not None and abs(xe - x) <= AGGANCIO_PX
        ]
        return min(vicini, key=lambda e: abs(e - t)) if vicini else t

    def _taglio_in(self, indice: int, t: float, nel_video: bool = False) -> float:
        """Dove taglia la lama: sull'evento vicino, se dentro il pezzo ce n'è uno. Vicino è a pochi punti
        dello schermo, nella corsia cliccata: «nel video» ha una scala sua, più larga dove è rallentato."""
        pezzo = self.montaggio.pezzi[indice]
        if not self.pannello.aggancia.isChecked() or pezzo.fermo:
            return t
        if nel_video:
            a, b = self._posti_nel_video()[indice]
        else:
            a, b = self.x(pezzo.inizio_s), self.x(pezzo.fine_s)
        if a is None or b is None:
            return t
        scala = (b - a) / (pezzo.fine_s - pezzo.inizio_s)
        vicini = [
            e.t_s
            for e in self.analisi.eventi_uniti()
            if pezzo.inizio_s + PEZZO_MINIMO_S <= e.t_s <= pezzo.fine_s - PEZZO_MINIMO_S
            and abs(e.t_s - t) * scala <= AGGANCIO_PX
        ]
        return min(vicini, key=lambda e: abs(e - t)) if vicini else t

    # ----------------------------------------------------------------------- disegno

    def _stato(self) -> tuple:
        """Tutto ciò da cui dipendono le corsie, tolta la testina: se è uguale, il fondo resta quello."""
        pannello = self.pannello
        # I disegni e la visibilità non toccano le corsie; il montaggio è qui con il suo valore.
        return (
            self.analisi.revisione_dei_dati, self.analisi.id_video, self.width(), self.height(),
            self.devicePixelRatioF(), pannello.ristretto.isChecked(), self.montaggio, pannello.scelto,
        )  # fmt: skip

    def paintEvent(self, _evento: QPaintEvent) -> None:
        stato = self._stato()
        if self._fondo is None or self._fondo[0] != stato:
            self._fondo = (stato, self._disegna_fondo())
            self.fondi_disegnati += 1
        pittore = QPainter(self)
        pittore.drawPixmap(0, 0, self._fondo[1])
        adesso = self.x(self.analisi.secondi_adesso())
        pittore.setPen(QPen(TESTO, 2))
        fondo = self._basso
        if adesso is not None:
            pittore.drawLine(QPointF(adesso, 0), QPointF(adesso, fondo))
        # La testina nel video finito: un'altra x, perché è un altro tempo.
        montaggio = self.montaggio
        nel_video = self.tempo_in_anteprima
        if nel_video is None:
            nel_video = montaggio.tempo_montaggio(self.analisi.secondi_adesso())
        if nel_video is not None:
            x0, x1 = ETICHETTE + MARGINE, max(self.width() - MARGINE, ETICHETTE + MARGINE + 10)
            x = x0 + nel_video / montaggio.durata_s * (x1 - x0)
            pittore.drawLine(QPointF(x, fondo + 1), QPointF(x, self.height()))

    def _disegna_fondo(self) -> QPixmap:
        """Tutte le corsie, senza la testina."""
        scala = self.devicePixelRatioF()
        fondo = QPixmap(round(self.width() * scala), round(self.height() * scala))
        fondo.setDevicePixelRatio(scala)
        pittore = QPainter(fondo)
        pittore.setRenderHint(QPainter.RenderHint.Antialiasing)
        pittore.fillRect(self.rect(), QColor(22, 22, 22))
        pittore.fillRect(QRectF(0, 0, ETICHETTE, self.height()), QColor(26, 26, 26))
        carattere = QFont(self.font())
        carattere.setPixelSize(11)
        pittore.setFont(carattere)
        nomi = {
            "pezzi": "Montaggio", "sensori": "Sensori", "fotocellule": "Fotocellule", "eventi": "Eventi",
            "video": "Nel video",
        }  # fmt: skip
        posti = self._y_corsie()
        self._basso = posti[("video", "")][0] - 2
        for (tipo, chiave), (y, altezza) in posti.items():
            nome = nomi.get(tipo, "")
            if tipo == "camera":
                ruolo = "in fila" if self.analisi.ruolo_camera(chiave) is Ruolo.IN_FILA else "altro angolo"
                nome = f"{self.analisi.nome_camera(chiave).split(' · ')[0]} · {ruolo}"
            pittore.setPen(SPENTO)
            pittore.drawText(QRectF(8, y, ETICHETTE - 12, altezza), Qt.AlignmentFlag.AlignVCenter, nome)
        self._disegna_righello(pittore)
        disegni = {
            "pezzi": self._disegna_pezzi, "camera": self._disegna_camera, "sensori": self._disegna_sensori,
            "fotocellule": self._disegna_fotocellule, "eventi": self._disegna_eventi,
            "video": self._disegna_nel_video,
        }  # fmt: skip
        for (tipo, chiave), (y, altezza) in posti.items():
            disegni[tipo](pittore, chiave, y, altezza)
        self._disegna_tolti(pittore)
        self._disegna_scelto(pittore)
        pittore.end()
        return fondo

    def _disegna_righello(self, pittore: QPainter) -> None:
        pittore.setPen(SPENTO)
        for tratto in self.tratti():
            durata = max(tratto.t1 - tratto.t0, 1e-6)
            larghezza = max(tratto.x1 - tratto.x0, 1.0)
            passo = next(
                (p for p in (0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60) if p / durata * larghezza >= 55), 60
            )
            k = math.ceil(tratto.t0 / passo - 1e-9)
            while k * passo <= tratto.t1 + 1e-9:
                x = self.x(k * passo)
                if x is not None:
                    pittore.drawLine(QPointF(x, RIGHELLO - 5), QPointF(x, RIGHELLO))
                    pittore.drawText(QPointF(x + 3, 12), f"{k * passo:g} s")
                k += 1

    def _disegna_pezzi(self, pittore: QPainter, _chiave: str, y: float, altezza: float) -> None:
        scelto = self.pannello.scelto
        for indice, pezzo in enumerate(self.montaggio.pezzi):
            xa = self.x(pezzo.inizio_s)
            if xa is None or pezzo.fermo:
                continue
            xb = self.x(pezzo.fine_s) or xa
            riquadro = QRectF(xa + 1, y, max(xb - xa - 2, 2.0), altezza)
            pittore.setPen(QPen(ARANCIONE, 2) if indice == scelto else QPen(QColor(58, 74, 90), 1))
            pittore.setBrush(QColor(36, 49, 64))
            pittore.drawRoundedRect(riquadro, 5, 5)
            if riquadro.width() > 30:
                vista = "" if pezzo.vista == Vista() else f" · {pezzo.vista.disposizione}"
                pittore.setPen(TESTO)
                testo = f"{indice + 1} · {scritta(pezzo.velocita)}{vista}"
                pittore.drawText(riquadro.adjusted(6, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter, testo)
            if indice == scelto:
                pittore.setPen(Qt.PenStyle.NoPen)
                pittore.setBrush(ARANCIONE)
                for x in (riquadro.left(), riquadro.right() - 4):
                    pittore.drawRoundedRect(QRectF(x, y + 7, 4, altezza - 14), 2, 2)
        # I fermi sopra i pezzi: un segno sull'istante e la durata in un'etichetta.
        for indice, pezzo in enumerate(self.montaggio.pezzi):
            xa = self.x(pezzo.inizio_s)
            if xa is None or not pezzo.fermo:
                continue
            colore = ARANCIONE if indice == scelto else QColor(200, 140, 40)
            pittore.setPen(Qt.PenStyle.NoPen)
            pittore.setBrush(colore)
            pittore.drawPolygon([QPointF(xa - 7, y - 2), QPointF(xa + 7, y - 2), QPointF(xa, y + 9)])
            etichetta = QRectF(xa - 34, y + altezza - 15, 68, 14)
            pittore.setBrush(QColor(58, 42, 16))
            pittore.drawRoundedRect(etichetta, 4, 4)
            pittore.setPen(QColor(255, 217, 160))
            pittore.drawText(
                etichetta, Qt.AlignmentFlag.AlignCenter, f"fermo {pezzo.fermo_s:g} s".replace(".", ",")
            )

    def _disegna_camera(self, pittore: QPainter, camera: str, y: float, altezza: float) -> None:
        camere = self.analisi.camere_nel_tempo()
        numero = next(i for i, c in enumerate(camere) if c.id == camera)
        dati = camere[numero]
        colore = COLORI_CAMERE[numero % len(COLORI_CAMERE)]
        tenue = QColor(colore)
        tenue.setAlpha(80)
        pittore.setPen(Qt.PenStyle.NoPen)
        montaggio = self.montaggio
        cambi = self.analisi.cambi_di_camera(montaggio)  # una volta per corsia, non per campione

        def si_vede(t: float) -> bool:
            pezzo = montaggio.pezzo_con(t)
            if pezzo is None:
                return False
            return camera in inquadratura(t, camere, cambi, montaggio.pezzi[pezzo].vista).camere

        # Dove si vede nel montaggio cambia solo ai bordi dei pezzi, ai cambi di camera e dove una
        # camera comincia o finisce: fra due di questi istanti basta guardare a metà.
        bordi = sorted(
            {
                *cambi.values(),
                *(t for c in camere for t in (c.inizio_s, c.fine_s)),
                *(t for p in montaggio.pezzi for t in (p.inizio_s, p.fine_s)),
            }
        )
        for tratto in self.tratti():
            a, b = max(dati.inizio_s, tratto.t0), min(dati.fine_s, tratto.t1)
            if b <= a:
                continue
            xa, xb = self.x(a), self.x(b)
            pittore.setBrush(tenue)
            pittore.drawRoundedRect(QRectF(xa, y, max(xb - xa, 1.0), altezza), 3, 3)
            pittore.setBrush(colore)
            da = None  # l'inizio del tratto che si vede, da unire ai vicini
            for t0, t1 in pairwise([a, *(t for t in bordi if a < t < b), b, None]):
                visibile = t1 is not None and si_vede((t0 + t1) / 2)
                if visibile and da is None:
                    da = t0
                elif not visibile and da is not None:
                    x0, x1 = self.x(da), self.x(t0)
                    pittore.drawRect(QRectF(x0, y + 3, max(x1 - x0, 1.0), altezza - 6))
                    da = None
        cambio = cambi.get(camera)
        x = None if cambio is None or dati.ruolo is not Ruolo.IN_FILA else self.x(cambio)
        if x is not None:
            a_mano = camera in montaggio.cambi_a_mano
            stile = Qt.PenStyle.SolidLine if a_mano else Qt.PenStyle.DashLine
            pittore.setPen(QPen(QColor(255, 217, 160), 2, stile))
            pittore.drawLine(QPointF(x, y - 2), QPointF(x, y + altezza + 2))
            maniglia = QRectF(x - 9, y + altezza / 2 - 7, 18, 14)
            pittore.setPen(Qt.PenStyle.NoPen)
            pittore.setBrush(QColor(58, 42, 16))
            pittore.drawRoundedRect(maniglia, 4, 4)
            pittore.setPen(QColor(255, 217, 160))
            pittore.drawText(maniglia, Qt.AlignmentFlag.AlignCenter, "⇄")

    def _disegna_sensori(self, pittore: QPainter, _chiave: str, y: float, altezza: float) -> None:
        tratti = self.tratti()
        for n, (id_sorgente, indice) in enumerate(self.analisi.canali_visibili()[: len(COLORI_CANALI)]):
            tempi, valori = self.analisi.finestra_segnale_sessione(id_sorgente, tratti[0].t0, tratti[-1].t1)
            if not len(tempi) or valori.ndim != 2:
                continue
            colonna = valori[:, indice]
            finiti = np.isfinite(colonna)
            if not np.any(finiti):
                continue
            basso, alto = np.percentile(colonna[finiti], [1, 99])
            passo = max(1, len(tempi) // max(self.width(), 1))
            pittore.setPen(penna_sottile(COLORI_CANALI[n]))
            # Tutti i campioni insieme; la curva si interrompe dove manca un valore o l'istante è tolto.
            valori = colonna[::passo]
            x = self.x_di(tempi[::passo])
            quota = y + altezza - (valori - basso) / max(alto - basso, 1e-9) * altezza
            buoni = np.isfinite(x) & np.isfinite(valori)
            bordi = np.flatnonzero(np.diff(np.concatenate(([False], buoni, [False])).astype(np.int8)))
            for inizio, fine in zip(bordi[::2].tolist(), bordi[1::2].tolist(), strict=True):
                if fine - inizio > 1:
                    pittore.drawPolyline(spezzata(x[inizio:fine], quota[inizio:fine]))

    def _disegna_fotocellule(self, pittore: QPainter, _chiave: str, y: float, altezza: float) -> None:
        pittore.setPen(QPen(QColor(199, 139, 255), 3))
        for traccia in self.analisi.tracce_fotocellule():
            for t, nome in traccia.porte:
                x = self.x(t)
                if x is not None:
                    pittore.drawLine(QPointF(x, y), QPointF(x, y + altezza))
                    pittore.drawText(QPointF(x + 4, y + altezza - 3), nome)

    def _disegna_eventi(self, pittore: QPainter, _chiave: str, y: float, altezza: float) -> None:
        pittore.setPen(Qt.PenStyle.NoPen)
        for evento in self.analisi.eventi_uniti():
            x = self.x(evento.t_s)
            if x is None:
                continue
            nome = etichetta_standard(evento.etichetta)
            lato = nome.split()[-1] if nome.startswith(("contatto", "stacco")) else None
            pittore.setBrush(colore_lato(lato) if lato else QColor(255, 215, 0))
            c = QPointF(x, y + altezza / 2)
            pittore.drawPolygon(
                [c + QPointF(-5, 0), c + QPointF(0, -5), c + QPointF(5, 0), c + QPointF(0, 5)]
            )

    def _disegna_nel_video(self, pittore: QPainter, _chiave: str, y: float, altezza: float) -> None:
        """Quanto posto prende ogni pezzo nel video finito: un quarto di secondo a ⅛× ne prende due."""
        scelto = self.pannello.scelto
        for indice, (pezzo, (xa, xb)) in enumerate(
            zip(self.montaggio.pezzi, self._posti_nel_video(), strict=True)
        ):
            riquadro = QRectF(xa, y, max(xb - xa - 2, 1.5), altezza)
            pittore.setPen(QPen(ARANCIONE if indice == scelto else QColor(70, 70, 70), 1))
            pittore.setBrush(QColor(74, 51, 16) if indice == scelto else QColor(36, 36, 36))
            pittore.drawRoundedRect(riquadro, 3, 3)
            durata = durata_in_parole(pezzo.durata_s)
            metrica = pittore.fontMetrics()
            posto = riquadro.adjusted(5, 0, -3, 0)
            for testo in (f"fermo · {durata}" if pezzo.fermo else f"{indice + 1} · {durata}", durata):
                if metrica.horizontalAdvance(testo) <= posto.width():
                    pittore.setPen(QColor(255, 217, 160) if pezzo.fermo or indice == scelto else TESTO)
                    pittore.drawText(posto, Qt.AlignmentFlag.AlignVCenter, testo)
                    break

    def _disegna_tolti(self, pittore: QPainter) -> None:
        """Le parti tolte, velate su tutte le corsie (a sessione intera), e i tagli."""
        alto, basso = RIGHELLO, self._basso
        if not self.pannello.ristretto.isChecked():
            inizio, fine = self.estremi()
            velo = QBrush(QColor(140, 50, 50, 160), Qt.BrushStyle.BDiagPattern)
            for a, b in self.montaggio.tolti(inizio, fine):
                xa, xb = self.x(a), self.x(b)
                pittore.fillRect(QRectF(xa, alto, xb - xa, basso - alto), QColor(0, 0, 0, 120))
                pittore.fillRect(QRectF(xa, alto, xb - xa, basso - alto), velo)
        pittore.setPen(QPen(QColor(255, 90, 90), 1, Qt.PenStyle.DashLine))
        for pezzo in self.montaggio.pezzi:
            if pezzo.fermo:
                continue
            for t in (pezzo.inizio_s, pezzo.fine_s):
                x = self.x(t)
                if x is not None:
                    pittore.drawLine(QPointF(x, alto), QPointF(x, basso))

    def _disegna_scelto(self, pittore: QPainter) -> None:
        """Il pezzo scelto, illuminato su tutte le corsie: si vede che cosa prende con sé."""
        scelto, pezzi = self.pannello.scelto, self.montaggio.pezzi
        if scelto is None or scelto >= len(pezzi) or pezzi[scelto].fermo:
            return
        xa, xb = self.x(pezzi[scelto].inizio_s), self.x(pezzi[scelto].fine_s)
        if xa is None or xb is None:
            return
        fascia = QRectF(xa, RIGHELLO + 1, xb - xa, self._basso - RIGHELLO - 2)
        velo = QColor(ARANCIONE)
        velo.setAlpha(22)
        pittore.fillRect(fascia, velo)
        bordo = QColor(ARANCIONE)
        bordo.setAlpha(170)
        pittore.setPen(QPen(bordo, 1))
        pittore.setBrush(Qt.BrushStyle.NoBrush)
        pittore.drawRect(fascia)

    # ----------------------------------------------------------------------- mouse

    def _fermo_in(self, corsia: tuple[str, str] | None, x: float) -> int | None:
        """Il fermo immagine sotto il mouse, sulla corsia dei pezzi."""
        if corsia != ("pezzi", ""):
            return None
        for indice, pezzo in enumerate(self.montaggio.pezzi):
            xf = self.x(pezzo.inizio_s) if pezzo.fermo else None
            if xf is not None and abs(xf - x) <= PRESA_PX:
                return indice
        return None

    def contextMenuEvent(self, evento: QContextMenuEvent) -> None:
        """Tasto destro: il menu del pezzo che c'è lì (o del fermo, o della parte tolta)."""
        x, y = evento.pos().x(), evento.pos().y()
        if x < ETICHETTE:
            return
        self.pannello.lascia_i_campi()
        corsia = self._corsia_in(y)
        t, fermo = self.t(x), self._fermo_in(corsia, x)
        if corsia == ("video", ""):
            indice, t = self.nel_video(x)
            fermo = indice if self.montaggio.pezzi[indice].fermo else None
        self.pannello.menu(t, fermo).exec(evento.globalPos())

    def _corsia_in(self, y: float) -> tuple[str, str] | None:
        for chiave, (alto, altezza) in self._y_corsie().items():
            if alto - 2 <= y <= alto + altezza + 2:
                return chiave
        return None

    def _vicino_al_cambio(self, corsia: tuple[str, str] | None, x: float) -> bool:
        if corsia is None or corsia[0] != "camera":
            return False
        cambio = self.analisi.cambi_di_camera(self.montaggio).get(corsia[1])
        xc = None if cambio is None else self.x(cambio)
        return xc is not None and abs(x - xc) <= PRESA_PX

    def _bordo_vicino(self, corsia: tuple[str, str] | None, x: float) -> str | None:
        scelto = self.pannello.scelto
        if corsia != ("pezzi", "") or scelto is None or scelto >= len(self.montaggio.pezzi):
            return None
        pezzo = self.montaggio.pezzi[scelto]
        if pezzo.fermo:
            return None
        for lato, bordo in (("bordo-inizio", pezzo.inizio_s), ("bordo-fine", pezzo.fine_s)):
            xb = self.x(bordo)
            if xb is not None and abs(x - xb) <= PRESA_PX:
                return lato
        return None

    def mousePressEvent(self, evento: QMouseEvent) -> None:
        self.pannello.lascia_i_campi()
        if evento.button() != Qt.MouseButton.LeftButton or evento.position().x() < ETICHETTE:
            return
        x, y = evento.position().x(), evento.position().y()
        corsia = self._corsia_in(y)
        t = self.t(x)
        if corsia == ("video", ""):
            indice, t = self.nel_video(x)
            if self.pannello.lama.isChecked():
                self.pannello.cambia(
                    self.montaggio.taglia(indice, self._taglio_in(indice, t, nel_video=True))
                )
            else:
                self.pannello.scegli(indice, dall_utente=True)
                self.pannello.vai(t)
            return
        if self._vicino_al_cambio(corsia, x):
            self._presa = ("cambio", corsia[1], x)
            return
        if (bordo := self._bordo_vicino(corsia, x)) is not None:
            self._presa = (bordo, self.pannello.scelto, x)
            return
        if self.pannello.lama.isChecked():
            indice = self.montaggio.pezzo_con(t)
            if indice is not None:
                self.pannello.cambia(self.montaggio.taglia(indice, self._taglio_in(indice, t)))
            return
        # Un clic sceglie il pezzo che c'è lì, su qualsiasi corsia (un fermo, sulla corsia dei pezzi).
        fermo = self._fermo_in(corsia, x)
        self.pannello.scegli(self.montaggio.pezzo_con(t) if fermo is None else fermo, dall_utente=True)
        self.pannello.vai(t, corsia[1] if corsia is not None and corsia[0] == "camera" else None)

    def mouseMoveEvent(self, evento: QMouseEvent) -> None:
        x = evento.position().x()
        if self._presa is None:
            corsia = self._corsia_in(evento.position().y())
            if self._vicino_al_cambio(corsia, x) or self._bordo_vicino(corsia, x) is not None:
                self.setCursor(Qt.CursorShape.SizeHorCursor)
            elif self.pannello.lama.isChecked():
                self.setCursor(Qt.CursorShape.IBeamCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)
            return
        tipo, chi, _partenza = self._presa
        base = self.pannello.montaggio
        t = self._agganciato(self.t(x))
        if tipo == "cambio":
            camera = next(c for c in self.analisi.camere_nel_tempo() if c.id == chi)
            self._anteprima = base.con_cambio(chi, min(max(t, camera.inizio_s), camera.fine_s))
        else:
            sinistra, destra = base.limiti(chi, *self.estremi())
            pezzo = base.pezzi[chi]
            if tipo == "bordo-inizio":
                self._anteprima = base.cambia(
                    chi, inizio_s=min(max(t, sinistra), pezzo.fine_s - PEZZO_MINIMO_S)
                )
            else:
                self._anteprima = base.cambia(
                    chi, fine_s=max(min(t, destra), pezzo.inizio_s + PEZZO_MINIMO_S)
                )
        self.update()

    def mostra_in_corso(self, montaggio: Montaggio | None) -> None:
        """Un montaggio non ancora scelto (il cursore della velocità che si muove)."""
        self._anteprima = montaggio
        self.update()

    def mouseReleaseEvent(self, evento: QMouseEvent) -> None:
        if evento.button() != Qt.MouseButton.LeftButton or self._presa is None:
            return
        anteprima = self._anteprima
        self._presa = self._anteprima = None
        if anteprima is not None:
            self.pannello.cambia(anteprima)
        self.update()

    def mouseDoubleClickEvent(self, evento: QMouseEvent) -> None:
        """Doppio clic su un cambio di camera scelto a mano: torna a quello automatico."""
        corsia = self._corsia_in(evento.position().y())
        if self._vicino_al_cambio(corsia, evento.position().x()) and corsia[1] in self.montaggio.cambi_a_mano:
            self.pannello.cambia(self.montaggio.con_cambio(corsia[1], None))
            return
        self.mousePressEvent(evento)


class PannelloMontaggio(QWidget):
    """I comandi del montaggio e le sue corsie."""

    def __init__(self, analisi: Analisi):
        super().__init__()
        self.setObjectName("montaggio")
        self.analisi = analisi
        self.scelto: int | None = None
        self.scelto_ora = False
        """Il pezzo è l'ultima cosa scelta dal coach: Canc toglie lui, non un disegno o un punto."""
        self.al_cambia: Callable[[Montaggio | None], None] | None = None
        self.al_vai: Callable[[float, str | None], None] | None = None
        self.al_esporta: Callable[[], None] | None = None
        self.al_anteprima: Callable[[], None] | None = None
        self.al_lavora_solo: Callable[[], None] | None = None
        colonna = QVBoxLayout(self)
        colonna.setContentsMargins(12, 6, 12, 6)
        colonna.setSpacing(4)
        riga = QHBoxLayout()
        riga.setSpacing(6)
        self.anteprima = self._pulsante(
            "▶ Anteprima", "Il montaggio come uscirà: ralenti, fermi e cambi di camera (Maiusc+Spazio)"
        )
        self.anteprima.setProperty("tipo", "primario")
        self.anteprima.clicked.connect(lambda: self.al_anteprima is not None and self.al_anteprima())
        riga.addWidget(self.anteprima)
        self.lama = self._pulsante(
            "Lama", "Un clic taglia lì. X taglia alla testina. Il tasto destro apre il menu del pezzo", True
        )
        self.lama.setIcon(icona("lama"))
        riga.addWidget(self.lama)
        riga.addSpacing(6)
        fermo = self._pulsante("Fermo immagine", "Tiene l'istante corrente per qualche secondo (K)")
        fermo.clicked.connect(self.fermo_alla_testina)
        togli = self._pulsante(
            "Togli", "Toglie il pezzo scelto dal video e chiude il buco (Canc, o tasto destro sul pezzo)"
        )
        togli.clicked.connect(self.togli_scelto)
        riga.addWidget(fermo)
        riga.addWidget(togli)
        riga.addWidget(QLabel("Vista"))
        self.vista = QComboBox()
        self.vista.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.vista.setToolTip(
            "Cosa mostra il pezzo scelto: in automatico le camere che riprendono quell'istante"
        )
        self.vista.activated.connect(self._vista_scelta)
        riga.addWidget(self.vista)
        self.aggancia = QCheckBox("aggancia agli eventi")
        self.aggancia.setChecked(True)
        self.aggancia.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.aggancia.setToolTip("Tagli, bordi e cambi vicini a un evento segnato ci cadono sopra")
        riga.addWidget(self.aggancia)
        riga.addStretch(1)
        self.riassunto = QLabel()
        riga.addWidget(self.riassunto)
        self.ristretto = self._pulsante("Restringi al montaggio", "Chiude le parti tolte", True)
        riga.addWidget(self.ristretto)
        self.lavora_solo = self._pulsante(
            "Lavora solo su questo",
            "Toglie dal lavoro quello che sta prima del primo pezzo e dopo l'ultimo: la linea del tempo in "
            "basso, i grafici e la riproduzione si accorciano. I file restano interi: «Rimetti tutto», in "
            "Ritaglia (passo Sincronizza), riporta ogni cosa",
        )
        self.lavora_solo.clicked.connect(lambda: self.al_lavora_solo is not None and self.al_lavora_solo())
        riga.addWidget(self.lavora_solo)
        tutto = self._pulsante("Tutta la sessione", "Ricomincia da tutta la sessione, al tempo vero")
        tutto.clicked.connect(lambda: self.al_cambia is not None and self.al_cambia(None))
        riga.addWidget(tutto)
        esporta = self._pulsante(
            "Esporta il video…", "Il montaggio in un video MP4, con i disegni e i sensori"
        )
        esporta.setProperty("tipo", "primario")
        esporta.clicked.connect(lambda: self.al_esporta is not None and self.al_esporta())
        riga.addWidget(esporta)
        colonna.addLayout(riga)
        colonna.addWidget(self._riga_del_pezzo())
        self.traccia = TracciaMontaggio(self)
        self.ristretto.toggled.connect(lambda _attivo: self.traccia.update())
        colonna.addWidget(self.traccia)
        self.aggiorna()

    def _riga_del_pezzo(self) -> QWidget:
        """La velocità del pezzo scelto, o la durata del fermo. C'è sempre, così scegliendo un pezzo le corsie
        e il video non si spostano."""
        contenitore = QWidget()
        riga = QHBoxLayout(contenitore)
        riga.setContentsMargins(0, 0, 0, 0)
        riga.setSpacing(6)
        self.titolo_del_pezzo = QLabel()
        riga.addWidget(self.titolo_del_pezzo)
        self.velocita = SceltaVelocita(VELOCITA)
        self.velocita.setMaximumWidth(520)
        self.velocita.cambiata.connect(lambda v: self._cambia_scelto(velocita=v))
        self.velocita.in_corso.connect(self._velocita_in_corso)
        riga.addWidget(self.velocita, 1)
        self.oppure = QLabel("oppure dura")
        riga.addWidget(self.oppure)
        self.durata_pezzo = NumeroCorto()
        self.durata_pezzo.setDecimals(2)
        self.durata_pezzo.setSingleStep(0.5)
        self.durata_pezzo.setSuffix(" s")
        self.durata_pezzo.setToolTip("Quanto deve durare il pezzo nel video: la velocità si calcola da sola")
        self.durata_pezzo.valueChanged.connect(self._durata_pezzo_cambiata)
        riga.addWidget(self.durata_pezzo)
        self.a_tutti = self._pulsante("A tutti i pezzi", "Questa velocità a tutti i pezzi del montaggio")
        self.a_tutti.clicked.connect(self.velocita_a_tutti)
        riga.addWidget(self.a_tutti)
        self.durata_fermo = NumeroCorto()
        self.durata_fermo.setRange(0.2, 30)
        self.durata_fermo.setSingleStep(0.5)
        self.durata_fermo.setSuffix(" s")
        self.durata_fermo.setValue(FERMO_PREDEFINITO_S)
        self.durata_fermo.setToolTip("Quanto dura il fermo immagine scelto")
        self.durata_fermo.valueChanged.connect(self._durata_fermo_cambiata)
        riga.addWidget(self.durata_fermo)
        for campo in (self.velocita.numero, self.durata_pezzo, self.durata_fermo):
            campo.fatto.connect(campo.clearFocus)  # la tastiera torna al video: frecce, X, Canc
        for campo in (self.velocita.numero, self.durata_pezzo):  # «a tutti» quello che si sta scrivendo
            campo.lineEdit().textEdited.connect(lambda _testo: self.a_tutti.setEnabled(True))
        riga.addStretch(1)
        contenitore.setFixedHeight(contenitore.sizeHint().height())
        return contenitore

    def conferma(self) -> None:
        """Quello che si sta scrivendo nei campi del pezzo vale: pulsanti e corsie non prendono la tastiera,
        e il campo non si accorge di essere stato lasciato."""
        if self.scelto is not None:
            for campo in (self.velocita.numero, self.durata_pezzo, self.durata_fermo):
                if not campo.isHidden():
                    campo.interpretText()

    def lascia_i_campi(self) -> None:
        self.conferma()
        for campo in (self.velocita.numero, self.durata_pezzo, self.durata_fermo):
            campo.clearFocus()

    def _pulsante(self, testo: str, spiegazione: str, scelta: bool = False) -> QPushButton:
        pulsante = QPushButton(testo)
        pulsante.pressed.connect(self.lascia_i_campi)
        pulsante.setToolTip(spiegazione)
        pulsante.setCheckable(scelta)
        pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return pulsante

    @property
    def montaggio(self) -> Montaggio:
        return self.analisi.montaggio

    def _viste(self) -> list[tuple[str, Vista]]:
        viste = list(VISTE)
        for id_video in self.analisi.video_della_sessione:
            nome = self.analisi.nome_camera(id_video).split(" · ")[0]
            viste.append((f"solo {nome}", Vista(Disposizione.UNA, (id_video,))))
            if len(self.analisi.video_della_sessione) > 1:
                viste.append((f"{nome} grande, le altre piccole", Vista(Disposizione.RIQUADRO, (id_video,))))
        return viste

    def aggiorna(self) -> None:
        """Dopo ogni cambio, del montaggio o del fotogramma corrente."""
        montaggio = self.montaggio
        if self.scelto is not None and self.scelto >= len(montaggio.pezzi):
            self.scelto = None
        pezzo = None if self.scelto is None else montaggio.pezzi[self.scelto]
        di_video = pezzo is not None and not pezzo.fermo
        for widget in (self.velocita, self.oppure, self.durata_pezzo, self.a_tutti):
            widget.setVisible(di_video)
        self.durata_fermo.setVisible(pezzo is not None and pezzo.fermo)
        if pezzo is None:
            self.titolo_del_pezzo.setText("Scegli un pezzo per cambiarne la velocità")
        elif pezzo.fermo:
            self.titolo_del_pezzo.setText("Fermo immagine · dura")
            with QSignalBlocker(self.durata_fermo):
                self.durata_fermo.mostra(pezzo.fermo_s)
        else:
            self.titolo_del_pezzo.setText(f"<b>Pezzo {self.scelto + 1}</b> · velocità")
            self.velocita.imposta(pezzo.velocita)
            self._mostra_la_durata(self.velocita.valore)
            stesse = all(p.fermo or p.velocita == pezzo.velocita for p in montaggio.pezzi)
            self.a_tutti.setEnabled(not stesse)
        viste = self._viste()
        self.vista.blockSignals(True)
        self.vista.clear()
        for testo, vista in viste:
            self.vista.addItem(testo, vista)
        self.vista.setEnabled(pezzo is not None)
        attuale = next((i for i, (_t, v) in enumerate(viste) if pezzo is not None and v == pezzo.vista), 0)
        self.vista.setCurrentIndex(attuale)
        self.vista.blockSignals(False)
        quanti = len(montaggio.pezzi)
        dura = durata_in_parole(montaggio.durata_s)
        self.riassunto.setText(f"{quanti} {'pezzo' if quanti == 1 else 'pezzi'} · nel video {dura}")
        # Si vede solo quando serve: la riga dei comandi è già lunga.
        self.lavora_solo.setVisible(self.da_togliere_dal_lavoro())
        self.traccia.setFixedHeight(self.traccia.altezza_necessaria())
        self.traccia.update()

    def segna_anteprima(self, attiva: bool) -> None:
        self.anteprima.setText("⏸ Anteprima" if attiva else "▶ Anteprima")

    def scegli(self, indice: int | None, dall_utente: bool = False) -> None:
        self.scelto = indice
        self.scelto_ora = dall_utente and indice is not None
        self.aggiorna()

    def da_togliere_dal_lavoro(self) -> bool:
        """Il montaggio comincia dopo l'inizio della sessione, o finisce prima della sua fine, di almeno
        un fotogramma: «Lavora solo su questo» ha qualcosa da togliere."""
        inizio, fine = self.analisi.estremi_sessione()
        pezzi = [p for p in self.montaggio.pezzi if not p.fermo]
        periodo = self.analisi.periodo_frame_ms / 1000
        return pezzi[0].inizio_s > inizio + periodo or pezzi[-1].fine_s < fine - periodo

    def tratto_tolto(self, t: float) -> tuple[float, float] | None:
        """Il tratto tolto dal montaggio che contiene l'istante, se c'è."""
        tolti = self.montaggio.tolti(*self.traccia.estremi())
        return next(((a, b) for a, b in tolti if a <= t <= b), None)

    def rimetti(self, t: float) -> bool:
        """Rimette nel montaggio il tratto tolto che contiene l'istante: torna un pezzo, scelto."""
        tratto = self.tratto_tolto(t)
        if tratto is None:
            return False
        nuovo = self.montaggio.rimetti(*tratto)
        self.cambia(nuovo, next(i for i, p in enumerate(nuovo.pezzi) if not p.fermo and p.contiene(t)))
        self.scelto_ora = True
        return True

    def tieni_solo(self) -> bool:
        """Tiene solo il pezzo scelto: il resto esce dal video."""
        if self.scelto is None:
            return False
        nuovo = self.montaggio.solo(self.scelto)
        if nuovo == self.montaggio:
            return False
        self.cambia(nuovo, 0)
        return True

    def menu(self, t: float, fermo: int | None = None) -> QMenu:
        """Il menu del tasto destro all'istante `t`: del pezzo che c'è lì, che diventa quello scelto;
        del fermo immagine; o della parte tolta, da rimettere. In fondo, quando serve, «Lavora solo su
        questo»: toglie dal lavoro quello che sta prima e dopo il montaggio."""
        menu = self._menu_del_posto(t, fermo)
        if self.da_togliere_dal_lavoro():
            menu.addSeparator()
            menu.addAction("Lavora solo su questo", lambda: self.al_lavora_solo and self.al_lavora_solo())
        return menu

    def _menu_del_posto(self, t: float, fermo: int | None) -> QMenu:
        montaggio = self.montaggio
        indice = montaggio.pezzo_con(t) if fermo is None else fermo
        self.scegli(indice, dall_utente=True)
        menu = QMenu(self)

        def titolo(testo: str) -> None:
            menu.addAction(testo).setEnabled(False)
            menu.addSeparator()

        if indice is None:
            tratto = self.tratto_tolto(t)
            if tratto is None:
                titolo("Qui non c'è video")
                return menu
            titolo(f"Tratto tolto · da {tratto[0]:z.2f} a {tratto[1]:.2f} s")
            menu.addAction("Rimetti", lambda: self.rimetti(t))
            return menu
        pezzo = montaggio.pezzi[indice]
        if pezzo.fermo:
            titolo(f"Fermo immagine · {pezzo.fermo_s:g} s")
            menu.addAction("Togli il fermo immagine\tCanc", self.togli_scelto)
            return menu
        titolo(f"Pezzo {indice + 1} · da {pezzo.inizio_s:z.2f} a {pezzo.fine_s:.2f} s")
        video = sum(not p.fermo for p in montaggio.pezzi)
        menu.addAction("Togli\tCanc", self.togli_scelto).setEnabled(video > 1)
        menu.addAction("Tieni solo questo", self.tieni_solo).setEnabled(len(montaggio.pezzi) > 1)
        menu.addSeparator()
        # Taglio e fermo immagine si fanno alla testina, che si mette sul fotogramma giusto: qui
        # valgono se la testina è dentro questo pezzo.
        testina = self.analisi.secondi_adesso()
        dentro = pezzo.inizio_s + PEZZO_MINIMO_S <= testina <= pezzo.fine_s - PEZZO_MINIMO_S
        menu.addAction("Taglia alla testina\tX", self.taglia_alla_testina).setEnabled(dentro)
        menu.addAction("Fermo immagine alla testina\tK", self.fermo_alla_testina).setEnabled(
            pezzo.inizio_s <= testina <= pezzo.fine_s
        )
        menu.addSeparator()
        velocita = menu.addMenu("Velocità")
        gruppo = QActionGroup(velocita)
        altra = [] if any(math.isclose(pezzo.velocita, v) for v in VELOCITA) else [pezzo.velocita]
        for valore in (*VELOCITA, *altra):  # quella scritta a mano, se c'è, in fondo
            voce = velocita.addAction(scritta(valore), lambda v=valore: self._cambia_scelto(velocita=v))
            voce.setCheckable(True)
            voce.setChecked(math.isclose(pezzo.velocita, valore))
            gruppo.addAction(voce)
        viste = menu.addMenu("Vista")
        gruppo = QActionGroup(viste)
        for testo, vista in self._viste():
            voce = viste.addAction(testo, lambda v=vista: self._cambia_scelto(vista=v))
            voce.setCheckable(True)
            voce.setChecked(vista == pezzo.vista)
            gruppo.addAction(voce)
        return menu

    def cambia(self, montaggio: Montaggio, scelto: int | None = None) -> None:
        self.traccia.mostra_in_corso(None)
        if scelto is not None:
            self.scelto = scelto
        if self.al_cambia is not None:
            self.al_cambia(montaggio)
        self.aggiorna()

    def vai(self, t: float, camera: str | None = None) -> None:
        if self.al_vai is not None:
            self.al_vai(t, camera)

    def _cambia_scelto(self, **modifiche) -> None:
        if self.scelto is not None:
            self.cambia(self.montaggio.cambia(self.scelto, **modifiche))

    def _mostra_la_durata(self, velocita: float) -> None:
        """Quanto dura nel video il pezzo scelto a una velocità, e fra quali durate si può scegliere."""
        pezzo = self.montaggio.pezzi[self.scelto]
        lungo = pezzo.fine_s - pezzo.inizio_s
        campo = self.durata_pezzo
        minima, massima = (max(round(lungo / v, 2), 0.01) for v in (MASSIMA, MINIMA))
        with QSignalBlocker(campo):
            if (campo.minimum(), campo.maximum()) != (minima, massima):
                campo.setRange(minima, massima)
            campo.mostra(lungo / velocita)

    def _velocita_in_corso(self, velocita: float) -> None:
        """Mentre il cursore si muove: la durata, e la corsia «nel video». Il montaggio cambia al rilascio."""
        if self.scelto is not None:
            self._mostra_la_durata(velocita)
            self.traccia.mostra_in_corso(self.montaggio.cambia(self.scelto, velocita=velocita))

    def _durata_pezzo_cambiata(self, secondi: float) -> None:
        if self.scelto is not None and not self.montaggio.pezzi[self.scelto].fermo:
            pezzo = self.montaggio.pezzi[self.scelto]
            # Il campo è al centesimo di secondo: in fondo e in cima sono le velocità giuste, non quasi.
            if secondi <= self.durata_pezzo.minimum():
                velocita = MASSIMA
            elif secondi >= self.durata_pezzo.maximum():
                velocita = MINIMA
            else:
                velocita = round((pezzo.fine_s - pezzo.inizio_s) / secondi, 6)
            self._cambia_scelto(velocita=nei_limiti(velocita))

    def velocita_a_tutti(self) -> None:
        """La velocità del pezzo scelto a tutti i pezzi; i fermi restano com'erano."""
        self.conferma()
        if self.scelto is not None and not self.montaggio.pezzi[self.scelto].fermo:
            self.cambia(self.montaggio.tutti_a(self.montaggio.pezzi[self.scelto].velocita))

    def _durata_fermo_cambiata(self, secondi: float) -> None:
        if self.scelto is not None and self.montaggio.pezzi[self.scelto].fermo:
            self._cambia_scelto(fermo_s=float(secondi))

    def _vista_scelta(self, indice: int) -> None:
        self._cambia_scelto(vista=self.vista.itemData(indice))

    def taglia_alla_testina(self) -> bool:
        t = self.analisi.secondi_adesso()
        indice = self.montaggio.pezzo_con(t)
        if indice is None:
            return False
        nuovo = self.montaggio.taglia(indice, t)
        if nuovo == self.montaggio:
            return False
        self.cambia(nuovo, indice + 1)
        return True

    def fermo_alla_testina(self) -> bool:
        t = self.analisi.secondi_adesso()
        indice = self.montaggio.pezzo_con(t)
        if indice is None:
            return False
        nuovo = self.montaggio.fermo(indice, t, float(self.durata_fermo.value()))
        if nuovo == self.montaggio:
            return False
        dove = next(i for i, p in enumerate(nuovo.pezzi) if p.fermo and math.isclose(p.inizio_s, t))
        self.cambia(nuovo, dove)
        return True

    def togli_scelto(self) -> bool:
        if self.scelto is None:
            return False
        nuovo = self.montaggio.togli(self.scelto)
        if nuovo == self.montaggio:
            return False
        self.scelto, self.scelto_ora = None, False
        self.cambia(nuovo)
        return True
