"""Il ritaglio delle tracce, nella finestra: il pannello «Ritaglia» del passo Sincronizza, «Comincia qui»
e «Finisci qui», le maniglie delle corsie, «Rimetti tutto», annulla."""

import importlib.util
import os
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tva_app.finestra import Finestra

_spec = importlib.util.spec_from_file_location(
    "finti_ritaglio_finestra", Path(__file__).with_name("conftest.py")
)
finti = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(finti)

PIEDE = "imu-piede dx"
FRAME = int(
    (finti.PARTENZA_DEL_PIEDE_S + (finti.PASSI_DEL_PIEDE + 1) * finti.PASSO_DEL_PIEDE_S) * finti.FPS_PIEDE
)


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
def finestra(applicazione, tmp_path):
    QSettings().clear()
    QSettings().setValue("vista/passo", "sincronizza")
    scena = finti.scena_del_piede(tmp_path)
    finestra = Finestra(scena.analisi, cartella_proxy=tmp_path / "proxy")
    finestra.resize(1400, 850)
    finestra.show()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    finestra.scena = scena
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def _al_frame(finestra, indice: int) -> None:
    finestra._vai(indice)
    assert _attendi(lambda: finestra.vista.tap_possibile and finestra.vista.indice_immagine == indice)


def _corsia(pannello, id_sorgente: str) -> float:
    """La y a metà della corsia di una traccia."""
    return next(y + h / 2 for traccia, y, h in pannello.corsie._posti() if traccia.id == id_sorgente)


def test_il_pannello_ritaglia_nel_passo_sincronizza(finestra):
    analisi, scena = finestra.analisi, finestra.scena
    # Chiuso finché non lo si apre dal passo Sincronizza; negli altri passi non si vede.
    assert not finestra.pannello_ritaglio.isVisible() and not finestra.pulsante_ritaglio.isChecked()
    assert "Nessun ritaglio" in finestra.testo_ritaglio.text()
    finestra.pulsante_ritaglio.click()
    pannello = finestra.pannello_ritaglio
    assert pannello.isVisible() and not pannello.rimetti.isEnabled()
    assert [t.tipo for t, _ in pannello.corsie.corsie()] == ["camera", "sensore"]
    finestra._scegli_passo("segna")
    assert not finestra.pannello_ritaglio.isVisible()
    finestra._scegli_passo("sincronizza")
    assert finestra.pannello_ritaglio.isVisible()

    # Il video comincia due secondi troppo presto: scelto «video», «Comincia qui».
    _al_frame(finestra, scena.frame(2.0))
    pannello.scelta.button(1).click()
    assert pannello.cosa() == "video"
    pannello.comincia.click()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    pannello = finestra.pannello_ritaglio  # la finestra si è ricostruita sulle tracce nuove
    assert analisi.n_frame == FRAME - scena.frame(2.0) and analisi.indice == 0
    assert finestra.cursore._massimo == analisi.n_frame - 1
    assert pannello.isVisible() and pannello.cosa() == "video" and pannello.rimetti.isEnabled()
    assert pannello.riassunto.text() == "Lavori su 5.5 s di video e 7.5 s di sensori"
    assert "5.5 s di video" in finestra.testo_ritaglio.text()
    assert "comincia da qui" in finestra.statusBar().currentMessage()
    assert "restano da parte" in finestra.statusBar().currentMessage()  # i punti dei frame tagliati
    assert len(analisi.segnale(PIEDE)) == FRAME  # i sensori no
    # Il video scorre sulla parte tenuta, dal suo primo fotogramma.
    _al_frame(finestra, 10)
    assert finestra.vista.indice_immagine == 10
    assert not pannello.corsie.grab().toImage().isNull()
    finestra._registra_storia()  # fra un ritaglio e l'altro passa del tempo: ognuno è un passo da annullare

    # «Finisci qui» per tutte le tracce, a 3 s dal nuovo inizio.
    _al_frame(finestra, scena.frame(3.0))
    pannello.scelta.button(0).click()
    pannello.finisci.click()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    assert analisi.n_frame == scena.frame(3.0) + 1 and len(analisi.segnale(PIEDE)) == scena.frame(5.0) + 1
    assert analisi.indice == analisi.n_frame - 1

    # Annulla riporta il ritaglio di prima, con la finestra rifatta; «Rimetti tutto» le registrazioni intere.
    finestra._annulla()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    assert analisi.n_frame == FRAME - scena.frame(2.0) and len(analisi.segnale(PIEDE)) == FRAME
    finestra.pannello_ritaglio.rimetti.click()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    assert analisi.n_frame == FRAME and not analisi.sessione.ritagli
    assert finestra.cursore._massimo == FRAME - 1
    assert "tornate intere" in finestra.statusBar().currentMessage()


def test_le_maniglie_e_il_clic_sulle_corsie(finestra):
    analisi, scena = finestra.analisi, finestra.scena
    finestra.pulsante_ritaglio.click()
    corsie = finestra.pannello_ritaglio.corsie
    camera, sensore = analisi.tracce_intere()

    def punto(traccia, t_ns: int) -> QPoint:
        return QPoint(round(corsie.x(t_ns)), round(_corsia(finestra.pannello_ritaglio, traccia.id)))

    # Un clic sulle corsie porta lì il video.
    QTest.mouseClick(corsie, Qt.MouseButton.LeftButton, pos=punto(camera, camera.inizio_ns + 4_000_000_000))
    assert _attendi(lambda: abs(analisi.indice - scena.frame(4.0)) <= 3)
    # La maniglia dell'inizio dei sensori trascinata a 1 s: i sensori cominciano lì, il video resta.
    QTest.mousePress(corsie, Qt.MouseButton.LeftButton, pos=punto(sensore, sensore.inizio_ns))
    a_un_secondo = punto(sensore, sensore.inizio_ns + 1_000_000_000)
    QTest.mouseMove(corsie, a_un_secondo)
    assert corsie._presa == (PIEDE, "inizio")
    assert not corsie.grab().toImage().isNull()  # il cartello con l'istante e quanto resta
    QTest.mouseRelease(corsie, Qt.MouseButton.LeftButton, pos=a_un_secondo)
    assert _attendi(lambda: finestra.vista.tap_possibile)
    assert analisi.n_frame == FRAME
    assert len(analisi.segnale(PIEDE)) == pytest.approx(FRAME - scena.frame(1.0), abs=3)
    assert "inizio di imu-piede dx" in finestra.statusBar().currentMessage()
    assert analisi.fermo_dei_sensori() is not None

    # A corsa cominciata il fermo in piedi non c'è più: la finestra lo dice.
    corsie = finestra.pannello_ritaglio.corsie
    sensore = analisi.tracce_intere()[1]
    QTest.mousePress(corsie, Qt.MouseButton.LeftButton, pos=punto(sensore, sensore.tenuta_ns[0]))
    oltre = punto(sensore, sensore.inizio_ns + 3_300_000_000)
    QTest.mouseMove(corsie, oltre)
    QTest.mouseRelease(corsie, Qt.MouseButton.LeftButton, pos=oltre)
    assert _attendi(lambda: finestra.vista.tap_possibile)
    assert analisi.fermo_dei_sensori() is None
    assert "non c'è più il fermo in piedi" in finestra.statusBar().currentMessage()

    # Un clic dove il video non arriva (lo si è tagliato) lascia scelto l'istante: «Comincia qui» lo usa.
    finestra.pannello_ritaglio.scelta.button(1).click()
    _al_frame(finestra, scena.frame(2.0))
    finestra.pannello_ritaglio.comincia.click()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    assert analisi.n_frame == FRAME - scena.frame(2.0)
    pannello = finestra.pannello_ritaglio
    corsie, camera = pannello.corsie, analisi.tracce_intere()[0]
    QTest.mouseClick(corsie, Qt.MouseButton.LeftButton, pos=punto(camera, camera.inizio_ns + 1_000_000_000))
    assert analisi.indice == 0  # il video resta sul primo fotogramma tenuto
    assert pannello.qui_ns() == pytest.approx(camera.inizio_ns + 1_000_000_000, abs=20_000_000)
    pannello.comincia.click()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    assert analisi.n_frame == pytest.approx(FRAME - scena.frame(1.0), abs=4)  # un secondo ripreso
    # Con «solo la parte tenuta» le corsie mostrano il tratto su cui si lavora, con un po' di margine.
    pannello = finestra.pannello_ritaglio
    tutta = pannello.corsie.tratto()
    pannello.solo_tenuta.click()
    stretta = pannello.corsie.tratto()
    assert stretta[0] > tutta[0] and stretta[1] >= tutta[1]
    assert not pannello.corsie.grab().toImage().isNull()
    pannello.solo_tenuta.click()
