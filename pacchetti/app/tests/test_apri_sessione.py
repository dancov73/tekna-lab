"""Aprire una sessione quando qualcosa non è più al suo posto: il video spostato, un file che non si legge."""

import os
import shutil
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from tva_app.controllo import Analisi
from tva_app.finestra import Finestra


@pytest.fixture(scope="module")
def applicazione(tmp_path_factory):
    applicazione = QApplication.instance() or QApplication([])
    QApplication.setOrganizationName("tva-test")
    QSettings.setPath(
        QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path_factory.mktemp("qt"))
    )
    QSettings().clear()
    return applicazione


def _attendi(condizione, secondi=10.0):
    fine = time.monotonic() + secondi
    while time.monotonic() < fine:
        QApplication.processEvents()
        if condizione():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def sessione(video_di_prova, cache, tmp_path, monkeypatch):
    """Una sessione salvata con un punto segnato; la memoria dei tempi del video è quella della prova."""
    monkeypatch.setattr("tva_io.sessione.cartella_cache_predefinita", lambda: cache["cartella_cache"])
    analisi = Analisi.da_video(video_di_prova, **cache)
    analisi.punto_corrente = "anca dx"
    analisi.tocca(100.0, 60.0)
    return analisi.salva(tmp_path / "prova.tva.json")


@pytest.fixture
def finestra(applicazione, tmp_path):
    QSettings().setValue("vista/passo", "segna")
    finestra = Finestra(None, cartella_proxy=tmp_path / "proxy")
    finestra.resize(1200, 700)
    finestra.show()
    yield finestra
    if finestra.analisi is not None:
        finestra.analisi.modificata = False
    finestra.close()


@pytest.fixture
def avvisi(monkeypatch):
    avvisi = []
    monkeypatch.setattr(
        QMessageBox, "warning", lambda _genitore, _titolo, testo, *_a, **_k: avvisi.append(testo)
    )
    return avvisi


def test_una_sessione_a_posto_si_apre_senza_domande(finestra, sessione, avvisi, monkeypatch):
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_a, **_k: pytest.fail("non deve chiedere"))
    finestra.apri_sessione_da_file(sessione)
    assert finestra.analisi is not None and [p.punto for p in finestra.analisi.punti_nel_frame()] == [
        "anca dx"
    ]
    assert avvisi == []


def test_il_video_spostato_si_chiede_dov_e(finestra, sessione, avvisi, video_di_prova, tmp_path, monkeypatch):
    nuovo = tmp_path / "altrove" / "spostato.mp4"
    nuovo.parent.mkdir()
    shutil.move(video_di_prova, nuovo)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_a, **_k: (str(nuovo), ""))
    finestra.apri_sessione_da_file(sessione)
    assert len(avvisi) == 1 and "non trovato" in avvisi[0] and "Indica dove si trova" in avvisi[0]
    analisi = finestra.analisi
    assert analisi is not None and analisi.sorgente.percorso == nuovo.resolve()
    assert _attendi(lambda: finestra.vista.tap_possibile)  # il video si vede


def test_chi_non_lo_ricollega_apre_lo_stesso_e_lo_sa(finestra, sessione, avvisi, video_di_prova, monkeypatch):
    video_di_prova.unlink()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_a, **_k: ("", ""))
    analisi = finestra._leggi_sessione(sessione)
    assert len(avvisi) == 1  # chiesto una volta, non all'infinito
    assert analisi is not None and [p.punto for p in analisi.punti_nel_frame()] == ["anca dx"]
    assert "Manca il file di un video" in finestra.statusBar().currentMessage()


def test_scelto_il_file_sbagliato_e_poi_rinunciato_si_apre_senza(
    finestra, sessione, avvisi, video_di_prova, tmp_path, monkeypatch
):
    sbagliato = tmp_path / "un altro video.mp4"
    sbagliato.write_bytes(b"non e' quel video")
    risposte = [(str(sbagliato), ""), ("", "")]
    monkeypatch.setattr(
        QFileDialog, "getOpenFileName", lambda *_a, **_k: risposte.pop(0) if risposte else ("", "")
    )
    video_di_prova.unlink()
    analisi = finestra._leggi_sessione(sessione)
    assert analisi is not None and not risposte


def test_un_file_che_non_e_una_sessione_si_dice(finestra, avvisi, tmp_path):
    rotto = tmp_path / "rotta.tva.json"
    rotto.write_text('{"non": "è una sessione"', encoding="utf-8")
    finestra.apri_sessione_da_file(rotto)
    assert finestra.analisi is None
    assert len(avvisi) == 1 and "non si apre" in avvisi[0] and "rotta.tva.json" in avvisi[0]

    altro = tmp_path / "altro.tva.json"
    altro.write_text('{"un": "json qualsiasi"}', encoding="utf-8")
    finestra.apri_sessione_da_file(altro)
    assert finestra.analisi is None and len(avvisi) == 2
