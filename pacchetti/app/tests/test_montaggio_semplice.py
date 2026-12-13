"""Il montaggio con i gesti semplici: un clic su qualsiasi corsia sceglie il pezzo, Canc lo toglie, il
tasto destro apre il menu del pezzo, una parte tolta si rimette."""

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

_spec = importlib.util.spec_from_file_location("finti_montaggio", Path(__file__).with_name("conftest.py"))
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
def finestra(applicazione, tmp_path):
    QSettings().clear()
    QSettings().setValue("vista/passo", "racconta")
    QSettings().setValue("vista/montaggio", True)
    scena = finti.scena_del_piede(tmp_path)
    finestra = Finestra(scena.analisi, cartella_proxy=tmp_path / "proxy")
    finestra.resize(1400, 850)
    finestra.show()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    finestra.scena = scena
    # Tre pezzi: tagli a 2 s e a 5 s.
    for secondi in (2.0, 5.0):
        finestra._vai(scena.frame(secondi))
        finestra.azione_taglia.trigger()
    assert len(scena.analisi.montaggio.pezzi) == 3
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def _voci(menu) -> dict[str, object]:
    return {azione.text().split("\t")[0]: azione for azione in menu.actions()}


def _clic(traccia, corsia: tuple[str, str], secondi: float) -> None:
    y = traccia._y_corsie()[corsia][0] + 8
    QTest.mouseClick(traccia, Qt.MouseButton.LeftButton, pos=QPoint(round(traccia.x(secondi)), round(y)))


def test_un_clic_su_qualsiasi_corsia_sceglie_il_pezzo_e_canc_lo_toglie(finestra):
    analisi, pannello = finestra.analisi, finestra.pannello_montaggio
    traccia = pannello.traccia
    inizio, fine = analisi.estremi_sessione()
    taglio = analisi.montaggio.pezzi[0].fine_s
    # Sulla corsia dei sensori, non solo su quella dei pezzi: il pezzo si illumina dall'alto in basso.
    spento = traccia.grab().toImage()
    _clic(traccia, ("sensori", ""), 1.0)
    assert pannello.scelto == 0 and pannello.scelto_ora
    assert traccia.grab().toImage() != spento
    # Canc lo toglie dal video da esportare: resta velato sulle corsie.
    finestra.azione_togli_punto.trigger()
    assert len(analisi.montaggio.pezzi) == 2 and analisi.montaggio.tolti(inizio, fine) == [(inizio, taglio)]
    assert pannello.scelto is None and "Tolto dal video" in finestra.statusBar().currentMessage()
    # Dopo un tap sul video Canc torna ai punti: il pezzo scelto resta dov'è.
    _clic(traccia, ("eventi", ""), 3.0)
    assert pannello.scelto == 0 and pannello.scelto_ora
    finestra._tap(50.0, 60.0)
    assert not pannello.scelto_ora
    finestra.azione_togli_punto.trigger()
    assert len(analisi.montaggio.pezzi) == 2
    # L'ultimo pezzo di video non si toglie.
    _clic(traccia, ("pezzi", ""), 3.0)
    finestra.azione_togli_punto.trigger()
    _clic(traccia, ("pezzi", ""), 6.0)
    finestra.azione_togli_punto.trigger()
    assert len(analisi.montaggio.pezzi) == 1
    assert "l'ultimo pezzo di video resta" in finestra.statusBar().currentMessage()


def test_il_menu_del_tasto_destro(finestra):
    analisi, pannello, scena = finestra.analisi, finestra.pannello_montaggio, finestra.scena
    # Sul pezzo di mezzo: diventa quello scelto; il menu ha le sue azioni.
    finestra._vai(scena.frame(1.0))
    menu = pannello.menu(3.0)
    voci = _voci(menu)
    assert pannello.scelto == 1 and pannello.scelto_ora
    assert next(iter(voci)).startswith("Pezzo 2 · da 2.00 a 5.00 s") and not menu.actions()[0].isEnabled()
    assert voci["Togli"].isEnabled() and voci["Tieni solo questo"].isEnabled()
    assert not voci["Taglia alla testina"].isEnabled()  # la testina è in un altro pezzo
    velocita = _voci(voci["Velocità"].menu())
    assert velocita["1×"].isChecked() and not velocita["¼×"].isChecked()
    velocita["¼×"].trigger()
    assert analisi.montaggio.pezzi[1].velocita == 0.25
    assert _voci(_voci(pannello.menu(3.0))["Velocità"].menu())["¼×"].isChecked()
    viste = _voci(_voci(pannello.menu(3.0))["Vista"].menu())
    assert viste["automatica"].isChecked()
    viste["affiancate"].trigger()
    assert str(analisi.montaggio.pezzi[1].vista.disposizione) == "affiancate"
    # Con la testina dentro il pezzo: taglio e fermo immagine lì.
    finestra._vai(scena.frame(3.5))
    voci = _voci(pannello.menu(3.0))
    assert voci["Taglia alla testina"].isEnabled() and voci["Fermo immagine alla testina"].isEnabled()
    voci["Taglia alla testina"].trigger()
    assert [round(p.inizio_s, 2) for p in analisi.montaggio.pezzi] == [0.0, 2.0, 3.5, 5.0]
    # «Togli» dal menu; sulla parte tolta il menu dice «Rimetti», e il pezzo torna al tempo vero.
    _voci(pannello.menu(3.0))["Togli"].trigger()
    assert len(analisi.montaggio.pezzi) == 3 and pannello.tratto_tolto(3.0) == pytest.approx((2.0, 3.5))
    menu = pannello.menu(3.0)
    voci = _voci(menu)
    assert pannello.scelto is None and next(iter(voci)).startswith("Tratto tolto · da 2.00 a 3.50 s")
    voci["Rimetti"].trigger()
    assert len(analisi.montaggio.pezzi) == 4 and pannello.scelto == 1
    assert analisi.montaggio.pezzi[1].velocita == 1.0 and pannello.tratto_tolto(3.0) is None
    # Un fermo immagine ha il suo menu.
    finestra._vai(scena.frame(4.0))
    finestra.azione_fermo.trigger()
    fermo = next(i for i, p in enumerate(analisi.montaggio.pezzi) if p.fermo)
    traccia = pannello.traccia
    assert traccia._fermo_in(("pezzi", ""), traccia.x(4.0)) == fermo
    assert traccia._fermo_in(("sensori", ""), traccia.x(4.0)) is None
    voci = _voci(pannello.menu(4.0, fermo))
    assert next(iter(voci)).startswith("Fermo immagine")
    voci["Togli il fermo immagine"].trigger()
    assert not any(p.fermo for p in analisi.montaggio.pezzi)
    # «Tieni solo questo»: resta un pezzo solo, e allora non c'è più niente da togliere.
    _voci(pannello.menu(1.0))["Tieni solo questo"].trigger()
    assert [(round(p.inizio_s, 2), p.fine_s) for p in analisi.montaggio.pezzi] == [(0.0, 2.0)]
    voci = _voci(pannello.menu(1.0))
    assert not voci["Togli"].isEnabled() and not voci["Tieni solo questo"].isEnabled()
    assert next(iter(_voci(pannello.menu(6.0)))).startswith("Tratto tolto")


def test_lavora_solo_su_questo_accorcia_la_linea_del_tempo(finestra):
    analisi, pannello, scena = finestra.analisi, finestra.pannello_montaggio, finestra.scena
    frame = analisi.n_frame
    # Finché il montaggio copre tutta la sessione il comando non serve, e non si vede.
    assert not pannello.lavora_solo.isVisibleTo(pannello)
    assert "Lavora solo su questo" not in _voci(pannello.menu(3.0))
    # Tolti i tempi morti prima dei 2 s e dopo i 5 s: compare, nella riga e nel menu del tasto destro.
    for secondi in (1.0, 6.0):
        _clic(pannello.traccia, ("pezzi", ""), secondi)
        finestra.azione_togli_punto.trigger()
    assert len(analisi.montaggio.pezzi) == 1 and analisi.n_frame == frame  # la linea in basso è intera
    assert pannello.lavora_solo.isVisibleTo(pannello)
    assert "Lavora solo su questo" in _voci(pannello.menu(1.0))  # anche sulla parte tolta
    finestra._registra_storia()  # i due pezzi tolti sono un passo a sé (nella prova tutto va di corsa)
    pannello.lavora_solo.click()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    # La linea del tempo in basso, e con lei la riproduzione, è lunga quanto il montaggio.
    assert analisi.n_frame == scena.frame(3.0) + 1 and finestra.cursore._massimo == analisi.n_frame - 1
    assert finestra.riproduzione.tempi_s[-1] == pytest.approx(3.0, abs=0.01)
    pannello = finestra.pannello_montaggio  # la finestra si è ricostruita
    assert pannello.isVisible() and not pannello.lavora_solo.isVisibleTo(pannello)
    assert [(round(p.inizio_s, 2), round(p.fine_s, 2)) for p in analisi.montaggio.pezzi] == [(0.0, 3.0)]
    assert "lavori solo sul montaggio" in finestra.statusBar().currentMessage()
    # Annulla riporta tutto: registrazioni intere e montaggio di prima.
    finestra._annulla()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    pannello = finestra.pannello_montaggio
    assert analisi.n_frame == frame and len(analisi.montaggio.pezzi) == 1
    assert pannello.lavora_solo.isVisibleTo(pannello)
