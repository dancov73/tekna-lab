"""Gli ostacoli: quanti se ne vedono, con l'altezza della gara o scritta; disegnati di fianco o, con la
camera nello spazio, larghi in prospettiva; e la scheda del loro passaggio."""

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
from tva_app.modello import metti_risultato
from tva_app.oggetti import (
    SCENA,
    anteprima,
    camera,
    da_disegnare,
    da_esportare,
    dal_precedente_m,
    dalla_partenza_m,
    descrivi,
    gara,
    ha_oggetti,
    incertezza,
    messi,
    metti,
    metti_quelli_che_si_vedono,
    nel_video,
    nello_spazio,
    nome_di,
    nuovo_ripetuto,
    oggetti_del_tipo,
    oggetto,
    scegli_gara,
    scrivi_dimensione,
    scrivi_numero,
    scrivi_zero,
    stato_della_camera,
    togli,
    zero_dalla_partenza,
)
from tva_app.tipo import ALLA_SCHEDA_SCENA, lista_del_tipo, scheda_del_tipo
from tva_core import Piano, ProfiloOttico, Provenienza, Valore
from tva_core.oggetti import ALTEZZA, BASE_DELL_OSTACOLO_M, LARGHEZZA_DELL_OSTACOLO_M
from tva_modello import Risposta, Scena

ALLIEVI = "fidal2026:allievi:110"
PRIMO, SECONDO = "ostacolo_1", "ostacolo_2"


@pytest.fixture
def analisi(video_di_prova, cache):
    """Un'analisi degli ostacoli senza calibrazione: 320 × 180 pixel."""
    analisi = Analisi.da_video(video_di_prova, **cache)
    analisi.imposta_tipo_analisi("ostacoli")
    return analisi


@pytest.fixture
def calibrata(corsa):
    """Un'analisi degli ostacoli con il piano della corsa calibrato, 240 fotogrammi al secondo."""
    corsa.analisi.imposta_tipo_analisi("ostacoli")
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


# --------------------------------------------------------------------------- nella sessione


def test_gli_ostacoli_si_mettono_uno_per_ognuno_che_si_vede(analisi):
    assert ha_oggetti(analisi) and oggetti_del_tipo(analisi) == () and nel_video(analisi) == []
    assert nuovo_ripetuto(analisi) == PRIMO
    metti(analisi, PRIMO, 120, 150)
    assert nuovo_ripetuto(analisi) == SECONDO
    metti(analisi, SECONDO, 260, 151)
    assert [o.chiave for o in nel_video(analisi)] == [PRIMO, SECONDO]
    assert [nome_di(o) for o in nel_video(analisi)] == ["ostacolo 1", "ostacolo 2"]
    # Senza gara l'altezza non si suppone: si dice per ogni ostacolo.
    assert [descrivi(o, analisi) for o in nel_video(analisi)] == ["altezza da dire", "altezza da dire"]
    scrivi_dimensione(analisi, PRIMO, ALTEZZA, 0.84)
    assert descrivi(oggetto(analisi, PRIMO), analisi) == "alto 0.84 m"
    with pytest.raises(ValueError, match=r"fra 0\.2 e 1\.3 m"):
        scrivi_dimensione(analisi, PRIMO, ALTEZZA, 2.0)
    with pytest.raises(ValueError, match="non è un oggetto"):
        metti(analisi, "blocco_davanti", 10, 10)  # gli ostacoli non hanno blocchi

    togli(analisi, PRIMO)  # gli altri restano com'erano, con il loro nome
    assert [o.chiave for o in nel_video(analisi)] == [SECONDO] and nuovo_ripetuto(analisi) == "ostacolo_3"
    analisi.imposta_tipo_analisi("corsa")
    assert not ha_oggetti(analisi) and nel_video(analisi) == []


def test_dalla_gara_vengono_l_altezza_e_la_distanza_dalla_partenza(analisi):
    metti(analisi, PRIMO, 120, 150)
    assert gara(analisi) is None
    scegli_gara(analisi, ALLIEVI)
    assert gara(analisi).nome == "Allievi · 110 hs"
    assert analisi.sessione.impostazioni[SCENA]["gara"] == ALLIEVI
    primo = oggetto(analisi, PRIMO)
    assert primo.dimensioni == {ALTEZZA: 0.91} and primo.della_gara == {ALTEZZA}
    assert descrivi(primo, analisi) == "alto 0.91 m" and dalla_partenza_m(analisi, primo) is None

    scrivi_numero(analisi, PRIMO, 3)  # è il terzo ostacolo della gara
    primo = oggetto(analisi, PRIMO)
    assert nome_di(primo) == "ostacolo n° 3" and dalla_partenza_m(analisi, primo) == 32.00
    assert descrivi(primo, analisi) == "32.00 m dalla partenza · alto 0.91 m"
    with pytest.raises(ValueError, match="fra 1 e 10"):
        scrivi_numero(analisi, PRIMO, 11)

    # L'altezza scritta vale più di quella della gara; tolta, torna quella della gara.
    scrivi_dimensione(analisi, PRIMO, ALTEZZA, 0.84)
    assert oggetto(analisi, PRIMO).della_gara == frozenset()
    assert descrivi(oggetto(analisi, PRIMO), analisi) == "32.00 m dalla partenza · alto 0.84 m"
    scrivi_dimensione(analisi, PRIMO, ALTEZZA, None)
    assert oggetto(analisi, PRIMO).dimensioni == {ALTEZZA: 0.91}

    with pytest.raises(ValueError, match="non è una gara"):
        scegli_gara(analisi, "fidal2026:allievi:120")
    scegli_gara(analisi, None)
    assert gara(analisi) is None and "gara" not in analisi.sessione.impostazioni[SCENA]
    assert descrivi(oggetto(analisi, PRIMO), analisi) == "altezza da dire"


def test_gli_ostacoli_e_la_gara_si_salvano_con_la_sessione(analisi, tmp_path):
    scegli_gara(analisi, ALLIEVI)
    metti(analisi, PRIMO, 120, 150)
    scrivi_numero(analisi, PRIMO, 3)
    file = analisi.salva(tmp_path / "ostacoli.tva.json")
    riaperta = Analisi.da_file_sessione(file)
    assert messi(riaperta) == messi(analisi) and gara(riaperta) == gara(analisi)
    assert descrivi(oggetto(riaperta, PRIMO), riaperta) == "32.00 m dalla partenza · alto 0.91 m"


def test_sul_video_l_ostacolo_e_il_suo_fianco_e_la_distanza_dal_precedente_si_misura(calibrata):
    scegli_gara(calibrata, ALLIEVI)
    metti(calibrata, PRIMO, *_px(calibrata, 1.0))
    scrivi_numero(calibrata, PRIMO, 3)
    # Un altro, un intervallo di gara più avanti: il programma propone che sia il quarto.
    metti(calibrata, SECONDO, *_px(calibrata, 1.0 + 9.14))
    secondo = oggetto(calibrata, SECONDO)
    assert secondo.numero == 4 and dal_precedente_m(calibrata, secondo) == pytest.approx(9.14, abs=1e-6)
    assert dal_precedente_m(calibrata, oggetto(calibrata, PRIMO)) is None  # è il primo lungo la corsa
    togli(calibrata, SECONDO)

    (disegno,) = da_disegnare(calibrata)
    # Senza il profilo ottico la camera nello spazio non c'è: l'ostacolo si disegna di fianco.
    assert camera(calibrata) is None and disegno.bordi == ()
    assert disegno.contorno[0] == pytest.approx(_px(calibrata, 1.0 - 0.70), abs=1e-6)  # il piede, indietro
    assert disegno.contorno[-1] == pytest.approx(_px(calibrata, 1.0, 0.91), abs=1e-6)  # la cima
    assert disegno.etichetta == "0.91 m" and disegno.nome == "ostacolo n° 3" and not disegno.a_occhio
    scegli_gara(calibrata, None)
    assert da_disegnare(calibrata)[0].a_occhio and da_disegnare(calibrata)[0].etichetta == ""
    # Mentre lo si mette, sotto il puntatore c'è già la sua forma.
    assert anteprima(calibrata, SECONDO, *_px(calibrata, 2.0)).contorno is not None


# --------------------------------------------------------------------------- con la camera nello spazio

FOCALE, CENTRO_OTTICO = 420.0, (160.0, 90.0)
PALINE = {"A0": (0, 0), "A1": (0, 1), "A2": (0, 2), "B0": (4, 0), "B1": (4, 1), "B2": (4, 2)}


def _camera_vera():
    """Una camera di fianco, a 7 metri dal piano della corsa e alta 1,1: rotazione, traslazione, centro."""
    pan, tilt = np.radians(6.0), np.radians(-2.0)
    di_fianco = np.array([[1.0, 0, 0], [0, -1, 0], [0, 0, -1]])
    giro = np.array([[np.cos(pan), 0, np.sin(pan)], [0, 1, 0], [-np.sin(pan), 0, np.cos(pan)]])
    su = np.array([[1, 0, 0], [0, np.cos(tilt), -np.sin(tilt)], [0, np.sin(tilt), np.cos(tilt)]])
    rotazione = su @ giro @ di_fianco
    centro = np.array([2.0, 1.1, 7.0])
    return rotazione, -rotazione @ centro, centro


def _vista_dalla_camera(punti) -> np.ndarray:
    rotazione, traslazione, _centro = _camera_vera()
    nella_camera = np.asarray(punti, dtype=float) @ rotazione.T + traslazione
    return nella_camera[:, :2] / nella_camera[:, 2:3] * FOCALE + CENTRO_OTTICO


def _con_la_camera(analisi) -> None:
    """Il profilo ottico e il piano della corsa calibrato con sei riferimenti, visti da quella camera."""
    errore = Valore(0.3, Provenienza.MISURATO_AUTOMATICO, "scacchiera")
    analisi.imposta_profilo_ottico(
        ProfiloOttico(FOCALE, FOCALE, *CENTRO_OTTICO, (0.0, 0.0, 0.0, 0.0, 0.0), errore, 320, 180)
    )
    for nome, (x, y) in PALINE.items():
        analisi.aggiungi_punto_libero(nome, fisso=True)
        analisi.punto_corrente = nome
        analisi.tocca(*_vista_dalla_camera([(x, y, 0.0)])[0])
    analisi.imposta_calibrazione(Piano.MOTO, [(nome, *reale, False) for nome, reale in PALINE.items()])


def test_con_la_camera_nello_spazio_l_ostacolo_si_disegna_largo_in_prospettiva(analisi):
    _con_la_camera(analisi)
    la_camera = camera(analisi)
    assert la_camera.centro == pytest.approx(_camera_vera()[2], abs=1e-4) and la_camera.scarto_px < 1e-3
    scegli_gara(analisi, ALLIEVI)
    metti(analisi, PRIMO, *_px(analisi, 2.5))
    (disegno,) = da_disegnare(analisi)
    assert (
        len(disegno.bordi) == 8
    )  # per ogni lato piede, montante e capo della sbarra; la sbarra sopra e sotto
    mezzo = LARGHEZZA_DELL_OSTACOLO_M / 2
    # La cima della sbarra va da un bordo all'altro della corsia: i suoi capi cadono dove li vede la camera.
    capi = _vista_dalla_camera([(2.5, 0.91, -mezzo), (2.5, 0.91, mezzo)])
    in_cima = [b for b in disegno.bordi if np.allclose(b[[0, -1]], capi, atol=1e-3)]
    assert len(in_cima) == 1
    # Il lato vicino alla camera e quello lontano non cadono nello stesso punto: si vede la larghezza.
    assert np.hypot(*(capi[0] - capi[1])) > 5
    # Togliendo il profilo ottico la camera non c'è più, e l'ostacolo torna a disegnarsi di fianco.
    analisi.imposta_profilo_ottico(None)
    assert camera(analisi) is None and da_disegnare(analisi)[0].bordi == ()


def test_nello_spazio_l_ostacolo_sta_a_cavallo_del_piano_della_corsa(calibrata):
    scegli_gara(calibrata, ALLIEVI)
    metti(calibrata, PRIMO, *_px(calibrata, 2.0))
    scrivi_numero(calibrata, PRIMO, 3)
    assert nello_spazio(calibrata) == []  # senza il modello dell'atleta non c'è uno spazio
    # Un modello inventato: basta il bacino, fermo.
    quanti = 6
    tempi = np.arange(quanti) / 240
    risposta = Risposta(
        np.arange(quanti), tempi, {"thigh": 1.0}, ("knee_angle_r",), np.zeros((quanti, 1)),
        np.ones(1, dtype=bool), ("bflh_r",), np.full((quanti, 1), 0.4), np.full(1, 0.4),
        np.full(quanti, 0.01), (), "motore finto", "abc", "2026-11-17T14:20:05", 1.0,
    )  # fmt: skip
    scena = Scena(
        np.arange(quanti), tempi, ("pelvis",), np.tile(np.float32([[[1.5, 0.95, 0.0]]]), (quanti, 1, 1)),
        np.tile(np.eye(3, dtype=np.float32), (quanti, 1, 1, 1)), (), (), np.array([0]),
        np.zeros((quanti, 0, 3), dtype=np.float32), "abc",
    )  # fmt: skip
    metti_risultato(calibrata, risposta, scena=scena)

    (ostacolo,) = nello_spazio(calibrata)
    punti = ostacolo.triangoli.reshape(-1, 3)
    assert ostacolo.nome == "ostacolo n° 3" and ostacolo.spigoli.shape == (8, 2, 3)
    # Lungo la corsa: i piedi vanno all'indietro dal punto del clic. In alto: fino a 0,91. Di lato: da un
    # bordo all'altro della corsia, a cavallo del piano.
    assert (punti[:, 0].min(), punti[:, 0].max()) == pytest.approx(
        (2.0 - BASE_DELL_OSTACOLO_M, 2.0), abs=1e-6
    )
    assert (punti[:, 1].min(), punti[:, 1].max()) == pytest.approx((0.0, 0.91), abs=1e-6)
    mezzo = LARGHEZZA_DELL_OSTACOLO_M / 2
    assert (punti[:, 2].min(), punti[:, 2].max()) == pytest.approx((-mezzo, mezzo))
    assert [o.nome for o in da_esportare(calibrata)] == ["ostacolo n° 3"]


# --------------------------------------------------------------------------- la lista e la scheda


def test_la_lista_degli_ostacoli_chiede_i_due_momenti_e_i_passi(analisi):
    righe = lista_del_tipo(analisi)
    assert [r.evento.chiave for r in righe] == ["attacco", "atterraggio", "passi"]
    assert [r.evento.nome for r in righe][:2] == ["stacco d'attacco", "contatto dopo l'ostacolo"]
    _evento(analisi, 5, "stacco d'attacco")  # un momento: non è lo stacco di un piede
    righe = lista_del_tipo(analisi)
    assert righe[0].fatto and not righe[2].fatto and righe[2].quanti == 0


def test_la_scheda_dell_ostacolo_dice_che_cosa_manca(analisi):
    voci = _voci(analisi)
    assert list(voci) == ["Passaggio dell'ostacolo", "Allo stacco e all'atterraggio", "Dopo l'ostacolo"]
    sola = voci["Passaggio dell'ostacolo"]["oggetti della scena"]
    assert (sola.manca, sola.porta) == ("da mettere", ALLA_SCHEDA_SCENA)
    dopo = voci["Dopo l'ostacolo"]
    assert dopo["appoggio dopo l'atterraggio"].manca == "manca contatto dopo l'ostacolo"
    assert dopo["velocità persa nel passaggio"].manca == "manca stacco d'attacco"

    metti(analisi, PRIMO, 150, 150)
    passaggio = _voci(analisi)["Passaggio dell'ostacolo"]
    assert passaggio["ostacolo"].manca == "altezza da dire"
    assert passaggio["distanza di stacco"].manca == "manca stacco d'attacco"
    _evento(analisi, 5, "stacco d'attacco")
    _evento(analisi, 9, "contatto dopo l'ostacolo")
    passaggio = _voci(analisi)["Passaggio dell'ostacolo"]
    assert passaggio["distanza di stacco"].manca == "serve la calibrazione"
    assert passaggio["tempo di volo sull'ostacolo"].valore == f"{4 / 30:.3f} s"
    assert passaggio["centro di massa sopra l'ostacolo"].manca == "altezza da dire"
    dopo = _voci(analisi)["Dopo l'ostacolo"]
    assert dopo["appoggio dopo l'atterraggio"].manca == "manca lo stacco dopo (dx o sx)"
    assert dopo["lunghezza dei tre passi"].manca == "segna quel contatto anche come contatto dx o sx"
    assert dopo["velocità persa nel passaggio"].manca.startswith("servono il contatto prima")


def test_la_scheda_dell_ostacolo_legge_il_passaggio(corsa, calibrata):
    """La corsa inventata: stacco al fotogramma 48, contatto al 76, il centro di massa in volo fra i due
    (un punto ogni tre fotogrammi). L'ostacolo sta a metà del volo."""
    corsa.corpo_nei_voli(calibrata)
    moto = calibrata.moto_di(CENTRO_DI_MASSA)
    dove = calibrata.calibrazione(Piano.MOTO).in_metri(moto.xy)
    in_volo = [i for i, f in enumerate(moto.frame) if 48 <= f <= 75]
    primo, ultimo = in_volo[len(in_volo) // 2 - 1], in_volo[len(in_volo) // 2]
    ostacolo = float((dove[primo, 0] + dove[ultimo, 0]) / 2)  # a metà fra due punti: lì si sa quanto vale
    alto = float((dove[primo, 1] + dove[ultimo, 1]) / 2)

    scegli_gara(calibrata, ALLIEVI)
    metti(calibrata, PRIMO, *_px(calibrata, ostacolo))
    scrivi_numero(calibrata, PRIMO, 3)
    _evento(calibrata, 48, "stacco d'attacco")
    _evento(calibrata, 76, "contatto dopo l'ostacolo")
    _punto(calibrata, 47, "metatarso dx", _px(calibrata, ostacolo - 2.05, 0.02))  # l'ultimo a terra
    _punto(calibrata, 76, "metatarso sx", _px(calibrata, ostacolo + 1.15, 0.02))
    _punto(calibrata, 126, "metatarso dx", _px(calibrata, ostacolo + 3.10, 0.02))
    _evento(calibrata, 130, "stacco dx")  # l'appoggio dopo, intero: così il passo fino a lui si misura

    voci = _voci(calibrata)
    passaggio = voci["Passaggio dell'ostacolo"]
    assert passaggio["ostacolo"].valore == "n° 3 · alto 0.91 m · dalla gara"
    assert passaggio["distanza di stacco"].valore == "2.05 m"
    assert passaggio["distanza di atterraggio"].valore == "1.15 m"
    assert passaggio["tempo di volo sull'ostacolo"].valore == f"{28 / 240:.3f} s"
    assert passaggio["centro di massa sopra l'ostacolo"].valore == f"{(alto - 0.91) * 100:.1f} cm"
    assert (
        passaggio["inclinazione del busto nel passaggio"].valore
        or passaggio["inclinazione del busto nel passaggio"].manca
    )  # i punti del busto sono tutti sul centro di massa: o un numero, o che cosa manca

    dopo = voci["Dopo l'ostacolo"]
    # Il contatto dopo l'ostacolo è anche il «contatto sx» della corsa, e lo stacco dopo è al 99.
    assert dopo["appoggio dopo l'atterraggio"].valore == f"{23 / 240:.3f} s"
    assert dopo["lunghezza dei tre passi"].valore == "1.95 m · 1 di 3"
    assert dopo["velocità persa nel passaggio"].manca == "servono i punti del corpo anche in quei due appoggi"

    # Scritta un'altezza diversa, il margine cambia con lei.
    scrivi_dimensione(calibrata, PRIMO, ALTEZZA, 0.76)
    passaggio = _voci(calibrata)["Passaggio dell'ostacolo"]
    assert passaggio["ostacolo"].valore == "n° 3 · alto 0.76 m · scritto"
    assert passaggio["centro di massa sopra l'ostacolo"].valore == f"{(alto - 0.76) * 100:.1f} cm"

    # Con due ostacoli nel video vale quello fra lo stacco e l'atterraggio.
    metti(calibrata, SECONDO, *_px(calibrata, ostacolo + 9.14))
    assert _voci(calibrata)["Passaggio dell'ostacolo"]["distanza di stacco"].valore == "2.05 m"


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
    schede, posto = finestra._posto_della_scena
    finestra._scegli_passo("scena")
    schede.setCurrentIndex(posto)
    QApplication.processEvents()  # la scheda prende posto: i clic cadono sui suoi pulsanti
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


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


def _scegli_gara(scena, chiave):
    posto = scena.scelta_gara.findData(chiave)
    scena.scelta_gara.setCurrentIndex(posto)
    scena.scelta_gara.activated.emit(posto)


def test_nella_scheda_scena_gli_ostacoli_si_aggiungono_e_la_gara_da_l_altezza(finestra):
    schede, posto = finestra._posto_della_scena
    scena, vista, analisi = finestra.scheda_scena, finestra.vista, finestra.analisi
    assert schede.isTabVisible(posto) and scena.riquadro_gara.isVisible()
    assert scena.conto.text() == "NESSUNO" and scena._righe == []
    assert scena._in_piu.nome.text() == "un ostacolo" and scena._in_piu.metti.property("tipo") == "primario"
    assert scena.scelta_gara.count() == 43 and scena.scelta_gara.currentData() is None

    QTest.mouseClick(scena._in_piu.metti, Qt.MouseButton.LeftButton)
    assert (
        vista.oggetto_in_mano == PRIMO and "al piede dell'ostacolo" in finestra.statusBar().currentMessage()
    )
    assert not scena._in_piu.metti.isVisible() and scena._in_piu.quanto.isVisible()
    _clic(finestra, *_px(analisi, 2.0))
    assert vista.oggetto_in_mano is None and oggetto(analisi, PRIMO).nel_piano == pytest.approx(
        (2.0, 0.0), abs=0.02
    )
    assert scena.conto.text() == "1 MESSO" and scena._righe[0].quanto.text() == "altezza da dire"
    assert scena._in_piu.nome.text() == "un altro ostacolo" and scena.scelto == PRIMO
    # Senza gara: l'altezza si dice, con un tocco su una di quelle delle gare o scrivendola.
    assert list(scena._campi) == [ALTEZZA] and len(scena._tocchi) == 7
    QTest.mouseClick(scena._tocchi[ALTEZZA, 0.84], Qt.MouseButton.LeftButton)
    assert oggetto(analisi, PRIMO).dimensioni == {ALTEZZA: 0.84} and scena._campi[ALTEZZA].text() == "0.84"
    assert scena._tocchi[ALTEZZA, 0.84].isChecked() and scena._righe[0].quanto.text() == "alto 0.84 m"
    _scrivi(scena._campi[ALTEZZA], "")  # vuoto: non detta
    assert oggetto(analisi, PRIMO).dimensioni == {}

    # Con la gara l'altezza viene da lei, e l'ostacolo può avere il suo numero.
    _scegli_gara(scena, ALLIEVI)
    assert gara(analisi).chiave == ALLIEVI and "13.72 m" in scena.testo_gara.text()
    assert scena._righe[0].quanto.text() == "alto 0.91 m"
    assert scena._campi[ALTEZZA].text() == "" and scena._campi[ALTEZZA].placeholderText() == "0.91 dalla gara"
    assert list(scena._campi) == ["numero", ALTEZZA]
    _scrivi(scena._campi["numero"], "3")
    assert scena._righe[0].nome.text() == "ostacolo n° 3"
    assert scena._righe[0].quanto.text() == "32.00 m dalla partenza · alto 0.91 m"
    assert "Dalla partenza: 32.00 m" in scena.nota.text()
    _scrivi(scena._campi["numero"], "12")  # la gara ne ha dieci
    assert "fra 1 e 10" in finestra.statusBar().currentMessage() and oggetto(analisi, PRIMO).numero == 3
    finestra._registra_storia()  # fin qui è un passo: quello che segue si annulla da solo
    _scrivi(scena._campi[ALTEZZA], "0,80")  # in allenamento: più basso
    assert scena._righe[0].quanto.text() == "32.00 m dalla partenza · alto 0.80 m"

    finestra._annulla()  # torna l'altezza della gara, senza ricostruire la finestra
    assert finestra.storia.solo_contenuti and scena._righe[0].quanto.text().endswith("alto 0.91 m")

    # Si vede sul video, e nella scheda dell'ostacolo del passo Analizza.
    assert [d.etichetta for d in da_disegnare(analisi)] == ["0.91 m"]
    finestra._scegli_passo("analizza")
    assert "n° 3 · alto 0.91 m · dalla gara" in finestra.scheda_del_tipo.testo.text()


# --------------------------------------------------------------------------- dalla partenza, senza clic

RAGAZZI = "fidal2026:ragazzi:60"
"""Sei ostacoli alti 0,60: il primo a 12 m dalla partenza, poi ogni 7,50."""


def test_con_lo_zero_della_calibrazione_gli_ostacoli_stanno_dove_dice_la_gara(calibrata):
    # Il piano calibrato va da 0 a 3 m; il suo zero sta a 10,5 m dalla partenza: il primo ostacolo è a 1,5.
    scegli_gara(calibrata, RAGAZZI)
    with pytest.raises(ValueError, match="servono la gara"):
        metti_quelli_che_si_vedono(calibrata)  # lo zero non è detto
    scrivi_zero(calibrata, 10.5)
    assert zero_dalla_partenza(calibrata) == 10.5
    assert calibrata.sessione.impostazioni[SCENA]["zero_dalla_partenza_m"] == 10.5

    assert metti_quelli_che_si_vedono(calibrata) == [1]  # il secondo, a 9 m, è fuori dal video
    (primo,) = nel_video(calibrata)
    assert primo.numero == 1 and primo.dal_numero and primo.nel_piano == pytest.approx((1.5, 0.0))
    assert primo.posto == pytest.approx(_px(calibrata, 1.5), abs=1e-6) and messi(calibrata)[PRIMO].posti == {}
    assert (
        nome_di(primo) == "ostacolo n° 1"
        and descrivi(primo, calibrata) == "12.00 m dalla partenza · alto 0.60 m"
    )
    assert metti_quelli_che_si_vedono(calibrata) == []  # c'è già: non lo rimette
    assert da_disegnare(calibrata)[0].contorno[-1] == pytest.approx(_px(calibrata, 1.5, 0.60), abs=1e-6)

    # Un clic resta da parte: accanto al numero dice quanto il video e la gara vanno d'accordo.
    metti(calibrata, PRIMO, *_px(calibrata, 1.44))
    primo = oggetto(calibrata, PRIMO)
    assert primo.dal_numero and primo.dal_clic_m == pytest.approx(11.94, abs=1e-6)
    # Un ostacolo messo con un clic prende il numero di quello della gara che gli è più vicino…
    togli(calibrata, PRIMO)
    metti(calibrata, PRIMO, *_px(calibrata, 1.44))
    assert oggetto(calibrata, PRIMO).numero == 1
    # …ma non se è lontano da tutti: allora si sa solo dove sta, più o meno.
    metti(calibrata, SECONDO, *_px(calibrata, 4.5))
    secondo = oggetto(calibrata, SECONDO)
    assert (
        secondo.numero is None
        and descrivi(secondo, calibrata) == "circa 15.00 m dalla partenza · alto 0.60 m"
    )

    # Lo zero a zero vale: la calibrazione conta dalla partenza. Tolto, tornano i clic.
    scrivi_zero(calibrata, 0)
    assert zero_dalla_partenza(calibrata) == 0.0 and oggetto(calibrata, PRIMO).nel_piano[0] == pytest.approx(
        12.0
    )
    scrivi_zero(calibrata, None)
    assert (
        zero_dalla_partenza(calibrata) is None
        and "zero_dalla_partenza_m" not in calibrata.sessione.impostazioni[SCENA]
    )
    assert not oggetto(calibrata, PRIMO).dal_numero
    assert oggetto(calibrata, PRIMO).nel_piano == pytest.approx((1.44, 0.0), abs=1e-6)


def test_nella_scheda_scena_lo_zero_mette_gli_ostacoli_che_si_vedono(finestra):
    scena, analisi = finestra.scheda_scena, finestra.analisi
    assert not scena.dalla_partenza.isVisible()  # senza gara non c'è niente da cui contare
    _scegli_gara(scena, RAGAZZI)
    assert scena.dalla_partenza.isVisible() and scena.campo_zero.isEnabled()
    assert not scena.metti_visibili.isEnabled() and "senza clic" in scena.testo_zero.text()

    _scrivi(scena.campo_zero, "dieci")
    assert "non è un numero" in finestra.statusBar().currentMessage() and zero_dalla_partenza(analisi) is None
    _scrivi(scena.campo_zero, "10,5")
    assert zero_dalla_partenza(analisi) == 10.5 and scena.metti_visibili.isEnabled()
    QTest.mouseClick(scena.metti_visibili, Qt.MouseButton.LeftButton)
    assert finestra.statusBar().currentMessage() == "Messi dalla gara: n° 1"
    assert scena.conto.text() == "1 MESSO" and scena._righe[0].nome.text() == "ostacolo n° 1"
    assert scena._righe[0].quanto.text() == "12.00 m dalla partenza · alto 0.60 m"

    QTest.mouseClick(scena._righe[0].nome, Qt.MouseButton.LeftButton)
    assert "Sta dove dice la gara" in scena.nota.text() and not scena.rimetti.isEnabled()
    QTest.mouseClick(scena.metti_visibili, Qt.MouseButton.LeftButton)
    assert finestra.statusBar().currentMessage().startswith("Nessun altro ostacolo della gara")
    _scrivi(scena.campo_zero, "")  # non detto: l'ostacolo senza clic non si vede più sul video
    assert zero_dalla_partenza(analisi) is None and da_disegnare(analisi) == []
    assert scena.rimetti.isEnabled() and scena.rimetti.text() == "Metti sul video"


def test_la_camera_nello_spazio_dice_se_c_e_e_quanto_sbaglia(analisi):
    assert stato_della_camera(analisi) == "serve il piano di moto calibrato" and incertezza(analisi) is None
    _con_la_camera(analisi)
    quanto = incertezza(analisi)
    # Sei riferimenti toccati senza errori: la calibrazione dice che sbaglia zero, e così la camera.
    assert quanto.al_bordo_m == pytest.approx(0.0, abs=1e-6) and not quanto.supposto
    assert stato_della_camera(analisi) == "c'è · al bordo della corsia sbaglia di circa 0.0 cm"
    assert incertezza(analisi) is quanto  # il conto non si rifà finché la calibrazione è quella

    # Un riferimento toccato male: la calibrazione sbaglia di più, e la camera con lei.
    analisi.punto_corrente = "B1"
    analisi.tocca(*(_vista_dalla_camera([(4, 1, 0.0)])[0] + [2.5, -2.0]))
    peggio = incertezza(analisi)
    assert peggio.al_bordo_m > 0.005 and "sbaglia di circa" in stato_della_camera(analisi)

    analisi.imposta_profilo_ottico(None)
    assert stato_della_camera(analisi) == "serve il profilo ottico" and incertezza(analisi) is None
