"""La scena vista dall'alto sullo schermo: il disegno della pianta in scala, la pianta grande al posto del
video e la scheda «Dall'alto» del passo Scena, con la pista, l'elenco delle cose e i segni del coach
(decisione del 28/11/2026, `tekna-lab-tipi-di-analisi.md` §4.8). I dati della pianta sono in
`tva_app.pianta`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from html import escape

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from tva_app.come_farla import (
    che_cosa_cambia,
    controlli,
    copia,
    copia_scritta,
    ottica_della_prova,
    pianta_da_fare,
    scrivi_copia,
)
from tva_app.controllo import Analisi
from tva_app.lingua_qt import proposto, scritto
from tva_app.pianta import (
    PASSO_DEL_TRASCINARE_M,
    SCHERMO,
    VERDE,
    X_DEL_SEGNO_M,
    Z_DEL_SEGNO_M,
    Z_DELLA_CAMERA_M,
    CameraNellaPianta,
    Colori,
    CosaNellaPianta,
    Pianta,
    _metri,
    da_dove,
    pianta,
    pista,
    scrivi_pista,
    scrivi_segni,
    segni,
)
from tva_app.tema import ARANCIONE, TESTO_TENUE
from tva_core import LINEA
from tva_core.come_farla import GIRATA_MASSIMA_GRADI, Ottica
from tva_core.pianta import (
    LARGHEZZA_DEL_CAMPO_M,
    LINEA_DELLE_CORSIE_M,
    NOMI_DELLE_FORME,
    FormaPista,
    Pista,
    Segno,
)

# --------------------------------------------------------------------------- il disegno


class DisegnoDellaPianta(QWidget):
    """La pianta in scala: le corsie, l'asse di corsa, gli oggetti, la camera e quello che vede."""

    MARGINI = (26.0, 14.0, 34.0, 14.0)
    """A sinistra (i numeri delle corsie), a destra, sopra (il righello) e sotto, in pixel."""

    def __init__(self) -> None:
        super().__init__()
        self.pianta: Pianta | None = None
        self.scelta: str | None = None
        """La chiave della cosa scelta nell'elenco: si accende."""
        self.al_sposta: Callable[[str, tuple[float, float] | None], None] | None = None
        """Un segno toccato o trascinato: la chiave e dove è stato lasciato (x, z in metri), cioè dove lo si
        vedeva; None se è stato solo toccato: diventa il segno scelto."""
        self._misure: tuple[float, float, float, float, float] | None = None
        """(sinistra, da, scala, z_0, z_min) dell'ultimo disegno: per tornare dai pixel ai metri."""
        self._dentro: tuple[float, float, float, float] | None = None
        """(da, a, z_min, z_max) in metri: quello che l'ultimo disegno mostra, dove si lascia un segno."""
        self._presa: str | None = None
        self._dove: tuple[float, float] | None = None
        self._preso_da: tuple[float, float] | None = None
        """Dove stava il segno preso, in metri."""
        self._premuto: QPointF | None = None
        """Dove si è premuto, in pixel: il segno si sposta di quanto si sposta il mouse, nella scala di adesso
        (la pianta può rifarsi mentre si trascina)."""
        self._trascinando = False
        self._preso: tuple[str, float, float] | None = None
        """Nome e metri del segno preso, per riconoscerlo se la pianta si rifà mentre lo si tiene."""
        self._ferma: tuple[float, float, float, float, float] | None = None
        """(da, a, scala, z_0, z_min) dell'ultimo disegno: resta questa finché si tiene preso un segno."""
        self.trascinabili: frozenset[str] = frozenset({"contrassegno"})
        """Che cosa si prende con il mouse: i segni sempre; in «Come farla» anche le paline e la camera."""
        self.nome_di_prima = "com'è stata"
        """Come si chiama la camera tratteggiata: in «Prepara la ripresa» è quella della scena di partenza."""
        self.tratto_per: Callable[[float, float], tuple[float, float] | None] | None = None
        """Mentre si trascina la camera: che cosa vedrebbe da lì (x, z), per ridisegnare il cono."""
        self.colori: Colori = SCHERMO
        self.lettere = False
        """Sul foglio per il campo: accanto a ogni palina il suo nome (A, B…), come nella tabella."""
        self.setMinimumHeight(240)

    def sizeHint(self) -> QSize:
        return QSize(468, 300)

    def mostra(self, nuova: Pianta | None, scelta: str | None = None) -> None:
        if self._presa is not None and not self._ancora_lui(nuova):
            # un Ctrl+Z mentre si tiene un segno: la chiave ora può essere di un altro, la presa si lascia
            self._presa = self._dove = self._preso_da = self._premuto = self._preso = None
            self._trascinando = False
            self.unsetCursor()
        self.pianta, self.scelta = nuova, scelta
        self.update()

    def _ancora_lui(self, nuova: Pianta | None) -> bool:
        """Nella pianta nuova la chiave di quello che si tiene è ancora la stessa cosa, dove stava."""
        if nuova is None:
            return False
        if self._presa == "camera":
            return nuova.camera is not None and ("camera", nuova.camera.x, nuova.camera.z) == self._preso
        cosa = next((c for c in nuova.cose if c.chiave == self._presa), None)
        return cosa is not None and (cosa.nome, cosa.x, cosa.z) == self._preso

    # ---- da metri a pixel

    def _estremi_z(self, p: Pianta) -> tuple[float, float]:
        bordi = p.pista.bordi()
        zeta = [float(bordi.min()), float(bordi.max())]
        zeta += [c.z for c in (p.camera, p.camera_prima) if c is not None]
        zeta += [c.z for c in p.cose if c.tipo == "contrassegno" and c.sulla_pianta]  # anche fuori pista
        return min(zeta) - 0.6, max(zeta) + 0.6

    def altezza_per(self, p: Pianta, larghezza: int, minima: int, massima: int) -> int:
        """L'altezza, in pixel, che a quella larghezza mostra tutta la pianta senza spazio vuoto sopra e
        sotto: fra `minima` e `massima`. Per il foglio per il campo, che non ha un riquadro già fatto."""
        sinistra, destra, sopra, sotto = self.MARGINI
        z_min, z_max = self._estremi_z(p)
        scala = (larghezza - sinistra - destra) / max(p.a_m - p.da_m, 1e-6)
        return int(min(max(round(scala * (z_max - z_min) + sopra + sotto), minima), massima))

    def _trasforma(self, p: Pianta):
        """Da metri a pixel, con la stessa scala nei due versi. Se l'altezza basta per meno campo di quanto
        il riquadro è largo, si mostra più pista avanti e indietro: il campo resta segnato sul righello.
        Mentre si trascina un segno la scala resta quella di quando lo si è preso: la pianta che si rifà
        (un numero scritto per un altro segno) non lo sposta da sotto il mouse."""
        sinistra, destra, sopra, sotto = self.MARGINI
        if self._presa is not None and self._ferma is not None:
            da, a, scala, z_0, z_min = self._ferma
        else:
            z_min, z_max = self._estremi_z(p)
            larga = max(self.width() - sinistra - destra, 10.0)
            alta = max(self.height() - sopra - sotto, 10.0)
            scala = min(larga / (p.a_m - p.da_m), alta / (z_max - z_min))
            in_piu = (larga / scala - (p.a_m - p.da_m)) / 2
            da, a = p.da_m - in_piu, p.a_m + in_piu
            z_0 = sopra + (alta - scala * (z_max - z_min)) / 2
            self._ferma = (da, a, scala, z_0, z_min)

        def punto(x: float, z: float) -> QPointF:
            return QPointF(sinistra + (x - da) * scala, z_0 + (z - z_min) * scala)

        self._misure = (sinistra, da, scala, z_0, z_min)
        alto_z = z_min + (self.height() - sotto - z_0) / scala
        self._dentro = (da, a, z_min - (z_0 - sopra) / scala, alto_z)
        return punto, scala, replace(p, da_m=da, a_m=a)

    def _in_metri(self, posto: QPointF) -> tuple[float, float] | None:
        if self._misure is None:
            return None
        sinistra, da, scala, z_0, z_min = self._misure
        return da + (posto.x() - sinistra) / scala, z_min + (posto.y() - z_0) / scala

    # ---- trascinare un segno

    def mousePressEvent(self, evento) -> None:
        dove = self._in_metri(evento.position())
        if (
            self.pianta is None or dove is None or self.al_sposta is None  # l'anteprima della libreria
            or evento.button() != Qt.MouseButton.LeftButton
        ):  # fmt: skip
            return super().mousePressEvent(evento)
        scala = self._misure[2]
        vicini = [
            (abs(c.x - dove[0]) + abs(c.z - dove[1]), c.chiave, c.nome, c.x, c.z) for c in self.pianta.cose
            if c.tipo in self.trascinabili and c.sulla_pianta
            and abs(c.x - dove[0]) * scala < 10 and abs(c.z - dove[1]) * scala < 10
        ]  # fmt: skip
        cam = self.pianta.camera
        if (
            "camera" in self.trascinabili and cam is not None
            and abs(cam.x - dove[0]) * scala < 16 and abs(cam.z - dove[1]) * scala < 16
        ):  # fmt: skip
            vicini.append((abs(cam.x - dove[0]) + abs(cam.z - dove[1]), "camera", "camera", cam.x, cam.z))
        if not vicini:
            return super().mousePressEvent(evento)
        _vicino, chiave, nome, x, z = min(vicini, key=lambda v: v[0])
        self._presa, self._dove, self.scelta = chiave, (x, z), chiave
        self._preso_da, self._premuto, self._trascinando = (x, z), evento.position(), False
        self._preso = (nome, x, z)
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self.update()

    def mouseMoveEvent(self, evento) -> None:
        if self._presa is None:
            return super().mouseMoveEvent(evento)
        posto = evento.position()
        if not self._trascinando:  # un tocco che trema non sposta il segno
            if (posto - self._premuto).manhattanLength() < QApplication.startDragDistance():
                return
            self._trascinando = True
        if self._misure is not None and self._dentro is not None:
            scala = self._misure[2]
            x = self._preso_da[0] + (posto.x() - self._premuto.x()) / scala
            z = self._preso_da[1] + (posto.y() - self._premuto.y()) / scala
            da, a, z_min, z_max = self._dentro  # si lascia dove si vede, e nei limiti dei numeri della riga
            limite = Z_DELLA_CAMERA_M if self._presa == "camera" else Z_DEL_SEGNO_M
            x = min(max(x, da, X_DEL_SEGNO_M[0]), a, X_DEL_SEGNO_M[1])
            z = min(max(z, z_min, -limite), z_max, limite)
            if self._presa.startswith("palina"):
                z = 0.0  # una palina sta sull'asse di corsa: si sposta solo in avanti
            passo = PASSO_DEL_TRASCINARE_M
            self._dove = (round(x / passo) * passo, round(z / passo) * passo)
            self.update()

    def mouseReleaseEvent(self, evento) -> None:
        if self._presa is None or evento.button() != Qt.MouseButton.LeftButton:
            return super().mouseReleaseEvent(evento)
        presa, dove, da, trascinato = self._presa, self._dove, self._preso_da, self._trascinando
        self._presa = self._dove = self._preso_da = self._premuto = self._preso = None
        self._trascinando = False
        self.unsetCursor()
        if self.al_sposta is not None:
            if not trascinato or dove is None:
                self.al_sposta(presa, None)  # solo toccato: diventa il segno scelto
                return self.update()
            passo = PASSO_DEL_TRASCINARE_M
            if all(abs(d - round(p / passo) * passo) < 1e-6 for d, p in zip(dove, da, strict=True)):
                dove = da  # riportato dov'era: resta com'era, anche fuori dal passo di 5 cm
            self.al_sposta(presa, dove)
        self.update()

    # ---- il disegno

    def paintEvent(self, _evento) -> None:
        pittore = QPainter(self)
        pittore.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self.colori
        pittore.fillRect(self.rect(), c.fondo)
        font = QFont(self.font())
        font.setPixelSize(11)
        pittore.setFont(font)
        p = self.pianta
        if p is None:
            pittore.end()
            return
        punto, scala, mostrata = self._trasforma(p)
        self._disegna_pista(pittore, mostrata, punto, scala)
        self._disegna_righello(pittore, mostrata, punto, scala)
        if p.pista.campo_da_m is not None or p.pista.campo_a_m is not None:
            self._disegna_campo(pittore, p, punto)
        if p.camera_prima is not None:
            self._disegna_camera(pittore, p, p.camera_prima, punto, fantasma=True)
        if p.camera is not None:
            cam = p.camera
            if self._presa == "camera" and self._dove is not None:  # mentre la si trascina
                visto = self.tratto_per(*self._dove) if self.tratto_per is not None else None
                cam = replace(cam, x=self._dove[0], z=self._dove[1], visto=visto)
            self._disegna_camera(pittore, p, cam, punto)
        for cosa in p.cose:
            if cosa.sulla_pianta:
                self._disegna_cosa(pittore, p, cosa, punto, scala)
        pittore.end()

    def _disegna_pista(self, pittore: QPainter, p: Pianta, punto, scala: float) -> None:
        c = self.colori
        bordi = p.pista.bordi()
        sinistra, destra = punto(p.da_m, 0).x(), punto(p.a_m, 0).x()
        alto, basso = punto(0, float(bordi[0])).y(), punto(0, float(bordi[-1])).y()
        pittore.fillRect(QRectF(sinistra, alto, destra - sinistra, basso - alto),
                         c.campo if p.pista.senza_corsie else c.pista)  # fmt: skip
        penna = QPen(c.linee, max(1.0, LINEA_DELLE_CORSIE_M * scala))
        if p.pista.senza_corsie:
            penna.setStyle(Qt.PenStyle.DashLine)
        pittore.setPen(penna)
        for z in bordi:
            y = punto(0, float(z)).y()
            pittore.drawLine(QPointF(sinistra, y), QPointF(destra, y))
        if not p.pista.senza_corsie:  # i numeri delle corsie, a sinistra: quella dell'atleta in arancione
            for indice in range(len(bordi) - 1):
                numero = indice + 1
                y = (punto(0, float(bordi[indice])).y() + punto(0, float(bordi[indice + 1])).y()) / 2
                atleta = numero == min(p.pista.corsia_atleta, len(bordi) - 1)
                pittore.setPen(QColor(c.arancione if atleta else c.tenue))
                scatola = QRectF(0, y - 8, sinistra - 6, 16)
                allineata = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                pittore.drawText(scatola, allineata, str(numero))
        # L'asse di corsa, con la punta nel verso di corsa.
        asse = QPen(QColor(c.arancione), 2)
        pittore.setPen(asse)
        y = punto(0, 0).y()
        pittore.drawLine(QPointF(sinistra, y), QPointF(destra - 2, y))
        punta = QPolygonF([QPointF(destra - 10, y - 5), QPointF(destra, y), QPointF(destra - 10, y + 5)])
        pittore.setBrush(QColor(c.arancione))
        pittore.drawPolygon(punta)
        pittore.setBrush(Qt.BrushStyle.NoBrush)

    def _disegna_righello(self, pittore: QPainter, p: Pianta, punto, scala: float) -> None:
        passo = next(s for s in (1, 2, 5, 10, 20, 50) if s * scala >= 24)
        pittore.setPen(QColor(self.colori.tenue))
        y = 22.0
        inizio = int(np.ceil(p.da_m / passo)) * passo
        for x in np.arange(inizio, p.a_m + 1e-9, passo):
            px = punto(float(x), 0).x()
            lungo = abs(x / (2 * passo) - round(x / (2 * passo))) < 1e-9
            pittore.drawLine(QPointF(px, y), QPointF(px, y + (6 if lungo else 3)))
            if lungo:
                scatola = QRectF(px - 20, 4, 40, 14)
                pittore.drawText(scatola, Qt.AlignmentFlag.AlignCenter, _metri(float(x), 0))
        pittore.drawText(QRectF(punto(p.a_m, 0).x() - 160, 4, 160, 14), Qt.AlignmentFlag.AlignRight, "m")

    def _disegna_campo(self, pittore: QPainter, p: Pianta, punto) -> None:
        """Il campo di analisi detto dal coach: una parentesi arancione sotto il righello."""
        pittore.setPen(QPen(QColor(self.colori.arancione), 2))
        da, a = punto(p.da_m, 0).x(), punto(p.a_m, 0).x()
        pittore.drawLine(QPointF(da, 30), QPointF(a, 30))
        for x in (da, a):
            pittore.drawLine(QPointF(x, 26), QPointF(x, 32))

    def _disegna_camera(
        self, pittore: QPainter, p: Pianta, cam: CameraNellaPianta, punto, fantasma: bool = False
    ) -> None:
        """La camera, il cono di quello che vede fino al bordo lontano della pista e le tacche sull'asse;
        `fantasma` è la camera di com'è stata in «Come farla»: tratteggiata, con i soli bordi del cono."""
        c = self.colori
        lato = 1.0 if cam.z >= 0 else -1.0
        bordi = p.pista.bordi()
        lontano = float(bordi[0] if lato > 0 else bordi[-1])  # il bordo della pista dalla parte opposta
        if fantasma:
            pittore.setPen(QPen(QColor(c.tenue), 1, Qt.PenStyle.DashLine))
            if cam.visto is not None and abs(cam.z) > 1e-6:
                for x_asse in cam.visto:
                    x_bordo = cam.x + (x_asse - cam.x) * (lontano - cam.z) / (0.0 - cam.z)
                    pittore.drawLine(punto(cam.x, cam.z), punto(x_bordo, lontano))
            centro = punto(cam.x, cam.z)
            pittore.drawRoundedRect(QRectF(centro.x() - 12, centro.y() - 7 + lato * 7, 24, 14), 3, 3)
            pittore.drawText(QPointF(centro.x() - 16 - 150, centro.y() + lato * 12),
                             f"{self.nome_di_prima}: a {_metri(abs(cam.z), 1)} m")  # fmt: skip
            return
        if cam.visto is not None and abs(cam.z) > 1e-6:

            def sul_bordo(x_asse: float) -> float:
                return cam.x + (x_asse - cam.x) * (lontano - cam.z) / (0.0 - cam.z)

            cono = QPolygonF([
                punto(cam.x, cam.z),
                punto(sul_bordo(cam.visto[0]), lontano),
                punto(sul_bordo(cam.visto[1]), lontano),
            ])  # fmt: skip
            pittore.setPen(QPen(c.bordo_del_cono, 1))
            pittore.setBrush(c.cono)
            pittore.drawPolygon(cono)
            pittore.setBrush(Qt.BrushStyle.NoBrush)
            pittore.setPen(QPen(QColor(c.chiaro), 2))
            for x in cam.visto:
                tacca = punto(x, 0)
                pittore.drawLine(QPointF(tacca.x(), tacca.y() - 6), QPointF(tacca.x(), tacca.y() + 6))
            testo = f"vede {_metri(cam.visto[1] - cam.visto[0], 1)} m sull'asse"
            meta = punto((cam.visto[0] + cam.visto[1]) / 2, cam.z / 2)
            pittore.setPen(QColor(c.testo))
            pittore.drawText(QPointF(meta.x() + 8, meta.y()), testo)
        # La distanza, tratteggiata, e il simbolo della camera che guarda l'asse.
        pittore.setPen(QPen(QColor(c.tenue), 1, Qt.PenStyle.DashLine))
        pittore.drawLine(punto(cam.x, cam.z), punto(cam.x, 0))
        centro = punto(cam.x, cam.z)
        corpo = QRectF(centro.x() - 12, centro.y() - 7 + lato * 7, 24, 14)
        lente = QPolygonF([
            QPointF(centro.x(), centro.y() - lato * 1), QPointF(centro.x() - 6, centro.y() + lato * 7),
            QPointF(centro.x() + 6, centro.y() + lato * 7),
        ])  # fmt: skip
        scelta = self.scelta == "camera"
        pittore.setPen(QPen(QColor(c.arancione if scelta else c.testo), 2 if scelta else 1))
        pittore.setBrush(QColor(c.testo))
        pittore.drawRoundedRect(corpo, 3, 3)
        pittore.drawPolygon(lente)
        pittore.setBrush(Qt.BrushStyle.NoBrush)
        pittore.setPen(QColor(c.testo))
        y_testo = centro.y() + (24 if lato > 0 else -18)
        # accanto alla camera, dentro il disegno: in alto sotto il righello, in basso sopra il bordo
        y_testo = min(max(y_testo, self.MARGINI[2] + 10), self.height() - 4)
        pittore.drawText(QPointF(centro.x() + 16, y_testo),
                         f"camera · a {_metri(abs(cam.z), 1)} m · alta {_metri(cam.alta_m)} m")  # fmt: skip

    def _disegna_cosa(self, pittore: QPainter, p: Pianta, cosa: CosaNellaPianta, punto, scala: float) -> None:
        mezza = p.pista.larghezza_della_corsia_m / 2 if not p.pista.senza_corsie else 0.61
        scelta = self.scelta == cosa.chiave
        c = self.colori
        penna = QPen(QColor(c.chiaro if scelta else c.testo), 2 if scelta else 1)
        if not cosa.sul_video:
            penna.setStyle(Qt.PenStyle.DashLine)
        pittore.setPen(penna)
        if cosa.tipo == LINEA:
            alto, basso = punto(cosa.x, -mezza), punto(cosa.x + 0.05, mezza)
            larga = max(basso.x() - alto.x(), 2.0)
            pittore.fillRect(QRectF(alto.x(), alto.y(), larga, basso.y() - alto.y()), c.linea_di_partenza)
            if scelta:
                pittore.drawRect(QRectF(alto.x() - 2, alto.y() - 2, larga + 4, basso.y() - alto.y() + 4))
        elif cosa.tipo == "blocco":
            alto, basso = punto(cosa.x - 0.10, -0.06), punto(cosa.x + 0.10, 0.06)
            rettangolo = QRectF(alto, basso).normalized()
            pittore.fillRect(rettangolo, c.pedane if cosa.sul_video else Qt.GlobalColor.transparent)
            pittore.drawRect(rettangolo)
        elif cosa.tipo == "ostacolo":
            sbarra = min(1.20, 2 * mezza) / 2
            pittore.drawLine(punto(cosa.x, -sbarra), punto(cosa.x, sbarra))
            for z in (-sbarra, sbarra):
                pittore.drawLine(punto(cosa.x, z), punto(cosa.x - 0.70, z))
        elif cosa.tipo == "asse":
            rettangolo = QRectF(punto(cosa.x - 0.20, -mezza), punto(cosa.x, mezza)).normalized()
            pittore.fillRect(rettangolo, c.asse_di_battuta)
            pittore.drawRect(rettangolo)
        elif cosa.tipo == "fotocellula":  # i due pali ai lati della corsia e il raggio, tratteggiato
            fuori = mezza + 0.35
            pittore.setPen(QPen(QColor(c.chiaro), 2 if scelta else 1, Qt.PenStyle.DashLine))
            pittore.drawLine(punto(cosa.x, -fuori), punto(cosa.x, fuori))
            pittore.setPen(penna)
            for z in (-fuori, fuori):
                centro = punto(cosa.x, z)
                pittore.drawRoundedRect(QRectF(centro.x() - 5, centro.y() - 4, 10, 8), 2, 2)
        elif cosa.tipo == "contrassegno":  # un nastro a terra: una crocetta con il suo nome
            x, z = self._dove if self._presa == cosa.chiave and self._dove else (cosa.x, cosa.z)
            centro = punto(x, z)
            pittore.setPen(QPen(QColor(c.chiaro), 3 if scelta else 2))
            pittore.drawLine(QPointF(centro.x() - 5, centro.y() - 5), QPointF(centro.x() + 5, centro.y() + 5))
            pittore.drawLine(QPointF(centro.x() - 5, centro.y() + 5), QPointF(centro.x() + 5, centro.y() - 5))
            pittore.setPen(QColor(c.chiaro))
            pittore.drawText(QPointF(centro.x() + 7, centro.y() - 6), cosa.nome)
        else:  # palina e segno del terreno: un quadratino
            preso = self._presa == cosa.chiave and self._dove is not None
            centro = punto(*(self._dove if preso else (cosa.x, cosa.z)))
            colore = QColor(c.arancione) if cosa.tipo == "palina" else QColor(c.chiaro)
            quadro = QRectF(centro.x() - 4, centro.y() - 4, 8, 8)
            pittore.setBrush(QBrush(colore) if cosa.sul_video else Qt.BrushStyle.NoBrush)
            pittore.setPen(QPen(QColor(c.chiaro), 2) if scelta else penna if not cosa.sul_video
                           else QPen(c.contorno, 1))  # fmt: skip
            pittore.drawRect(quadro)
            pittore.setBrush(Qt.BrushStyle.NoBrush)
            if self.lettere and cosa.tipo == "palina":
                pittore.setPen(QColor(c.testo))
                pittore.drawText(QPointF(centro.x() + 6, centro.y() - 6), cosa.nome)


class InterruttoreComeFarla(QWidget):
    """«Com'è stata · Come farla»: la ripresa fatta, o la copia su cui si prepara la prossima."""

    def __init__(self) -> None:
        super().__init__()
        riga = QHBoxLayout(self)
        riga.setContentsMargins(0, 0, 0, 0)
        riga.setSpacing(0)
        self.al_modo: Callable[[bool], None] | None = None
        self.stata, self.farla = QPushButton("Com'è stata"), QPushButton("Come farla")
        self.stata.setToolTip("La ripresa fatta, com'è nella prova")
        self.farla.setToolTip("Prepara la prossima ripresa su una copia: la prova aperta non cambia")
        self._gruppo = QButtonGroup(self)
        for pulsante in (self.stata, self.farla):
            pulsante.setCheckable(True)
            self._gruppo.addButton(pulsante)
            riga.addWidget(pulsante)
        self.stata.setChecked(True)
        self.farla.toggled.connect(self._cambiato)

    def imposta(self, farla: bool) -> None:
        self.farla.blockSignals(True)
        (self.farla if farla else self.stata).setChecked(True)
        self.farla.blockSignals(False)

    def _cambiato(self, farla: bool) -> None:
        if self.al_modo is not None:
            self.al_modo(farla)


class PiantaGrande(QWidget):
    """La stessa pianta, grande, al posto del video: l'interruttore «Video · Dall'alto» del passo Scena."""

    def __init__(self) -> None:
        super().__init__()
        colonna = QVBoxLayout(self)
        colonna.setContentsMargins(10, 8, 10, 8)
        colonna.setSpacing(6)
        riga = QHBoxLayout()
        self.interruttore = InterruttoreComeFarla()
        riga.addWidget(self.interruttore, 0, Qt.AlignmentFlag.AlignTop)
        self.testo = QLabel()
        self.testo.setWordWrap(True)
        self.testo.setProperty("ruolo", "tenue")
        riga.addWidget(self.testo, 1)
        colonna.addLayout(riga)
        self.disegno = DisegnoDellaPianta()
        colonna.addWidget(self.disegno, 1)

    def mostra(self, fatta: Pianta, scelta: str | None = None, farla: bool = False) -> None:
        self.interruttore.imposta(farla)
        if farla:
            testo = (
                "Come farla: la prossima ripresa, su una copia della scena (la prova aperta non cambia). "
                f"Metri {fatta.origine}; si trascinano la camera, le paline e i segni; tratteggiata, la "
                "camera di com'è stata. I numeri sono nella scheda «Dall'alto»."
            )
        else:
            testo = (
                f"La scena vista dall'alto, in scala: metri {fatta.origine}, nel verso di corsa da sinistra "
                "a destra, la destra dell'atleta in basso. Le misure e la pista sono nella scheda "
                "«Dall'alto»; «Video» torna al video."
            )
        self.testo.setText(f"<small>{escape(testo)}</small>")
        self.disegno.mostra(fatta, scelta)


# --------------------------------------------------------------------------- la scheda


def stessa_ottica(una: Ottica, altra: Ottica) -> bool:
    """La stessa ottica: lo stesso dispositivo della libreria, o lo stesso nome e la stessa focale."""
    if una.id or altra.id:
        return una.id == altra.id
    return una.nome == altra.nome and abs(una.fx - altra.fx) < 1e-6


class SchedaDallAlto(QWidget):
    """Nel passo Scena, la terza scheda: la pista, la pianta, gli oggetti con le loro misure."""

    def __init__(self) -> None:
        super().__init__()
        self.analisi: Analisi | None = None
        self.al_cambio: Callable[[], None] | None = None
        self.al_scelta: Callable[[str | None], None] | None = None
        """Una riga scelta nell'elenco: la finestra la accende anche nella pianta grande."""
        self.la_prova: Callable[[], Analisi | None] | None = None
        """La prova aperta nella finestra: la scheda nuova, quando si vede la prima volta, la legge da qui."""
        self._scrivendo = False
        self._fatto_per: tuple | None = None
        self._riga_per: int | None = None
        """Il numero del segno per cui è stata riempita la riga del segno."""
        self._toccati: set[str] = set()
        """I campi della riga («nome», «x», «z») che il coach ha cambiato e non sono ancora nel segno: solo
        questi si scrivono, gli altri seguono la sessione (un trascinamento, Ctrl+Z dalla barra)."""
        self.farla = False
        """«Come farla»: si lavora sulla copia della scena (`tva_app.come_farla`), non su com'è stata."""
        self.al_salva_da_fare: Callable[[], None] | None = None
        """«Salva nella libreria come scena da fare…»: la finestra chiede il nome e la salva."""
        self.ottiche: Callable[[], list[Ottica]] | None = None
        """Le ottiche dei dispositivi della libreria, fra cui scegliere quella della camera da piazzare."""
        self._della_libreria: list[Ottica] = []
        self._ottiche_offerte: list[Ottica | None] = []

        colonna = QVBoxLayout(self)
        colonna.setSpacing(8)
        self.interruttore = InterruttoreComeFarla()
        self.interruttore.al_modo = self.imposta_modo
        colonna.addWidget(self.interruttore, 0, Qt.AlignmentFlag.AlignLeft)
        self.testo = QLabel()
        self.testo.setWordWrap(True)
        self.testo.setProperty("ruolo", "tenue")
        colonna.addWidget(self.testo)

        griglia = QGridLayout()
        griglia.setHorizontalSpacing(8)
        griglia.setVerticalSpacing(6)
        titolo = QLabel("<b>Pista</b>")
        griglia.addWidget(titolo, 0, 0)
        self.forma = QComboBox()
        for forma, nome in NOMI_DELLE_FORME.items():
            self.forma.addItem(nome, forma.value)
        self.forma.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.forma.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.forma.setMinimumContentsLength(12)  # nel pannello stretto il nome si accorcia
        griglia.addWidget(self.forma, 0, 1, 1, 3)
        self.corsie = QSpinBox()
        self.corsie.setRange(1, 12)
        self.larga = QDoubleSpinBox()
        self.larga.setRange(0.50, 2.00)
        self.larga.setDecimals(2)
        self.larga.setSingleStep(0.01)
        self.larga.setSuffix(" m")
        self.corsia = QSpinBox()
        self.corsia.setRange(1, 12)
        for riga, (testo, campo) in enumerate(
            (("Corsie", self.corsie), ("Larga", self.larga), ("Corsia dell'atleta", self.corsia)), start=1
        ):
            etichetta = QLabel(testo)
            etichetta.setBuddy(campo)
            griglia.addWidget(etichetta, riga, 0)
            griglia.addWidget(campo, riga, 1)
        campo_di_analisi = QHBoxLayout()
        self.campo_da, self.campo_a = QLineEdit(), QLineEdit()
        for campo in (self.campo_da, self.campo_a):
            campo.setPlaceholderText("da sé")
            campo.setFixedWidth(64)
            campo.setAlignment(Qt.AlignmentFlag.AlignRight)
            campo.editingFinished.connect(self._scritto)
        etichetta = QLabel("Campo da")
        etichetta.setBuddy(self.campo_da)
        campo_di_analisi.addWidget(etichetta)
        campo_di_analisi.addWidget(self.campo_da)
        etichetta = QLabel("a")
        etichetta.setBuddy(self.campo_a)
        campo_di_analisi.addWidget(etichetta)
        campo_di_analisi.addWidget(self.campo_a)
        campo_di_analisi.addWidget(QLabel("m"))
        campo_di_analisi.addStretch(1)
        griglia.addLayout(campo_di_analisi, 4, 0, 1, 4)
        self.senza = QCheckBox("senza corsie")
        griglia.addWidget(self.senza, 5, 0)
        self.larghezza_campo = QDoubleSpinBox()
        self.larghezza_campo.setRange(0.5, 50.0)
        self.larghezza_campo.setDecimals(1)
        self.larghezza_campo.setSingleStep(0.5)
        self.larghezza_campo.setSuffix(" m")
        etichetta = QLabel("Larghezza del campo")
        etichetta.setBuddy(self.larghezza_campo)
        griglia.addWidget(etichetta, 5, 1, alignment=Qt.AlignmentFlag.AlignRight)
        griglia.addWidget(self.larghezza_campo, 5, 2)
        griglia.setColumnStretch(3, 1)
        colonna.addLayout(griglia)
        aiuto = QLabel(
            "<small>Su una pista non standard la larghezza delle corsie si misura con il metro e si scrive "
            "qui. Senza corsie (un corridoio, un prato, una palestra) restano l'asse e la larghezza del "
            "campo.</small>"
        )
        aiuto.setWordWrap(True)
        aiuto.setProperty("ruolo", "tenue")
        colonna.addWidget(aiuto)
        self.avvisi = QLabel()
        self.avvisi.setWordWrap(True)
        colonna.addWidget(self.avvisi)

        self.disegno = DisegnoDellaPianta()
        colonna.addWidget(self.disegno)
        self.elenco = QTreeWidget()
        self.elenco.setColumnCount(3)
        self.elenco.setHeaderHidden(True)
        self.elenco.setRootIsDecorated(False)
        self.elenco.setUniformRowHeights(True)
        self.elenco.setMinimumHeight(150)
        self.elenco.currentItemChanged.connect(self._scelta_cambiata)
        colonna.addWidget(self.elenco)

        # I segni a terra del coach: si aggiungono qui, si correggono con i numeri o trascinandoli sulla
        # pianta.
        self.riga_segno = QWidget()
        riga = QGridLayout(self.riga_segno)
        riga.setContentsMargins(0, 0, 0, 0)
        riga.setHorizontalSpacing(6)
        self.nome_segno = QLineEdit()
        self.nome_segno.setPlaceholderText("nome")
        self.nome_segno.textEdited.connect(lambda _testo: self._toccato("nome"))
        self.nome_segno.editingFinished.connect(self._segno_scritto)
        self.x_segno, self.z_segno = QDoubleSpinBox(), QDoubleSpinBox()
        for chiave, campo, (da, a), aiuto in (
            ("x", self.x_segno, X_DEL_SEGNO_M, "In avanti: metri da dove li conta la pianta"),
            (
                "z",
                self.z_segno,
                (-Z_DEL_SEGNO_M, Z_DEL_SEGNO_M),
                "Di traverso dall'asse: in più a destra dell'atleta",
            ),
        ):
            campo.setRange(da, a)
            campo.setDecimals(2)
            campo.setSingleStep(0.05)
            campo.setSuffix(" m")
            campo.setToolTip(aiuto)
            campo.setKeyboardTracking(False)
            campo.lineEdit().textEdited.connect(lambda _testo, chiave=chiave: self._toccato(chiave))
            campo.valueChanged.connect(lambda _valore, chiave=chiave: self._numero_cambiato(chiave))
            campo.editingFinished.connect(self._segno_scritto)  # anche un numero riscritto uguale
        self.togli_segno = QPushButton("Togli")
        self.togli_segno.clicked.connect(self._togli_segno)
        for testo, campo, riga_, colonna_ in (
            ("Segno", self.nome_segno, 0, 0),
            ("avanti, x", self.x_segno, 1, 0),
            ("di traverso, z", self.z_segno, 1, 2),
        ):
            etichetta = QLabel(testo)
            etichetta.setBuddy(campo)
            riga.addWidget(etichetta, riga_, colonna_)
        riga.addWidget(self.nome_segno, 0, 1, 1, 3)
        riga.addWidget(self.togli_segno, 0, 4)
        riga.addWidget(self.x_segno, 1, 1)
        riga.addWidget(self.z_segno, 1, 3)
        riga.setColumnStretch(1, 1)
        riga.setColumnStretch(3, 1)
        self.riga_segno.hide()
        colonna.addWidget(self.riga_segno)
        self.aggiungi_segno = QPushButton("+ Aggiungi un segno")
        self.aggiungi_segno.setToolTip("Un nastro o un cono a terra: in metri, e si sposta sulla pianta")
        self.aggiungi_segno.clicked.connect(self._aggiungi_segno)
        colonna.addWidget(self.aggiungi_segno, 0, Qt.AlignmentFlag.AlignLeft)
        self.disegno.al_sposta = self.segno_spostato
        colonna.addWidget(self._riquadro_come_farla())
        colonna.addStretch(1)

        self.forma.currentIndexChanged.connect(self._scritto)
        self.senza.toggled.connect(self._scritto)
        self._numeri = (self.corsie, self.larga, self.corsia, self.larghezza_campo)
        for campo in self._numeri:
            campo.setKeyboardTracking(False)  # «1,05» vale quando è scritto tutto, non a «1,»
            campo.valueChanged.connect(self._scritto)

    def _riquadro_come_farla(self) -> QWidget:
        """In «Come farla»: la camera da piazzare, che cosa cambia da com'è stata, quello che vedrai e il
        salvataggio nella libreria."""
        self.riquadro_farla = QWidget()
        colonna = QVBoxLayout(self.riquadro_farla)
        colonna.setContentsMargins(0, 4, 0, 0)
        colonna.setSpacing(6)
        colonna.addWidget(QLabel("<b>Camera</b> <small>· si trascina anche sulla pianta</small>"))
        griglia = QGridLayout()
        griglia.setHorizontalSpacing(6)
        self.x_camera, self.z_camera = QDoubleSpinBox(), QDoubleSpinBox()
        self.alta_camera, self.girata_camera = QDoubleSpinBox(), QDoubleSpinBox()
        for chiave, campo, (da, a), decimali, passo, unita, aiuto in (
            ("x_m", self.x_camera, X_DEL_SEGNO_M, 2, 0.05, " m", "Avanti: dove sta lungo la corsa"),
            ("z_m", self.z_camera, (-Z_DELLA_CAMERA_M, Z_DELLA_CAMERA_M), 2, 0.05, " m",
             "Dall'asse di corsa: in più a destra dell'atleta, in meno a sinistra"),
            ("alta_m", self.alta_camera, (0.05, 30.0), 2, 0.05, " m", "Alta da terra"),
            ("girata_gradi", self.girata_camera, (-GIRATA_MASSIMA_GRADI, GIRATA_MASSIMA_GRADI), 1, 1.0, "°",
             "Girata in pianta: in più verso il verso di corsa, zero dritta verso l'asse"),
        ):  # fmt: skip
            campo.setRange(da, a)
            campo.setDecimals(decimali)
            campo.setSingleStep(passo)
            campo.setSuffix(unita)
            campo.setToolTip(aiuto)
            campo.setKeyboardTracking(False)
            # si scrive solo il numero cambiato: gli altri restano come sono nella copia
            campo.valueChanged.connect(
                lambda _valore, chiave=chiave, campo=campo: self._camera_scritta(chiave, campo)
            )
            campo.editingFinished.connect(lambda campo=campo: campo.lineEdit().setModified(False))
        for testo, campo, riga, col in (
            ("Avanti", self.x_camera, 0, 0), ("Dall'asse", self.z_camera, 0, 2),
            ("Alta", self.alta_camera, 1, 0), ("Girata", self.girata_camera, 1, 2),
        ):  # fmt: skip
            etichetta = QLabel(testo)
            etichetta.setBuddy(campo)
            griglia.addWidget(etichetta, riga, col)
            griglia.addWidget(campo, riga, col + 1)
        self.ottica_camera = QComboBox()
        self.ottica_camera.setToolTip(
            "Quanto vede la camera: il profilo ottico di un dispositivo della libreria, o quello della prova"
        )
        self.ottica_camera.currentIndexChanged.connect(self._ottica_scelta)
        etichetta = QLabel("Ottica")
        etichetta.setBuddy(self.ottica_camera)
        griglia.addWidget(etichetta, 2, 0)
        griglia.addWidget(self.ottica_camera, 2, 1, 1, 3)
        griglia.setColumnStretch(1, 1)
        griglia.setColumnStretch(3, 1)
        colonna.addLayout(griglia)
        riga_cambia = QHBoxLayout()
        self.cambia = QLabel()
        self.cambia.setWordWrap(True)
        riga_cambia.addWidget(self.cambia, 1)
        self.rimetti = QPushButton("Rimetti com'era")
        self.rimetti.setToolTip("La copia torna com'è stata la ripresa")
        self.rimetti.clicked.connect(self._rimetti)
        riga_cambia.addWidget(self.rimetti, 0, Qt.AlignmentFlag.AlignTop)
        colonna.addLayout(riga_cambia)
        self.vedrai = QLabel()
        self.vedrai.setWordWrap(True)
        colonna.addWidget(self.vedrai)
        pulsanti = QHBoxLayout()
        self.salva_da_fare = QPushButton("Salva nella libreria come scena da fare…")
        self.salva_da_fare.setProperty("ruolo", "primario")
        self.salva_da_fare.clicked.connect(self._salva_da_fare)
        pulsanti.addWidget(self.salva_da_fare, 1)
        self.foglio = QPushButton("Foglio per il campo…")
        self.foglio.setToolTip(
            "Un A4 con la pianta e le misure per mettere la scena in pista: si salva come PDF o si stampa"
        )
        pulsanti.addWidget(self.foglio)
        colonna.addLayout(pulsanti)
        self.riquadro_farla.hide()
        return self.riquadro_farla

    # ---- com'è stata o come farla

    def imposta_modo(self, farla: bool) -> None:
        """«Com'è stata» o «Come farla»: la scheda, la pianta piccola e quella grande mostrano l'una o
        l'altra."""
        if farla == self.farla:
            self.interruttore.imposta(farla)
            return
        self._metti_la_riga()  # il nome o i metri di un segno appena lasciati, prima che la riga cambi copia
        self.conferma()  # quello che si stava scrivendo vale, dove lo si scriveva
        self.farla = farla
        self.interruttore.imposta(farla)
        if farla and self.ottiche is not None:
            self._della_libreria = self.ottiche()
        self._riga_per, self._fatto_per = None, None
        self._toccati.clear()
        self.elenco.blockSignals(True)
        self.elenco.setCurrentItem(None)
        self.elenco.blockSignals(False)
        if self.analisi is not None:
            self.aggiorna(self.analisi)
        if self.al_scelta is not None:
            self.al_scelta(None)

    def pianta_mostrata(self, analisi: Analisi | None = None) -> Pianta:
        """La pianta che la scheda mostra: com'è stata, o quella della ripresa da fare."""
        analisi = analisi or self.analisi
        return pianta_da_fare(analisi) if self.farla else pianta(analisi)

    def configura(self, disegno: DisegnoDellaPianta) -> None:
        """Che cosa si trascina su un disegno della pianta (questo o quello grande), secondo il modo."""
        if self.farla:
            disegno.trascinabili = frozenset({"contrassegno", "palina", "camera"})
            disegno.tratto_per = self._tratto_per
        else:
            disegno.trascinabili = frozenset({"contrassegno"})
            disegno.tratto_per = None

    def _tratto_per(self, x: float, z: float) -> tuple[float, float] | None:
        if self.analisi is None:
            return None
        return replace(copia(self.analisi).camera, x_m=x, z_m=z).tratto()

    def _pista_mostrata(self) -> Pista:
        return copia(self.analisi).pista if self.farla else pista(self.analisi)

    def _segni_mostrati(self) -> list[Segno]:
        return list(copia(self.analisi).segni) if self.farla else segni(self.analisi)

    def _scrivi_segni_mostrati(self, lista: list[Segno]) -> None:
        if self.farla:
            scrivi_copia(self.analisi, replace(copia(self.analisi), segni=tuple(lista)))
        else:
            scrivi_segni(self.analisi, lista)

    def _scrivi_copia(self, nuova) -> None:
        if nuova != copia(self.analisi):
            scrivi_copia(self.analisi, nuova)
            if self.al_cambio is not None:
                self.al_cambio()
            self.aggiorna(self.analisi)

    def _mostra_come_farla(self) -> None:
        self.riquadro_farla.setVisible(self.farla)
        if not self.farla or self.analisi is None:
            return
        da_fare = copia(self.analisi)
        camera = da_fare.camera
        self._scrivendo = True
        for campo, valore in (
            (self.x_camera, camera.x_m), (self.z_camera, camera.z_m), (self.alta_camera, camera.alta_m),
            (self.girata_camera, camera.girata_gradi),
        ):  # fmt: skip
            if not (campo.hasFocus() and campo.lineEdit().isModified()):  # quello che si scrive non si tocca
                campo.blockSignals(True)
                campo.setValue(valore)
                campo.blockSignals(False)
        della_prova, _girata = ottica_della_prova(self.analisi, pianta(self.analisi))
        offerte: list[Ottica | None] = [della_prova] if della_prova is not None else []
        offerte += [o for o in self._della_libreria if not any(stessa_ottica(o, a) for a in offerte if a)]
        if camera.ottica is not None and not any(stessa_ottica(camera.ottica, o) for o in offerte if o):
            offerte.insert(0, camera.ottica)
        offerte.append(None)
        nomi = [o.nome if o is not None else "nessuna: non si sa quanto vede" for o in offerte]
        self.ottica_camera.blockSignals(True)
        if nomi != [self.ottica_camera.itemText(i) for i in range(self.ottica_camera.count())]:
            self.ottica_camera.clear()
            self.ottica_camera.addItems(nomi)
        self._ottiche_offerte = offerte
        scelta = next(
            (
                i
                for i, o in enumerate(offerte)
                if o is not None and camera.ottica and stessa_ottica(o, camera.ottica)
            ),
            len(offerte) - 1,
        )
        self.ottica_camera.setCurrentIndex(scelta)
        self.ottica_camera.blockSignals(False)
        self._scrivendo = False

        cambi = che_cosa_cambia(self.analisi)
        righe = "<br>".join(escape(c, quote=False) for c in cambi) if cambi else "niente: è com'è stata"
        self.cambia.setText(f"<b>Che cosa cambia da com'è stata</b><br><small>{righe}</small>")
        self.rimetti.setEnabled(copia_scritta(self.analisi))
        vedrai = [
            f'<b style="color:{VERDE if c.va_bene else ARANCIONE}">{"✓" if c.va_bene else "!"}</b> '
            f"{escape(c.testo, quote=False)}"
            for c in controlli(self.analisi)
        ]
        self.vedrai.setText(
            "<b>Quello che vedrai</b><br><small>"
            + ("<br>".join(vedrai) if vedrai else "scegli un'ottica: senza, non si sa quanto vede la camera")
            + "</small>"
        )

    def _camera_scritta(self, chiave: str, campo: QDoubleSpinBox) -> None:
        """Un numero della camera confermato (Invio, il campo lasciato, le frecce): nella copia va solo
        lui."""
        if self._scrivendo or self.analisi is None or not self.farla:
            return
        campo.lineEdit().setModified(False)
        da_fare = copia(self.analisi)
        valore = round(campo.value(), campo.decimals())
        self._scrivi_copia(replace(da_fare, camera=replace(da_fare.camera, **{chiave: valore})))

    def _ottica_scelta(self, indice: int) -> None:
        if self._scrivendo or self.analisi is None or not self.farla:
            return
        if 0 <= indice < len(self._ottiche_offerte):
            da_fare = copia(self.analisi)
            ottica = self._ottiche_offerte[indice]
            self._scrivi_copia(replace(da_fare, camera=replace(da_fare.camera, ottica=ottica)))

    def _rimetti(self) -> None:
        if self.analisi is not None and copia_scritta(self.analisi):
            scrivi_copia(self.analisi, None)
            if self.al_cambio is not None:
                self.al_cambio()
            self.aggiorna(self.analisi)

    def _salva_da_fare(self) -> None:
        self.conferma()
        if self.al_salva_da_fare is not None:
            self.al_salva_da_fare()

    def _cosa_spostata(self, chiave: str, dove: tuple[float, float] | None) -> None:
        """La camera o una palina trascinata sulla pianta, in «Come farla»; toccata, diventa quella scelta."""
        self._metti_la_riga()
        if self.farla and dove is not None:
            da_fare, nuova = copia(self.analisi), None
            x = min(max(round(dove[0], 2), X_DEL_SEGNO_M[0]), X_DEL_SEGNO_M[1])
            if chiave == "camera":
                for campo in (self.x_camera, self.z_camera):
                    campo.lineEdit().setModified(False)  # il trascinare viene dopo quello che si scriveva
                z = min(max(round(dove[1], 2), -Z_DELLA_CAMERA_M), Z_DELLA_CAMERA_M)
                nuova = replace(da_fare, camera=replace(da_fare.camera, x_m=x, z_m=z))
            else:
                numero = int(chiave.removeprefix("palina da fare "))
                if numero < len(da_fare.paline):
                    paline = list(da_fare.paline)
                    paline[numero] = (paline[numero][0], x)  # resta la palina della prova da cui viene
                    nuova = replace(da_fare, paline=tuple(paline))
            if nuova is not None:
                self._scrivi_copia(nuova)
        self._scegli_la_chiave(chiave)

    # ---- quello che si vede

    def aggiorna(self, analisi: Analisi) -> None:
        if analisi is not self.analisi:
            self._riga_per = None  # la riga era di un segno di un'altra prova
            self._toccati.clear()
        self.analisi = analisi
        fatta = self.pianta_mostrata(analisi)
        scelta = self._pista_mostrata()
        self._scrivendo = True
        self.forma.setCurrentIndex(max(self.forma.findData(scelta.forma.value), 0))
        valori = (
            scelta.quante_corsie, scelta.larghezza_della_corsia_m, scelta.corsia_atleta,
            scelta.larghezza_campo_m or LARGHEZZA_DEL_CAMPO_M,
        )  # fmt: skip
        for campo, valore in zip(self._numeri, valori, strict=True):
            if not campo.hasFocus():  # quello che si sta scrivendo non si tocca
                campo.setValue(valore)
        self.larga.setEnabled(scelta.larghezza_scrivibile and not scelta.senza_corsie)
        for campo, valore in ((self.campo_da, scelta.campo_da_m), (self.campo_a, scelta.campo_a_m)):
            if not (campo.hasFocus() and campo.isModified()):  # quello che si sta scrivendo non si tocca
                campo.setText("" if valore is None else _metri(valore, 1).replace("−", "-"))
        self.senza.setChecked(scelta.senza_corsie)
        self.corsie.setEnabled(not scelta.senza_corsie)
        self.corsia.setEnabled(not scelta.senza_corsie)
        self.larghezza_campo.setEnabled(scelta.senza_corsie)
        self._scrivendo = False

        if self.farla:
            testo = (
                f"Come farla: la prossima ripresa, su una copia della scena (la prova aperta non cambia). "
                f"Metri {fatta.origine}; si trascinano la camera, le paline e i segni; tratteggiata, la "
                "camera di com'è stata."
            )
        else:
            detta = "" if fatta.detta else " La pista non è detta: vale quella di partenza, all'aperto."
            testo = (
                f"Com'è stata la ripresa, vista dall'alto: metri {fatta.origine}, nel verso di corsa da "
                f"sinistra a destra, la destra dell'atleta in basso.{detta}"
            )
        self.testo.setText(f"<small>{escape(testo)}</small>")
        self.avvisi.setText(
            "<br>".join(
                f'<small><b style="color:{ARANCIONE}">!</b> {escape(a)}</small>' for a in fatta.avvisi
            )
        )
        self.avvisi.setVisible(bool(fatta.avvisi))
        self._mostra_elenco(fatta)
        self.configura(self.disegno)
        self.disegno.mostra(fatta, self._scelta())
        self._mostra_il_segno()  # l'elenco rifatto non lo dice: la riga del segno segue la scelta
        self._mostra_come_farla()

    def _righe(self, fatta: Pianta) -> list[tuple[str, str, str, str, bool]]:
        righe = []
        if fatta.camera is not None:
            cam = fatta.camera
            misure = f"x {_metri(cam.x, 1)} · a {_metri(abs(cam.z), 1)} m · alta {_metri(cam.alta_m)} m"
            stato = cam.fonte + (f" · {cam.nota}" if cam.nota else "")
            righe.append(("camera", "Camera", misure, stato, True))
            if cam.visto is not None:
                vede = f"da {_metri(cam.visto[0], 1)} a {_metri(cam.visto[1], 1)} m"
                pixel = f"1 pixel = {_metri(cam.mm_per_pixel, 1)} mm" if cam.mm_per_pixel else ""
                righe.append(("visto", "Vede sull'asse", vede, pixel, True))
        lato = "corsia " + str(fatta.pista.corsia_atleta) if not fatta.pista.senza_corsie else "senza corsie"
        righe.append(("asse", "Asse di corsa", lato, "dalla calibrazione" if fatta.calibrata else "", True))
        for cosa in sorted(fatta.cose, key=lambda c: (not c.sulla_pianta, c.x, c.z)):
            righe.append((cosa.chiave, cosa.nome, cosa.misure, cosa.stato, cosa.sul_video))
        return righe

    def _mostra_elenco(self, fatta: Pianta) -> None:
        righe = self._righe(fatta)
        if righe == self._fatto_per:
            return
        scelta = self._scelta()
        self._fatto_per = righe
        self.elenco.blockSignals(True)
        self.elenco.clear()
        for chiave, nome, misure, stato, sul_video in righe:
            voce = QTreeWidgetItem([nome, misure, stato])
            voce.setData(0, Qt.ItemDataRole.UserRole, chiave)
            voce.setForeground(2, QBrush(QColor(VERDE if stato.startswith("✓") else TESTO_TENUE)))
            if not sul_video:
                voce.setForeground(1, QBrush(QColor(TESTO_TENUE)))
            self.elenco.addTopLevelItem(voce)
            if chiave == scelta:
                self.elenco.setCurrentItem(voce)
        for colonna in range(3):
            self.elenco.resizeColumnToContents(colonna)
        self.elenco.blockSignals(False)

    def _scelta(self) -> str | None:
        voce = self.elenco.currentItem()
        return None if voce is None else voce.data(0, Qt.ItemDataRole.UserRole)

    def _scelta_cambiata(self, *_argomenti) -> None:
        self._metti_la_riga()  # quello che era scritto per il segno di prima va a lui
        self.disegno.mostra(self.disegno.pianta, self._scelta())
        self._mostra_il_segno()
        if self.al_scelta is not None:
            self.al_scelta(self._scelta())

    def _numero_del_segno(self, chiave: str | None) -> int | None:
        if chiave is None or not chiave.startswith("contrassegno "):
            return None
        numero = int(chiave.removeprefix("contrassegno "))
        return numero if self.analisi is not None and numero < len(self._segni_mostrati()) else None

    def _mostra_il_segno(self) -> None:
        """La riga del segno scelto, com'è nella sessione. Per lo stesso segno quello che il coach sta
        scrivendo non si tocca; per un altro segno la riga si riscrive tutta."""
        numero = self._numero_del_segno(self._scelta())
        if numero != self._riga_per:
            self._toccati.clear()
        self._riga_per = numero
        self.riga_segno.setVisible(numero is not None)
        if numero is None:
            return
        segno = self._segni_mostrati()[numero]
        self._scrivendo = True
        if "nome" not in self._toccati:
            self.nome_segno.setText(proposto(segno.nome))
        for chiave, campo, valore in (("x", self.x_segno, segno.x_m), ("z", self.z_segno, segno.z_m)):
            if chiave not in self._toccati:
                campo.blockSignals(True)
                campo.setValue(valore)
                campo.blockSignals(False)
        self._scrivendo = False

    def _scegli_la_chiave(self, chiave: str) -> None:
        for indice in range(self.elenco.topLevelItemCount()):
            voce = self.elenco.topLevelItem(indice)
            if voce.data(0, Qt.ItemDataRole.UserRole) == chiave:
                self.elenco.setCurrentItem(voce)
                return

    def _aggiungi_segno(self) -> None:
        if self.analisi is None:
            return
        self._metti_la_riga()
        fatta, lista = self.pianta_mostrata(), self._segni_mostrati()
        mezzo = round((fatta.da_m + fatta.a_m) / 2 * 2) / 2  # a metà del campo, al mezzo metro
        usati, numero = {segno.nome for segno in lista}, 1
        while f"segno {numero}" in usati:
            numero += 1
        lista.append(Segno(f"segno {numero}", mezzo, 0.0, da_dove(fatta.origine)))
        self._scrivi_segni_mostrati(lista)
        if self.al_cambio is not None:
            self.al_cambio()
        self.aggiorna(self.analisi)
        self._scegli_la_chiave(f"contrassegno {len(lista) - 1}")

    def _toccato(self, chiave: str) -> None:
        if not self._scrivendo:
            self._toccati.add(chiave)

    def _numero_cambiato(self, chiave: str) -> None:
        """Un numero confermato (Invio, il campo lasciato) o cambiato con le frecce o la rotella."""
        self._toccato(chiave)
        self._segno_scritto()

    def _segno_scritto(self, *_argomenti) -> None:
        if self._scrivendo:
            return
        if any(campo.hasFocus() for campo in (self.nome_segno, self.x_segno, self.z_segno)):
            self._metti_la_riga()  # Invio, o le frecce: subito
        else:
            # il campo è stato lasciato con un clic altrove: prima vale quel clic, sull'elenco com'è adesso
            # (scrivere il segno rifà l'elenco, in ordine di metri); una riga scelta mette già la riga
            QTimer.singleShot(0, self, self._metti_la_riga)

    def _metti_la_riga(self) -> None:
        """I campi della riga cambiati dal coach vanno al segno per cui la riga è stata riempita, anche se
        intanto se n'è scelto un altro; gli altri campi restano come sono nella sessione."""
        numero, toccati = self._riga_per, self._toccati
        if self._scrivendo or self.analisi is None or numero is None or not toccati:
            return
        lista = self._segni_mostrati()
        if numero >= len(lista):
            self._toccati = set()
            return
        self._scrivendo = True
        for chiave, campo in (("x", self.x_segno), ("z", self.z_segno)):
            if chiave in toccati and campo.hasFocus():
                campo.interpretText()  # il numero scritto e non ancora confermato
        self._scrivendo = False
        self._toccati = set()
        prima = lista[numero]
        nome = scritto(self.nome_segno.text().strip(), prima.nome) or prima.nome
        nuovo = replace(
            prima,
            nome=nome if "nome" in toccati else prima.nome,
            x_m=round(self.x_segno.value(), 2) if "x" in toccati else prima.x_m,
            z_m=round(self.z_segno.value(), 2) if "z" in toccati else prima.z_m,
        )
        if nuovo != prima:
            lista[numero] = nuovo
            self._scrivi_i_segni(lista, None)
        else:
            self._mostra_il_segno()  # un nome cancellato torna quello di prima

    def segno_spostato(self, chiave: str, dove: tuple[float, float] | None) -> None:
        """Un segno trascinato sulla pianta (piccola o grande) e lasciato in `dove` (x, z), o solo toccato
        (None): diventa quello scelto. Quello che era scritto nella riga va prima al suo segno; ma il segno
        trascinato va dove lo si è lasciato, anche se nella riga c'erano i suoi metri scritti e non confermati
        (il trascinare viene dopo)."""
        if self.analisi is None:
            return
        if chiave == "camera" or chiave.startswith("palina da fare "):
            self._cosa_spostata(chiave, dove)
            return
        numero = self._numero_del_segno(chiave)
        if dove is not None and numero is not None and numero == self._riga_per:
            self._toccati -= {"x", "z"}
        self._metti_la_riga()
        if numero is None:
            return
        lista = self._segni_mostrati()
        if dove is not None:  # il passo di 5 cm l'ha già dato il disegno: qui i centimetri e i limiti
            x = min(max(round(dove[0], 2), X_DEL_SEGNO_M[0]), X_DEL_SEGNO_M[1])
            z = min(max(round(dove[1], 2), -Z_DEL_SEGNO_M), Z_DEL_SEGNO_M)
            lista[numero] = replace(lista[numero], x_m=x, z_m=z)
        self._scrivi_i_segni(lista, chiave)

    def _togli_segno(self) -> None:
        numero = self._numero_del_segno(self._scelta())
        if numero is None:
            return
        lista = self._segni_mostrati()
        del lista[numero]
        self._riga_per = None  # i numeri dei segni dopo scalano: la riga non è più di nessuno
        self._toccati.clear()
        self.elenco.blockSignals(True)
        self.elenco.setCurrentItem(None)  # niente scelto: un secondo «Togli» non toglie il segno dopo
        self.elenco.blockSignals(False)
        self._scrivi_i_segni(lista, None)
        if self.al_scelta is not None:
            self.al_scelta(None)

    def _scrivi_i_segni(self, lista: list[Segno], scegli: str | None) -> None:
        if lista != self._segni_mostrati():
            self._scrivi_segni_mostrati(lista)
            if self.al_cambio is not None:
                self.al_cambio()
            self.aggiorna(self.analisi)
        if scegli is not None:
            self._scegli_la_chiave(scegli)

    def scelta(self) -> str | None:
        """La chiave della riga scelta nell'elenco, se ce n'è una."""
        return self._scelta()

    # ---- quello che si fa

    def _numero(self, campo: QLineEdit) -> float | None:
        testo = campo.text().strip().replace(",", ".").replace("−", "-")
        try:
            return float(testo) if testo else None
        except ValueError:
            return None

    def _scritto(self, *_argomenti) -> None:
        if self._scrivendo or self.analisi is None:
            return
        forma = FormaPista(self.forma.currentData())
        prima = self._pista_mostrata()
        # il campo mostra un decimale: se il coach non l'ha cambiato vale il numero della sessione
        campo_da = self._numero(self.campo_da) if self.campo_da.isModified() else prima.campo_da_m
        campo_a = self._numero(self.campo_a) if self.campo_a.isModified() else prima.campo_a_m
        if forma is not prima.forma:  # un'altra forma: si riparte dalla sua regola
            nuova = replace(
                prima, forma=forma, corsie=None, larghezza_m=None, campo_da_m=campo_da, campo_a_m=campo_a
            )
        else:
            larga, campo = round(self.larga.value(), 2), round(self.larghezza_campo.value(), 1)
            scritta = prima.larghezza_m is not None or abs(larga - prima.larghezza_della_corsia_m) > 1e-6
            nuova = replace(
                prima,
                corsie=self.corsie.value() if self.corsie.value() != Pista(forma).quante_corsie else None,
                larghezza_m=larga if prima.larghezza_scrivibile and scritta else None,
                corsia_atleta=self.corsia.value(),
                senza_corsie=self.senza.isChecked(),
                larghezza_campo_m=campo if abs(campo - LARGHEZZA_DEL_CAMPO_M) > 1e-6 else None,
                campo_da_m=campo_da,
                campo_a_m=campo_a,
            )
        for campo in (self.campo_da, self.campo_a):
            campo.setModified(False)
        if self.farla:
            self._scrivi_copia(replace(copia(self.analisi), pista=nuova))
            return
        scrivi_pista(self.analisi, nuova)
        if self.al_cambio is not None:
            self.al_cambio()

    def conferma(self) -> None:
        """Prima di salvare: quello che è scritto nei campi vale, anche se non sono stati lasciati."""
        for campo in self._numeri:
            if campo.hasFocus():
                campo.interpretText()  # manda valueChanged, se il numero è cambiato
        if any(campo.hasFocus() and campo.isModified() for campo in (self.campo_da, self.campo_a)):
            self._scritto()
        if any(campo.hasFocus() for campo in (self.nome_segno, self.x_segno, self.z_segno)):
            self._metti_la_riga()
        for campo in (self.x_camera, self.z_camera, self.alta_camera, self.girata_camera):
            if campo.hasFocus() and campo.lineEdit().isModified():
                campo.interpretText()  # manda valueChanged, se il numero è cambiato: la camera della copia
                campo.lineEdit().setModified(False)  # uguale a prima: il campo torna a seguire la copia

    def showEvent(self, evento) -> None:
        """Torna visibile (un'altra scheda, il tutto schermo, Ctrl+Z mentre non si vedeva): si rilegge la
        sessione, perché i campi non riscrivano numeri di prima."""
        super().showEvent(evento)
        analisi = self.la_prova() if self.la_prova is not None else self.analisi
        if analisi is not None:
            self.aggiorna(analisi)
