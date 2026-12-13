"""Gli appoggi segnati in Segna restano com'erano dopo «Riconosci» e dopo lo scheletro che si adatta al video.

Nasce da un dubbio del coach (13/12/2026): «mia impressione è che qualcuno si perda e vada risegnato».
"""

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from tva_app.controllo import Analisi
from tva_app.corpo import CHIAVE_MODO_SCHELETRO, CHIAVE_SCHELETRO
from tva_app.finestra import Finestra
from tva_app.timeline import ALTEZZA_SEMPLICE

SEGNATI = [
    (0, "contatto dx"),  # il primo fotogramma
    (3, "stacco dx"),
    (7, "contatto sx"),
    (8, "stacco sx"),  # un appoggio di un fotogramma solo
    (9, "contatto dx"),
    (12, "contatto sx"),  # tutti e due i piedi a terra
    (13, "stacco dx"),
    (15, "stacco sx"),
    (20, "stacco dx"),  # uno stacco senza contatto
    (22, "contatto dx"),  # un contatto senza stacco
    (24, "contatto dx"),
    (26, "stacco dx"),
    (29, "contatto sx"),  # l'ultimo fotogramma
]


ATTESA_SCHELETRO = 30.0
"""Lo scheletro si adatta in un altro thread: con il PC carico (tutte le prove insieme) ci può mettere."""


def _attendi(condizione, secondi=10.0):
    fine = time.monotonic() + secondi
    while time.monotonic() < fine:
        QApplication.processEvents()
        if condizione():
            return True
        time.sleep(0.01)
    return False


def _adattato(finestra) -> bool:
    return (
        finestra.lavoro_scheletro is None
        and not finestra.analisi.scheletro_da_rifare()
        and bool(finestra.analisi.lunghezze_dello_scheletro())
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


@pytest.fixture
def finestra(applicazione, video_di_prova, cache, tmp_path, rete_finta):
    QSettings().setValue("vista/passo", "segna")
    QSettings().remove(CHIAVE_SCHELETRO)
    QSettings().remove(CHIAVE_MODO_SCHELETRO)
    analisi = Analisi.da_video(video_di_prova, **cache)
    finestra = Finestra(analisi, cartella_proxy=tmp_path / "proxy", cartella_modelli=tmp_path / "modelli")
    finestra.crea_stimatore_corpo = rete_finta.Stimatore
    finestra.resize(1300, 800)
    finestra.show()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def _segna(finestra, eventi) -> None:
    for indice, etichetta in eventi:
        finestra._vai(indice)
        finestra._evento(etichetta)  # il pulsante della scheda Eventi
        finestra._registra_storia()


def _riconosci(finestra) -> None:
    finestra.scheda_corpo.pulsante.click()
    assert _attendi(
        lambda: finestra.lavoro_corpo is None and finestra.analisi.corpo_riconosciuto(), ATTESA_SCHELETRO
    )
    assert _attendi(lambda: _adattato(finestra), ATTESA_SCHELETRO)
    finestra._registra_storia()


def test_segnati_prima_di_riconosci_restano_tutti(finestra):
    analisi = finestra.analisi
    _segna(finestra, SEGNATI)
    assert analisi.eventi() == SEGNATI
    appoggi = analisi.appoggi_dei_piedi()
    _riconosci(finestra)
    assert analisi.eventi() == SEGNATI and analisi.appoggi_dei_piedi() == appoggi
    _riconosci(finestra)  # «Riconosci» un'altra volta, e lo scheletro rifatto a mano
    finestra._rifai_lo_scheletro()
    assert _attendi(lambda: _adattato(finestra), ATTESA_SCHELETRO)
    assert analisi.eventi() == SEGNATI and analisi.appoggi_dei_piedi() == appoggi


def test_segnati_mentre_la_rete_e_lo_scheletro_lavorano(finestra):
    """Il coach non aspetta: segna mentre la rete guarda il video e mentre lo scheletro si adatta."""
    analisi = finestra.analisi
    _segna(finestra, SEGNATI[:4])
    finestra.scheda_corpo.pulsante.click()
    _segna(finestra, SEGNATI[4:8])
    assert _attendi(lambda: finestra.lavoro_corpo is None and analisi.corpo_riconosciuto(), ATTESA_SCHELETRO)
    _attendi(lambda: finestra.lavoro_scheletro is not None, 5.0)
    _segna(finestra, SEGNATI[8:])
    assert _attendi(lambda: _adattato(finestra), ATTESA_SCHELETRO)
    assert analisi.eventi() == SEGNATI


def test_segnati_dopo_lo_scheletro_e_poi_annulla_e_ripeti(finestra):
    analisi = finestra.analisi
    _riconosci(finestra)
    _segna(finestra, SEGNATI)
    assert _attendi(lambda: _adattato(finestra), ATTESA_SCHELETRO)
    assert analisi.eventi() == SEGNATI
    for quanti in range(len(SEGNATI) - 1, len(SEGNATI) - 4, -1):  # un passo, un evento
        finestra._annulla()
        assert analisi.eventi() == SEGNATI[:quanti]
    for quanti in range(len(SEGNATI) - 2, len(SEGNATI) + 1):
        finestra._ripeti()
        assert analisi.eventi() == SEGNATI[:quanti]
    assert _attendi(lambda: _adattato(finestra), ATTESA_SCHELETRO)
    assert analisi.eventi() == SEGNATI


def test_salvati_e_riaperti_con_lo_scheletro(finestra, cache, tmp_path):
    _segna(finestra, SEGNATI)
    _riconosci(finestra)
    salvata = finestra.analisi.salva(tmp_path / "prova.tva.json")
    riaperta = Analisi.da_file_sessione(salvata, **cache)
    assert riaperta.eventi() == SEGNATI and not riaperta.scheletro_da_rifare()


def test_lo_scheletro_resta_fatto_dopo_la_copia_per_l_annulla(finestra):
    """La copia per l'annulla toglieva dalla sessione la voce dello scheletro: 40 ms dopo averlo adattato
    risultava «da rifare», e così finiva anche nel file."""
    _segna(finestra, SEGNATI)
    _riconosci(finestra)  # finisce con la copia
    assert _adattato(finestra)
    finestra._vai(5)
    finestra._evento("momento di prova")
    assert _attendi(lambda: _adattato(finestra), ATTESA_SCHELETRO)
    finestra._registra_storia()
    assert _adattato(finestra)


def test_a_chi_manca_il_compagno_si_dice_e_il_suo_segno_resta(finestra):
    """Un contatto senza il suo stacco non è un appoggio e non ha una fascia: se sparisse anche il suo segno
    dalla linea del tempo sembrerebbe perso."""
    analisi, linea = finestra.analisi, finestra.cursore
    _segna(finestra, SEGNATI)
    assert analisi.eventi_fuori_dalle_fasce() == {
        (20, "stacco dx"): True,
        (22, "contatto dx"): True,
        (29, "contatto sx"): False,  # l'ultimo: l'appoggio arriva alla fine del video, e conta
    }
    testo = finestra.testo_eventi.text()
    assert testo.count("non conta come appoggio") == 2
    assert "stacco dx · <span" in testo and "manca il contatto" in testo and "manca lo stacco" in testo

    finestra.fonte_appoggi.setCurrentIndex(finestra.fonte_appoggi.findData("eventi"))
    linea.grab()

    def segno(indice: int) -> bool:
        """Sopra il binario, dove stanno i segni, in quella colonna c'è qualcosa?"""
        fondo, scala = linea._fondo[1].toImage(), linea.devicePixelRatioF()
        x = round(linea._x(indice) * scala)
        y = round((ALTEZZA_SEMPLICE / 2 + 4 - 5) * scala)
        return any(fondo.pixelColor(x + dx, y).alpha() > 60 for dx in (-1, 0, 1))

    assert segno(20) and segno(22) and segno(29)
    assert not segno(9) and not segno(13)  # questi hanno la loro fascia
    finestra._vai(21)
    finestra._evento("contatto dx")  # ora il 21 e il 22 sono due contatti di fila: manca ancora lo stacco
    finestra._vai(23)
    finestra._evento("stacco dx")
    assert analisi.eventi_fuori_dalle_fasce()[21, "contatto dx"]
    assert (22, "contatto dx") not in analisi.eventi_fuori_dalle_fasce()


def test_i_casi_che_si_confondono(finestra):
    """Trovati dal revisore: due piedi nello stesso fotogramma, un appoggio cominciato prima del video, uno
    stacco che non è di un piede."""
    analisi, linea = finestra.analisi, finestra.cursore
    segnati = [(2, "stacco sx"), (10, "contatto dx"), (10, "stacco sx"), (16, "stacco dx")]
    _segna(finestra, [*segnati, (22, "stacco dal blocco dietro")])
    # Lo stacco sinistro al 10 non ha il contatto, anche se lì c'è il contatto destro, che ce l'ha. Il primo
    # invece chiude un appoggio cominciato prima del video: il contatto non si può segnare, e va bene così.
    assert analisi.eventi_fuori_dalle_fasce() == {(2, "stacco sx"): False, (10, "stacco sx"): True}
    finestra.fonte_appoggi.setCurrentIndex(finestra.fonte_appoggi.findData("eventi"))
    linea.grab()
    fondo, scala = linea._fondo[1].toImage(), linea.devicePixelRatioF()
    y = round((ALTEZZA_SEMPLICE / 2 + 4 - 5) * scala)
    for indice, si_vede in ((2, True), (10, True), (16, False), (22, True)):
        x = round(linea._x(indice) * scala)
        assert any(fondo.pixelColor(x + dx, y).alpha() > 60 for dx in (-1, 0, 1)) is si_vede, indice


def test_annullato_un_ritaglio_lo_scheletro_si_rifa(finestra):
    """Con il video tornato intero, lo scheletro del pezzo ritagliato non basta: non deve dirsi adattato."""
    _segna(finestra, SEGNATI)
    _riconosci(finestra)
    QSettings().setValue(CHIAVE_SCHELETRO, False)  # niente rifacimento in automatico: si guarda lo stato
    analisi = finestra.analisi
    intero = analisi.n_frame
    analisi.vai(20)
    assert analisi.finisci_a(analisi.tempo_master_ns()) == []
    finestra._registra_storia()
    assert analisi.n_frame == 21
    assert finestra.storia.annulla()
    assert finestra.analisi.n_frame == intero and finestra.analisi.scheletro_da_rifare()
