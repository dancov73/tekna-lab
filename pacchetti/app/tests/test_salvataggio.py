"""Quando la sessione non si riesce a scrivere: lo si dice, e la finestra non si chiude con il lavoro."""

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QMessageBox

from tva_app import controllo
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
def finestra(applicazione, video_di_prova, cache, tmp_path):
    QSettings().setValue("vista/passo", "segna")
    analisi = Analisi.da_video(video_di_prova, **cache)
    analisi.salva(tmp_path / "prova.tva.json")
    finestra = Finestra(analisi, cartella_proxy=tmp_path / "proxy")
    finestra.resize(1200, 700)
    finestra.show()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


@pytest.fixture
def avvisi(monkeypatch):
    avvisi = []
    monkeypatch.setattr(
        QMessageBox, "warning", lambda _genitore, titolo, testo, *_a, **_k: avvisi.append(testo)
    )
    return avvisi


def _file_occupato(*_argomenti, **_parole):
    raise PermissionError(13, "il file è usato da un altro processo")


def test_un_salvataggio_fallito_si_dice_e_le_modifiche_restano(finestra, avvisi, monkeypatch, tmp_path):
    analisi, sessione = finestra.analisi, tmp_path / "prova.tva.json"
    prima = sessione.read_text(encoding="utf-8")
    finestra._tap(100, 60)
    assert analisi.modificata
    monkeypatch.setattr(controllo, "salva_sessione", _file_occupato)
    assert not finestra._salva()
    assert len(avvisi) == 1 and "non si è salvata" in avvisi[0] and "prova.tva.json" in avvisi[0]
    assert "un altro processo" in avvisi[0] and "Salva sessione con nome" in avvisi[0]
    assert analisi.modificata and sessione.read_text(encoding="utf-8") == prima
    assert "Salvata" not in finestra.statusBar().currentMessage()

    # Tornato libero il file, il salvataggio riesce.
    monkeypatch.undo()
    assert finestra._salva() and not analisi.modificata
    assert sessione.read_text(encoding="utf-8") != prima


def test_chiudendo_un_salvataggio_fallito_tiene_aperta_la_finestra(finestra, avvisi, monkeypatch):
    finestra._tap(100, 60)
    monkeypatch.setattr(QMessageBox, "question", lambda *_a, **_k: QMessageBox.StandardButton.Save)
    monkeypatch.setattr(controllo, "salva_sessione", _file_occupato)
    assert not finestra.close()  # «Salva» non è riuscito: non si chiude
    assert finestra.isVisible() and finestra.analisi.modificata and len(avvisi) == 1


def test_un_errore_qualsiasi_mentre_si_chiude_non_chiude(finestra, monkeypatch):
    finestra._tap(100, 60)

    def rotto(_finestra):
        raise RuntimeError("un errore che nessuno aveva previsto")

    monkeypatch.setattr(Finestra, "_conferma_chiusura", rotto)
    with pytest.raises(RuntimeError, match="nessuno aveva previsto"):
        finestra.close()
    assert finestra.isVisible() and finestra.analisi.modificata
    monkeypatch.undo()  # la chiusura alla fine della prova torna quella vera
