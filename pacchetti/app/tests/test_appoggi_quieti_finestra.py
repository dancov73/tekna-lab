"""Gli appoggi dal sensore allineato, nella finestra: la tabella di «Appoggi dagli IMU» con appoggio,
volo e frenata, la riga della taratura e i suoi dettagli, la freccia della frenata sul video."""

import csv
import importlib.util
import os
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from tva_app.controllo import PREFISSO_IMU
from tva_app.dialoghi import DialogoAppoggiImu, DialogoTaratura
from tva_app.finestra import Finestra

_spec = importlib.util.spec_from_file_location(
    "finti_quieti_finestra", Path(__file__).with_name("conftest.py")
)
finti = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(finti)

PIEDE = "imu-piede dx"
CHI = f"{PREFISSO_IMU}{PIEDE}"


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
    QSettings().setValue("vista/passo", "segna")
    QSettings().setValue("vista/imu", True)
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


def _colonna(dialogo: DialogoAppoggiImu, nome: str) -> list[str]:
    numero = dialogo.COLONNE.index(nome)
    return [dialogo.tabella.item(riga, numero).text() for riga in range(dialogo.tabella.rowCount())]


def test_la_finestra_degli_appoggi_con_il_sensore_allineato(finestra, tmp_path):
    analisi, scena = finestra.analisi, finestra.scena
    finestra._appoggi_imu()
    dialogo = finestra.dialogo_appoggi_imu
    assert _attendi(dialogo.isVisible)
    assert "tratto quieto" in dialogo.come.text()
    assert not dialogo.verso.isEnabled() and not dialogo.soglia.isEnabled()  # servono solo ai picchi
    assert dialogo.tabella.rowCount() == finti.PASSI_DEL_PIEDE
    assert set(_colonna(dialogo, "come")) == {"misurato"}
    assert all(130 <= float(testo) <= 145 for testo in _colonna(dialogo, "appoggio (ms)"))
    assert all(testo.startswith("+0.") for testo in _colonna(dialogo, "frenata (m/s)"))
    assert set(_colonna(dialogo, "volo (ms)")) == {"—"}  # un piede solo: nessun volo
    assert set(_colonna(dialogo, "Δ contatto (ms)")) == {"—"}
    assert "In mediana" in dialogo.riepilogo.text() and "frenata" in dialogo.riepilogo.text()
    # La taratura: ancora vuota, e questa prova non ha appoggi segnati.
    assert "servono più appoggi" in dialogo.taratura.text()
    assert "nessun appoggio segnato per intero" in dialogo.taratura.text()
    assert dialogo.taratura.property("stato") == ""

    # Due appoggi segnati a mano: compaiono le differenze, e la prova ha due confronti da dare.
    scena.segna([2, 3])
    dialogo.aggiorna()
    scarti = _colonna(dialogo, "Δ stacco (ms)")
    assert [testo != "—" for testo in scarti] == [False, False, True, True, *[False] * 4]
    assert -27 <= float(scarti[2]) <= -13  # il sensore vede lo stacco 20 ms prima
    assert "Questa prova: 2 appoggi" in dialogo.taratura.text()
    assert "2 contatti e 2 stacchi" in dialogo.riepilogo.text()
    analisi.salva(tmp_path / "piede.tva.json")
    finestra._dopo_il_salvataggio()
    assert "Finora 2 in 1 prova" in dialogo.taratura.text()

    # I dettagli: una riga per appoggio segnato, senza nomi; «ricomincia» svuota.
    dettagli = DialogoTaratura(analisi, dialogo)
    assert dettagli.tabella.rowCount() == 2 and dettagli.ricomincia.isEnabled()
    assert dettagli.tabella.item(0, 2).text() == "dx" and dettagli.tabella.item(0, 6).text() == "sì"
    assert len(dettagli.tabella.item(0, 1).text()) == 8  # l'inizio dell'impronta del file
    assert "ne servono almeno" in dettagli.riepilogo.text()
    dettagli.ricomincia_da_capo(chiedi=False)
    assert dettagli.tabella.rowCount() == 0 and not dettagli.ricomincia.isEnabled()
    assert analisi.taratura.campioni == ()

    # Il CSV porta la tabella e gli istanti in secondi.
    righe = dialogo.salva_csv(tmp_path / "appoggi.csv")
    assert righe == finti.PASSI_DEL_PIEDE
    with (tmp_path / "appoggi.csv").open(encoding="utf-8-sig", newline="") as file:
        letto = list(csv.reader(file, delimiter=";"))
    assert letto[0][0] == "piede" and "frenata (m/s)" in letto[0] and "contatto (s)" in letto[0]
    assert len(letto) == finti.PASSI_DEL_PIEDE + 1 and letto[1][0] == "dx"
    contatto_s = letto[1][letto[0].index("contatto (s)")]
    assert "," in contatto_s and "." not in contatto_s  # virgola decimale, come gli altri CSV

    # Doppio clic: si va al contatto.
    dialogo._vai(2, 0)
    contatto = scena.frame(float(finti.contatti_del_piede()[2]))
    assert _attendi(lambda: abs(finestra.vista.indice_immagine - contatto) <= 2)
    dialogo.close()


def test_la_frenata_si_accende_sul_sensore_del_piede(finestra):
    analisi, vista, riquadro, scena = (
        finestra.analisi,
        finestra.vista,
        finestra.riquadro_punto,
        finestra.scena,
    )
    appoggio = scena.frame(float(finti.contatti_del_piede()[2]) + 0.05)
    _al_frame(finestra, appoggio)
    finestra._apri_riquadro(CHI)
    assert riquadro.righe["fr"].isVisibleTo(riquadro)
    assert riquadro.caselle["fr"].text() == "Frenata del piede"
    assert riquadro.valori["fr"].text().startswith("frena 0.")
    senza = vista.grab().toImage()
    riquadro.caselle["fr"].click()
    assert analisi.frecce_accese() == {CHI: ("fr",)}
    assert vista.grab().toImage() != senza  # la freccia è sul video
    # La sua curva sotto il video, con gli appoggi e la frenata colorata.
    assert _attendi(finestra.grafici.isVisible)
    assert [c.titolo for c in analisi.corsie_dei_vettori()] == ["IMU imu-piede dx · accelerazione in avanti"]
    finestra.grafici.resize(900, 320)
    immagine = finestra.grafici.grab().toImage()
    arancioni = sum(
        immagine.pixelColor(x, y).red() > 220
        and 100 < immagine.pixelColor(x, y).green() < 175
        and immagine.pixelColor(x, y).blue() < 110
        for x in range(80, 890, 2)
        for y in range(0, 320, 2)
    )
    assert arancioni > 5
    # In volo la freccia non c'è; nel riquadro il valore dell'ultimo appoggio resta ancora un momento.
    _al_frame(finestra, appoggio - scena.frame(0.2))
    assert analisi.frecce_nel_frame() == [] and riquadro.valori["fr"].text().startswith("frena")
    _al_frame(finestra, scena.frame(1.5))  # fermo in piedi, prima di correre
    assert riquadro.valori["fr"].text() == ""
