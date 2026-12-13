"""«Come l'ultima volta»: salvando, i numeri detti della scena si mettono da parte; in un'altra analisi
dello stesso tipo un pulsante della scheda «Scena» li riscrive. I clic non si portano mai."""

import os
import time
from datetime import datetime

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tva_app.benvenuto import ULTIMO_TIPO
from tva_app.controllo import Analisi
from tva_app.finestra import Finestra
from tva_app.oggetti import (
    SCENA,
    come_l_ultima_volta,
    descrivi,
    di_quando,
    gara,
    messi,
    metti,
    nel_video,
    oggetto,
    racconta_i_numeri,
    scegli_gara,
    scrivi_dimensione,
    scrivi_distanza,
    scrivi_numero,
    scrivi_zero,
    ultima_volta,
    zero_dalla_partenza,
)
from tva_core import LINEA, Piano, tipo_di_analisi
from tva_core.oggetti import ALTEZZA, INCLINAZIONE
from tva_io.scene import NOME_DEL_FILE, leggi_scene

DAVANTI, DIETRO, PRIMO = "blocco_davanti", "blocco_dietro", "ostacolo_1"
RAGAZZI = "fidal2026:ragazzi:60"
"""Sei ostacoli alti 0,60: il primo a 12 m dalla partenza, poi ogni 7,50."""
IL_15 = datetime(2026, 11, 15, 9, 30)


def _nuova(video, cache, tipo="blocchi", atleta=None) -> Analisi:
    analisi = Analisi.da_video(video, **cache)
    analisi.imposta_tipo_analisi(tipo)
    analisi.sessione.atleta = atleta
    return analisi


def _con_i_blocchi(analisi, davanti=0.54, gradi=50.0) -> Analisi:
    """Una partenza con i suoi numeri: i blocchi a una distanza e con un'inclinazione, più un clic."""
    metti(analisi, LINEA, 200, 150)
    scrivi_distanza(analisi, DAVANTI, davanti)
    scrivi_dimensione(analisi, DAVANTI, INCLINAZIONE, gradi)
    scrivi_dimensione(analisi, DIETRO, INCLINAZIONE, 65)
    return analisi


@pytest.fixture
def analisi(video_di_prova, cache):
    return _nuova(video_di_prova, cache)


# --------------------------------------------------------------------------- che cosa si ricorda


def test_salvando_si_ricordano_i_numeri_della_scena_e_non_i_clic(analisi, tmp_path, scene_finte):
    metti(analisi, LINEA, 200, 150)
    analisi.salva(tmp_path / "prima.tva.json")
    assert not scene_finte.exists()  # solo un clic: niente da ricordare, e niente file

    _con_i_blocchi(analisi)
    analisi.salva()
    (ricordata,) = leggi_scene(scene_finte).scene
    assert (ricordata.tipo, ricordata.atleta) == ("blocchi", None)
    assert ricordata.numeri == {
        "oggetti": {
            DAVANTI: {"x_m": -0.54, "dimensioni": {INCLINAZIONE: 50.0}},
            DIETRO: {"dimensioni": {INCLINAZIONE: 65.0}},
        }
    }
    testo = (scene_finte / NOME_DEL_FILE).read_text(encoding="utf-8")
    assert "posti" not in testo and "prima" not in testo  # né i clic, né il nome del file della sessione
    # Qui i numeri sono già quelli: non c'è niente da offrire. E salvare di nuovo non riscrive.
    assert ultima_volta(analisi) is None and come_l_ultima_volta(analisi) is None
    assert not analisi.ricorda_la_scena() and leggi_scene(scene_finte).scene == (ricordata,)


def test_un_tipo_senza_oggetti_non_ricorda_e_non_offre(analisi, tmp_path, scene_finte):
    _con_i_blocchi(analisi).salva(tmp_path / "prima.tva.json")
    analisi.imposta_tipo_analisi("corsa")  # la corsa non ha oggetti: quelli dei blocchi restano, ma non suoi
    com_era = dict(analisi.sessione.impostazioni[SCENA])
    assert not analisi.ricorda_la_scena() and ultima_volta(analisi) is None
    assert analisi.sessione.impostazioni[SCENA] == com_era
    assert [s.tipo for s in leggi_scene(scene_finte).scene] == ["blocchi"]


# --------------------------------------------------------------------------- come si riprende


def test_in_un_altra_analisi_dello_stesso_tipo_i_numeri_si_riprendono(analisi, corsa):
    assert _con_i_blocchi(analisi).ricorda_la_scena(IL_15)

    seconda = corsa.analisi  # un altro video, con il piano della corsa calibrato
    seconda.imposta_tipo_analisi("blocchi")
    x, y = (float(v) for v in seconda.calibrazione(Piano.MOTO).in_pixel([(1.0, 0.0)])[0])
    metti(seconda, LINEA, x, y)
    scrivi_distanza(seconda, DAVANTI, 0.60)
    seconda.modificata = False

    ricordata = ultima_volta(seconda)
    assert ricordata is not None and di_quando(ricordata, seconda) == "del 15/11/2026"
    blocchi = tipo_di_analisi("blocchi")
    assert racconta_i_numeri(ricordata.numeri, blocchi) == "blocco davanti 0.54 m, 50° · blocco dietro 65°"

    assert come_l_ultima_volta(seconda) == ricordata and seconda.modificata
    assert messi(seconda)[LINEA].posti == {seconda.id_video: (x, y)}  # il clic resta quello di adesso
    assert [descrivi(o) for o in nel_video(seconda)] == ["0 m", "0.54 m dalla linea · 50°", "da mettere"]
    assert oggetto(seconda, DAVANTI).nel_piano == pytest.approx((0.46, 0.0), abs=1e-6)  # dal numero
    assert oggetto(seconda, DIETRO).dimensioni == {INCLINAZIONE: 65.0}
    assert ultima_volta(seconda) is None  # adesso i numeri sono quelli

    scrivi_dimensione(seconda, DIETRO, INCLINAZIONE, 70)  # un numero diverso: si può tornare a quello
    assert ultima_volta(seconda) == ricordata


def test_vale_la_scena_dello_stesso_atleta_e_se_non_c_e_l_ultima_del_tipo(video_di_prova, cache):
    di_anna = _con_i_blocchi(_nuova(video_di_prova, cache, atleta="anna0001"), gradi=50)
    di_bea = _con_i_blocchi(_nuova(video_di_prova, cache, atleta="bea00002"), gradi=60)
    assert di_anna.ricorda_la_scena(IL_15) and di_bea.ricorda_la_scena(datetime(2026, 11, 16, 9, 30))

    def offerta(atleta):
        nuova = _nuova(video_di_prova, cache, atleta=atleta)
        ricordata = ultima_volta(nuova)
        gradi = ricordata.numeri["oggetti"][DAVANTI]["dimensioni"][INCLINAZIONE]
        return gradi, di_quando(ricordata, nuova)

    assert offerta("anna0001") == (50.0, "del 15/11/2026, con lo stesso atleta")
    assert offerta("bea00002") == (60.0, "del 16/11/2026, con lo stesso atleta")
    assert offerta("carla003") == (60.0, "del 16/11/2026, con un altro atleta")  # la più recente
    assert offerta(None) == (60.0, "del 16/11/2026")
    # Un altro tipo di analisi non vede i numeri dei blocchi.
    assert ultima_volta(_nuova(video_di_prova, cache, tipo="ostacoli", atleta="anna0001")) is None


def test_degli_ostacoli_si_riprendono_la_gara_lo_zero_e_i_numeri(video_di_prova, cache, corsa):
    prima = _nuova(video_di_prova, cache, tipo="ostacoli")
    scegli_gara(prima, RAGAZZI)
    scrivi_zero(prima, 10.5)
    metti(prima, PRIMO, 150, 150)
    scrivi_numero(prima, PRIMO, 1)
    metti(prima, "ostacolo_2", 250, 150)  # solo un clic: di lui non si ricorda niente
    assert prima.ricorda_la_scena(IL_15)

    seconda = corsa.analisi  # il piano calibrato va da 0 a 3 m: con lo zero a 10,5 il primo è a 1,5
    seconda.imposta_tipo_analisi("ostacoli")
    ricordata = ultima_volta(seconda)
    assert racconta_i_numeri(ricordata.numeri, tipo_di_analisi("ostacoli")) == (
        "Ragazzi/e · 60 hs · lo zero a 10.5 m dalla partenza · 1 ostacolo"
    )
    come_l_ultima_volta(seconda)
    assert gara(seconda).chiave == RAGAZZI and zero_dalla_partenza(seconda) == 10.5
    (primo,) = nel_video(seconda)
    assert primo.numero == 1 and primo.dal_numero and primo.nel_piano == pytest.approx((1.5, 0.0))
    assert messi(seconda)[PRIMO].posti == {} and primo.dimensioni == {ALTEZZA: 0.60}  # l'altezza dalla gara

    # Dove il coach ha già messo i suoi ostacoli vengono solo la gara e lo zero.
    terza = _nuova(video_di_prova, cache, tipo="ostacoli")
    metti(terza, PRIMO, 100, 150)
    come_l_ultima_volta(terza)
    assert gara(terza).chiave == RAGAZZI and zero_dalla_partenza(terza) == 10.5
    assert list(messi(terza)) == [PRIMO] and messi(terza)[PRIMO].numero is None


def test_gli_ostacoli_con_la_stessa_altezza_si_raccontano_in_una_parola():
    ostacoli = tipo_di_analisi("ostacoli")
    alti = {"oggetti": {f"ostacolo_{n}": {"dimensioni": {ALTEZZA: 0.84}} for n in (1, 2, 3)}}
    assert racconta_i_numeri(alti, ostacoli) == "3 ostacoli alti 0.84 m"
    alti["oggetti"]["ostacolo_2"] = {"dimensioni": {ALTEZZA: 0.76}}
    assert racconta_i_numeri(alti, ostacoli) == "3 ostacoli"
    assert racconta_i_numeri({"oggetti": {PRIMO: {"dimensioni": {ALTEZZA: 0.76}}}}, ostacoli) == (
        "1 ostacolo alto 0.76 m"
    )


# --------------------------------------------------------------------------- nella finestra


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
def finestra(applicazione, tmp_path, video_di_prova):
    QSettings().clear()
    QSettings().setValue(ULTIMO_TIPO, "blocchi")
    QSettings().setValue("vista/passo", "segna")
    finestra = Finestra(cartella_proxy=tmp_path / "proxy")
    finestra.apri_video(video_di_prova, chiedi=False)
    finestra.resize(1400, 850)
    finestra.show()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    schede, posto = finestra._posto_della_scena
    finestra._scegli_passo("scena")
    schede.setCurrentIndex(posto)
    QApplication.processEvents()  # la scheda prende posto: i clic cadono sui suoi pulsanti
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def test_senza_una_scena_ricordata_il_pulsante_non_c_e(finestra):
    assert not finestra.scheda_scena.riquadro_ultima.isVisible()


@pytest.fixture
def ricordata(video_di_prova, cache):
    """Un'altra partenza dai blocchi, salvata prima: i suoi numeri sono quelli dell'ultima volta."""
    assert _con_i_blocchi(_nuova(video_di_prova, cache)).ricorda_la_scena(IL_15)


def test_come_l_ultima_volta_scrive_i_numeri_e_si_annulla(ricordata, finestra):
    scena, analisi = finestra.scheda_scena, finestra.analisi
    assert scena.riquadro_ultima.isVisible() and scena.come_ultima.text() == "Come l'ultima volta"
    assert "del 15/11/2026: blocco davanti 0.54 m, 50° · blocco dietro 65°" in scena.testo_ultima.text()
    assert [riga.quanto.text() for riga in scena._righe[1:]] == ["da mettere", "da mettere"]
    finestra._registra_storia()

    QTest.mouseClick(scena.come_ultima, Qt.MouseButton.LeftButton)
    assert finestra.statusBar().currentMessage().startswith("Ripresi i numeri del 15/11/2026.")
    assert not scena.riquadro_ultima.isVisible()  # i numeri sono quelli: non c'è altro da riprendere
    assert scena._righe[1].quanto.text() == "0.54 m dalla linea · 50°"
    assert oggetto(analisi, DIETRO).dimensioni == {INCLINAZIONE: 65.0} and analisi.modificata
    finestra._registra_storia()

    finestra._annulla()  # un passo solo, e la finestra resta quella
    assert finestra.storia.solo_contenuti and finestra.scheda_scena is scena
    assert SCENA not in finestra.analisi.sessione.impostazioni and scena.riquadro_ultima.isVisible()
    assert [riga.quanto.text() for riga in scena._righe[1:]] == ["da mettere", "da mettere"]
