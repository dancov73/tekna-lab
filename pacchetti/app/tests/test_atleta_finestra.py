"""Più persone nel video, nella finestra: la domanda sopra il video, il clic sull'atleta, il riquadro
trascinato a mano, «Indica sul video…» e «Togli» nella scheda Punti."""

import os
import time

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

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
def finestra(applicazione, due_persone, tmp_path):
    QSettings().setValue("vista/passo", "segna")
    finestra = Finestra(
        Analisi.da_video(due_persone.video, cartella_cache=tmp_path / "cache"),
        cartella_proxy=tmp_path / "proxy",
        cartella_modelli=tmp_path / "modelli",
    )
    finestra.rete = due_persone.Rete()
    finestra.crea_stimatore_corpo = lambda: finestra.rete
    finestra.scena = due_persone
    finestra.resize(1300, 800)
    finestra.show()
    finestra.pagine.currentWidget().setCurrentIndex(1)  # la scheda Punti
    assert _attendi(lambda: finestra.vista.tap_possibile)
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def _al_frame(finestra, indice: int) -> None:
    finestra._vai(indice)
    assert _attendi(lambda: finestra.vista.tap_possibile and finestra.vista.indice_immagine == indice)


def _a_schermo(finestra, riquadro):
    vista = finestra.vista
    return vista._riquadro_a_widget(vista._adattamento(), np.asarray(riquadro, dtype=float))


def _e_l_atleta(finestra, punto: str = "ginocchio sx", posto: int = 13) -> bool:
    traccia = finestra.analisi.traccia_punti(punto)
    veri = np.array([finestra.scena.atleta(i)[posto] for i in range(len(traccia))])
    return len(traccia) == 30 and bool(np.allclose(traccia.xy, veri, atol=0.01))


def test_la_rete_chiede_chi_e_l_atleta_e_un_clic_basta(finestra):
    analisi, scheda, scena = finestra.analisi, finestra.scheda_corpo, finestra.scena
    assert scheda.testo_atleta.text() == "se vede più persone, te lo chiede"
    assert not scheda.togli_atleta.isVisibleTo(scheda)
    _al_frame(finestra, 7)  # si sta guardando altro: la domanda porta al fotogramma della scelta
    scheda.pulsante.click()
    assert _attendi(lambda: finestra.scelta_atleta is not None)
    assert _attendi(lambda: finestra.vista.tap_possibile and analisi.indice == 0)
    vista, barra = finestra.vista, finestra.barra_corpo
    assert vista.scelta_atleta[0] == 0 and len(vista.scelta_atleta[1]) == 2
    assert barra.isVisible() and "Vedo 2 persone" in barra.testo_scelta.text()
    assert not barra.vai_alla_scelta.isVisibleTo(barra)
    assert scheda.pulsante.text() == "Ferma" and "dimmi chi è l'atleta" in scheda.stima.text()
    assert "più di una persona" in finestra.statusBar().currentMessage()
    assert analisi.corpo_riconosciuto() is None and finestra.rete.frame == []
    # Le due figure sono contornate; quella sotto il puntatore si accende.
    atleta = _a_schermo(finestra, scena.riquadro(scena.atleta(0)))
    prima = vista.grab().toImage()
    QTest.mouseMove(vista, atleta.center().toPoint())
    assert vista._atleta_sopra == 1 and vista.grab().toImage() != prima
    # Su un altro fotogramma la scelta non si fa: la barra dice dove, e «Vai lì» ci riporta.
    _al_frame(finestra, 5)
    assert "al fotogramma 1" in barra.testo_scelta.text() and barra.vai_alla_scelta.isVisibleTo(barra)
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=atleta.center().toPoint())
    assert finestra.scelta_atleta is not None and analisi.atleta_indicato() == {}
    barra.vai_alla_scelta.click()
    assert _attendi(lambda: vista.tap_possibile and analisi.indice == 0)
    # La finestra che si ricostruisce (una rotazione, un annulla) resta in attesa della scelta.
    finestra._ricarica()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    vista = finestra.vista
    assert vista.scelta_atleta is not None and finestra.barra_corpo.isVisible()
    assert finestra.scheda_corpo.pulsante.text() == "Ferma"
    # Un clic sull'atleta: la rete riparte e segue lui, non l'allenatrice che è più grande.
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=atleta.center().toPoint())
    assert finestra.scelta_atleta is None and vista.scelta_atleta is None
    assert _attendi(lambda: finestra.lavoro_corpo is None and analisi.corpo_riconosciuto())
    assert _e_l_atleta(finestra)
    assert sorted(analisi.atleta_indicato()) == [0]
    scheda = finestra.scheda_corpo
    assert scheda.testo_atleta.text() == "indicato al fotogramma 1" and scheda.togli_atleta.isVisibleTo(
        scheda
    )
    assert "camera 1: 30 fotogrammi" in finestra.statusBar().currentMessage()
    # Rifacendo non chiede più: l'indicazione è nella sessione.
    scheda.pulsante.click()
    assert _attendi(lambda: finestra.lavoro_corpo is None)
    assert finestra.scelta_atleta is None and _e_l_atleta(finestra)
    # «Togli» riporta alla scelta del programma.
    scheda.togli_atleta.click()
    assert analisi.atleta_indicato() == {} and "te lo chiede" in finestra.scheda_corpo.testo_atleta.text()


def test_annullando_la_domanda_la_rete_si_ferma(finestra):
    analisi = finestra.analisi
    finestra.scheda_corpo.pulsante.click()
    assert _attendi(lambda: finestra.scelta_atleta is not None and finestra.vista.scelta_atleta is not None)
    QTest.keyClick(finestra.vista, Qt.Key.Key_Escape)
    assert _attendi(lambda: finestra.lavoro_corpo is None)
    assert finestra.scelta_atleta is None and finestra.vista.scelta_atleta is None
    assert not finestra.barra_corpo.isVisible() and finestra.scheda_corpo.pulsante.text() == "Riconosci"
    assert analisi.corpo_riconosciuto() is None and analisi.atleta_indicato() == {}
    assert "fermato prima della fine" in finestra.statusBar().currentMessage()
    # Anche con «Ferma» nella scheda, mentre aspetta.
    finestra.scheda_corpo.pulsante.click()
    assert _attendi(lambda: finestra.scelta_atleta is not None)
    finestra.scheda_corpo.pulsante.click()
    assert _attendi(lambda: finestra.lavoro_corpo is None)
    assert finestra.scelta_atleta is None and finestra.scheda_corpo.pulsante.text() == "Riconosci"
    # Chiudendo mentre aspetta non resta niente in sospeso.
    finestra.scheda_corpo.pulsante.click()
    assert _attendi(lambda: finestra.scelta_atleta is not None)
    finestra._chiudi_lavori()
    assert finestra.lavoro_corpo is None


def test_il_riquadro_a_mano_in_un_fotogramma_qualsiasi(finestra):
    analisi, scena = finestra.analisi, finestra.scena
    # La rete che trova le persone non vede l'atleta raccolto nei primi fotogrammi: da sola prenderebbe
    # l'allenatrice, senza chiedere. Il coach lo indica a mano, più avanti, dove si vede bene.
    finestra.rete = scena.Rete(non_visto=lambda indice: indice < 8)
    _al_frame(finestra, 12)
    finestra.scheda_corpo.indica.click()
    vista, barra = finestra.vista, finestra.barra_corpo
    assert vista.scelta_atleta[0] == 12 and len(vista.scelta_atleta[1]) == 0
    assert barra.isVisible() and "Trascina un riquadro attorno all'atleta" in barra.testo_scelta.text()
    # Un clic e basta non indica niente; un riquadro troppo piccolo nemmeno.
    forma = _a_schermo(finestra, scena.riquadro(scena.atleta(12)))
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=forma.center().toPoint())
    assert finestra.scelta_atleta is not None and analisi.atleta_indicato() == {}
    # Trascinato da un angolo all'altro, anche al contrario.
    QTest.mousePress(vista, Qt.MouseButton.LeftButton, pos=forma.bottomRight().toPoint())
    QTest.mouseMove(vista, forma.center().toPoint())
    assert vista._atleta_trascinato is not None and not vista.grab().toImage().isNull()
    QTest.mouseMove(vista, forma.topLeft().toPoint())
    QTest.mouseRelease(vista, Qt.MouseButton.LeftButton, pos=forma.topLeft().toPoint())
    assert finestra.scelta_atleta is None and vista.scelta_atleta is None and not barra.isVisible()
    indicato = analisi.atleta_indicato()
    assert list(indicato) == [12]
    assert np.allclose(indicato[12], scena.riquadro(scena.atleta(12)), atol=2.0)
    assert "Atleta indicato al fotogramma 13" in finestra.statusBar().currentMessage()
    assert finestra.scheda_corpo.testo_atleta.text() == "indicato al fotogramma 13"
    # Nel suo fotogramma il riquadro resta a schermo, con scritto che cos'è.
    con = vista.grab().toImage()
    _al_frame(finestra, 13)
    _al_frame(finestra, 12)
    assert vista.grab().toImage() == con
    # «Riconosci»: da lì in avanti e all'indietro, senza domande, sempre l'atleta.
    finestra.scheda_corpo.pulsante.click()
    assert _attendi(lambda: finestra.lavoro_corpo is None and analisi.corpo_riconosciuto())
    assert finestra.scelta_atleta is None and _e_l_atleta(finestra)
    assert finestra.rete.frame == [*range(12, 30), *range(12, -1, -1)] and finestra.rete.ricerche == 0


def test_l_atleta_perso_si_dice_alla_fine(finestra, monkeypatch):
    from tva_app import tracciamento

    monkeypatch.setattr(tracciamento, "RIPROVA_FRAME", 3)
    analisi, scena = finestra.analisi, finestra.scena
    finestra.rete = scena.Rete(sparito=lambda indice: indice >= 20)
    analisi.indica_atleta(scena.riquadro(scena.atleta(0)), 0)
    finestra.scheda_corpo.pulsante.click()
    assert _attendi(lambda: finestra.lavoro_corpo is None and analisi.corpo_riconosciuto())
    messaggio = finestra.statusBar().currentMessage()
    assert "camera 1: 20 fotogrammi su 30" in messaggio
    assert "atleta perso in 10 fotogrammi (dal 21)" in messaggio and "Indica sul video" in messaggio
    assert len(analisi.traccia_punti("ginocchio sx")) == 20  # mai i punti dell'allenatrice
