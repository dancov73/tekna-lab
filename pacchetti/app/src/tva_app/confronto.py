"""Due prove a confronto: la prova aperta (A) e un'altra sessione salvata (B), allineate su un evento.

B si apre solo per guardarla: non si modifica e non si salva. Le due prove si allineano su un istante
che hanno tutte e due (l'inizio, il via, il primo contatto destro o sinistro, un momento chiave con
lo stesso nome): spostandosi in A, B mostra lo stesso momento della sua corsa. I numeri si mettono
uno accanto all'altro (fotocellule, tempi di contatto e di volo, frequenza, le misure nel momento
allineato) e una misura si disegna con le due curve sovrapposte.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

from tva_app.controllo import Analisi
from tva_app.vista import Vista
from tva_core import etichetta_standard

COLORE_A, COLORE_B = QColor(255, 153, 0), QColor(79, 179, 240)
FINESTRA_S = 1.0
"""Il grafico mostra un secondo prima e uno dopo il momento corrente."""


@dataclass(frozen=True)
class RigaConfronto:
    nome: str
    a: float | None
    b: float | None
    unita: str
    decimali: int = 2

    def testo(self, valore: float | None) -> str:
        return "—" if valore is None else f"{valore:.{self.decimali}f} {self.unita}".strip()

    @property
    def differenza(self) -> str:
        if self.a is None or self.b is None:
            return ""
        differenza = self.a - self.b
        if abs(differenza) < 0.5 * 10**-self.decimali:
            return "0"  # niente «−0»
        return f"{differenza:+.{self.decimali}f}"


def _istante(analisi: Analisi, chiave: str) -> float | None:
    """L'istante (s della sessione) su cui allineare la prova."""
    if chiave == "inizio":
        return 0.0
    eventi = analisi.eventi_uniti()
    if chiave == "via":
        via = [e.t_s for e in eventi if e.etichetta == "via"]
        if via:
            return via[0]
        fotocellule = analisi.fotocellule()
        return analisi.porte(fotocellule[0])[0].secondi if fotocellule else None
    if chiave.startswith("momento:"):
        nome = chiave.removeprefix("momento:")
        return next((e.t_s for e in eventi if e.etichetta == nome), None)
    tipo, _, numero = chiave.rpartition(" ")
    istanti = sorted(e.t_s for e in eventi if etichetta_standard(e.etichetta) == tipo)
    n = int(numero) - 1
    return istanti[n] if 0 <= n < len(istanti) else None


def _statistiche(analisi: Analisi) -> dict[str, tuple[float | None, str, int]]:
    """Dagli appoggi segnati: contatti e voli medi, frequenza, quanti appoggi."""
    fasi = sorted(analisi.fasi_di_appoggio("eventi"), key=lambda f: f.inizio_s)
    risultato: dict[str, tuple[float | None, str, int]] = {}
    for lato in ("dx", "sx"):
        durate = [f.fine_s - f.inizio_s for f in fasi if f.lato == lato]
        risultato[f"contatto medio {lato}"] = (float(np.mean(durate)) * 1000 if durate else None, "ms", 0)
    voli = [b.inizio_s - a.fine_s for a, b in itertools.pairwise(fasi) if b.inizio_s > a.fine_s]
    risultato["volo medio"] = (float(np.mean(voli)) * 1000 if voli else None, "ms", 0)
    frequenza = (len(fasi) - 1) / (fasi[-1].inizio_s - fasi[0].inizio_s) if len(fasi) > 1 else None
    risultato["frequenza"] = (frequenza, "passi/s", 2)
    risultato["appoggi segnati"] = (float(len(fasi)) if fasi else None, "", 0)
    return risultato


def _valore_al_frame(analisi: Analisi, nome: str, indice: int) -> float | None:
    for riga, _tempo, valore, _unita, _provenienza in analisi.serie(nome):
        if riga == indice:
            return float(valore)
    return None


class Confronto:
    def __init__(self, a: Analisi, b: Analisi, percorso_b: Path):
        self.a, self.b, self.percorso_b = a, b, percorso_b
        scelte = self.scelte_allineamento()
        self.allineamento = next((c for c, _t in scelte if c == "via"), scelte[0][0])

    @property
    def nome_b(self) -> str:
        return self.percorso_b.name.removesuffix(".tva.json")

    def scelte_allineamento(self) -> list[tuple[str, str]]:
        """Gli istanti che hanno tutte e due le prove, per allinearle."""
        candidati = [("inizio", "l'inizio delle due sessioni"), ("via", "il via")]
        for tipo in ("contatto dx", "contatto sx"):
            candidati.append((f"{tipo} 1", f"il primo {tipo}"))
        nomi_b = {e.etichetta for e in self.b.eventi_uniti()}
        for evento in self.a.eventi_uniti():
            standard = etichetta_standard(evento.etichetta)
            contatto_o_stacco = standard.startswith(("contatto ", "stacco "))
            if evento.etichetta in nomi_b and evento.etichetta != "via" and not contatto_o_stacco:
                candidati.append((f"momento:{evento.etichetta}", f"«{evento.etichetta}»"))
        visti, scelte = set(), []
        for chiave, testo in candidati:
            if chiave in visti:
                continue
            visti.add(chiave)
            if _istante(self.a, chiave) is not None and _istante(self.b, chiave) is not None:
                scelte.append((chiave, testo))
        return scelte

    @property
    def scarto_s(self) -> float:
        """Di quanto il momento di B sta prima di quello di A: t_B = t_A − scarto."""
        istante_a, istante_b = _istante(self.a, self.allineamento), _istante(self.b, self.allineamento)
        return 0.0 if istante_a is None or istante_b is None else istante_a - istante_b

    def tempo_b(self, t_a: float | None = None) -> float:
        return (self.a.secondi_adesso() if t_a is None else t_a) - self.scarto_s

    def indice_b(self) -> tuple[int, bool]:
        """Il fotogramma di B nel momento corrente di A, e se B lo riprende."""
        t = self.tempo_b()
        camera = next(c for c in self.b.camere_nel_tempo() if c.id == self.b.id_video)
        return self.b.indice_dai_secondi_sessione(t), camera.copre(t)

    def righe(self) -> list[RigaConfronto]:
        righe = []
        porte_a = {p.nome: p for f in self.a.fotocellule()[:1] for p in self.a.porte(f) if p.nome != "via"}
        porte_b = {p.nome: p for f in self.b.fotocellule()[:1] for p in self.b.porte(f) if p.nome != "via"}
        for nome in sorted(set(porte_a) & set(porte_b), key=lambda n: porte_a[n].distanza_m):
            righe.append(
                RigaConfronto(f"{nome} (fotocellule)", porte_a[nome].tempo_s, porte_b[nome].tempo_s, "s")
            )
        stat_a, stat_b = _statistiche(self.a), _statistiche(self.b)
        for nome, (valore, unita, decimali) in stat_a.items():
            if valore is not None or stat_b[nome][0] is not None:
                righe.append(RigaConfronto(nome, valore, stat_b[nome][0], unita, decimali))
        indice_b, dentro = self.indice_b()
        for nome in self.misure_comuni():
            valore_a = _valore_al_frame(self.a, nome, self.a.indice)
            valore_b = _valore_al_frame(self.b, nome, indice_b) if dentro else None
            unita = next((u for _i, _t, _v, u, _p in self.a.serie(nome)), "")
            simbolo = {"gradi": "°", "m": "m"}.get(unita, unita)
            righe.append(
                RigaConfronto(f"{nome.removeprefix('misura: ')}, adesso", valore_a, valore_b, simbolo, 1)
            )
        return righe

    def misure_comuni(self) -> list[str]:
        return [n for n in self.a.nomi_misure() if n in set(self.b.nomi_misure())]

    def curva(self, analisi: Analisi, nome: str, scarto_s: float) -> tuple[np.ndarray, np.ndarray]:
        """La misura nel tempo della sessione di A (per B, spostata dello scarto)."""
        serie = analisi.serie(nome)
        if not serie:
            return np.zeros(0), np.zeros(0)
        secondi = analisi.secondi_dei_frame()
        indici = np.array([r[0] for r in serie])
        valori = np.array([r[2] for r in serie], dtype=float)
        return secondi[indici] + scarto_s, valori


class VistaB(Vista):
    """La prova B accanto alla A: si guarda, non si tocca. Rotella e zoom come sulla vista."""

    def __init__(self, analisi: Analisi, quarti: int):
        super().__init__(analisi, quarti, lambda *_: None)
        self.mostra_marker = self.mostra_altre_camere = False
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, evento: QMouseEvent) -> None:
        if evento.button() in (Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton) or (
            evento.button() == Qt.MouseButton.LeftButton and self.mano_di_passaggio
        ):
            super().mousePressEvent(evento)

    def mouseMoveEvent(self, evento: QMouseEvent) -> None:
        if self._trascinamento is not None:
            super().mouseMoveEvent(evento)

    def _disegna_cornice(self, pittore: QPainter) -> None:
        super()._disegna_cornice(pittore)
        pittore.setPen(QPen(COLORE_B, 3))
        pittore.setBrush(Qt.BrushStyle.NoBrush)
        pittore.drawRect(QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5))


class GraficoConfronto(QWidget):
    """Una misura di A e di B, un secondo prima e uno dopo il momento corrente, sovrapposte."""

    def __init__(self, confronto_di: Callable[[], Confronto | None]):
        super().__init__()
        self.confronto_di = confronto_di
        self.misura: str | None = None
        self.setMinimumHeight(170)

    def paintEvent(self, _evento: QPaintEvent) -> None:
        pittore = QPainter(self)
        pittore.setRenderHint(QPainter.RenderHint.Antialiasing)
        pittore.fillRect(self.rect(), QColor(22, 22, 22))
        carattere = QFont(self.font())
        carattere.setPixelSize(11)
        pittore.setFont(carattere)
        confronto = self.confronto_di()
        area = QRectF(self.rect()).adjusted(34, 10, -8, -18)
        if confronto is None or self.misura is None:
            pittore.setPen(QColor(150, 150, 150))
            pittore.drawText(
                self.rect(), Qt.AlignmentFlag.AlignCenter, "scegli una misura che hanno tutte e due"
            )
            return
        adesso = confronto.a.secondi_adesso()
        curve = [
            (confronto.curva(confronto.a, self.misura, 0.0), COLORE_A),
            (confronto.curva(confronto.b, self.misura, confronto.scarto_s), COLORE_B),
        ]
        dentro = [v[(t >= adesso - FINESTRA_S) & (t <= adesso + FINESTRA_S)] for (t, v), _c in curve]
        tutti = np.concatenate([d for d in dentro if len(d)]) if any(len(d) for d in dentro) else np.zeros(0)
        if not len(tutti):
            pittore.setPen(QColor(150, 150, 150))
            pittore.drawText(
                self.rect(), Qt.AlignmentFlag.AlignCenter, "nessun valore vicino a questo momento"
            )
            return
        basso, alto = float(np.min(tutti)), float(np.max(tutti))
        margine = max(alto - basso, 1e-6) * 0.1
        basso, alto = basso - margine, alto + margine

        def punto(t: float, v: float) -> QPointF:
            x = area.left() + (t - adesso + FINESTRA_S) / (2 * FINESTRA_S) * area.width()
            return QPointF(x, area.bottom() - (v - basso) / (alto - basso) * area.height())

        pittore.setPen(QColor(110, 110, 110))
        for valore in (basso + margine, alto - margine):
            pittore.drawText(QPointF(2, punto(adesso, valore).y() + 4), f"{valore:.0f}")
        for (tempi, valori), colore in curve:
            pittore.setPen(QPen(colore, 2))
            precedente = None
            for t, v in zip(tempi, valori, strict=True):
                if not adesso - FINESTRA_S - 0.1 <= t <= adesso + FINESTRA_S + 0.1:
                    precedente = None
                    continue
                attuale = punto(float(t), float(v))
                if precedente is not None:
                    pittore.drawLine(precedente, attuale)
                pittore.drawEllipse(attuale, 2, 2)
                precedente = attuale
        pittore.setPen(QPen(QColor(237, 237, 237), 1.5))
        pittore.drawLine(QPointF(area.center().x(), area.top()), QPointF(area.center().x(), area.bottom()))
        pittore.setPen(QColor(150, 150, 150))
        pittore.drawText(QPointF(area.left(), self.height() - 4), "−1 s")
        pittore.drawText(QPointF(area.right() - 24, self.height() - 4), "+1 s")
