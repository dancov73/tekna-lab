"""Curve dei segnali sotto il video, sincronizzate con il frame corrente (sessione 02, §16).

Una corsia per sensore e grandezza (accelerazione, velocità angolare…), ognuna con la sua scala
sui dati visibili. Al centro il cursore del frame corrente; le linee sottili sono gli eventi.
Un clic sceglie un istante nel segnale (per sincronizzare), il doppio clic porta il video lì.
Come sul video, la rotella scorre i frame (Maiusc: dieci) e Ctrl+rotella allarga o stringe la finestra
di tempo, uno scatto alla volta anche dal touchpad. La scala verticale è fissa su tutta la
registrazione, così le curve non cambiano altezza mentre si scorre; dal menu del tasto destro si può
adattare a quello che si vede. Trascinando in orizzontale si fa scorrere la traccia del sensore
rispetto al video, per allinearla a mano a un riferimento (il cursore del frame, un evento).

Con gli appoggi da mostrare (scheda Eventi) lo sfondo della corsia è colorato durante ogni appoggio
(destro verde, sinistro rosso; tratteggiato se proposto dall'IMU), con la sua durata scritta in alto;
nella corsia più bassa anche la durata dei voli. La corsia di un IMU su un piede mostra solo i suoi
appoggi.

Sulla corsia dell'IMU di un piede i segni del rilevamento degli appoggi (Appoggi dagli IMU): un
triangolo pieno sul picco scelto come contatto, uno vuoto su quello scelto come stacco.

Con molti campioni per pixel si disegna l'inviluppo (minimo e massimo per colonna): nessun picco
sparisce per il ridisegno.

Sotto le corsie dei sensori, una corsia per ogni freccia accesa su un punto (scheda Vettori): il modulo
della velocità, dell'accelerazione o della forza nel tempo. Sul posto di un sensore l'accelerazione
ricavata dal video e quella del sensore stanno nella stessa corsia, con i colori delle frecce.
"""

from __future__ import annotations

from collections.abc import Callable
from itertools import pairwise

import numpy as np
from PySide6.QtCore import QLineF, QPointF, QRectF, QSettings, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QContextMenuEvent,
    QFont,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPolygonF,
    QWheelEvent,
)
from PySide6.QtWidgets import QMenu, QWidget

from tva_app.colori import COLORE_FERMO, COLORE_VOLO, COLORI_FRECCE, colore_lato
from tva_app.controllo import Analisi, CorsiaVettori
from tva_app.geometria import penna_sottile, spezzata
from tva_app.impostazioni import decimale
from tva_app.modello import TIPO_ANGOLO, TIPO_MUSCOLO, corsie_dei_muscoli
from tva_app.vista import passi_della_rotella
from tva_core.filtri import BUCO_PERIODI

COLORI_ASSI = {"x": QColor(255, 90, 90), "y": QColor(90, 220, 90), "z": QColor(90, 160, 255)}
ALTRI_COLORI = [QColor(255, 200, 60), QColor(220, 120, 255), QColor(80, 220, 220), QColor(255, 150, 80)]
COLORE_CURSORE = QColor(255, 255, 255)
COLORE_SCELTO = QColor(255, 220, 0)
COLORE_EVENTO = QColor(160, 160, 160)
COLORE_BUCO = QColor(160, 160, 160, 45)
MARGINE_SINISTRO = 64
ALTEZZA_ASSE = 18
FINESTRE = (0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0)
"""Mezze larghezze possibili della finestra di tempo (s)."""
SOGLIA_SCORRIMENTO_PX = 5
"""Oltre questo spostamento il clic diventa uno scorrimento della traccia."""
SCALE = (("fissa", "fissa su tutta la registrazione"), ("adattata", "adattata a quello che si vede"))


class PannelloSegnali(QWidget):
    def __init__(self, analisi: Analisi, al_punto_scelto: Callable[[], None], al_vai: Callable[[int], None]):
        super().__init__()
        self.analisi = analisi
        self.al_punto_scelto, self.al_vai = al_punto_scelto, al_vai
        impostazioni = QSettings()
        self.mezza_finestra_s = decimale("grafici/finestra", 1.0)
        if self.mezza_finestra_s not in FINESTRE:
            self.mezza_finestra_s = 1.0
        self.scala = impostazioni.value("grafici/scala", "fissa", type=str)
        """"fissa": su tutta la registrazione; "adattata": su quello che si vede."""
        self.al_passo: Callable[[int], None] | None = None
        """Rotella: quanti frame avanti (o indietro), come sul video."""
        self._rotella = 0.0
        self._scale_fisse: dict[tuple, tuple[float, float]] = {}
        self.punto_scelto: tuple[str, int] | None = None
        """Sorgente e tempo locale (ns) del campione scelto con un clic."""
        self._corsie: list[tuple[QRectF, str, list[int]]] = []
        self.al_sposta: Callable[[str, int], None] | None = None
        """Traccia fatta scorrere: sorgente e spostamento (ns, positivo = più tardi)."""
        self._premuto: tuple[str, float] | None = None
        """Sorgente della corsia e x dove si è premuto."""
        self.scorrimento: tuple[str, int] | None = None
        """Durante il trascinamento: sorgente e spostamento provvisorio (ns), solo da disegnare."""
        self.fonte_appoggi = "nessuna"
        """Gli appoggi da colorare sullo sfondo: "nessuna", "eventi", "imu" o "entrambi"."""
        self.setMinimumHeight(150)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setToolTip(
            "Clic: scegli un istante del segnale · trascina: fai scorrere la traccia sul video · "
            "doppio clic: vai al frame · rotella: frame avanti e indietro · Ctrl+rotella: zoom nel tempo · "
            "tasto destro: scala e finestra"
        )

    # ------------------------------------------------------------------- geometria

    def _gruppi(self) -> list[tuple[str, str, list[int]]]:
        """(sorgente, grandezza, canali) nell'ordine dei canali visibili."""
        gruppi: dict[tuple[str, str], list[int]] = {}
        for id_sorgente, indice in self.analisi.canali_visibili():
            grandezza = self.analisi.canali_del_segnale(id_sorgente)[indice].grandezza
            gruppi.setdefault((id_sorgente, grandezza), []).append(indice)
        return [(s, g, c) for (s, g), c in gruppi.items()]

    def _corsie_dei_vettori(self) -> list[CorsiaVettori]:
        """Le corsie sotto quelle dei sensori: le frecce accese e i muscoli del modello."""
        return self.analisi.corsie_dei_vettori() + corsie_dei_muscoli(self.analisi)

    def _testo_vuoto(self) -> str:
        return "Scegli i canali da mostrare nella scheda Segnali, o accendi una freccia su un punto"

    def _stato_dell_asse(self) -> str:
        """In fondo a destra: quanto tempo si vede e che scala si usa."""
        return f"±{self.mezza_finestra_s:g} s · scala {self.scala}"

    def _intervallo(self) -> tuple[float, float]:
        centro = self.analisi.tempo_frame_s()
        return centro - self.mezza_finestra_s, centro + self.mezza_finestra_s

    def _x(self, secondi, da: float, a: float):
        """La x di un istante, o di tanti insieme (un array)."""
        larghezza = self.width() - MARGINE_SINISTRO - 8
        return MARGINE_SINISTRO + (secondi - da) / (a - da) * larghezza

    def _secondi(self, x: float) -> float:
        da, a = self._intervallo()
        larghezza = self.width() - MARGINE_SINISTRO - 8
        return da + (x - MARGINE_SINISTRO) / larghezza * (a - da)

    # ------------------------------------------------------------------- disegno

    def paintEvent(self, _evento: QPaintEvent) -> None:
        pittore = QPainter(self)
        pittore.fillRect(self.rect(), QColor(18, 18, 22))
        gruppi = self._gruppi()
        vettori = self._corsie_dei_vettori()
        pittore.setFont(QFont(self.font().family(), 8))
        if not gruppi and not vettori:
            pittore.setPen(QColor(170, 170, 170))
            pittore.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._testo_vuoto())
            return
        da, a = self._intervallo()
        quante = len(gruppi) + len(vettori)
        altezza = (self.height() - ALTEZZA_ASSE) / quante
        self._corsie = []
        piedi = dict(self.analisi.sensori_dei_piedi())
        lati = piedi if self.fonte_appoggi != "nessuna" else {}
        for n, (id_sorgente, grandezza, canali) in enumerate(gruppi):
            corsia = QRectF(
                MARGINE_SINISTRO, n * altezza + 3, self.width() - MARGINE_SINISTRO - 8, altezza - 6
            )
            self._corsie.append((corsia, id_sorgente, canali))
            pittore.fillRect(corsia, QColor(28, 28, 34))
            if self.fonte_appoggi != "nessuna":
                self._disegna_appoggi(pittore, corsia, lati.get(id_sorgente), da, a, voli=n == quante - 1)
            self._disegna_corsia(pittore, corsia, id_sorgente, grandezza, canali, da, a)
            if piedi.get(id_sorgente):
                self._disegna_segni_imu(pittore, corsia, id_sorgente, piedi[id_sorgente], da, a)
        for n, dei_vettori in enumerate(vettori, start=len(gruppi)):
            corsia = QRectF(
                MARGINE_SINISTRO, n * altezza + 3, self.width() - MARGINE_SINISTRO - 8, altezza - 6
            )
            pittore.fillRect(corsia, QColor(28, 28, 34))
            if dei_vettori.lato is not None and self.fonte_appoggi in ("nessuna", "eventi"):
                # La corsia della frenata di un piede mostra sempre i suoi appoggi visti dal sensore.
                self._disegna_appoggi(pittore, corsia, dei_vettori.lato, da, a, voli=False, fonte="imu")
            elif self.fonte_appoggi != "nessuna":
                self._disegna_appoggi(pittore, corsia, dei_vettori.lato, da, a, voli=n == quante - 1)
            self._disegna_corsia_dei_vettori(pittore, corsia, dei_vettori, da, a)
        self._disegna_asse(pittore, da, a)
        self._disegna_linee(pittore, da, a)

    def _disegna_appoggi(
        self,
        pittore: QPainter,
        corsia: QRectF,
        lato: str | None,
        da: float,
        a: float,
        voli: bool,
        fonte: str | None = None,
    ) -> None:
        """Lo sfondo degli appoggi (e, nella corsia più bassa, le durate dei voli)."""
        fasi = self.analisi.fasi_di_appoggio(fonte or self.fonte_appoggi)
        pittore.save()
        pittore.setClipRect(corsia)
        pittore.setFont(QFont(self.font().family(), 8))
        for fase in fasi:
            if fase.fine_s < da or fase.inizio_s > a or (lato is not None and fase.lato != lato):
                continue
            x0, x1 = self._x(fase.inizio_s, da, a), self._x(fase.fine_s, da, a)
            colore = QColor(colore_lato(fase.lato))
            if fase.fonte == "imu":
                colore.setAlpha(70 if fase.incerto else 140)
                pittore.fillRect(
                    QRectF(x0, corsia.top(), x1 - x0, corsia.height()),
                    QBrush(colore, Qt.BrushStyle.BDiagPattern),
                )
            else:
                colore.setAlpha(55)
                pittore.fillRect(QRectF(x0, corsia.top(), x1 - x0, corsia.height()), colore)
            testo = f"{(fase.fine_s - fase.inizio_s) * 1000:.0f} ms"
            if x1 - x0 > pittore.fontMetrics().horizontalAdvance(testo) + 4:
                testo_colore = QColor(colore_lato(fase.lato))
                pittore.setPen(testo_colore.lighter(130))
                riga = corsia.top() + (24 if fase.fonte == "eventi" else 35)
                pittore.drawText(QPointF(x0 + 2, riga), testo)
        if voli:
            pittore.setPen(COLORE_VOLO.lighter(120))
            for inizio, fine in self.analisi.voli(fasi):
                if fine < da or inizio > a:
                    continue
                x0, x1 = self._x(inizio, da, a), self._x(fine, da, a)
                testo = f"{(fine - inizio) * 1000:.0f} ms"  # in grigio: il volo
                larghezza = pittore.fontMetrics().horizontalAdvance(testo)
                if x1 - x0 > larghezza + 4:
                    pittore.drawText(QPointF((x0 + x1 - larghezza) / 2, corsia.bottom() - 4), testo)
        pittore.restore()

    def _disegna_segni_imu(
        self, pittore: QPainter, corsia: QRectF, id_sorgente: str, lato: str, da: float, a: float
    ) -> None:
        """Triangoli in cima alla corsia: pieno il contatto (picco d'impatto), vuoto lo stacco."""
        colore = QColor(colore_lato(lato))
        alto = corsia.top() + 1
        for proposto in self.analisi.appoggi_imu(id_sorgente, lato):
            tinta = QColor(colore)
            tinta.setAlpha(110 if proposto.incerto else 255)
            for istante, pieno in ((proposto.contatto_s, True), (proposto.stacco_s, False)):
                if istante is None or not da <= istante <= a:
                    continue
                x = self._x(istante, da, a)
                triangolo = QPolygonF([QPointF(x - 5, alto), QPointF(x + 5, alto), QPointF(x, alto + 8)])
                pittore.setPen(QPen(tinta, 1.5))
                pittore.setBrush(tinta if pieno else Qt.BrushStyle.NoBrush)
                pittore.drawPolygon(triangolo)
                pittore.setPen(QPen(tinta, 1, Qt.PenStyle.DotLine))
                pittore.drawLine(QPointF(x, alto + 8), QPointF(x, corsia.bottom()))
        pittore.setBrush(Qt.BrushStyle.NoBrush)

    def _disegna_corsia(
        self, pittore, corsia: QRectF, id_sorgente: str, grandezza: str, canali, da, a
    ) -> None:
        spostamento = (
            self.scorrimento[1] / 1e9 if self.scorrimento and self.scorrimento[0] == id_sorgente else 0.0
        )
        tempi, valori = self.analisi.finestra_segnale(id_sorgente, da - spostamento, a - spostamento)
        tempi = tempi + spostamento
        tutti = self.analisi.canali_del_segnale(id_sorgente)
        valori = valori[:, canali] if len(valori) else np.empty((0, len(canali)))
        visibili = (tempi >= da) & (tempi <= a)
        basso, alto = self.estremi_della_scala(id_sorgente, canali, valori[visibili])

        def y(v: np.ndarray) -> np.ndarray:
            return corsia.bottom() - (v - basso) / (alto - basso) * corsia.height()

        pittore.save()
        pittore.setClipRect(corsia)
        if basso < 0 < alto:
            pittore.setPen(QPen(QColor(70, 70, 80), 1, Qt.PenStyle.DashLine))
            pittore.drawLine(
                QPointF(corsia.left(), float(y(np.array(0.0)))),
                QPointF(corsia.right(), float(y(np.array(0.0)))),
            )
        xs = self._x(np.asarray(tempi, dtype=np.float64), da, a) if len(tempi) else np.empty(0)
        buchi = self._disegna_buchi(pittore, corsia, tempi, xs)
        legenda = []
        for k, indice in enumerate(canali):
            canale = tutti[indice]
            colore = COLORI_ASSI.get(canale.asse or "", ALTRI_COLORI[k % len(ALTRI_COLORI)])
            legenda.append((canale.nome, colore))
            pittore.setPen(penna_sottile(colore))
            self._disegna_curva(pittore, xs, y(valori[:, k]) if len(valori) else np.empty(0), corsia, buchi)
        pittore.restore()

        # Etichette: sorgente, grandezza e unità, scala, stato della sincronizzazione.
        unita = tutti[canali[0]].unita
        pittore.setPen(QColor(200, 200, 200))
        pittore.drawText(QPointF(4, corsia.top() + 11), f"{alto:.3g}")
        pittore.drawText(QPointF(4, corsia.bottom() - 2), f"{basso:.3g}")
        titolo = f"{id_sorgente} · {grandezza}" + (f" ({unita})" if unita else "")
        if self.analisi.filtro_applicato(id_sorgente):
            titolo += f" · filtrato a {self.analisi.filtro_grafici_hz:g} Hz"
        pittore.drawText(QPointF(corsia.left() + 6, corsia.top() + 12), titolo)
        x = corsia.left() + 10 + pittore.fontMetrics().horizontalAdvance(titolo)
        for nome, colore in legenda:
            pittore.setPen(colore)
            pittore.drawText(QPointF(x, corsia.top() + 12), nome)
            x += pittore.fontMetrics().horizontalAdvance(nome) + 8
        if spostamento or not self.analisi.sincronizzato(id_sorgente):
            pittore.setPen(QColor(255, 160, 40))
            testo = (
                f"spostata di {spostamento * 1000:+.1f} ms"
                if spostamento
                else "tempi provvisori: da sincronizzare"
            )
            pittore.drawText(
                QPointF(
                    corsia.right() - pittore.fontMetrics().horizontalAdvance(testo) - 6, corsia.top() + 12
                ),
                testo,
            )

    def _disegna_corsia_dei_vettori(
        self, pittore: QPainter, corsia: QRectF, dei_vettori: CorsiaVettori, da: float, a: float
    ) -> None:
        """Una grandezza di un punto nel tempo, una curva per fonte. Un modulo va da zero in su;
        un'inclinazione sta sopra e sotto lo zero, con il fermo in piedi segnato: lì vale zero. I muscoli
        del modello sono una curva per muscolo: lo zero è la lunghezza in piedi, un pallino il massimo."""
        finiti = [c.valori[np.isfinite(c.valori)] for c in dei_vettori.curve]
        if self.scala != "fissa":
            finiti = [
                c.valori[(c.tempi_s >= da) & (c.tempi_s <= a) & np.isfinite(c.valori)]
                for c in dei_vettori.curve
            ]
        massimo = max((float(v.max()) for v in finiti if len(v)), default=1.0)
        basso, alto = 0.0, (1.08 * massimo if massimo > 1e-12 else 1.0)
        if dei_vettori.con_segno:
            minimo = min((float(v.min()) for v in finiti if len(v)), default=-1.0)
            basso, alto = self._con_margine(np.array([minimo, massimo]))

        pittore.save()
        pittore.setClipRect(corsia)
        if dei_vettori.fermo_s is not None:
            x0, x1 = self._x(dei_vettori.fermo_s[0], da, a), self._x(dei_vettori.fermo_s[1], da, a)
            velo = QColor(COLORE_FERMO)
            velo.setAlpha(45)
            pittore.fillRect(QRectF(x0, corsia.top(), max(x1 - x0, 2.0), corsia.height()), velo)
            if x1 - x0 > 40:
                pittore.setPen(COLORE_FERMO)
                pittore.drawText(QPointF(x0 + 3, corsia.bottom() - 4), "fermo")
        if basso < 0 < alto:
            zero = corsia.bottom() + basso / (alto - basso) * corsia.height()
            pittore.setPen(QPen(QColor(70, 70, 80), 1, Qt.PenStyle.DashLine))
            pittore.drawLine(QPointF(corsia.left(), zero), QPointF(corsia.right(), zero))
        for curva in dei_vettori.curve:
            # Un campione in più per lato: la curva arriva fino ai bordi della finestra.
            primo = max(int(np.searchsorted(curva.tempi_s, da)) - 1, 0)
            ultimo = min(int(np.searchsorted(curva.tempi_s, a, side="right")) + 1, len(curva.tempi_s))
            tempi, valori = curva.tempi_s[primo:ultimo], curva.valori[primo:ultimo]
            if len(tempi) < 2:
                continue
            intervalli = np.diff(tempi)
            positivi = intervalli[intervalli > 0]
            buchi = intervalli > BUCO_PERIODI * float(np.median(positivi)) if len(positivi) else None
            xs = self._x(np.asarray(tempi, dtype=np.float64), da, a)
            ys = corsia.bottom() - (valori - basso) / (alto - basso) * corsia.height()
            if curva is dei_vettori.curve[0] and dei_vettori.aree and basso < 0 < alto:
                self._disegna_aree(pittore, corsia, dei_vettori, tempi, xs, ys, basso, alto)
            colore = QColor(COLORI_FRECCE[curva.tipo])
            if dei_vettori.velata:
                colore.setAlpha(90)
            pittore.setPen(penna_sottile(colore))
            self._disegna_curva(pittore, xs, ys, corsia, buchi)
        if dei_vettori.segni:
            self._disegna_segni(pittore, corsia, dei_vettori, da, a, basso, alto)
        pittore.restore()

        pittore.setPen(QColor(200, 200, 200))
        pittore.drawText(QPointF(4, corsia.top() + 11), f"{alto:.3g}")
        pittore.drawText(QPointF(4, corsia.bottom() - 2), f"{basso:.3g}" if dei_vettori.con_segno else "0")
        titolo = f"{dei_vettori.titolo} ({dei_vettori.unita})"
        pittore.drawText(QPointF(corsia.left() + 6, corsia.top() + 12), titolo)
        x = corsia.left() + 10 + pittore.fontMetrics().horizontalAdvance(titolo)
        for curva in dei_vettori.curve:
            if curva.tipo.startswith((TIPO_MUSCOLO, TIPO_ANGOLO)):
                # Tante curve in una corsia: un trattino del loro colore, e il nome scritto in chiaro.
                pittore.setPen(
                    QPen(COLORI_FRECCE[curva.tipo], 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                )
                pittore.drawLine(QPointF(x + 2, corsia.top() + 8), QPointF(x + 12, corsia.top() + 8))
                pittore.setPen(QColor(200, 200, 200))
                x += 17
            else:
                pittore.setPen(COLORI_FRECCE[curva.tipo])
            pittore.drawText(QPointF(x, corsia.top() + 12), curva.nome)
            x += pittore.fontMetrics().horizontalAdvance(curva.nome) + 8

    def _disegna_segni(
        self,
        pittore: QPainter,
        corsia: QRectF,
        dei_vettori: CorsiaVettori,
        da: float,
        a: float,
        basso: float,
        alto: float,
    ) -> None:
        """I pallini sulle curve con la loro scritta: il massimo di un muscolo a ogni ciclo del passo.
        La scritta c'è solo se non finisce sopra quella di prima."""
        pittore.setRenderHint(QPainter.RenderHint.Antialiasing)
        occupato: list[QRectF] = []
        for istante, valore, testo, tipo in dei_vettori.segni:
            if not da <= istante <= a:
                continue
            x = self._x(istante, da, a)
            y = corsia.bottom() - (valore - basso) / (alto - basso) * corsia.height()
            colore = QColor(COLORI_FRECCE[tipo])
            if dei_vettori.velata:
                colore.setAlpha(90)
            pittore.setPen(QPen(QColor(28, 28, 34), 2))  # un anello del colore del fondo: stacca dalle curve
            pittore.setBrush(colore)
            pittore.drawEllipse(QPointF(x, y), 4.5, 4.5)
            larghezza = pittore.fontMetrics().horizontalAdvance(testo)
            posto = QRectF(x + 7, y - 5, larghezza + 2, 12)
            if posto.right() > corsia.right():
                posto.moveRight(x - 7)
            if posto.top() < corsia.top() + 16:  # sotto il titolo della corsia
                posto.moveTop(y + 6)
            if any(posto.intersects(altro) for altro in occupato):
                continue
            occupato.append(posto)
            pittore.setPen(QColor(215, 215, 215))
            pittore.drawText(posto, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, testo)
        pittore.setBrush(Qt.BrushStyle.NoBrush)

    @staticmethod
    def _disegna_aree(
        pittore: QPainter,
        corsia: QRectF,
        dei_vettori: CorsiaVettori,
        tempi: np.ndarray,
        xs: np.ndarray,
        ys: np.ndarray,
        basso: float,
        alto: float,
    ) -> None:
        """I tratti da colorare fra la curva e lo zero, dove la curva sta sotto: la frenata del piede in
        ogni impatto, con accanto quanto vale (se c'è posto: da lontano le scritte si toccherebbero)."""
        zero = corsia.bottom() + basso / (alto - basso) * corsia.height()
        colore = QColor(COLORI_FRECCE["fr"])
        pieno = QColor(colore)
        pieno.setAlpha(210)
        fine_scritta = -1e9
        for da_s, a_s, testo in dei_vettori.aree:
            dentro = np.flatnonzero((tempi >= da_s) & (tempi <= a_s) & np.isfinite(ys))
            if len(dentro) < 2:
                continue
            punti = [QPointF(float(xs[dentro[0]]), zero)]
            punti += [QPointF(float(xs[i]), max(float(ys[i]), zero)) for i in dentro]
            punti.append(QPointF(float(xs[dentro[-1]]), zero))
            pittore.setPen(Qt.PenStyle.NoPen)
            pittore.setBrush(pieno)
            pittore.drawPolygon(QPolygonF(punti))
            pittore.setBrush(Qt.BrushStyle.NoBrush)
            x = float(xs[dentro[-1]]) + 4
            if testo and x > fine_scritta + 6:
                pittore.setPen(colore.lighter(125))
                pittore.drawText(QPointF(x, min(zero + 13, corsia.bottom() - 2)), testo)
                fine_scritta = x + pittore.fontMetrics().horizontalAdvance(testo)

    @staticmethod
    def _disegna_buchi(pittore: QPainter, corsia: QRectF, tempi: np.ndarray, xs: np.ndarray) -> np.ndarray:
        """I campioni persi: velati in grigio, con la scritta se c'è posto. Ritorna dove la curva si
        interrompe (vero tra il campione i e il successivo): una linea dritta sopra un buco sembrerebbe un
        segnale senza picchi."""
        if len(tempi) < 3:
            return np.zeros(max(len(tempi) - 1, 0), dtype=bool)
        intervalli = np.diff(tempi)
        positivi = intervalli[intervalli > 0]
        buchi = intervalli > BUCO_PERIODI * float(np.median(positivi)) if len(positivi) else intervalli < 0
        pittore.setPen(Qt.PenStyle.NoPen)
        pittore.setBrush(COLORE_BUCO)
        for i in np.flatnonzero(buchi):
            riquadro = QRectF(xs[i], corsia.top(), xs[i + 1] - xs[i], corsia.height())
            pittore.drawRect(riquadro)
            if riquadro.width() > 60:
                pittore.setPen(QColor(170, 170, 170))
                pittore.drawText(riquadro, Qt.AlignmentFlag.AlignCenter, "dati persi")
                pittore.setPen(Qt.PenStyle.NoPen)
        pittore.setBrush(Qt.BrushStyle.NoBrush)
        return buchi

    @staticmethod
    def _disegna_curva(
        pittore: QPainter, xs: np.ndarray, ys: np.ndarray, corsia: QRectF, buchi: np.ndarray | None = None
    ) -> None:
        validi = np.isfinite(ys)
        if validi.sum() < 2:
            return
        colonne = int(corsia.width())
        if len(xs) > 3 * colonne:
            # Inviluppo: per ogni colonna di pixel il minimo e il massimo, così i picchi restano.
            gruppo = np.clip(((xs - corsia.left()) / corsia.width() * colonne).astype(int), 0, colonne - 1)
            gruppo, valori = gruppo[validi], ys[validi]
            if np.any(np.diff(gruppo) < 0):  # tempi non in ordine: le colonne si raggruppano lo stesso
                ordine = np.argsort(gruppo, kind="stable")
                gruppo, valori = gruppo[ordine], valori[ordine]
            inizi = np.flatnonzero(np.diff(gruppo, prepend=-1))  # dove comincia ogni colonna
            x = (corsia.left() + gruppo[inizi] + 0.5).tolist()
            minimi = np.minimum.reduceat(valori, inizi).tolist()
            massimi = np.maximum.reduceat(valori, inizi).tolist()
            pittore.drawLines([QLineF(c, m, c, M) for c, m, M in zip(x, minimi, massimi, strict=True)])
            return
        # Una spezzata per ogni tratto senza valori mancanti né campioni persi: i buchi restano buchi.
        rotture = np.zeros(len(xs), dtype=bool)
        rotture[~validi] = True
        if buchi is not None and len(buchi):
            rotture[1:][buchi] = True
        tagli = [0, *np.flatnonzero(rotture).tolist(), len(xs)]
        for inizio, fine in pairwise(tagli):
            # Un tratto comincia sulla rottura: se lì il valore manca, dal campione dopo.
            if inizio < fine and not validi[inizio]:
                inizio += 1
            if fine - inizio >= 2:
                pittore.drawPolyline(spezzata(xs[inizio:fine], ys[inizio:fine]))

    def estremi_della_scala(
        self, id_sorgente: str, canali: list[int], visibili: np.ndarray
    ) -> tuple[float, float]:
        """Dove va la curva in altezza: su tutta la registrazione (fissa) o sui valori visibili."""
        if self.scala == "fissa":
            chiave = (id_sorgente, tuple(canali), self.analisi.revisione, self.analisi.filtro_grafici_hz)
            if chiave not in self._scale_fisse:
                if len(self._scale_fisse) > 32:
                    self._scale_fisse.clear()  # revisioni vecchie
                tutti = self.analisi._valori_da_mostrare(id_sorgente)
                self._scale_fisse[chiave] = self._con_margine(tutti[:, canali] if len(tutti) else np.empty(0))
            return self._scale_fisse[chiave]
        return self._con_margine(visibili)

    @staticmethod
    def _con_margine(valori: np.ndarray) -> tuple[float, float]:
        finiti = valori[np.isfinite(valori)]
        basso, alto = (float(finiti.min()), float(finiti.max())) if finiti.size else (-1.0, 1.0)
        if alto - basso < 1e-12:
            basso, alto = basso - 1, alto + 1
        margine = 0.08 * (alto - basso)
        return basso - margine, alto + margine

    def _disegna_asse(self, pittore: QPainter, da: float, a: float) -> None:
        passo = next(p for p in (0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10) if (a - da) / p <= 12)
        basso = self.height() - ALTEZZA_ASSE
        pittore.setPen(QColor(150, 150, 150))
        for tacca in np.arange(np.ceil(da / passo) * passo, a + 1e-9, passo):
            tacca = round(float(tacca), 6) + 0.0  # niente "-0.0"
            x = self._x(tacca, da, a)
            pittore.drawLine(QPointF(x, basso), QPointF(x, basso + 4))
            pittore.drawText(
                QPointF(x + 2, self.height() - 4), f"{tacca:.2f} s" if passo < 0.1 else f"{tacca:.1f} s"
            )
        stato = self._stato_dell_asse()
        larghezza = pittore.fontMetrics().horizontalAdvance(stato)
        pittore.fillRect(
            QRectF(self.width() - larghezza - 12, basso + 1, larghezza + 12, ALTEZZA_ASSE - 1),
            QColor(18, 18, 22),
        )
        pittore.drawText(QPointF(self.width() - larghezza - 6, self.height() - 4), stato)

    def _disegna_linee(self, pittore: QPainter, da: float, a: float) -> None:
        alto, basso = 0.0, float(self.height() - ALTEZZA_ASSE)
        pittore.setPen(QPen(COLORE_EVENTO, 1, Qt.PenStyle.DotLine))
        libero_da = -1e9  # le etichette che non ci stanno si saltano: la linea resta
        for indice, etichetta in sorted(self.analisi.eventi()):
            t = self.analisi.tempo_frame_s(indice)
            if da <= t <= a:
                x = self._x(t, da, a)
                pittore.drawLine(QPointF(x, alto), QPointF(x, basso))
                if x >= libero_da:
                    pittore.drawText(QPointF(x + 2, basso - 3), etichetta)
                    libero_da = x + pittore.fontMetrics().horizontalAdvance(etichetta) + 6
        if self.punto_scelto is not None and self.punto_scelto[0] in self.analisi.sessione.sorgenti:
            id_sorgente, t_locale = self.punto_scelto
            master, _ = self.analisi.sessione.in_master(id_sorgente, t_locale)
            t = float(self.analisi.secondi_dal_primo_frame(master))
            if da <= t <= a:
                x = self._x(t, da, a)
                pittore.setPen(QPen(COLORE_SCELTO, 1.5))
                pittore.drawLine(QPointF(x, alto), QPointF(x, basso))
        x = self._x(self.analisi.tempo_frame_s(), da, a)
        pittore.setPen(QPen(COLORE_CURSORE, 1.5))
        pittore.drawLine(QPointF(x, alto), QPointF(x, basso))

    # ------------------------------------------------------------------- interazione

    def _corsia_in(self, y: float) -> tuple[QRectF, str, list[int]] | None:
        return next((c for c in self._corsie if c[0].top() <= y <= c[0].bottom()), None)

    def _ns_per_pixel(self) -> float:
        da, a = self._intervallo()
        return (a - da) * 1e9 / max(1, self.width() - MARGINE_SINISTRO - 8)

    def mousePressEvent(self, evento: QMouseEvent) -> None:
        corsia = self._corsia_in(evento.position().y())
        if (
            evento.button() != Qt.MouseButton.LeftButton
            or corsia is None
            or evento.position().x() < MARGINE_SINISTRO
        ):
            return
        self._premuto = (corsia[1], evento.position().x())

    def mouseMoveEvent(self, evento: QMouseEvent) -> None:
        if self._premuto is None:
            return
        id_sorgente, x = self._premuto
        spostato = evento.position().x() - x
        if self.scorrimento is None and abs(spostato) < SOGLIA_SCORRIMENTO_PX:
            return
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        self.scorrimento = (id_sorgente, round(spostato * self._ns_per_pixel()))
        self.update()

    def mouseReleaseEvent(self, evento: QMouseEvent) -> None:
        if evento.button() != Qt.MouseButton.LeftButton or self._premuto is None:
            return
        id_sorgente, x = self._premuto
        self._premuto = None
        if self.scorrimento is not None:
            _, spostamento = self.scorrimento
            self.scorrimento = None
            self.setCursor(Qt.CursorShape.CrossCursor)
            if spostamento and self.al_sposta is not None:
                self.al_sposta(id_sorgente, spostamento)
            self.update()
            return
        self.punto_scelto = (id_sorgente, self.analisi.campione_vicino(id_sorgente, self._secondi(x)))
        self.al_punto_scelto()
        self.update()

    def mouseDoubleClickEvent(self, evento: QMouseEvent) -> None:
        if evento.position().x() >= MARGINE_SINISTRO:
            self.al_vai(self.analisi.indice_del_tempo(self._secondi(evento.position().x())))

    def wheelEvent(self, evento: QWheelEvent) -> None:
        """Come sul video: la rotella scorre i frame, Ctrl+rotella cambia la finestra di tempo. Il
        touchpad manda frazioni di scatto: si sommano, e ogni scatto intero è un passo."""
        passi, self._rotella = passi_della_rotella(evento, self._rotella)
        if not passi:
            return
        if evento.modifiers() & Qt.KeyboardModifier.ControlModifier:
            # Su (passi negativi): finestra più stretta, si ingrandisce.
            self.cambia_finestra(int(np.sign(passi)))
        elif self.al_passo is not None:
            self.al_passo(passi)

    def cambia_finestra(self, verso: int) -> None:
        """Un passo nella scala delle finestre: negativo più stretta, positivo più larga."""
        attuale = min(range(len(FINESTRE)), key=lambda i: abs(FINESTRE[i] - self.mezza_finestra_s))
        self.imposta_finestra(FINESTRE[int(np.clip(attuale + verso, 0, len(FINESTRE) - 1))])

    def imposta_finestra(self, mezza_s: float) -> None:
        self.mezza_finestra_s = mezza_s
        QSettings().setValue("grafici/finestra", mezza_s)
        self.update()

    def imposta_scala(self, scala: str) -> None:
        self.scala = scala
        QSettings().setValue("grafici/scala", scala)
        self.update()

    def contextMenuEvent(self, evento: QContextMenuEvent) -> None:
        menu = QMenu(self)
        scala = menu.addMenu("Scala verticale")
        for chiave, testo in SCALE:
            voce = scala.addAction(testo)
            voce.setCheckable(True)
            voce.setChecked(chiave == self.scala)
            voce.triggered.connect(lambda _=False, c=chiave: self.imposta_scala(c))
        finestra = menu.addMenu("Finestra di tempo")
        for mezza in FINESTRE:
            voce = finestra.addAction(f"±{mezza:g} s")
            voce.setCheckable(True)
            voce.setChecked(mezza == self.mezza_finestra_s)
            voce.triggered.connect(lambda _=False, m=mezza: self.imposta_finestra(m))
        menu.exec(evento.globalPos())

    def canali_della_corsia_scelta(self) -> list[int]:
        """I canali disegnati nella corsia del punto scelto: per cercare il picco su di loro."""
        if self.punto_scelto is None:
            return []
        return [i for s, i in self.analisi.canali_visibili() if s == self.punto_scelto[0]]
