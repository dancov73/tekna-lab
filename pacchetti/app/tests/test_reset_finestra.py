"""Il reset dei sensori nella finestra: la barretta sul video, il riquadro del sensore, «Azzera qui» nel
vassoio e nella scheda Vettori, la fascia del fermo sulla linea del tempo, la corsia dell'inclinazione."""

import importlib.util
import os
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from tva_app.controllo import PREFISSO_IMU, STATO_A_MANO, STATO_ALLINEATO, STATO_INCERTO
from tva_app.finestra import Finestra

_spec = importlib.util.spec_from_file_location(
    "finti_reset_finestra", Path(__file__).with_name("conftest.py")
)
finti = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(finti)

SACRO = "imu-sacro"
CHI = f"{PREFISSO_IMU}{SACRO}"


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
    QSettings().setValue("vista/passo", "analizza")
    QSettings().setValue("vista/imu", True)
    scena = finti.scena_del_tronco(tmp_path)
    finestra = Finestra(scena.analisi, cartella_proxy=tmp_path / "proxy")
    finestra.resize(1400, 850)
    finestra.show()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    schede = finestra.pagine.currentWidget()
    schede.setCurrentIndex([schede.tabText(i) for i in range(schede.count())].index("Vettori"))
    assert _attendi(finestra.scheda_vettori.isVisible)
    finestra.scena = scena
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def _al_frame(finestra, indice: int) -> None:
    finestra._vai(indice)
    assert _attendi(lambda: finestra.vista.tap_possibile and finestra.vista.indice_immagine == indice)


def test_il_sensore_allineato_ha_la_barretta_e_il_riquadro_lo_racconta(finestra):
    analisi, vista, riquadro, scena = (
        finestra.analisi,
        finestra.vista,
        finestra.riquadro_punto,
        finestra.scena,
    )
    _al_frame(finestra, scena.frame(4.0))
    # Nel vassoio il sensore ha il segno dell'allineato, e c'è «Azzera qui».
    assert finestra.vassoio.isVisible() and finestra.vassoio.gettoni[SACRO].text().endswith("✓")
    assert finestra.vassoio.azzera.isVisibleTo(finestra.vassoio)
    assert "Allineato da solo" in finestra.vassoio.gettoni[SACRO].toolTip()
    # La barretta è sul video, anche senza niente di acceso: togliendo i sensori sparisce.
    assert analisi.frecce_accese() == {} and analisi.corsie_dei_vettori() == []
    con = vista.grab().toImage()
    vista.mostra_imu = False
    senza = vista.grab().toImage()
    vista.mostra_imu = True
    assert con != senza
    # Il fermo è segnato sulla linea del tempo.
    assert finestra.cursore.fermo == pytest.approx((1.1, 2.5), abs=0.3)
    finestra.cursore.grab()

    finestra._apri_riquadro(CHI)
    assert riquadro.isVisible() and riquadro.reset.isVisibleTo(riquadro)
    assert "Allineato da solo" in riquadro.reset.text() and "fermo in piedi da" in riquadro.reset.text()
    assert riquadro.reset.property("stato") == STATO_ALLINEATO
    assert riquadro.righe["inc"].isVisibleTo(riquadro) and riquadro.righe["rot"].isVisibleTo(riquadro)
    assert riquadro.valori["inc"].text() == "45° in avanti"
    assert "dal video, il tronco: 45° in avanti" in riquadro.confronto.text()
    assert riquadro.azzera.isVisibleTo(riquadro) and riquadro.inverti.isEnabled()
    assert riquadro.asse.currentData() is None  # l'asse in avanti lo trova il reset

    # Accesa l'inclinazione: i gradi accanto alla barretta e la curva sotto il video.
    riquadro.caselle["inc"].click()
    assert analisi.frecce_accese() == {CHI: ("inc",)}
    assert _attendi(finestra.grafici.isVisible)
    finestra.grafici.resize(900, 300)
    finestra.grafici.grab()
    assert analisi.barrette_nel_frame()[0].testo == "45°"
    scheda = finestra.scheda_vettori
    assert (
        scheda._caselle[(CHI, "inc")].isChecked() and scheda._caselle[(CHI, "inc")].text() == "45° in avanti"
    )
    assert "allineato" in scheda._reset[SACRO].text() and not scheda._inverti[SACRO].isVisibleTo(scheda)
    assert "trovato da solo" in scheda.testo_fermo.text() and not scheda.da_solo.isVisibleTo(scheda)

    # «Vai» porta al fermo: lì l'atleta è in piedi e la barretta è dritta.
    scheda.vai_al_fermo.click()
    assert _attendi(lambda: vista.indice_immagine == analisi.indice_del_fermo())
    assert abs(analisi.barrette_nel_frame()[0].gradi) < 1.5
    assert "in piedi" in finestra.statusBar().currentMessage()


def test_azzera_qui_inverti_e_asse_a_mano_dalla_finestra(finestra):
    analisi, riquadro, scheda, scena = (
        finestra.analisi,
        finestra.riquadro_punto,
        finestra.scheda_vettori,
        finestra.scena,
    )
    _al_frame(finestra, scena.frame(4.0))  # l'atleta aspetta piegato: fermo, ma non in piedi
    finestra._apri_riquadro(CHI)
    finestra.vassoio.azzera.click()
    assert analisi.reset_scelto is not None and "azzerati qui" in finestra.statusBar().currentMessage()
    assert riquadro.reset.property("stato") == STATO_INCERTO and "da controllare" in riquadro.reset.text()
    assert "piegato all'indietro" in riquadro.reset.text()
    assert finestra.vassoio.gettoni[SACRO].text().endswith("?")
    assert "scelto da te" in scheda.testo_fermo.text() and scheda.da_solo.isVisibleTo(scheda)
    assert "da controllare" in scheda._reset[SACRO].text() and scheda._inverti[SACRO].isVisibleTo(scheda)
    assert finestra.cursore.fermo == pytest.approx((3.5, 4.5), abs=0.05)
    scheda.da_solo.click()
    assert analisi.reset_scelto is None and riquadro.reset.property("stato") == STATO_ALLINEATO
    assert "trovato dal programma" in finestra.statusBar().currentMessage()

    # In un momento in cui si muove, il reset non lo prende e la finestra lo dice.
    _al_frame(finestra, scena.frame(2.95))
    riquadro.azzera.click()
    assert "si muovono" in finestra.statusBar().currentMessage()
    assert "Senza reset" in riquadro.reset.text() and not riquadro.righe["inc"].isVisibleTo(riquadro)
    assert not riquadro.inverti.isEnabled()
    finestra._registra_storia()
    finestra._annulla()
    assert analisi.reset_scelto is None and riquadro.righe["inc"].isVisibleTo(riquadro)

    # Inverti: avanti e dietro scambiati; il video non è d'accordo e la riga di controllo lo dice.
    _al_frame(finestra, scena.frame(4.0))
    riquadro.inverti.click()
    assert analisi.sensore_invertito(SACRO) and riquadro.valori["inc"].text() == "45° indietro"
    assert "Inverti" in riquadro.reset.text() and "scambiati" in finestra.statusBar().currentMessage()
    scheda._inverti[SACRO].click()  # la riga di controllo della scheda ha il suo pulsante
    assert not analisi.sensore_invertito(SACRO) and riquadro.valori["inc"].text() == "45° in avanti"

    # L'asse in avanti scelto a mano vale al posto del reset; «lo trova il reset» torna indietro.
    riquadro.asse.setCurrentIndex(riquadro.asse.findData("+x"))
    riquadro.asse.activated.emit(riquadro.asse.currentIndex())
    assert analisi.allineamento_del_sensore(SACRO).stato == STATO_A_MANO
    assert "Allineato a mano" in riquadro.reset.text() and riquadro.asse.currentData() == "+x"
    assert not riquadro.inverti.isEnabled()
    riquadro.asse.setCurrentIndex(0)
    riquadro.asse.activated.emit(0)
    assert (
        analisi.allineamento_del_sensore(SACRO).stato == STATO_ALLINEATO
        and riquadro.asse.currentData() is None
    )
