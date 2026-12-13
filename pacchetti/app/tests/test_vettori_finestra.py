"""Frecce sui punti e sensori sul corpo, nella finestra: il riquadro sul punto, il vassoio dei sensori,
la scheda Vettori e le curve sotto il video."""

import importlib.util
import os
import time
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tva_app.controllo import CENTRO_DI_MASSA, PREFISSO_IMU, Analisi
from tva_app.finestra import Finestra
from tva_app.tracciamento import EsitoCorpo
from tva_core import DEMPSTER_WINTER, applica_omografia
from tva_io import importa_segnale, leggi_anteprima, proponi_mappa

_spec = importlib.util.spec_from_file_location("finti_app_finestra", Path(__file__).with_name("conftest.py"))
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


def _imu(analisi, tmp_path, nome):
    righe = ["t (s),ax (g),ay (g),az (g),AngleX (deg),AngleY (deg)"]
    righe += [f"{i / 200:.3f},0.5,0,1.3,0,0" for i in range(200)]
    file = tmp_path / f"{nome}.csv"
    file.write_text("\n".join(righe) + "\n")
    analisi.aggiungi_segnale(importa_segnale(file, proponi_mappa(leggi_anteprima(file)), nome).sorgente)
    return nome


def _corpo(analisi, rete_finta):
    """I punti del corpo in ogni frame, come li darebbe la rete (senza lo scambio delle gambe)."""
    esito = EsitoCorpo(modello="rete finta")
    for indice in range(30):
        esito.visti.append(indice)
        esito.indici.append(indice)
        esito.xy.append(rete_finta.posa(indice, None))
        esito.fiducia.append(np.full(26, 0.9))
        esito.taglia.append(150.0)
        esito.agganciati.append(np.zeros(26, dtype=bool))
    analisi.applica_corpo(esito)


@pytest.fixture
def finestra(applicazione, video_di_prova, cache, tmp_path, rete_finta):
    QSettings().setValue("vista/passo", "segna")
    QSettings().setValue("vista/imu", True)
    analisi = Analisi.da_video(video_di_prova, **cache)
    _corpo(analisi, rete_finta)
    _imu(analisi, tmp_path, "imu-polso")
    finestra = Finestra(analisi, cartella_proxy=tmp_path / "proxy")
    finestra.resize(1400, 850)
    finestra.show()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def _a_schermo(finestra, xy) -> QPoint:
    vista = finestra.vista
    return vista._a_widget(vista._adattamento(), float(xy[0]), float(xy[1])).toPoint()


def _al_frame(finestra, indice: int) -> None:
    finestra._vai(indice)
    assert _attendi(lambda: finestra.vista.tap_possibile and finestra.vista.indice_immagine == indice)


def test_un_clic_su_un_punto_apre_il_riquadro_delle_sue_frecce(finestra, rete_finta):
    analisi, vista, riquadro = finestra.analisi, finestra.vista, finestra.riquadro_punto
    _al_frame(finestra, 4)
    assert not riquadro.isVisible()
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=_a_schermo(finestra, rete_finta.posa(4, None)[15]))
    assert riquadro.isVisible() and riquadro.chi == "caviglia sx" and analisi.punto_corrente == "caviglia sx"
    assert riquadro.titolo.text() == "caviglia sx"
    assert riquadro.righe["v"].isVisibleTo(riquadro) and riquadro.righe["a"].isVisibleTo(riquadro)
    assert not riquadro.righe["F"].isVisibleTo(riquadro) and not riquadro.sensore.isVisibleTo(riquadro)
    assert "numeri no" in riquadro.nota.text()  # il piano di moto non è calibrato
    # Il riquadro sta accanto al punto, non sopra.
    dove = _a_schermo(finestra, rete_finta.posa(4, None)[15])
    assert not riquadro.geometry().contains(dove)

    senza = vista.grab().toImage()
    riquadro.caselle["v"].click()
    assert analisi.frecce_accese() == {"caviglia sx": ("v",)}
    assert vista.grab().toImage() != senza  # la freccia è sul video
    _al_frame(finestra, 9)  # il riquadro resta aperto e segue il punto
    assert riquadro.isVisible() and riquadro.caselle["v"].isChecked()
    riquadro.caselle["v"].click()
    assert analisi.frecce_accese() == {}
    QTest.keyClick(vista, Qt.Key.Key_Escape)
    assert not riquadro.isVisible()

    # Il centro di massa: velocità e forza, non accelerazione.
    centro = analisi.centro_di_massa_nel_frame()
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=_a_schermo(finestra, (centro.x, centro.y)))
    assert riquadro.isVisible() and riquadro.chi == CENTRO_DI_MASSA
    assert riquadro.righe["F"].isVisibleTo(riquadro) and not riquadro.righe["a"].isVisibleTo(riquadro)
    assert (
        analisi.traccia_punti("caviglia sx").metodi[9].startswith("riconoscimento")
    )  # nessun tap per sbaglio


def test_il_sensore_si_prende_dal_vassoio_e_si_mette_con_un_clic(finestra, rete_finta):
    analisi, vista, vassoio = finestra.analisi, finestra.vista, finestra.vassoio
    _al_frame(finestra, 6)
    assert vassoio.isVisible() and list(vassoio.gettoni) == ["imu-polso"]
    gettone = vassoio.gettoni["imu-polso"]
    assert "mettilo" in gettone.text()  # dal nome non si capisce dove sta
    QTest.mouseClick(gettone, Qt.MouseButton.LeftButton)
    assert vista.posa == "imu-polso" and "clic sul corpo" in gettone.text()
    assert "un clic sul video" in finestra.statusBar().currentMessage()
    gomito, polso = rete_finta.posa(6, None)[8], rete_finta.posa(6, None)[10]
    bersaglio = _a_schermo(finestra, gomito + 0.8 * (polso - gomito))
    QTest.mouseMove(vista, bersaglio)
    vista.grab()  # il segmento evidenziato e il sensore sotto il puntatore si disegnano
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=bersaglio)
    sensore = analisi.sensore_sul_corpo("imu-polso")
    assert vista.posa is None and sensore.dove() == "fra gomito e polso dx"
    assert finestra.riquadro_punto.isVisible() and finestra.riquadro_punto.chi == sensore.chi
    assert finestra.riquadro_punto.sensore.isVisibleTo(finestra.riquadro_punto)
    assert "■" in gettone.text() and analisi.frecce_accese() == {sensore.chi: ("imu",)}
    assert analisi.traccia_punti("polso dx").metodi[6].startswith("riconoscimento")  # nessun tap per sbaglio

    # Preso di nuovo e lasciato con Esc: resta dov'era.
    finestra.riquadro_punto.al_sposta("imu-polso")
    assert vista.posa == "imu-polso"
    QTest.keyClick(vista, Qt.Key.Key_Escape)
    assert vista.posa is None and analisi.sensore_sul_corpo("imu-polso").dove() == "fra gomito e polso dx"
    # L'asse in avanti si sceglie dal riquadro.
    finestra.riquadro_punto.asse.setCurrentIndex(finestra.riquadro_punto.asse.findData("-y"))
    finestra.riquadro_punto.asse.activated.emit(finestra.riquadro_punto.asse.currentIndex())
    assert analisi.sensore_sul_corpo("imu-polso").avanti == "-y"
    # Annulla: il sensore torna dov'era prima di metterlo, cioè da nessuna parte.
    finestra._registra_storia()
    finestra._annulla()
    finestra._annulla()
    assert not analisi.sensore_sul_corpo("imu-polso").messo


def test_il_sensore_si_puo_anche_trascinare_sul_corpo(finestra, rete_finta):
    analisi, vista = finestra.analisi, finestra.vista
    _al_frame(finestra, 6)
    gettone = finestra.vassoio.gettoni["imu-polso"]
    anca, ginocchio = rete_finta.posa(6, None)[12], rete_finta.posa(6, None)[14]
    bersaglio = gettone.mapFromGlobal(vista.mapToGlobal(_a_schermo(finestra, (anca + ginocchio) / 2)))
    QTest.mousePress(gettone, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    QTest.mouseMove(gettone, bersaglio)
    assert vista.posa == "imu-polso" and vista._dove_posa is not None
    QTest.mouseRelease(gettone, Qt.MouseButton.LeftButton, pos=bersaglio)
    assert vista.posa is None
    assert analisi.sensore_sul_corpo("imu-polso").dove() == "fra anca e ginocchio dx"


def test_la_scheda_vettori(finestra):
    analisi = finestra.analisi
    finestra._scegli_passo("analizza")
    schede = finestra.pagine.currentWidget()
    nomi = [schede.tabText(i) for i in range(schede.count())]
    assert nomi == ["Misure", "Disegni", "Confronto", "Forze", "Vettori", "Muscoli", "Cronometri"]
    schede.setCurrentIndex(nomi.index("Vettori"))
    scheda = finestra.scheda_vettori
    assert _attendi(scheda.isVisible)
    assert scheda._chi_in_elenco() == [CENTRO_DI_MASSA]  # il sensore non ha ancora un posto
    assert scheda._pulsanti["imu-polso"].text() == "Metti sul video"
    scheda._caselle[(CENTRO_DI_MASSA, "v")].click()
    assert analisi.frecce_accese() == {CENTRO_DI_MASSA: ("v",)}

    scheda.aggiungi_punto("ginocchio dx")
    assert analisi.frecce_accese()["ginocchio dx"] == ("v",)
    assert ("ginocchio dx", "a") in scheda._caselle and scheda._caselle[("ginocchio dx", "v")].isChecked()
    scheda._caselle[("ginocchio dx", "v")].click()  # spenta: la riga resta, per riaccenderla
    assert "ginocchio dx" not in analisi.frecce_accese() and "ginocchio dx" in scheda._chi_in_elenco()

    scheda.lunghezza.setValue(200)
    assert analisi.lunghezza_frecce == 2.0
    scheda.numeri.click()
    assert analisi.numeri_sulle_frecce is False
    scheda.lisciatura.setCurrentIndex(scheda.lisciatura.findData(8.0))
    scheda.lisciatura.activated.emit(scheda.lisciatura.currentIndex())
    assert analisi.taglio_dei_vettori == 8.0

    scheda._pulsanti["imu-polso"].click()  # «Metti sul video» dalla scheda
    assert finestra.vista.posa == "imu-polso" and "lo stai mettendo" in scheda._dove["imu-polso"].text()
    finestra._prendi_sensore(None)
    con = finestra.vista.grab().toImage()
    scheda.mostra.click()  # frecce e sensori via dal video
    assert not finestra.vista.mostra_imu and not finestra.vassoio.isVisible()
    assert finestra.vista.grab().toImage() != con
    scheda.mostra.click()


def test_le_curve_delle_frecce_sotto_il_video(applicazione, corsa, tmp_path):
    """Senza sensori i grafici non ci sono; accesa una freccia con i numeri, compare la sua curva."""
    analisi = corsa.analisi
    analisi.scegli_atleta(corsa.atleta(analisi))
    pixel = applica_omografia(finti.VERA, finti._traiettoria())
    for punto in DEMPSTER_WINTER.punti:
        analisi.applica_inseguimento(punto, list(range(len(pixel))), [tuple(p) for p in pixel], "prova")
    finestra = Finestra(analisi, cartella_proxy=tmp_path / "proxy")
    finestra.resize(1400, 850)
    finestra.show()
    try:
        assert _attendi(lambda: finestra.vista.tap_possibile)
        assert not finestra.grafici.isVisible() and analisi.corsie_dei_vettori() == []
        finestra._accendi_freccia(CENTRO_DI_MASSA, "v", True)
        finestra._accendi_freccia(CENTRO_DI_MASSA, "F", True)
        assert _attendi(finestra.grafici.isVisible)
        assert [c.unita for c in analisi.corsie_dei_vettori()] == ["m/s", "N"]
        finestra.grafici.resize(900, 300)
        immagine = finestra.grafici.grab().toImage()
        rossi = sum(
            immagine.pixelColor(x, y).red() > 200 and immagine.pixelColor(x, y).green() < 110
            for x in range(80, 880, 3)
            for y in range(150, 290, 2)
        )
        assert rossi > 20  # la curva della forza, rossa, nella corsia di sotto
        _al_frame(finestra, 37)
        finestra._apri_riquadro(CENTRO_DI_MASSA)
        assert "N · 2.5 × peso" in finestra.riquadro_punto.valori["F"].text()
        finestra._accendi_freccia(CENTRO_DI_MASSA, "v", False)
        finestra._accendi_freccia(CENTRO_DI_MASSA, "F", False)
        assert not finestra.grafici.isVisible()
        assert f"{PREFISSO_IMU}x" not in analisi.frecce_accese()
    finally:
        analisi.modificata = False
        finestra.close()
