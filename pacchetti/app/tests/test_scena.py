"""La scena su un'altra finestra: il video e gli strumenti si staccano dai comandi e tornano."""

import importlib.util
import os
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tva_app.controllo import Analisi
from tva_app.finestra import ALTEZZA_SEGNAPOSTO, Finestra
from tva_io import importa_segnale, leggi_anteprima, proponi_mappa
from tva_io.sintetici import genera_video

_spec = importlib.util.spec_from_file_location("finti_scena", Path(__file__).with_name("conftest.py"))
finti = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(finti)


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
    QSettings().remove("scena")
    analisi = Analisi.da_video(video_di_prova, **cache)
    finestra = Finestra(analisi, cartella_proxy=tmp_path / "proxy")
    finestra.resize(1400, 850)
    finestra.show()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def _sensore(analisi, tmp_path):
    righe = ["t (s),ax (g),ay (g),az (g)"] + [f"{i / 200:.3f},0.5,0,1.3" for i in range(200)]
    file = tmp_path / "imu.csv"
    file.write_text("\n".join(righe) + "\n")
    analisi.aggiungi_segnale(importa_segnale(file, proponi_mappa(leggi_anteprima(file)), "imu").sorgente)


def test_senza_una_prova_aperta_la_scena_non_si_stacca(applicazione):
    vuota = Finestra()
    assert not vuota.azione_scena.isEnabled() and vuota.finestra_scena is None
    vuota.close()


def test_la_scena_si_stacca_su_un_altra_finestra_e_torna(finestra):
    assert finestra.azione_scena.isEnabled() and not finestra.scena_staccata
    assert finestra.viste.window() is finestra and finestra.divisore.indexOf(finestra.viste) == 0

    finestra.azione_scena.trigger()
    scena = finestra.finestra_scena
    assert finestra.scena_staccata and scena.isVisible() and scena.windowTitle() == "Tekna Lab — scena"
    # Il video e gli strumenti sono là; qui, al loro posto, una riga che lo dice.
    assert finestra.viste.window() is scena and finestra.barra_strumenti.window() is scena
    assert finestra.vista.window() is scena and finestra.vista.isVisible()
    assert finestra.divisore.indexOf(finestra.segnaposto_scena) == 0 and finestra.segnaposto_scena.isVisible()
    assert finestra.divisore.indexOf(finestra.viste) == -1

    # Si lavora come sempre: i fotogrammi, i tasti con la finestra della scena davanti, la riga in fondo.
    finestra._vai(10)
    assert "frame 11 /" in scena.posizione.text()
    QTest.keyClick(scena, Qt.Key.Key_Right)
    assert finestra.analisi.indice == 11 and "frame 12 /" in scena.posizione.text()
    QTest.keyClick(scena, Qt.Key.Key_Left, Qt.KeyboardModifier.ShiftModifier)
    assert finestra.analisi.indice == 1
    scena.play.click()
    assert scena.play.text() == "⏸" == finestra.pulsante_play.text()
    scena.play.click()
    assert scena.play.text() == "▶"

    # Chiudere la finestra della scena la riporta qui, com'era.
    scena.close()
    assert not finestra.scena_staccata and not scena.isVisible() and not finestra.azione_scena.isChecked()
    assert finestra.viste.window() is finestra and finestra.divisore.indexOf(finestra.viste) == 0
    assert finestra.barra_strumenti.window() is finestra and finestra.segnaposto_scena is None
    assert finestra.vista.isVisible()

    # Di nuovo staccata: è la stessa finestra, e si riporta anche dal pulsante in fondo o da qui.
    finestra.azione_scena.trigger()
    assert finestra.finestra_scena is scena and scena.isVisible() and finestra.vista.window() is scena
    scena.riporta.click()
    assert not finestra.scena_staccata and finestra.vista.window() is finestra


def test_con_la_scena_staccata_i_grafici_prendono_il_posto_del_video(finestra, tmp_path):
    _sensore(finestra.analisi, tmp_path)
    finestra._aggiorna()
    assert _attendi(finestra.grafici.isVisible)
    video, grafici = finestra.divisore.sizes()[:2]
    assert video > grafici  # di solito il video ha più posto dei grafici
    finestra.azione_scena.trigger()
    segnaposto, grafici_dopo = finestra.divisore.sizes()[:2]
    assert segnaposto <= ALTEZZA_SEGNAPOSTO + 20 and grafici_dopo > grafici + video // 2
    finestra.azione_scena.trigger()
    video_dopo, grafici_tornati = finestra.divisore.sizes()[:2]
    assert video_dopo > grafici_tornati


def test_cambiando_camera_la_scena_resta_sull_altra_finestra(finestra, tmp_path):
    finestra.azione_scena.trigger()
    scena = finestra.finestra_scena
    prima = finestra.vista
    altra = genera_video(tmp_path / "altra.mp4", [i * 3000 for i in range(20)], larghezza=320, altezza=180)
    seconda = finestra.analisi.aggiungi_video(altra)
    finestra._mostra_camera(seconda)
    assert _attendi(lambda: finestra.vista.tap_possibile)
    # La finestra si è ricostruita: la vista nuova è nella scena, quella di prima non c'è più.
    assert finestra.vista is not prima and finestra.scena_staccata and scena.isVisible()
    assert finestra.vista.window() is scena and finestra.barra_strumenti.window() is scena
    assert finestra.divisore.indexOf(finestra.segnaposto_scena) == 0
    finestra.azione_scena.trigger()
    assert finestra.vista.window() is finestra and finestra.divisore.indexOf(finestra.viste) == 0


def test_chiudendo_il_programma_la_scena_non_resta_aperta(finestra):
    finestra.azione_scena.trigger()
    scena = finestra.finestra_scena
    finestra.analisi.modificata = False
    finestra.close()
    assert not scena.isVisible() and not finestra.scena_staccata
