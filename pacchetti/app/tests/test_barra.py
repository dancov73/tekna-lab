"""La barra in alto a ogni larghezza: i passi si leggono sempre per intero, il resto si stringe."""

import os
import time
from itertools import pairwise
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication

from tva_app.barra import NOME_MINIMO, SOLO_IL_PALLINO, TIPO_IN_ICONA
from tva_app.finestra import Finestra
from tva_app.tema import applica_tema

FILE = "Prova 2 atleta A <60> metri.tva.json"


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


@pytest.fixture
def finestra(con_il_tema, video_di_prova, tmp_path):
    QSettings().clear()
    finestra = Finestra(cartella_proxy=tmp_path / "proxy")
    finestra.show()
    finestra.apri_video(video_di_prova, chiedi=False)
    finestra._cambia_tipo("corsa")  # «Corsa libera o lanciata»: il nome più lungo
    finestra.analisi.percorso_sessione = Path(tmp_path / FILE)
    finestra._aggiorna_titolo()
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def _larga(finestra, larghezza: int):
    finestra.resize(larghezza, 700)
    fine = time.monotonic() + 0.15
    while time.monotonic() < fine:
        QApplication.processEvents()
    assert finestra.width() == finestra.barra_alta.width() == larghezza
    return finestra.barra_alta


def _in_icona(pulsante) -> bool:
    return pulsante.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly


@pytest.mark.parametrize("larghezza", [1900, 1600, 1366, 1280, 1220, 1150, 1085])
def test_i_passi_si_leggono_sempre(finestra, larghezza):
    barra = _larga(finestra, larghezza)
    for passo in barra.passi:
        assert passo.width() >= passo.sizeHint().width(), passo.text()
    in_fila = [barra.nome, barra.tipo, *barra.passi, *barra.in_icona, finestra.pulsante_esporta]
    for prima, dopo in pairwise(in_fila):
        assert prima.geometry().right() < dopo.geometry().left()
    assert finestra.pulsante_esporta.geometry().right() < larghezza


def test_prima_le_icone_poi_il_nome_poi_il_tipo(finestra):
    """Larga: tutto scritto. Su un portatile: due comandi in icona e il nome del lavoro accorciato. Nella
    finestra più piccola: il tipo in icona e del nome il pallino. Riallargando torna com'era."""
    barra, comandi = _larga(finestra, 1900), finestra.barra_alta.in_icona
    assert not barra.stretta and not any(_in_icona(c) for c in comandi)
    intero = barra.nome.width()
    assert intero == barra.nome.sizeHint().width() and barra.nome.text().endswith("&lt;60&gt; metri.tva.json")

    _larga(finestra, 1366)
    assert all(_in_icona(c) and not c.icon().isNull() for c in comandi) and not _in_icona(barra.tipo)
    assert barra.tipo.width() == barra.tipo.sizeHint().width()
    assert NOME_MINIMO <= barra.nome.width() <= intero

    _larga(finestra, 1085)
    assert _in_icona(barra.tipo) and barra.tipo.width() == TIPO_IN_ICONA and not barra.tipo.icon().isNull()
    assert SOLO_IL_PALLINO <= barra.nome.width() < intero and "metri" not in barra.nome.text()

    _larga(finestra, 1900)
    assert not barra.stretta and not barra.fitti and not _in_icona(barra.tipo)
    assert barra.nome.width() == intero and not any(_in_icona(c) for c in comandi)


def test_il_nome_e_il_tipo_nuovi_prendono_subito_il_loro_posto(finestra):
    barra = _larga(finestra, 1900)
    prima = barra.nome.width()
    finestra.analisi.percorso_sessione = Path("A.tva.json")
    finestra._aggiorna_titolo()
    assert barra.nome.width() == barra.nome.sizeHint().width() < prima
    assert "A.tva.json" in barra.nome.text()
    largo = barra.tipo.width()
    finestra._cambia_tipo("ostacoli")
    assert barra.tipo.width() == barra.tipo.sizeHint().width() < largo


def test_quello_che_diventa_icona_dice_il_suo_nome(finestra):
    scena, salva = finestra.barra_alta.in_icona
    assert scena.toolTip().startswith("Scena a parte") and salva.toolTip().startswith("Salva")
    assert finestra.pulsante_tipo.toolTip().startswith("Corsa libera o lanciata")
    assert not finestra.azioni_file["Salva sessione"].isIconVisibleInMenu()  # il menu resta com'era
