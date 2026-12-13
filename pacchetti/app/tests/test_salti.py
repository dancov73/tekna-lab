"""Lungo e triplo: l'asse di battuta nella scena, la lista con l'atterraggio facoltativo e la scheda del
salto, su una corsa inventata."""

import os
import time

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tva_app.controllo import CENTRO_DI_MASSA, Analisi
from tva_app.finestra import Finestra
from tva_app.oggetti import da_disegnare, descrivi, ha_oggetti, metti, nel_video, oggetto, prossimo_da_mettere
from tva_app.tipo import ALLA_SCHEDA_SCENA, lista_del_tipo, prossimo_da_segnare, scheda_del_tipo
from tva_core import Piano, solido
from tva_core.oggetti import LARGHEZZA_DELL_ASSE_M, LUNGHEZZA_DELL_ASSE_M, SEGNO_DELLA_LINEA_M

ASSE = "asse"


@pytest.fixture
def analisi(video_di_prova, cache):
    """Un salto senza calibrazione: 30 fotogrammi a 30 al secondo."""
    analisi = Analisi.da_video(video_di_prova, **cache)
    analisi.imposta_tipo_analisi("lungo_triplo")
    return analisi


@pytest.fixture
def calibrata(corsa):
    """La corsa inventata come rincorsa di un salto: piano calibrato, 240 fotogrammi al secondo; appoggio
    destro dal 26 al 48, sinistro dal 76 al 99, destro dal 126; il centro di massa c'è nei voli."""
    corsa.corpo_nei_voli(corsa.analisi)
    corsa.analisi.imposta_tipo_analisi("lungo_triplo")
    return corsa.analisi


def _px(analisi, x_m: float, y_m: float = 0.0) -> tuple[float, float]:
    x, y = analisi.calibrazione(Piano.MOTO).in_pixel([(x_m, y_m)])[0]
    return float(x), float(y)


def _evento(analisi, frame, etichetta):
    analisi.vai(frame)
    analisi.aggiungi_evento(etichetta)


def _punto(analisi, frame, punto, xy):
    analisi.vai(frame)
    analisi.punto_corrente = punto
    analisi.tocca(*xy)


def _voci(analisi) -> dict[str, dict]:
    return {titolo: {r.nome: r for r in righe} for titolo, righe in scheda_del_tipo(analisi)}


# --------------------------------------------------------------------------- l'asse di battuta


def test_l_asse_di_battuta_e_l_oggetto_del_salto(calibrata):
    assert ha_oggetti(calibrata) and [o.chiave for o in nel_video(calibrata)] == [ASSE]
    assert prossimo_da_mettere(calibrata).chiave == ASSE
    metti(calibrata, ASSE, *_px(calibrata, 3.40))
    asse = oggetto(calibrata, ASSE)
    assert asse.messo and asse.nel_piano == pytest.approx((3.40, 0.0), abs=1e-6)
    assert prossimo_da_mettere(calibrata) is None and descrivi(asse, calibrata) == "sul video"
    (disegno,) = da_disegnare(calibrata)
    # Di fianco: l'asse a terra, che finisce sulla linea di stacco, e un segno sopra la linea.
    assert disegno.etichetta == "asse" and not disegno.a_occhio and disegno.bordi == ()
    assert disegno.contorno[0] == pytest.approx(_px(calibrata, 3.40 - LARGHEZZA_DELL_ASSE_M), abs=1e-6)
    assert disegno.contorno[-1] == pytest.approx(_px(calibrata, 3.40, SEGNO_DELLA_LINEA_M), abs=1e-6)
    # Nello spazio: una tavola sottile, da un bordo all'altro della pedana, fino alla linea di stacco.
    tavola = solido("asse", {})
    punti = tavola.triangoli.reshape(-1, 3)
    assert tavola.triangoli.shape == (12, 3, 3) and tavola.spigoli.shape == (4, 2, 3)
    assert (punti[:, 0].min(), punti[:, 0].max()) == (-LARGHEZZA_DELL_ASSE_M, 0.0)
    assert punti[:, 2].max() - punti[:, 2].min() == pytest.approx(LUNGHEZZA_DELL_ASSE_M)


# --------------------------------------------------------------------------- la lista


def test_la_lista_del_salto_offre_l_atterraggio_senza_aspettarlo(analisi):
    righe = lista_del_tipo(analisi)
    assert [r.evento.chiave for r in righe] == ["stacco", "atterraggio", "passi"]
    assert [r.evento.facoltativo for r in righe] == [False, True, False]
    assert prossimo_da_segnare(righe).chiave == "stacco"
    _evento(analisi, 5, "stacco del salto")
    righe = lista_del_tipo(analisi)
    assert righe[0].fatto and prossimo_da_segnare(righe) is None  # l'atterraggio serve solo al triplo
    _evento(analisi, 9, "atterraggio in buca")
    assert lista_del_tipo(analisi)[1].fatto


# --------------------------------------------------------------------------- la scheda


def test_la_scheda_del_salto_dice_che_cosa_manca(analisi):
    voci = _voci(analisi)
    # i tre balzi ci sono solo nel triplo
    assert list(voci) == ["Rincorsa", "Stacco", "Angoli nell'appoggio di stacco"]
    assert voci["Rincorsa"]["ultimi due passi"].manca == "manca stacco del salto"
    assert {r.manca for r in voci["Stacco"].values()} == {"manca stacco del salto"}

    _evento(analisi, 5, "stacco del salto")
    stacco = _voci(analisi)["Stacco"]
    punta = stacco["punta del piede e linea di stacco"]
    assert (punta.manca, punta.porta) == ("manca l'asse di battuta", ALLA_SCHEDA_SCENA)
    assert stacco["appoggio allo stacco"].manca == "manca il contatto prima (dx o sx)"
    assert stacco["velocità del centro di massa"].manca.startswith("manca il centro di massa")
    metti(analisi, ASSE, 200, 150)
    stacco = _voci(analisi)["Stacco"]
    assert stacco["punta del piede e linea di stacco"].manca == "serve la calibrazione"
    _evento(analisi, 2, "contatto sx")
    assert _voci(analisi)["Stacco"]["appoggio allo stacco"].valore == f"{3 / 30:.3f} s"


def test_la_scheda_del_lungo_legge_la_rincorsa_e_lo_stacco(calibrata):
    calibrata.vai(126)
    calibrata.cancella_eventi_nel_frame()  # un lungo: dopo lo stacco non ci sono altri appoggi
    _evento(calibrata, 99, "stacco del salto")  # lo stacco sinistro della corsa è lo stacco del salto
    metti(calibrata, ASSE, *_px(calibrata, 3.40))
    _punto(calibrata, 30, "metatarso dx", _px(calibrata, 1.00, 0.02))
    _punto(calibrata, 80, "metatarso sx", _px(calibrata, 3.20, 0.02))
    _punto(calibrata, 98, "punta sx", _px(calibrata, 3.32, 0.01))  # l'ultimo fotogramma a terra

    voci = _voci(calibrata)
    assert list(voci) == ["Rincorsa", "Stacco", "Angoli nell'appoggio di stacco"]
    # Del penultimo passo manca il contatto prima: si dice solo l'ultimo, fino all'appoggio di stacco.
    assert voci["Rincorsa"]["ultimi due passi"].valore == "ultimo 2.20 m"
    stacco = voci["Stacco"]
    assert stacco["punta del piede e linea di stacco"].valore == "8.0 cm prima della linea di stacco"
    assert stacco["appoggio allo stacco"].valore == f"{23 / 240:.3f} s"
    moto = calibrata.moto_di(CENTRO_DI_MASSA)
    avanti, alto = moto.moto.velocita[int(np.flatnonzero(moto.frame == 99)[0])]
    assert (
        stacco["velocità del centro di massa"].valore
        == f"{avanti:.2f} m/s in avanti · {alto:.2f} m/s in alto"
    )
    assert stacco["angolo di stacco"].valore == f"{np.degrees(np.arctan2(alto, avanti)):.1f}°"
    assert 5 < np.degrees(np.arctan2(alto, avanti)) < 12  # la corsa inventata stacca bassa
    # Nell'appoggio i punti del corpo non ci sono: la velocità al contatto non si sa.
    persa = stacco["velocità persa nell'appoggio di stacco"]
    assert persa.manca == "servono i punti del corpo anche nei fotogrammi attorno"

    # La punta oltre la linea: lo dice, senza giudicare.
    _punto(calibrata, 98, "punta sx", _px(calibrata, 3.43, 0.01))
    oltre = _voci(calibrata)["Stacco"]["punta del piede e linea di stacco"]
    assert oltre.valore == "3.0 cm oltre la linea di stacco"


def test_nel_triplo_i_tre_balzi_e_quanto_pesano(calibrata):
    # Dopo lo stacco (al 99) due appoggi, destro al 126 e sinistro al 129, e l'atterraggio al 130.
    _evento(calibrata, 99, "stacco del salto")
    _evento(calibrata, 128, "stacco dx")
    _evento(calibrata, 129, "contatto sx")
    _evento(calibrata, 130, "stacco sx")
    balzi = _voci(calibrata)["I tre balzi"]["lunghezze e proporzioni"]
    assert balzi.manca == "manca atterraggio in buca (triplo)"
    _evento(calibrata, 130, "atterraggio in buca")
    assert _voci(calibrata)["I tre balzi"]["lunghezze e proporzioni"].manca == "mancano i punti del piede"
    _punto(calibrata, 80, "metatarso sx", _px(calibrata, 3.20, 0.02))
    _punto(calibrata, 126, "metatarso dx", _px(calibrata, 8.80, 0.02))
    _punto(calibrata, 129, "metatarso sx", _px(calibrata, 13.30, 0.02))
    _punto(calibrata, 130, "metatarso dx", _px(calibrata, 18.40, 0.0))
    balzi = _voci(calibrata)["I tre balzi"]
    assert balzi["lunghezze e proporzioni"].valore == "5.60 · 4.50 · 5.10 m"
    assert balzi["sul totale"].valore == "37% · 30% · 34% di 15.20 m"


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
def finestra(applicazione, tmp_path, calibrata):
    QSettings().clear()
    QSettings().setValue("vista/passo", "segna")
    finestra = Finestra(calibrata, cartella_proxy=tmp_path / "proxy")
    finestra.resize(1400, 900)
    finestra.show()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def test_nel_passo_segna_l_asse_si_mette_e_l_atterraggio_si_offre(finestra):
    analisi, lista = finestra.analisi, finestra.lista_del_tipo
    # La lista: i passi ci sono già, lo stacco è il prossimo; l'atterraggio si può segnare, ma non è
    # atteso, e finché manca non si conta.
    assert lista.conto.text() == "1 DI 2" and lista.prossimo.chiave == "stacco"
    stacco, atterraggio, _passi = lista._righe
    assert stacco.segna.isVisible() and stacco.segna.text() == "Segna qui · Invio"
    assert atterraggio.segna.isVisible() and atterraggio.segna.text() == "Segna qui"
    assert atterraggio.segna.property("tipo") != "primario"
    finestra._vai(130)
    QTest.mouseClick(atterraggio.segna, Qt.MouseButton.LeftButton)
    assert (130, "atterraggio in buca") in analisi.eventi()
    assert lista.conto.text() == "2 DI 3" and not atterraggio.segna.isVisible()
    assert lista.prossimo.chiave == "stacco"  # Invio segna ancora lo stacco

    # La scheda Scena: un oggetto solo, senza gara e senza numeri.
    schede, posto = finestra._posto_della_scena
    assert schede.isTabVisible(posto)
    finestra._scegli_passo("scena")
    schede.setCurrentIndex(posto)
    QApplication.processEvents()
    scena, vista = finestra.scheda_scena, finestra.vista
    assert not scena.riquadro_gara.isVisible() and scena._in_piu is None
    assert scena.conto.text() == "0 DI 1" and scena._righe[0].nome.text() == "asse di battuta"
    QTest.mouseClick(scena._righe[0].metti, Qt.MouseButton.LeftButton)
    assert vista.oggetto_in_mano == ASSE and "linea di stacco" in finestra.statusBar().currentMessage()
    dove = vista._a_widget(vista._adattamento(), *_px(analisi, 3.40)).toPoint()
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=dove)
    assert vista.oggetto_in_mano is None and scena.conto.text() == "TUTTI MESSI"
    assert oggetto(analisi, ASSE).nel_piano == pytest.approx((3.40, 0.0), abs=0.02)
    assert scena.riquadro.isVisible() and scena._campi == {}  # dell'asse non c'è niente da scrivere
