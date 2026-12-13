"""Gli oggetti della scena: la linea e i blocchi messi con un clic o scritti con un numero, la scheda
«Scena» del passo Segna, il disegno sul video e le righe che ne vengono nella scheda della partenza."""

import os
import time

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tva_app.benvenuto import ULTIMO_TIPO
from tva_app.controllo import Analisi
from tva_app.finestra import Finestra
from tva_app.modello import metti_risultato
from tva_app.oggetti import (
    SCENA,
    anteprima,
    da_disegnare,
    da_esportare,
    descrivi,
    messi,
    metti,
    nel_video,
    nello_spazio,
    oggetti_del_tipo,
    oggetto,
    prossimo_da_mettere,
    scrivi_dimensione,
    scrivi_distanza,
    togli,
)
from tva_app.tipo import ALLA_SCHEDA_SCENA, scheda_del_tipo
from tva_core import LINEA, Piano
from tva_core.oggetti import (
    ALTEZZA_DELLA_LINEA_M,
    INCLINAZIONE,
    LARGHEZZA_DELLA_LINEA_M,
    LARGHEZZA_DELLA_PEDANA_M,
    LUNGHEZZA_DELLA_LINEA_M,
)
from tva_modello import Risposta, Scena

DAVANTI, DIETRO = "blocco_davanti", "blocco_dietro"


@pytest.fixture
def analisi(video_di_prova, cache):
    """Una partenza dai blocchi senza calibrazione: 320 × 180 pixel."""
    analisi = Analisi.da_video(video_di_prova, **cache)
    analisi.imposta_tipo_analisi("blocchi")
    return analisi


@pytest.fixture
def calibrata(corsa):
    """Una partenza dai blocchi con il piano della corsa calibrato."""
    corsa.analisi.imposta_tipo_analisi("blocchi")
    return corsa.analisi


def _px(analisi, x_m: float, y_m: float = 0.0) -> tuple[float, float]:
    """Dove cade sul video un punto del piano della corsa."""
    x, y = analisi.calibrazione(Piano.MOTO).in_pixel([(x_m, y_m)])[0]
    return float(x), float(y)


def _voci(analisi) -> dict[str, dict]:
    return {titolo: {r.nome: r for r in righe} for titolo, righe in scheda_del_tipo(analisi)}


# --------------------------------------------------------------------------- nella sessione


def test_gli_oggetti_si_mettono_con_un_clic_nell_ordine_del_tipo(analisi):
    assert [o.chiave for o in oggetti_del_tipo(analisi)] == [LINEA, DAVANTI, DIETRO]
    assert prossimo_da_mettere(analisi).chiave == LINEA and da_disegnare(analisi) == []
    assert SCENA not in analisi.sessione.impostazioni
    analisi.modificata = False

    metti(analisi, LINEA, 200, 150)
    assert analisi.modificata and prossimo_da_mettere(analisi).chiave == DAVANTI
    metti(analisi, DAVANTI, 170, 151)
    metti(analisi, DIETRO, 150, 152)
    assert prossimo_da_mettere(analisi) is None
    # Senza calibrazione sono un segno sul video: i metri non si sanno.
    assert [descrivi(o) for o in nel_video(analisi)] == ["0 m", "sul video", "sul video"]
    disegni = da_disegnare(analisi)
    assert [d.posto for d in disegni] == [(200.0, 150.0), (170.0, 151.0), (150.0, 152.0)]
    assert all(d.contorno is None for d in disegni)
    assert [d.etichetta for d in disegni] == ["linea", "", ""]

    metti(analisi, DIETRO, 148, 152)  # un altro clic lo sposta
    assert oggetto(analisi, DIETRO).posto == (148.0, 152.0)


def test_i_numeri_si_scrivono_e_si_tolgono(analisi):
    scrivi_distanza(analisi, DAVANTI, 0.52)  # i blocchi stanno prima della linea: all'indietro
    davanti = oggetto(analisi, DAVANTI)
    assert davanti.messo and davanti.scritta and davanti.x_m == -0.52 and davanti.posto is None
    assert descrivi(davanti) == "0.52 m dalla linea"
    scrivi_dimensione(analisi, DAVANTI, INCLINAZIONE, 50)
    assert descrivi(oggetto(analisi, DAVANTI)) == "0.52 m dalla linea · 50°"
    assert analisi.sessione.impostazioni[SCENA] == {
        "oggetti": {DAVANTI: {"x_m": -0.52, "dimensioni": {INCLINAZIONE: 50.0}}}
    }

    with pytest.raises(ValueError, match="fra 10 e 90°"):
        scrivi_dimensione(analisi, DAVANTI, INCLINAZIONE, 95)
    with pytest.raises(ValueError, match="non è una dimensione"):
        scrivi_dimensione(analisi, DAVANTI, "altezza_m", 1.0)
    with pytest.raises(ValueError, match="la linea sta a zero"):
        scrivi_distanza(analisi, LINEA, 1.0)
    with pytest.raises(ValueError, match="non è un oggetto"):
        metti(analisi, "ostacolo_1", 10, 10)
    assert descrivi(oggetto(analisi, DAVANTI)) == "0.52 m dalla linea · 50°"  # niente è cambiato

    scrivi_distanza(analisi, DAVANTI, None)
    scrivi_dimensione(analisi, DAVANTI, INCLINAZIONE, None)
    assert not oggetto(analisi, DAVANTI).messo
    assert SCENA not in analisi.sessione.impostazioni  # niente di detto: non resta la voce vuota


def test_gli_oggetti_si_salvano_con_la_sessione_e_togli_li_toglie(analisi, tmp_path):
    metti(analisi, LINEA, 200, 150)
    metti(analisi, DAVANTI, 170, 151)
    scrivi_distanza(analisi, DIETRO, 0.8)
    scrivi_dimensione(analisi, DIETRO, INCLINAZIONE, 65)
    file = analisi.salva(tmp_path / "prova.tva.json")
    riaperta = Analisi.da_file_sessione(file)
    assert messi(riaperta) == messi(analisi) and len(messi(riaperta)) == 3
    assert [descrivi(o) for o in nel_video(riaperta)] == ["0 m", "sul video", "0.80 m dalla linea · 65°"]

    togli(riaperta, DIETRO)  # tutto quello che se ne è detto: la distanza e l'inclinazione
    assert DIETRO not in messi(riaperta) and not oggetto(riaperta, DIETRO).messo
    riaperta.modificata = False
    togli(riaperta, DIETRO)  # non c'è più niente da togliere
    assert not riaperta.modificata


def test_gli_oggetti_sono_del_tipo_di_analisi(analisi):
    metti(analisi, LINEA, 200, 150)
    analisi.imposta_tipo_analisi("corsa")  # la corsa non ha oggetti: non si vedono, ma restano
    assert oggetti_del_tipo(analisi) == () and nel_video(analisi) == [] and da_disegnare(analisi) == []
    assert LINEA in messi(analisi)
    analisi.imposta_tipo_analisi("blocchi")
    assert oggetto(analisi, LINEA).posto == (200.0, 150.0)


def test_con_la_calibrazione_le_distanze_si_misurano_e_la_forma_si_disegna(calibrata):
    metti(calibrata, LINEA, *_px(calibrata, 3.0))
    metti(calibrata, DAVANTI, *_px(calibrata, 2.48))
    metti(calibrata, DIETRO, *_px(calibrata, 2.20))
    davanti = oggetto(calibrata, DAVANTI)
    assert davanti.dalla_linea_m == pytest.approx(0.52, abs=1e-6) and not davanti.scritta
    assert [descrivi(o) for o in nel_video(calibrata)] == ["0 m", "0.52 m dalla linea", "0.80 m dalla linea"]

    disegni = {d.chiave: d for d in da_disegnare(calibrata)}
    # La linea è la verticale sopra di lei, in prospettiva; il blocco la sua pedana.
    assert disegni[LINEA].contorno[0] == pytest.approx(_px(calibrata, 3.0), abs=1e-6)
    assert disegni[LINEA].contorno[-1] == pytest.approx(_px(calibrata, 3.0, ALTEZZA_DELLA_LINEA_M), abs=1e-6)
    assert disegni[DAVANTI].etichetta == "0.52 m" and disegni[DIETRO].etichetta == "0.80 m"
    assert disegni[DAVANTI].contorno[0] == pytest.approx(disegni[DAVANTI].contorno[-1])  # chiuso
    assert disegni[DAVANTI].a_occhio and not disegni[LINEA].a_occhio  # l'inclinazione non è detta
    scrivi_dimensione(calibrata, DAVANTI, INCLINAZIONE, 60)
    assert not {d.chiave: d for d in da_disegnare(calibrata)}[DAVANTI].a_occhio

    # Un numero scritto vale più del clic: il blocco va dove dice il numero, e il clic resta da parte.
    scrivi_distanza(calibrata, DAVANTI, 0.60)
    davanti = oggetto(calibrata, DAVANTI)
    assert davanti.dal_numero and davanti.posto == pytest.approx(_px(calibrata, 2.40), abs=1e-6)
    assert davanti.dal_clic_m == pytest.approx(-0.52, abs=1e-6)
    # Mentre lo si rimette, sotto il puntatore si vede come verrebbe con il clic lì.
    sotto = anteprima(calibrata, DAVANTI, *_px(calibrata, 2.30))
    assert sotto.etichetta == "0.70 m" and sotto.contorno is not None


# --------------------------------------------------------------------------- nello spazio del modello


def _con_il_modello(analisi, girato=False, quanti=8):
    """Un modello inventato: il bacino e i due piedi, fermi. Il piede destro sta davanti, a 9 cm dal
    piano della corsa dalla parte della destra; il sinistro dietro, dall'altra parte."""
    tempi = np.arange(quanti) / 240
    risposta = Risposta(
        np.arange(quanti), tempi, {"thigh": 1.0}, ("knee_angle_r",), np.zeros((quanti, 1)),
        np.ones(1, dtype=bool), ("bflh_r",), np.full((quanti, 1), 0.4), np.full(1, 0.4),
        np.full(quanti, 0.01), (), "motore finto", "abc", "2026-11-17T14:20:05", 1.0,
    )  # fmt: skip
    verso = -1.0 if girato else 1.0  # nel modello l'atleta guarda sempre verso le x che crescono
    corpi = np.array([[verso * 2.6, 0.6, 0.0], [verso * 2.50, 0.05, 0.09], [verso * 2.22, 0.05, -0.09]])
    scena = Scena(
        np.arange(quanti), tempi, ("pelvis", "toes_r", "toes_l"),
        np.tile(corpi.astype(np.float32), (quanti, 1, 1)),
        np.tile(np.eye(3, dtype=np.float32), (quanti, 3, 1, 1)),
        (), (), np.array([0]), np.zeros((quanti, 0, 3), dtype=np.float32), "abc",
    )  # fmt: skip
    metti_risultato(analisi, risposta, scena=scena, girato=girato)
    return scena


def test_nello_spazio_gli_oggetti_stanno_dove_dice_il_piano_e_di_lato_sotto_i_piedi_del_modello(calibrata):
    metti(calibrata, LINEA, *_px(calibrata, 3.0))
    metti(calibrata, DAVANTI, *_px(calibrata, 2.48))
    metti(calibrata, DIETRO, *_px(calibrata, 2.20))
    assert nello_spazio(calibrata) == [] and da_esportare(calibrata) == []  # senza il modello non c'è spazio

    _con_il_modello(calibrata)
    linea, davanti, dietro = nello_spazio(calibrata)
    assert [o.chiave for o in (linea, davanti, dietro)] == [LINEA, DAVANTI, DIETRO]
    # La linea: una striscia a terra che dal suo bordo va in avanti, a cavallo del piano della corsa.
    punti = linea.triangoli.reshape(-1, 3)
    assert (punti[:, 0].min(), punti[:, 0].max()) == pytest.approx((3.0, 3.0 + LARGHEZZA_DELLA_LINEA_M))
    assert punti[:, 1] == pytest.approx(np.zeros(len(punti)), abs=1e-6)
    assert (punti[:, 2].min(), punti[:, 2].max()) == pytest.approx(
        (-LUNGHEZZA_DELLA_LINEA_M / 2, LUNGHEZZA_DELLA_LINEA_M / 2)
    )
    # I blocchi: lungo la corsa dove sono sul video; di lato ognuno sotto il piede più vicino.
    for blocco, avanti, di_lato in ((davanti, 2.48, 0.09), (dietro, 2.20, -0.09)):
        punti = blocco.triangoli.reshape(-1, 3)
        assert punti[:, 0].max() == pytest.approx(avanti, abs=1e-6)  # dove la pedana tocca terra
        assert punti[:, 0].min() < avanti - 0.05 and punti[:, 1].max() > 0.05  # sale all'indietro
        assert punti[:, 2].mean() == pytest.approx(di_lato, abs=1e-6)
        assert np.ptp(punti[:, 2]) == pytest.approx(LARGHEZZA_DELLA_PEDANA_M)
        assert blocco.spigoli.shape == (9, 2, 3)

    # Per i programmi 3D: gli stessi, con il nome e l'arancione.
    esportati = da_esportare(calibrata)
    assert [o.nome for o in esportati] == ["linea di partenza", "blocco davanti", "blocco dietro"]
    assert esportati[1].triangoli == pytest.approx(davanti.triangoli) and esportati[1].colore == (
        1.0,
        0.6,
        0.0,
    )

    # Un atleta che sul piano andava all'indietro è girato, e con lui gli oggetti: allo specchio.
    _con_il_modello(calibrata, girato=True)
    _linea, girato, _dietro = nello_spazio(calibrata)
    punti = girato.triangoli.reshape(-1, 3)
    assert punti[:, 0].min() == pytest.approx(-2.48, abs=1e-6) and punti[:, 0].max() > -2.43
    lati = np.cross(
        girato.triangoli[:, 1] - girato.triangoli[:, 0], girato.triangoli[:, 2] - girato.triangoli[:, 0]
    )
    centro = punti.mean(axis=0)
    fuori = np.einsum("ij,ij->i", lati, girato.triangoli.mean(axis=1) - centro)
    assert (fuori > 0).all()  # le facce guardano ancora in fuori


def test_senza_la_calibrazione_gli_oggetti_nello_spazio_non_ci_sono(analisi):
    metti(analisi, LINEA, 200, 150)
    scrivi_distanza(analisi, DAVANTI, 0.5)
    assert nello_spazio(analisi) == []  # il modello stesso vuole la calibrazione


# --------------------------------------------------------------------------- nella scheda della partenza


def _evento(analisi, frame, etichetta):
    analisi.vai(frame)
    analisi.aggiungi_evento(etichetta)


def _punto(analisi, frame, punto, xy):
    analisi.vai(frame)
    analisi.punto_corrente = punto
    analisi.tocca(*xy)


def test_la_scheda_della_partenza_legge_la_linea_e_i_blocchi(calibrata):
    voci = _voci(calibrata)
    assert next(iter(voci)) == "Linea e blocchi"
    sola = voci["Linea e blocchi"]["oggetti della scena"]
    assert (sola.manca, sola.collegamento, sola.porta) == ("da mettere", "passo Scena", ALLA_SCHEDA_SCENA)

    metti(calibrata, LINEA, *_px(calibrata, 3.0))
    metti(calibrata, DAVANTI, *_px(calibrata, 2.48))
    blocchi = _voci(calibrata)["Linea e blocchi"]
    assert blocchi["blocco davanti dalla linea"].valore == "0.52 m · dal video"
    assert blocchi["blocco dietro dalla linea"].manca == "da mettere"
    assert blocchi["fra i due blocchi"].manca == "da mettere"
    assert blocchi["inclinazione dei blocchi"].manca == "da scrivere nel passo Scena"

    scrivi_distanza(calibrata, DIETRO, 0.8)
    scrivi_dimensione(calibrata, DAVANTI, INCLINAZIONE, 50)
    scrivi_dimensione(calibrata, DIETRO, INCLINAZIONE, 65)
    blocchi = _voci(calibrata)["Linea e blocchi"]
    assert blocchi["blocco dietro dalla linea"].valore == "0.80 m · scritto"
    assert blocchi["fra i due blocchi"].valore == "0.28 m"
    assert blocchi["inclinazione dei blocchi"].valore == "davanti 50° · dietro 65°"


def test_le_spalle_oltre_la_linea_nei_pronti(calibrata):
    assert _voci(calibrata)["Nei «pronti»"]["spalle oltre la linea"].manca == "manca «pronti»"
    _evento(calibrata, 3, "pronti")
    assert _voci(calibrata)["Nei «pronti»"]["spalle oltre la linea"].manca == "mancano i punti: spalla"
    _punto(calibrata, 3, "spalla dx", _px(calibrata, 3.06, 0.9))
    senza = _voci(calibrata)["Nei «pronti»"]["spalle oltre la linea"]
    assert (senza.manca, senza.porta) == ("manca la linea", ALLA_SCHEDA_SCENA)
    metti(calibrata, LINEA, *_px(calibrata, 3.0))
    assert _voci(calibrata)["Nei «pronti»"]["spalle oltre la linea"].valore == "+6.0 cm"
    _punto(calibrata, 3, "spalla sx", _px(calibrata, 2.98, 0.9))  # la media dei due lati
    assert _voci(calibrata)["Nei «pronti»"]["spalle oltre la linea"].valore == "+2.0 cm"


def test_senza_calibrazione_la_scheda_dice_che_cosa_serve(analisi, calibrata):
    metti(analisi, LINEA, 200, 150)
    metti(analisi, DAVANTI, 170, 151)
    _evento(analisi, 3, "pronti")
    _punto(analisi, 3, "spalla dx", (205, 90))
    voci = _voci(analisi)
    attesa = "serve la calibrazione, o la distanza scritta"
    assert voci["Linea e blocchi"]["blocco davanti dalla linea"].manca == attesa
    assert voci["Nei «pronti»"]["spalle oltre la linea"].manca == "serve la calibrazione"
    scrivi_distanza(analisi, DAVANTI, 0.5)  # scritta, vale anche senza calibrazione
    assert _voci(analisi)["Linea e blocchi"]["blocco davanti dalla linea"].valore == "0.50 m · scritto"

    # Con la calibrazione ma senza la linea: i due blocchi si misurano fra loro, dalla linea no.
    metti(calibrata, DAVANTI, *_px(calibrata, 2.48))
    metti(calibrata, DIETRO, *_px(calibrata, 2.20))
    blocchi = _voci(calibrata)["Linea e blocchi"]
    assert blocchi["blocco davanti dalla linea"].manca == "manca la linea"
    assert blocchi["fra i due blocchi"].valore == "0.28 m"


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


def _apri(finestra):
    finestra.resize(1400, 850)
    finestra.show()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    return finestra


@pytest.fixture
def finestra(applicazione, tmp_path, video_di_prova):
    QSettings().clear()
    QSettings().setValue(ULTIMO_TIPO, "blocchi")
    QSettings().setValue("vista/passo", "segna")
    finestra = Finestra(cartella_proxy=tmp_path / "proxy")
    finestra.apri_video(video_di_prova, chiedi=False)
    yield _apri(finestra)
    finestra.analisi.modificata = False
    finestra.close()


@pytest.fixture
def finestra_calibrata(applicazione, tmp_path, calibrata):
    QSettings().clear()
    QSettings().setValue("vista/passo", "segna")
    finestra = Finestra(calibrata, cartella_proxy=tmp_path / "proxy")
    yield _apri(finestra)
    finestra.analisi.modificata = False
    finestra.close()


def _scena(finestra):
    """Apre la scheda «Oggetti» del passo Scena."""
    finestra._scegli_passo("scena")
    schede, posto = finestra._posto_della_scena
    schede.setCurrentIndex(posto)
    QApplication.processEvents()  # la scheda prende posto: i clic cadono sui suoi pulsanti
    return finestra.scheda_scena


def _clic(finestra, x, y):
    vista = finestra.vista
    dove = vista._a_widget(vista._adattamento(), float(x), float(y)).toPoint()
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=dove)
    finestra._registra_storia()  # fra un clic e l'altro passa del tempo: ognuno è un passo da annullare


def _scrivi(campo, testo):
    campo.setFocus()
    campo.selectAll()
    QTest.keyClick(campo, Qt.Key.Key_Delete)
    QTest.keyClicks(campo, testo)
    QTest.keyClick(campo, Qt.Key.Key_Return)


def _arancioni(finestra) -> int:
    """Quanti pixel del video a schermo hanno l'arancione degli oggetti (pieno, non in trasparenza)."""
    immagine = finestra.vista.grab().toImage()
    quanti = 0
    for y in range(0, immagine.height(), 1):
        for x in range(0, immagine.width(), 1):
            colore = immagine.pixelColor(x, y)
            if colore.red() > 235 and 120 < colore.green() < 235 and colore.blue() < 175:
                quanti += 1
    return quanti


def test_la_linea_e_i_blocchi_si_mettono_con_tre_clic_di_fila(finestra):
    schede, posto = finestra._posto_della_scena
    assert schede.isTabVisible(posto) and schede.tabText(posto) == "Oggetti"
    scena, vista, analisi = _scena(finestra), finestra.vista, finestra.analisi
    assert scena.conto.text() == "0 DI 3" and not scena.riquadro.isVisible()
    assert [riga.metti.isVisible() for riga in scena._righe] == [True, False, False]

    QTest.mouseClick(scena._righe[0].metti, Qt.MouseButton.LeftButton)
    assert vista.oggetto_in_mano == LINEA and scena.scelto == LINEA
    assert scena._righe[0].quanto.text() == "un clic sul video…" and not scena._righe[0].metti.isVisible()
    assert "bordo della linea" in finestra.statusBar().currentMessage()

    _clic(finestra, 200, 150)
    assert oggetto(analisi, LINEA).posto == pytest.approx((200, 150), abs=1.0)
    assert vista.oggetto_in_mano == DAVANTI  # il prossimo è già in mano
    _clic(finestra, 170, 151)
    assert vista.oggetto_in_mano == DIETRO
    _clic(finestra, 150, 152)
    assert vista.oggetto_in_mano is None and scena.conto.text() == "TUTTI MESSI"
    assert scena.scelto == DIETRO and scena.riquadro.isVisible()
    assert [riga.quanto.text() for riga in scena._righe] == ["0 m", "sul video", "sul video"]
    assert analisi.punti_nel_frame() == []  # i clic erano degli oggetti, non di un punto del corpo

    finestra._annulla()  # la finestra resta quella: si aggiorna e basta
    assert finestra.storia.solo_contenuti and finestra.scheda_scena is scena
    assert not oggetto(finestra.analisi, DIETRO).messo and scena.conto.text() == "2 DI 3"

    # Esc lascia stare; e chi cambia scheda con un oggetto in mano lo lascia.
    QTest.mouseClick(scena._righe[2].metti, Qt.MouseButton.LeftButton)
    assert vista.oggetto_in_mano == DIETRO
    QTest.keyClick(vista, Qt.Key.Key_Escape)
    assert vista.oggetto_in_mano is None and not oggetto(finestra.analisi, DIETRO).messo
    QTest.mouseClick(scena._righe[2].metti, Qt.MouseButton.LeftButton)
    schede.setCurrentIndex(0)
    assert vista.oggetto_in_mano is None and vista.oggetto_scelto is None


def test_i_numeri_si_scrivono_nel_riquadro_dell_oggetto_scelto(finestra):
    scena, analisi = _scena(finestra), finestra.analisi
    QTest.mouseClick(scena._righe[1].nome, Qt.MouseButton.LeftButton)  # il blocco davanti
    assert scena.scelto == DAVANTI and scena.riquadro.isVisible()
    assert list(scena._campi) == ["distanza", INCLINAZIONE]
    assert scena.rimetti.text() == "Metti sul video" and not scena.togli.isEnabled()
    assert finestra.vista.oggetto_scelto == DAVANTI

    _scrivi(scena._campi["distanza"], "0,52")  # con la virgola o con il punto
    assert oggetto(analisi, DAVANTI).x_m == -0.52
    assert scena._campi["distanza"].text() == "0.52" and scena.togli.isEnabled()
    _scrivi(scena._campi[INCLINAZIONE], "50")
    assert scena._righe[1].quanto.text() == "0.52 m dalla linea · 50°"
    assert "linea e la calibrazione" in scena.nota.text()  # scritto, ma sul video non si può disegnare

    _scrivi(scena._campi[INCLINAZIONE], "95")  # fuori misura: resta com'era, e lo dice
    assert "fra 10 e 90°" in finestra.statusBar().currentMessage()
    assert scena._campi[INCLINAZIONE].text() == "50"
    _scrivi(scena._campi["distanza"], "mezzo metro")
    assert "non è un numero" in finestra.statusBar().currentMessage()
    assert oggetto(analisi, DAVANTI).x_m == -0.52

    _scrivi(scena._campi["distanza"], "")  # vuoto: non detta
    assert not oggetto(analisi, DAVANTI).scritta
    assert scena._righe[1].quanto.text() == "da mettere"  # l'inclinazione detta resta, il posto manca
    assert scena._campi[INCLINAZIONE].text() == "50"

    QTest.mouseClick(scena._righe[0].nome, Qt.MouseButton.LeftButton)  # la linea: non ha numeri
    assert scena.scelto == LINEA and list(scena._campi) == []
    QTest.mouseClick(scena._righe[0].nome, Qt.MouseButton.LeftButton)  # un altro clic chiude il riquadro
    assert scena.scelto is None and not scena.riquadro.isVisible()

    QTest.mouseClick(scena._righe[1].nome, Qt.MouseButton.LeftButton)
    QTest.mouseClick(scena.togli, Qt.MouseButton.LeftButton)
    assert DAVANTI not in messi(analisi) and scena._righe[1].quanto.text() == "da mettere"


def test_gli_oggetti_si_vedono_sul_video_e_si_possono_spegnere(finestra_calibrata):
    finestra, analisi = finestra_calibrata, finestra_calibrata.analisi
    scena = _scena(finestra)
    prima = _arancioni(finestra)
    metti(analisi, LINEA, *_px(analisi, 3.0))
    metti(analisi, DAVANTI, *_px(analisi, 2.48))
    metti(analisi, DIETRO, *_px(analisi, 2.20))
    finestra._aggiorna()
    assert scena.conto.text() == "TUTTI MESSI"
    dove = [riga.quanto.text() for riga in scena._righe]
    assert dove == ["0 m", "0.52 m dalla linea", "0.80 m dalla linea"]
    QApplication.processEvents()
    con_gli_oggetti = _arancioni(finestra)
    assert con_gli_oggetti > prima + 150  # la verticale della linea e i contorni dei due blocchi

    scena.mostra.setChecked(False)
    QApplication.processEvents()
    assert not finestra.vista.mostra_oggetti and _arancioni(finestra) <= prima + 5
    scena.mostra.setChecked(True)

    # Con il numero scritto il blocco sta dove dice il numero: «Metti di nuovo» si spegne, e il
    # riquadro mette accanto quello che dice il clic.
    QTest.mouseClick(scena._righe[1].nome, Qt.MouseButton.LeftButton)
    assert scena._campi["distanza"].placeholderText() == "0.52 dal video" and scena.rimetti.isEnabled()
    _scrivi(scena._campi["distanza"], "0.60")
    assert not scena.rimetti.isEnabled()
    assert "Sul video, dal clic: 0.52 m." in scena.nota.text() and "cancella il numero" in scena.nota.text()


def test_la_scheda_scena_c_e_solo_dove_il_tipo_ha_oggetti(finestra):
    schede, posto = finestra._posto_della_scena
    scena = _scena(finestra)
    QTest.mouseClick(scena._righe[0].metti, Qt.MouseButton.LeftButton)
    finestra.analisi.imposta_tipo_analisi("corsa")
    finestra._aggiorna()
    assert not schede.isTabVisible(posto) and finestra.vista.oggetto_in_mano is None
    finestra.analisi.imposta_tipo_analisi("blocchi")
    finestra._aggiorna()
    assert schede.isTabVisible(posto)

    # Dalla scheda della partenza, nel passo Analizza, il collegamento porta qui.
    finestra._scegli_passo("analizza")
    finestra.scheda_del_tipo._collegamento(ALLA_SCHEDA_SCENA)
    assert finestra._passo_corrente() == "scena" and schede.currentIndex() == posto
