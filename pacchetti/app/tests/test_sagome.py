"""Le sagome da trascinare: un oggetto della scena si prende sul video e si sposta, la maniglia di quello
scelto misura la sua dimensione, la lente ingrandisce il punto che si porta, Alt e una freccia ritoccano."""

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tva_app.controllo import Analisi
from tva_app.finestra import Finestra
from tva_app.oggetti import (
    POSTO,
    da_disegnare,
    descrivi,
    fermo,
    lascia_trascinato,
    messi,
    metti,
    oggetto,
    ritocca,
    scegli_gara,
    scrivi_dimensione,
    scrivi_distanza,
    scrivi_numero,
    scrivi_zero,
    trascinato,
)
from tva_app.tipo import scheda_del_tipo
from tva_app.vista import RAGGIO_LENTE_OGGETTO, SCARTO_LENTE_OGGETTO
from tva_core import LINEA, Piano
from tva_core.oggetti import ALTEZZA, INCLINAZIONE
from tva_core.ultima_scena import numeri_della_scena

DAVANTI, DIETRO, PRIMO = "blocco_davanti", "blocco_dietro", "ostacolo_1"
RAGAZZI = "fidal2026:ragazzi:60"
"""Sei ostacoli alti 0,60: il primo a 12 m dalla partenza, poi ogni 7,50."""


def _px(analisi, x_m: float, y_m: float = 0.0) -> tuple[float, float]:
    """Dove cade sul video un punto del piano della corsa."""
    x, y = analisi.calibrazione(Piano.MOTO).in_pixel([(x_m, y_m)])[0]
    return float(x), float(y)


@pytest.fixture
def blocchi(corsa):
    """Una partenza dai blocchi calibrata (il piano va da 0 a 3 m): la linea a 2 m, un blocco a 1,5."""
    analisi = corsa.analisi
    analisi.imposta_tipo_analisi("blocchi")
    metti(analisi, LINEA, *_px(analisi, 2.0))
    metti(analisi, DAVANTI, *_px(analisi, 1.5))
    return analisi


@pytest.fixture
def ostacoli(corsa):
    """Gli ostacoli, calibrati: uno a 1,5 m, senza altezza detta."""
    analisi = corsa.analisi
    analisi.imposta_tipo_analisi("ostacoli")
    metti(analisi, PRIMO, *_px(analisi, 1.5))
    return analisi


def _disegno(analisi, chiave):
    return next(d for d in da_disegnare(analisi) if d.chiave == chiave)


# --------------------------------------------------------------------------- spostare


def test_un_oggetto_trascinato_resta_a_terra_e_scorre_lungo_la_corsa(blocchi):
    x, y = _px(blocchi, 1.4)
    sotto = _px(blocchi, 1.4, -0.15)  # il puntatore è sceso lungo la verticale: l'oggetto resta a terra
    blocchi.modificata = False
    portato = trascinato(blocchi, DAVANTI, POSTO, *sotto)
    assert portato.posto == pytest.approx((x, y), abs=1e-6) and portato.etichetta == "0.60 m dalla linea"
    assert not blocchi.modificata and oggetto(blocchi, DAVANTI).x_m == pytest.approx(-0.5)  # è un'anteprima

    assert lascia_trascinato(blocchi, DAVANTI, POSTO, *sotto) and blocchi.modificata
    davanti = oggetto(blocchi, DAVANTI)
    assert davanti.nel_piano == pytest.approx((1.4, 0.0), abs=1e-6) and not davanti.scritta
    assert descrivi(davanti) == "0.60 m dalla linea"
    assert not lascia_trascinato(blocchi, DAVANTI, POSTO, *sotto)  # è già lì: non cambia niente

    # Con Alt va dove lo si porta, anche in alto e in basso.
    assert trascinato(blocchi, DAVANTI, POSTO, *sotto, libero=True).posto == sotto
    assert lascia_trascinato(blocchi, DAVANTI, POSTO, *sotto, libero=True)
    assert oggetto(blocchi, DAVANTI).posto == sotto
    # Fuori dal video non si lascia: resta dov'era.
    assert not lascia_trascinato(blocchi, DAVANTI, POSTO, -40.0, y, libero=True)
    assert oggetto(blocchi, DAVANTI).posto == sotto

    # La linea si sposta come gli altri: le distanze si contano da lei.
    assert lascia_trascinato(blocchi, LINEA, POSTO, *_px(blocchi, 2.1))
    assert oggetto(blocchi, LINEA).nel_piano == pytest.approx((2.1, 0.0), abs=1e-6)


def test_quello_che_sta_dove_dice_un_numero_non_si_trascina(blocchi, corsa):
    assert fermo(blocchi, DAVANTI, POSTO) == ""
    assert fermo(blocchi, DIETRO, POSTO) == "in questa camera non è ancora sul video"
    scrivi_distanza(blocchi, DAVANTI, 0.52)
    assert "numero scritto" in fermo(blocchi, DAVANTI, POSTO) and _disegno(blocchi, DAVANTI).fermo
    x, y = _px(blocchi, 1.4)
    assert trascinato(blocchi, DAVANTI, POSTO, x, y) is None
    assert not lascia_trascinato(blocchi, DAVANTI, POSTO, x, y)
    assert oggetto(blocchi, DAVANTI).x_m == -0.52
    assert "numero scritto" in ritocca(blocchi, DAVANTI, lungo=1)

    blocchi.imposta_tipo_analisi("ostacoli")  # un ostacolo con il suo numero, con la gara e lo zero
    scegli_gara(blocchi, RAGAZZI)
    scrivi_zero(blocchi, 10.5)
    metti(blocchi, PRIMO, *_px(blocchi, 1.44))
    assert oggetto(blocchi, PRIMO).numero == 1 and "dove dice la gara" in fermo(blocchi, PRIMO, POSTO)
    scrivi_numero(blocchi, PRIMO, None)  # senza numero torna a valere il clic, e si trascina
    assert fermo(blocchi, PRIMO, POSTO) == "" and lascia_trascinato(blocchi, PRIMO, POSTO, x, y)


def test_senza_calibrazione_si_trascina_a_mano_libera_e_la_maniglia_non_c_e(video_di_prova, cache):
    analisi = Analisi.da_video(video_di_prova, **cache)
    analisi.imposta_tipo_analisi("blocchi")
    metti(analisi, DAVANTI, 170, 151)
    disegno = _disegno(analisi, DAVANTI)
    assert disegno.maniglia is None and disegno.dimensione is None and not disegno.fermo
    assert "serve il piano della corsa calibrato" in fermo(analisi, DAVANTI, INCLINAZIONE)
    assert trascinato(analisi, DAVANTI, POSTO, 150, 140).posto == (150.0, 140.0)
    assert lascia_trascinato(analisi, DAVANTI, POSTO, 150, 140)
    assert oggetto(analisi, DAVANTI).posto == (150.0, 140.0)
    assert "serve il piano della corsa calibrato" in ritocca(analisi, DAVANTI, lungo=1)
    assert "serve il piano della corsa calibrato" in ritocca(analisi, DAVANTI, dimensione=1)


# --------------------------------------------------------------------------- misurare con la maniglia


def test_la_maniglia_dell_ostacolo_ne_misura_l_altezza_sul_video(ostacoli):
    disegno = _disegno(ostacoli, PRIMO)
    assert disegno.dimensione == ALTEZZA and disegno.a_occhio and not disegno.maniglia_ferma
    assert disegno.maniglia == pytest.approx(_px(ostacoli, 1.5, 0.84), abs=1e-6)  # dove si disegna

    cima = _px(ostacoli, 1.52, 0.763)  # in cima all'ostacolo vero: un po' di lato non conta
    portato = trascinato(ostacoli, PRIMO, ALTEZZA, *cima)
    assert portato.etichetta == "alto 0.76 m" and not portato.a_occhio
    assert portato.maniglia == pytest.approx(_px(ostacoli, 1.5, 0.76), abs=1e-6)
    assert oggetto(ostacoli, PRIMO).dimensioni == {}  # è un'anteprima

    assert lascia_trascinato(ostacoli, PRIMO, ALTEZZA, *cima)
    primo = oggetto(ostacoli, PRIMO)
    assert primo.dimensioni == {ALTEZZA: 0.76} and primo.dal_video == {ALTEZZA}
    assert descrivi(primo, ostacoli) == "alto 0.76 m, dal video"
    assert messi(ostacoli)[PRIMO].dimensioni == {} and messi(ostacoli)[PRIMO].dal_video == {ALTEZZA: 0.76}
    riga = {r.nome: r for _titolo, righe in scheda_del_tipo(ostacoli) for r in righe}["ostacolo"]
    assert riga.valore == "alto 0.76 m · dal video"

    scegli_gara(ostacoli, RAGAZZI)  # la gara dice 0,60 per tutti: su questo vale la misura
    assert oggetto(ostacoli, PRIMO).dimensioni == {ALTEZZA: 0.76}
    scrivi_dimensione(ostacoli, PRIMO, ALTEZZA, 0.84)  # detta: vale lei, e la maniglia si ferma
    assert oggetto(ostacoli, PRIMO).dimensioni == {ALTEZZA: 0.84} and not oggetto(ostacoli, PRIMO).dal_video
    assert "l'altezza è scritta" in fermo(ostacoli, PRIMO, ALTEZZA)
    assert _disegno(ostacoli, PRIMO).maniglia_ferma and trascinato(ostacoli, PRIMO, ALTEZZA, *cima) is None
    assert "l'altezza è scritta" in ritocca(ostacoli, PRIMO, dimensione=1)
    scrivi_dimensione(ostacoli, PRIMO, ALTEZZA, None)  # cancellata: torna quella misurata
    assert oggetto(ostacoli, PRIMO).dal_video == {ALTEZZA} and fermo(ostacoli, PRIMO, ALTEZZA) == ""


def test_la_maniglia_del_blocco_ne_misura_l_inclinazione(blocchi):
    disegno = _disegno(blocchi, DAVANTI)
    assert disegno.dimensione == INCLINAZIONE and disegno.maniglia is not None
    assert _disegno(blocchi, LINEA).maniglia is None  # la linea non ha dimensioni
    # La pedana sale all'indietro: la maniglia portata 10 cm indietro e 12 in alto fa 50 gradi.
    assert lascia_trascinato(blocchi, DAVANTI, INCLINAZIONE, *_px(blocchi, 1.5 - 0.10, 0.12))
    davanti = oggetto(blocchi, DAVANTI)
    assert davanti.dimensioni == {INCLINAZIONE: 50.0} and davanti.dal_video == {INCLINAZIONE}
    assert descrivi(davanti) == "0.50 m dalla linea · 50° dal video"
    righe = {r.nome: r for _titolo, righe in scheda_del_tipo(blocchi) for r in righe}
    assert righe["inclinazione dei blocchi"].valore == "davanti 50° (dal video)"


def test_la_misura_si_salva_con_la_sessione_ma_non_si_ricorda_per_un_altra_volta(ostacoli, tmp_path):
    lascia_trascinato(ostacoli, PRIMO, ALTEZZA, *_px(ostacoli, 1.5, 0.76))
    riaperta = Analisi.da_file_sessione(ostacoli.salva(tmp_path / "prova.tva.json"))
    assert messi(riaperta) == messi(ostacoli) and oggetto(riaperta, PRIMO).dal_video == {ALTEZZA}
    # È di questo video, come il clic: «Come l'ultima volta» non la porta.
    assert numeri_della_scena(ostacoli.sessione.impostazioni["scena"]) == {}


# --------------------------------------------------------------------------- un colpo di freccia


def test_un_colpo_di_freccia_sposta_di_un_centimetro_o_cambia_la_dimensione_di_un_passo(blocchi):
    assert ritocca(blocchi, DAVANTI, lungo=1) == ""
    assert oggetto(blocchi, DAVANTI).nel_piano == pytest.approx((1.51, 0.0), abs=1e-6)
    assert ritocca(blocchi, DAVANTI, lungo=-3) == ""
    assert oggetto(blocchi, DAVANTI).nel_piano == pytest.approx((1.48, 0.0), abs=1e-6)
    # La dimensione parte da dove è disegnata (45°) e diventa misurata sul video.
    assert ritocca(blocchi, DAVANTI, dimensione=2) == ""
    assert oggetto(blocchi, DAVANTI).dimensioni == {INCLINAZIONE: 47.0}
    assert oggetto(blocchi, DAVANTI).dal_video == {INCLINAZIONE}
    assert ritocca(blocchi, DAVANTI, dimensione=-1) == ""
    assert oggetto(blocchi, DAVANTI).dimensioni == {INCLINAZIONE: 46.0}
    assert ritocca(blocchi, LINEA, dimensione=1) == "non ha una dimensione da regolare"
    assert ritocca(blocchi, DIETRO, lungo=1) == "in questa camera non è ancora sul video"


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


def _finestra(analisi, tmp_path):
    QSettings().clear()
    QSettings().setValue("vista/passo", "segna")
    finestra = Finestra(analisi, cartella_proxy=tmp_path / "proxy")
    finestra.resize(1400, 900)
    finestra.show()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    schede, posto = finestra._posto_della_scena
    finestra._scegli_passo("scena")
    schede.setCurrentIndex(posto)
    QApplication.processEvents()  # la scheda prende posto: i clic cadono sui suoi pulsanti
    return finestra


@pytest.fixture
def finestra_ostacoli(applicazione, tmp_path, ostacoli):
    finestra = _finestra(ostacoli, tmp_path)
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


@pytest.fixture
def finestra_blocchi(applicazione, tmp_path, blocchi):
    finestra = _finestra(blocchi, tmp_path)
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def _schermo(finestra, x, y):
    vista = finestra.vista
    return vista._a_widget(vista._adattamento(), float(x), float(y))


def _trascina(finestra, da, a, lascia=True, modificatori=Qt.KeyboardModifier.NoModifier):
    """Preme in `da`, porta fino ad `a` (punti del frame) e, se `lascia`, rilascia."""
    vista = finestra.vista
    inizio, fine = _schermo(finestra, *da), _schermo(finestra, *a)
    QTest.mousePress(vista, Qt.MouseButton.LeftButton, modificatori, inizio.toPoint())
    QTest.mouseMove(vista, ((inizio + fine) / 2).toPoint())
    QTest.mouseMove(vista, fine.toPoint())
    if lascia:
        QTest.mouseRelease(vista, Qt.MouseButton.LeftButton, modificatori, fine.toPoint())
        finestra._registra_storia()  # fra un gesto e l'altro passa del tempo: ognuno è un passo da annullare


def test_un_clic_sull_oggetto_lo_sceglie_e_trascinato_si_sposta(finestra_ostacoli):
    finestra, analisi = finestra_ostacoli, finestra_ostacoli.analisi
    vista, scena = finestra.vista, finestra.scheda_scena
    assert vista.oggetti_da_prendere and scena.scelto is None and vista.oggetto_scelto is None
    punti = len(analisi.punti_nel_frame())  # i riferimenti della calibrazione
    finestra._registra_storia()

    piede = oggetto(analisi, PRIMO).posto
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=_schermo(finestra, *piede).toPoint())
    assert scena.scelto == PRIMO and vista.oggetto_scelto == PRIMO and scena.riquadro.isVisible()
    assert "Sul video si prende e si trascina" in scena.dove_scelto.text()
    # Il clic era dell'oggetto, non di un punto del corpo; e l'oggetto non si è mosso.
    assert len(analisi.punti_nel_frame()) == punti and oggetto(analisi, PRIMO).posto == piede
    # Un altro clic non lo chiude; un clic lungo il suo montante lo prende lo stesso.
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=_schermo(finestra, *piede).toPoint())
    assert scena.scelto == PRIMO

    arrivo = _px(analisi, 1.8)
    _trascina(finestra, _px(analisi, 1.5, 0.4), _px(analisi, 1.8, 0.4), lascia=False)
    portato = vista._oggetto_trascinato
    assert portato is not None and portato.posto == pytest.approx(arrivo, abs=0.6)
    assert oggetto(analisi, PRIMO).posto == piede  # finché non lo si lascia resta dov'era
    # Accanto al punto che si porta c'è la lente: il suo bordo chiaro, in alto a sinistra del punto.
    qui = _schermo(finestra, *portato.posto)
    lontano = RAGGIO_LENTE_OGGETTO + SCARTO_LENTE_OGGETTO
    bordo = QPointF(qui.x() - lontano + RAGGIO_LENTE_OGGETTO, qui.y() - lontano - 3)
    assert vista.grab().toImage().pixelColor(bordo.toPoint()).lightness() > 150

    fine = _schermo(finestra, *_px(analisi, 1.8, 0.4)).toPoint()
    QTest.mouseRelease(vista, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, fine)
    finestra._registra_storia()
    assert vista._oggetto_trascinato is None and vista._oggetto_preso is None
    assert oggetto(analisi, PRIMO).nel_piano == pytest.approx((1.8, 0.0), abs=0.02)
    assert finestra.statusBar().currentMessage().startswith("Ostacolo 1: altezza da dire")
    assert vista.grab().toImage().pixelColor(bordo.toPoint()).lightness() < 150  # la lente non c'è più

    finestra._annulla()  # un passo solo, e la finestra resta quella
    assert finestra.storia.solo_contenuti and oggetto(finestra.analisi, PRIMO).posto == piede


def test_la_maniglia_si_trascina_e_esc_lascia_com_era(finestra_ostacoli):
    finestra, analisi = finestra_ostacoli, finestra_ostacoli.analisi
    vista, scena = finestra.vista, finestra.scheda_scena
    piede = oggetto(analisi, PRIMO).posto
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=_schermo(finestra, *piede).toPoint())
    maniglia, punti = _disegno(analisi, PRIMO).maniglia, len(analisi.punti_nel_frame())

    _trascina(finestra, maniglia, _px(analisi, 1.5, 0.60), lascia=False)
    assert vista._oggetto_trascinato.etichetta == "alto 0.60 m"
    QTest.keyClick(vista, Qt.Key.Key_Escape)
    assert vista._oggetto_trascinato is None and vista._oggetto_preso is None
    QTest.mouseRelease(vista, Qt.MouseButton.LeftButton, pos=_schermo(finestra, *maniglia).toPoint())
    assert oggetto(analisi, PRIMO).dimensioni == {} and len(analisi.punti_nel_frame()) == punti

    _trascina(finestra, maniglia, _px(analisi, 1.5, 0.76))
    assert oggetto(analisi, PRIMO).dimensioni == {ALTEZZA: pytest.approx(0.76, abs=0.011)}
    assert oggetto(analisi, PRIMO).dal_video == {ALTEZZA} and oggetto(analisi, PRIMO).posto == piede
    assert scena._campi[ALTEZZA].text() == "" and "dal video" in scena._campi[ALTEZZA].placeholderText()
    assert "misurata sul video" in scena.nota.text()
    assert "dal video" in scena._righe[0].quanto.text()


def test_un_oggetto_scritto_con_un_numero_sul_video_non_si_muove_e_dice_perche(finestra_blocchi):
    finestra, analisi = finestra_blocchi, finestra_blocchi.analisi
    scrivi_distanza(analisi, DAVANTI, 0.52)
    finestra._aggiorna()
    dove = oggetto(analisi, DAVANTI).posto
    _trascina(finestra, dove, _px(analisi, 1.2))
    assert finestra.scheda_scena.scelto == DAVANTI  # il clic lo sceglie lo stesso
    assert oggetto(analisi, DAVANTI).posto == dove and oggetto(analisi, DAVANTI).x_m == -0.52
    assert finestra.statusBar().currentMessage().startswith("Sta dove dice il numero scritto")


def test_alt_e_una_freccia_ritoccano_l_oggetto_scelto(finestra_blocchi):
    finestra, analisi = finestra_blocchi, finestra_blocchi.analisi
    QTest.keyClick(finestra, Qt.Key.Key_Right, Qt.KeyboardModifier.AltModifier)
    assert "Prima scegli un oggetto" in finestra.statusBar().currentMessage()
    assert oggetto(analisi, DAVANTI).nel_piano == pytest.approx((1.5, 0.0), abs=1e-6)

    QTest.mouseClick(
        finestra.vista, Qt.MouseButton.LeftButton, pos=_schermo(finestra, *_px(analisi, 1.5)).toPoint()
    )
    assert finestra.scheda_scena.scelto == DAVANTI and finestra.vista.corsa_verso_destra()
    QTest.keyClick(finestra, Qt.Key.Key_Right, Qt.KeyboardModifier.AltModifier)
    QTest.keyClick(finestra, Qt.Key.Key_Right, Qt.KeyboardModifier.AltModifier)
    assert oggetto(analisi, DAVANTI).nel_piano == pytest.approx((1.52, 0.0), abs=1e-6)
    QTest.keyClick(finestra, Qt.Key.Key_Left, Qt.KeyboardModifier.AltModifier)
    assert oggetto(analisi, DAVANTI).nel_piano == pytest.approx((1.51, 0.0), abs=1e-6)
    assert finestra.statusBar().currentMessage().startswith("Blocco davanti: 0.49 m dalla linea")
    QTest.keyClick(finestra, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
    assert oggetto(analisi, DAVANTI).dimensioni == {INCLINAZIONE: 46.0}
    QTest.keyClick(finestra, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
    assert oggetto(analisi, DAVANTI).dimensioni == {INCLINAZIONE: 45.0}
    # Allo specchio la destra dello schermo è l'altro verso della corsa.
    finestra.vista.specchio = True
    assert not finestra.vista.corsa_verso_destra()

    # Con un'altra scheda davanti le frecce con Alt non toccano gli oggetti.
    schede, _posto = finestra._posto_della_scena
    schede.setCurrentIndex(0)
    QTest.keyClick(finestra, Qt.Key.Key_Right, Qt.KeyboardModifier.AltModifier)
    assert oggetto(analisi, DAVANTI).nel_piano == pytest.approx((1.51, 0.0), abs=1e-6)
    assert not finestra.vista.oggetti_da_prendere
