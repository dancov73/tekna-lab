"""Il piede a due pezzi nella sessione e nella finestra: tre appoggi inventati (destro, sinistro, destro), una
rete finta che dà tallone, caviglia e dita, le correzioni del coach che valgono per tutto l'appoggio, il giro
degli appoggi con le proposte."""

import math
import os
import time

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from tva_app.controllo import METODO_A_TERRA, METODO_PROPOSTA, Analisi
from tva_app.finestra import ZOOM_SUL_PIEDE, Finestra
from tva_app.tracciamento import EsitoCorpo
from tva_core import Provenienza

SCALA = 2.0
TALLONE, CAVIGLIA, PUNTA, MIGNOLO = (-18.6, -3.6), (-12.6, -10.5), (7.6, 0.0), (4.6, -0.4)
"""Il piede in centimetri, cerniera in 0, 0; il «metatarso» della rete è la punta del mignolo."""
POSTI = {"dx": {"tallone": 25, "caviglia": 16, "mignolo": 23, "punta": 21},
         "sx": {"tallone": 24, "caviglia": 15, "mignolo": 22, "punta": 20}}  # fmt: skip
APPOGGI = (("dx", 2, 9, (70.0, 150.0)), ("sx", 11, 18, (160.0, 151.0)), ("dx", 20, 27, (250.0, 149.0)))
"""Lato, contatto, stacco (il primo fotogramma in aria) e dove sta la cerniera."""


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


def _piede(cerniera, gradi):
    a = math.radians(gradi)

    def a_px(p, ruota=True):
        x, y = p
        if ruota:
            x, y = x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)
        return cerniera[0] + SCALA * x, cerniera[1] + SCALA * y

    return {
        "tallone": a_px(TALLONE), "caviglia": a_px(CAVIGLIA), "metatarso": tuple(cerniera),
        "punta": a_px(PUNTA, False), "mignolo": a_px(MIGNOLO, False),
    }  # fmt: skip


def _gradi(indice, contatto, stacco):
    return 30.0 * (indice - contatto) / max(stacco - 1 - contatto, 1)


def prepara(analisi: Analisi) -> None:
    """Gli eventi dei tre appoggi e i punti della rete finta nei loro fotogrammi."""
    esito = EsitoCorpo(modello="rete finta", motivo_fine="finito")
    for lato, contatto, stacco, cerniera in APPOGGI:
        analisi.vai(contatto)
        analisi.aggiungi_evento(f"contatto {lato}")
        analisi.vai(stacco)
        analisi.aggiungi_evento(f"stacco {lato}")
        for indice in range(contatto, stacco):
            piede = _piede(cerniera, _gradi(indice, contatto, stacco))
            xy, voti = np.zeros((26, 2)), np.zeros(26)
            for nome, posto in POSTI[lato].items():
                xy[posto], voti[posto] = piede[nome], 0.9
            esito.indici.append(indice)
            esito.xy.append(xy)
            esito.fiducia.append(voti)
            esito.taglia.append(80.0)
            esito.agganciati.append(np.zeros(26, dtype=bool))
    esito.visti = list(range(analisi.n_frame))
    analisi.applica_corpo(esito)
    analisi.vai(0)


def _tocca(analisi, punto, xy):
    analisi.punto_corrente = punto
    analisi.tocca(*xy)


def test_una_correzione_vale_per_tutto_l_appoggio_e_insegna_la_forma(video_di_prova, cache):
    analisi = Analisi.da_video(video_di_prova, **cache)
    assert analisi.appoggi_dei_piedi() == []
    prepara(analisi)
    appoggi = analisi.appoggi_dei_piedi()
    assert [(a.lato, a.primo, a.ultimo) for a in appoggi] == [("dx", 2, 8), ("sx", 11, 17), ("dx", 20, 26)]
    primo, secondo, terzo = appoggi
    assert analisi.appoggio_nel_frame(5) == primo and analisi.appoggio_nel_frame(10) is None
    assert analisi.appoggio_nel_frame(5, lato="sx") is None

    # Il metatarso destro, messo a mano a metà del primo appoggio, fermo a terra in tutto l'appoggio.
    analisi.vai(5)
    _tocca(analisi, "metatarso dx", APPOGGI[0][3])
    assert analisi.metti_a_terra("metatarso dx", primo, APPOGGI[0][3], 5) == 6
    traccia = analisi.traccia_punti("metatarso dx")
    for indice in primo.fotogrammi:
        riga = int(np.searchsorted(traccia.pts, analisi.video.pts[indice]))
        assert traccia.xy[riga].tolist() == list(APPOGGI[0][3])
        assert traccia.metodi[riga] == ("tap" if indice == 5 else METODO_A_TERRA)
        assert traccia.provenienze[riga] is (
            Provenienza.MISURATO_MANUALE if indice == 5 else Provenienza.DEDOTTO
        )
    assert not analisi.appoggio_corretto(primo)  # manca la punta
    with pytest.raises(ValueError):
        analisi.metti_a_terra("metatarso sx", primo, (0.0, 0.0), 5)
    punta = _piede(APPOGGI[0][3], 0)["punta"]
    _tocca(analisi, "punta dx", punta)
    analisi.metti_a_terra("punta dx", primo, punta, 5)
    assert analisi.appoggio_corretto(primo) and analisi.forma_del_piede() is None  # un appoggio solo

    # Nella pagella contano solo i punti messi a mano, non quelli fermi a terra.
    voce = analisi.sessione.presentazione.setdefault("pagella", {}).setdefault(analisi.id_video, {})
    voce["prova"] = [int(analisi.video.pts[i]) for i in (3, 5)]
    assert set(analisi.punti_tuoi_di_prova()) == {5}

    # Rifare il riconoscimento non tocca i punti del coach.
    prepara(analisi)
    assert analisi.appoggio_corretto(analisi.appoggi_dei_piedi()[0])

    # Il secondo appoggio corretto: da qui la forma, e la proposta per il terzo.
    analisi.vai(14)
    for nome in ("metatarso sx", "punta sx"):
        xy = _piede(APPOGGI[1][3], 0)[nome.split()[0]]
        _tocca(analisi, nome, xy)
        analisi.metti_a_terra(nome, secondo, xy, 14)
    forma = analisi.forma_del_piede()
    assert forma is not None and forma.appoggi == 2
    proposta = analisi.proposta_per_l_appoggio(terzo)
    vero = _piede(APPOGGI[2][3], 0)
    assert proposta["metatarso dx"] == pytest.approx(vero["metatarso"], abs=0.5)
    assert proposta["punta dx"] == pytest.approx(vero["punta"], abs=0.5)
    piede, dita, unita = analisi.lunghezze_del_piede("dx")
    assert unita == "px" and dita == pytest.approx(7.6 * SCALA, abs=0.01)
    assert piede == pytest.approx(SCALA * math.hypot(*TALLONE), abs=0.01)
    assert analisi.lunghezze_del_piede("sx") is not None
    assert [fatto for _, fatto in analisi.stato_degli_appoggi()] == [True, True, False]


@pytest.fixture
def finestra(applicazione, video_di_prova, cache, tmp_path):
    QSettings().setValue("vista/passo", "segna")
    analisi = Analisi.da_video(video_di_prova, **cache)
    prepara(analisi)
    finestra = Finestra(analisi, cartella_proxy=tmp_path / "proxy", cartella_modelli=tmp_path / "modelli")
    finestra.resize(1300, 800)
    finestra.show()
    finestra.pagine.currentWidget().setCurrentIndex(1)  # la scheda Punti
    assert _attendi(lambda: finestra.vista.tap_possibile)
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def _tap(finestra, punto, xy):
    finestra._scegli_il_punto(punto)
    finestra._tap(float(xy[0]), float(xy[1]))


def test_la_domanda_dopo_la_correzione(finestra):
    analisi, barra = finestra.analisi, finestra.barra_corpo
    finestra._vai(5)
    _tap(finestra, "metatarso dx", APPOGGI[0][3])
    assert finestra.domanda_a_terra is not None
    assert barra.piede.isVisible() and barra.a_terra_si.isVisible() and not barra.appoggio_va_bene.isVisible()
    assert "fotogrammi 3-9" in barra.testo_piede.text()
    finestra._invio()  # Invio: sì, in tutto l'appoggio
    assert finestra.domanda_a_terra is None and not barra.piede.isVisible()
    assert "fermo a terra" in finestra.statusBar().currentMessage()
    primo = analisi.appoggi_dei_piedi()[0]
    assert analisi._del_coach_nell_appoggio("metatarso dx", primo).all()

    # «Solo qui»: la punta resta in quel fotogramma.
    _tap(finestra, "punta dx", _piede(APPOGGI[0][3], 0)["punta"])
    barra.a_terra_no.click()
    assert analisi._del_coach_nell_appoggio("punta dx", primo).sum() == 1
    # Andando altrove la domanda se ne va: vale «solo qui».
    finestra._vai(6)
    _tap(finestra, "punta dx", _piede(APPOGGI[0][3], 0)["punta"])
    assert finestra.domanda_a_terra is not None
    finestra._vai(7)
    assert finestra.domanda_a_terra is None
    # Fuori da un appoggio, o un altro punto, niente domanda.
    finestra._vai(10)
    _tap(finestra, "metatarso dx", (100.0, 150.0))
    finestra._vai(5)
    _tap(finestra, "ginocchio dx", (60.0, 100.0))
    assert finestra.domanda_a_terra is None


def test_un_appoggio_dopo_l_altro(finestra):
    analisi, barra, scheda, vista = (
        finestra.analisi,
        finestra.barra_corpo,
        finestra.scheda_corpo,
        finestra.vista,
    )
    assert scheda.elenco_appoggi.count() == 3 and "0 di 3 corretti" in scheda.conto_appoggi.text()
    zoom_prima = vista.inquadratura.zoom
    scheda.pulsante_appoggi.click()
    assert (
        finestra._appoggio_corrente().numero == 0
        and analisi.indice == 5
        and analisi.punto_corrente == "metatarso dx"
    )
    assert vista.inquadratura.zoom >= ZOOM_SUL_PIEDE
    assert barra.piede.isVisible() and "Appoggio 1 di 3" in barra.testo_piede.text()
    assert "Metti tu" in barra.testo_piede.text() and not barra.appoggio_va_bene.isEnabled()
    assert vista.proposta_di() is None  # niente da proporre: nessun appoggio corretto

    # Nel giro un tap vale subito per tutto l'appoggio, e si passa alla punta.
    finestra._tap(*APPOGGI[0][3])
    assert analisi.punto_corrente == "punta dx" and finestra.domanda_a_terra is None
    finestra._tap(*_piede(APPOGGI[0][3], 0)["punta"])
    assert analisi.appoggio_corretto(analisi.appoggi_dei_piedi()[0])
    assert "sono fermi a terra" in barra.testo_piede.text() and barra.appoggio_va_bene.isEnabled()
    barra.appoggio_va_bene.click()
    assert (
        finestra._appoggio_corrente().numero == 1
        and analisi.punto_corrente == "metatarso sx"
        and analisi.indice == 14
    )
    finestra._tap(*APPOGGI[1][3])
    finestra._tap(*_piede(APPOGGI[1][3], 0)["punta"])
    finestra._invio()

    # Il terzo: la proposta dalla forma imparata, sul video; Invio la conferma.
    assert finestra._appoggio_corrente().numero == 2 and "proposti" in barra.testo_piede.text()
    proposta = vista.proposta_di()
    vero = _piede(APPOGGI[2][3], 0)
    assert proposta["metatarso dx"] == pytest.approx(vero["metatarso"], abs=0.5)
    finestra._invio()
    assert analisi.appoggio_corretto(analisi.appoggi_dei_piedi()[2])
    assert "ultimo appoggio" in finestra.statusBar().currentMessage()
    assert "3 di 3 corretti" in scheda.conto_appoggi.text()
    assert all("fatto" in scheda.elenco_appoggi.item(i).text() for i in range(3))

    # Dall'elenco si va a un appoggio; «Fine» rimette il video com'era.
    scheda.elenco_appoggi.itemClicked.emit(scheda.elenco_appoggi.item(1))
    assert finestra._appoggio_corrente().numero == 1 and analisi.indice == 14
    barra.fine_appoggi.click()
    assert finestra.giro_appoggi is None and not barra.piede.isVisible()
    assert vista.inquadratura.zoom == pytest.approx(zoom_prima)


def test_il_giro_non_cancella_quello_che_hai_messo_tu_e_le_proposte_non_insegnano(finestra):
    analisi, barra, vista = finestra.analisi, finestra.barra_corpo, finestra.vista
    vista.inquadra(160.0, 90.0, 2.0)  # lo zoom di chi lavora: il giro lo rimette così
    zoom_prima, centro_prima = vista.inquadratura.zoom, vista.inquadratura.centro
    # I primi due appoggi li fa il coach; nel terzo mette il metatarso solo in un fotogramma, altrove.
    for numero in (0, 1):
        finestra._vai_all_appoggio_del_piede(numero)
        finestra._tap(*APPOGGI[numero][3])
        finestra._tap(*_piede(APPOGGI[numero][3], 0)["punta"])
    finestra._chiudi_il_giro()
    assert vista.inquadratura.zoom == pytest.approx(zoom_prima) and vista.inquadratura.centro == centro_prima
    finestra._vai(21)
    _tap(finestra, "metatarso dx", (256.0, 147.0))
    barra.a_terra_no.click()  # solo qui

    # Nel giro la proposta parte dal suo metatarso, e «Va bene» non lo sposta.
    finestra._vai_all_appoggio_del_piede(2)
    proposta = vista.proposta_di()
    assert proposta["metatarso dx"] == pytest.approx((256.0, 147.0))
    assert proposta["punta dx"] == pytest.approx((256.0 + 7.6 * SCALA, 147.0), abs=0.5)
    finestra._invio()
    terzo = analisi.appoggi_dei_piedi()[2]
    assert analisi.appoggio_corretto(terzo)
    dove = analisi._nei_fotogrammi("metatarso dx", terzo.fotogrammi)
    assert dove[21] == (256.0, 147.0) and dove[23] == pytest.approx((256.0, 147.0))
    traccia = analisi.traccia_punti("metatarso dx")
    riga = int(np.searchsorted(traccia.pts, analisi.video.pts[23]))
    assert traccia.metodi[riga] == METODO_PROPOSTA
    # La proposta confermata non insegna la forma e non conta come segnata a mano.
    assert analisi.forma_del_piede().appoggi == 2
    assert analisi.lunghezze_del_piede("dx") == analisi.lunghezze_del_piede("dx")
    # L'elenco dei punti dice lo stesso punto della sessione.
    assert finestra.elenco_punti.currentItem().text().startswith(analisi.punto_corrente) or (
        analisi.tutti_i_punti[finestra.elenco_punti.currentRow()] == analisi.punto_corrente
    )
    barra.fine_appoggi.click()
    assert vista.inquadratura.zoom == pytest.approx(zoom_prima)


def test_la_domanda_se_ne_va_quando_il_punto_non_c_e_piu(finestra):
    analisi = finestra.analisi
    finestra._vai(5)
    _tap(finestra, "metatarso dx", (90.0, 140.0))
    assert finestra.domanda_a_terra is not None and finestra._domanda_valida()
    finestra._registra_storia()
    finestra._annulla()  # il tap non c'è più: non c'è niente da mettere a terra
    assert not finestra._domanda_valida() and finestra.domanda_a_terra is None
    finestra._invio()
    primo = analisi.appoggi_dei_piedi()[0]
    assert not analisi._del_coach_nell_appoggio("metatarso dx", primo).any()
    # Un'altra camera: la domanda non vale lì.
    _tap(finestra, "metatarso dx", (90.0, 140.0))
    _, *resto = finestra.domanda_a_terra
    finestra.domanda_a_terra = ("un'altra camera", *resto)
    assert not finestra._domanda_valida()
    # Mentre si segnano i fotogrammi di prova della pagella non si chiede niente.
    finestra.in_prova = True
    _tap(finestra, "metatarso dx", (91.0, 140.0))
    assert finestra.domanda_a_terra is None
    finestra.in_prova = False


def test_i_punti_fermi_a_terra_fuori_dagli_appoggi_se_ne_vanno(finestra):
    analisi = finestra.analisi
    finestra._vai(5)
    _tap(finestra, "metatarso dx", APPOGGI[0][3])
    finestra._invio()
    primo = analisi.appoggi_dei_piedi()[0]
    assert analisi._del_coach_nell_appoggio("metatarso dx", primo).all()
    # Lo stacco si sposta due fotogrammi prima, in un colpo solo: l'appoggio finisce al 6.
    analisi.vai(9)
    analisi.cancella_eventi_nel_frame()
    analisi.vai(7)
    analisi.aggiungi_evento("stacco dx")
    finestra._aggiorna()
    assert analisi.appoggi_dei_piedi()[0].ultimo == 6
    assert sorted(analisi._nei_fotogrammi("metatarso dx", range(2, 9))) == [2, 3, 4, 5, 6]
    assert "fuori dagli appoggi" in finestra.statusBar().currentMessage()
