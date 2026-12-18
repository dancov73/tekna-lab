"""Un portatile con Windows al 150% dà al programma 1280 × 640 punti (scelte AY1 e AZ1 dell'utente del
18/12/2026): la prima pagina ci sta senza scorrere, il pannello di destra parte a 400 punti e in ogni passo,
in ogni scheda, niente vi si taglia."""

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QSettings
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QComboBox,
    QLabel,
    QLineEdit,
    QScrollArea,
    QTabBar,
    QTabWidget,
    QWidget,
)

import tva_app.finestra as modulo_finestra
from tva_app.benvenuto import Benvenuto
from tva_app.finestra import LARGHEZZA_PANNELLO, PASSI, Finestra
from tva_app.piani import aggiungi_riferimento
from tva_app.tema import applica_tema
from tva_core import Piano

PORTATILE = (1280, 640)
"""Un 1920 × 1080 con le scritte al 150%, tolte la barra delle applicazioni e quella del titolo."""


@pytest.fixture(scope="module")
def con_il_tema(tmp_path_factory):
    """Le misure dei testi sono quelle vere solo con il carattere e lo stile del programma."""
    applicazione = QApplication.instance() or QApplication([])
    QApplication.setOrganizationName("tva-test")
    QSettings.setPath(
        QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path_factory.mktemp("qt"))
    )
    stile, tavolozza, carattere = applicazione.style().name(), applicazione.palette(), applicazione.font()
    applica_tema(applicazione)
    yield
    applicazione.setStyleSheet("")
    applicazione.setStyle(stile)
    applicazione.setPalette(tavolozza)
    applicazione.setFont(carattere)


def _gira(secondi: float = 0.1) -> None:
    fine = time.monotonic() + secondi
    while time.monotonic() < fine:
        QApplication.processEvents()


def _apri(tmp_path, video=None, larghezza_altezza=PORTATILE) -> Finestra:
    QSettings().clear()
    finestra = Finestra(cartella_proxy=tmp_path / "proxy", cartella_libreria=tmp_path / "libreria")
    finestra.resize(*larghezza_altezza)
    finestra.show()
    if video is not None:
        finestra.apri_video(video, chiedi=False)
        finestra._cambia_tipo("corsa")
    _gira()
    return finestra


@pytest.fixture
def finestra(con_il_tema, video_di_prova, tmp_path):
    finestra = _apri(tmp_path, video_di_prova)
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def _tagli(pannello: QWidget) -> list[str]:
    """Le scritte, i pulsanti e i campi che escono dal posto che hanno, o che vi stanno stretti."""
    trovati = []
    for widget in pannello.findChildren(QWidget):
        if not widget.isVisible() or widget.width() <= 0 or isinstance(widget.parentWidget(), QTabBar):
            continue
        if not isinstance(widget, QLabel | QAbstractButton | QLineEdit | QComboBox):
            continue
        testo = widget.text() if isinstance(widget, QLabel | QAbstractButton | QLineEdit) else ""
        nome = f"{type(widget).__name__} «{testo[:40]}»"
        # Fuori: più largo del posto che gli lascia il suo contenitore (una pagina che sborda).
        sinistra = widget.mapTo(pannello, QPoint(0, 0)).x()
        visibile = widget.width()
        sopra = widget.parentWidget()
        while sopra is not None and sopra is not pannello:
            inizio = sopra.mapTo(pannello, QPoint(0, 0)).x()
            visibile = min(visibile, inizio + sopra.width() - sinistra)
            sopra = sopra.parentWidget()
        visibile = min(visibile, pannello.width() - sinistra)
        if visibile < widget.width() - 2:
            trovati.append(f"fuori di {widget.width() - visibile}: {nome}")
            continue
        # Stretto: una scritta che non va a capo, o un pulsante, più corto del suo testo.
        scritta = isinstance(widget, QLabel) and not widget.wordWrap() and testo
        if scritta or (isinstance(widget, QAbstractButton) and len(testo) > 1):
            manca = widget.sizeHint().width() - widget.width()
        elif isinstance(widget, QLineEdit) and testo:
            manca = widget.fontMetrics().horizontalAdvance(testo) + 12 - widget.width()
        else:
            manca = 0
        if manca > 2:
            trovati.append(f"stretto di {manca}: {nome}")
    return trovati


def test_su_un_portatile_il_pannello_parte_stretto_e_il_video_prende_il_resto(finestra):
    assert finestra.pannello_dei_passi.width() == LARGHEZZA_PANNELLO
    assert finestra.lati.sizes()[0] > 2 * LARGHEZZA_PANNELLO
    # Il bordo si trascina ancora: più largo sì, più stretto no.
    finestra.lati.setSizes([400, 800])
    _gira()
    assert finestra.pannello_dei_passi.width() > LARGHEZZA_PANNELLO
    finestra.lati.setSizes([1200, 100])
    _gira()
    assert finestra.pannello_dei_passi.width() == LARGHEZZA_PANNELLO


def test_su_uno_schermo_grande_il_pannello_e_largo_quanto_chiede(
    con_il_tema, video_di_prova, tmp_path, monkeypatch
):
    monkeypatch.setattr(modulo_finestra, "schermo_piccolo", lambda finestra: False)
    finestra = _apri(tmp_path, video_di_prova, (1600, 960))
    try:
        assert finestra.pannello_dei_passi.width() > LARGHEZZA_PANNELLO
    finally:
        finestra.analisi.modificata = False
        finestra.close()


def test_nel_pannello_stretto_non_si_taglia_niente(finestra):
    for nome, (x, y) in (("A0", (0, 0)), ("A1", (0, 1)), ("B1", (-12.5, 1)), ("Paletto", (6, 2))):
        aggiungi_riferimento(finestra.analisi, Piano.MOTO, nome, x, y)
    tagli = []
    for chiave, *_ in PASSI:
        finestra._scegli_passo(chiave)
        finestra._aggiorna()
        _gira(0.05)
        pagina = finestra.pagine.currentWidget()
        schede = pagina if isinstance(pagina, QTabWidget) else None
        for indice in range(schede.count() if schede is not None else 1):
            dove = chiave
            if schede is not None:
                schede.setTabVisible(indice, True)  # anche le schede che questo tipo non mostra
                schede.setCurrentIndex(indice)
                _gira(0.05)
                dove = f"{chiave} · {schede.tabText(indice)}"
            tagli += [f"{dove}: {taglio}" for taglio in _tagli(finestra.pannello_dei_passi)]
    assert finestra.pannello_dei_passi.width() == LARGHEZZA_PANNELLO
    assert tagli == []


def test_la_prima_pagina_sta_tutta_in_un_portatile(con_il_tema, tmp_path):
    finestra = _apri(tmp_path)
    try:
        pagina = finestra.centralWidget()
        assert isinstance(pagina, Benvenuto)
        area = pagina.findChild(QScrollArea)
        assert area.verticalScrollBar().maximum() == 0 and area.horizontalScrollBar().maximum() == 0
        # Un gruppo corto va accanto a quello prima, se nella riga c'è posto: «Senza un tipo» accanto a
        # «Corpo e posizione»; «Lanci» no, perché accanto a «Salti» non ci sta.
        tessere = pagina.tessere
        assert tessere["libera"].y() == tessere["bici"].y() > tessere["giavellotto"].y()
        assert tessere["libera"].x() > tessere["posturale"].x()
        assert tessere["giavellotto"].y() > tessere["alto"].y()
        assert all(not tessera.visibleRegion().isEmpty() for tessera in tessere.values())
    finally:
        finestra.close()
