"""Il tipo di analisi: si sceglie nella pagina di benvenuto, resta scritto nella sessione, si legge e si
cambia in alto accanto al nome della sessione."""

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tva_app.benvenuto import ULTIMO_TIPO, Benvenuto, tipo_per_le_nuove
from tva_app.controllo import Analisi
from tva_app.finestra import Finestra
from tva_core import ANALISI_LIBERA, TIPI_DI_ANALISI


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
    finestra = Finestra(cartella_proxy=tmp_path / "proxy")
    finestra.resize(1400, 850)
    finestra.show()
    yield finestra
    if finestra.analisi is not None:
        finestra.analisi.modificata = False
    finestra.close()


def _apri(finestra, video) -> None:
    finestra.apri_video(video, chiedi=False)
    assert _attendi(lambda: finestra.vista.tap_possibile)


def test_senza_una_prova_il_benvenuto_chiede_il_tipo(finestra):
    pagina = finestra.centralWidget()
    assert isinstance(pagina, Benvenuto)
    assert list(pagina.tessere) == [tipo.chiave for tipo in TIPI_DI_ANALISI]
    # Si scelgono solo i tipi pronti: gli altri si vedono spenti, con scritto «più avanti».
    assert {chiave for chiave, t in pagina.tessere.items() if t.isEnabled()} == {
        "blocchi", "corsa", "ostacoli", "lungo_triplo", ANALISI_LIBERA,
    }  # fmt: skip
    assert pagina.tessere["staffetta"].sotto.text() == "più avanti"
    # La prima volta è scelta l'analisi libera: aprendo senza toccare niente è tutto come prima.
    assert pagina.tipo() == ANALISI_LIBERA and pagina.nome_scelto.text() == "Analisi libera"
    assert finestra.pulsante_tipo.isHidden()  # il tipo in alto c'è solo con una sessione aperta


def test_un_clic_sulla_tessera_sceglie_il_tipo_e_resta_per_la_prossima_volta(finestra, tmp_path):
    pagina = finestra.centralWidget()
    QTest.mouseClick(pagina.tessere["blocchi"], Qt.MouseButton.LeftButton)
    assert pagina.tipo() == "blocchi" and pagina.nome_scelto.text() == "Partenza dai blocchi"
    assert "il via dato da Dok" in pagina.serve.text()
    assert QSettings().value(ULTIMO_TIPO) == "blocchi" and tipo_per_le_nuove() == "blocchi"
    QTest.mouseClick(pagina.tessere["staffetta"], Qt.MouseButton.LeftButton)  # spenta: non si sceglie
    assert pagina.tipo() == "blocchi"
    altra = Finestra(cartella_proxy=tmp_path / "proxy")  # il programma riaperto: è già scelto l'ultimo
    assert altra.centralWidget().tipo() == "blocchi"
    altra.close()


def test_la_prova_nuova_prende_il_tipo_scelto_e_lo_mostra_in_alto(finestra, video_di_prova):
    QTest.mouseClick(finestra.centralWidget().tessere["blocchi"], Qt.MouseButton.LeftButton)
    _apri(finestra, video_di_prova)
    assert finestra.analisi.tipo_analisi == "blocchi"
    assert finestra.pulsante_tipo.text() == "Partenza dai blocchi" and not finestra.pulsante_tipo.isHidden()
    assert [chiave for chiave, a in finestra.azioni_tipo.items() if a.isChecked()] == ["blocchi"]
    assert not finestra.azioni_tipo["staffetta"].isEnabled()
    assert "più avanti" in finestra.azioni_tipo["staffetta"].text()


def test_il_tipo_si_cambia_in_alto_si_annulla_e_resta_nel_file(finestra, video_di_prova, tmp_path):
    _apri(finestra, video_di_prova)
    assert finestra.analisi.tipo_analisi == ANALISI_LIBERA
    assert finestra.pulsante_tipo.text() == "Analisi libera"
    finestra._registra_storia()
    finestra.analisi.modificata = False

    finestra.azioni_tipo["corsa"].trigger()
    assert finestra.analisi.tipo_analisi == "corsa" and finestra.analisi.modificata
    assert finestra.pulsante_tipo.text() == "Corsa libera o lanciata"
    assert tipo_per_le_nuove() == "corsa"  # è anche quello delle prossime sessioni nuove

    finestra._registra_storia()
    finestra._annulla()
    assert finestra.analisi.tipo_analisi == ANALISI_LIBERA
    assert finestra.pulsante_tipo.text() == "Analisi libera"
    finestra._ripeti()
    assert finestra.analisi.tipo_analisi == "corsa"

    file = finestra.analisi.salva(tmp_path / "prova.tva.json")
    QSettings().setValue(ULTIMO_TIPO, "blocchi")
    finestra.carica(Analisi.da_file_sessione(file))  # una sessione salvata ha il suo tipo: non quello scelto
    assert finestra.analisi.tipo_analisi == "corsa"
    assert finestra.pulsante_tipo.text() == "Corsa libera o lanciata"


def test_un_tipo_che_non_si_puo_scegliere_non_va_alle_sessioni_nuove(finestra, video_di_prova):
    for chiave in ("staffetta", "biathlon"):  # non ancora pronto; mai esistito
        QSettings().setValue(ULTIMO_TIPO, chiave)
        assert tipo_per_le_nuove() == ANALISI_LIBERA
    # Una sessione di un programma più recente, con un tipo che questo non conosce: si legge la chiave.
    _apri(finestra, video_di_prova)
    finestra.analisi.imposta_tipo_analisi("biathlon")
    finestra._aggiorna_titolo()
    assert finestra.pulsante_tipo.text() == "biathlon"
    assert not any(azione.isChecked() for azione in finestra.azioni_tipo.values())


# --------------------------------------------------------------------------- com'è fatta la ripresa


def test_la_ripresa_si_dice_nel_passo_prova_e_resta_nella_sessione(finestra, video_di_prova, tmp_path):
    _apri(finestra, video_di_prova)
    analisi = finestra.analisi
    assert analisi.ripresa() == {}
    assert finestra.campi_ripresa["altezza_m"].text() == "non detta"
    finestra._registra_storia()

    finestra.campi_ripresa["altezza_m"].setValue(1.1)
    finestra.campi_ripresa["altezza_m"].editingFinished.emit()
    QTest.keyClicks(finestra.campi_ripresa["allineata_su"], "  linea di partenza ")
    finestra.campi_ripresa["allineata_su"].editingFinished.emit()
    assert analisi.ripresa() == {"altezza_m": 1.1, "allineata_su": "linea di partenza"}
    assert analisi.modificata

    # Un campo scritto e non ancora lasciato vale lo stesso, quando si salva.
    finestra.campi_ripresa["distanza_m"].setValue(6.5)
    QTest.keyClicks(finestra.campi_ripresa["nota"], "treppiede sul segno giallo")
    analisi.percorso_sessione = tmp_path / "prova.tva.json"
    assert finestra._salva()
    riaperta = Analisi.da_file_sessione(tmp_path / "prova.tva.json")
    assert riaperta.ripresa() == {
        "altezza_m": 1.1,
        "distanza_m": 6.5,
        "allineata_su": "linea di partenza",
        "nota": "treppiede sul segno giallo",
    }
    finestra.carica(riaperta)
    assert finestra.campi_ripresa["distanza_m"].value() == 6.5
    assert finestra.campi_ripresa["nota"].text() == "treppiede sul segno giallo"

    # Zero e il testo vuoto tolgono la voce: non resta niente di scritto a metà.
    for voce in ("altezza_m", "distanza_m"):
        riaperta.imposta_ripresa(voce, 0)
    for voce in ("allineata_su", "nota"):
        riaperta.imposta_ripresa(voce, " ")
    assert riaperta.ripresa() == {} and "ripresa" not in riaperta.sessione.impostazioni
    with pytest.raises(ValueError):
        riaperta.imposta_ripresa("colore", "rosso")
