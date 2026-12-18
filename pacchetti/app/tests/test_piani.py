"""Il passo Scena, scheda «Camera e piani»: i riferimenti della calibrazione si scrivono con le loro misure
e si mettono con un clic sul video, il verso di corsa, la camera nello spazio. Nel passo Scena un clic sul
video non mette punti del corpo."""

import os
import time

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tva_app.controllo import Analisi
from tva_app.finestra import Finestra
from tva_app.piani import (
    Z_AL_CONTRARIO,
    aggiungi_riferimento,
    conto,
    metti_qui,
    metti_riferimento,
    nome_libero,
    posizione_della_camera,
    prossimo_da_mettere,
    riferimenti,
    scena_pronta,
    scrivi_riferimento,
    stato_del_piano,
    stato_della_prospettiva,
    togli_riferimento,
    z_al_contrario,
)
from tva_app.riferimento_qui import INGRANDIMENTO_DELLA_LENTE
from tva_app.vista import RAGGIO_LENTE_OGGETTO, SCARTO_LENTE_OGGETTO
from tva_core import Piano, ProfiloOttico, Provenienza, Valore, Verso, applica_omografia
from tva_core.disegni import TipoDisegno

VERA = np.array([[60.0, 4.0, 60.0], [-2.0, -55.0, 150.0], [0.01, 0.02, 1.0]])
"""Dal piano della corsa (metri) ai pixel del video di prova, 320 × 180."""
SEGNI = {"A0": (0, 0), "A2": (0, 2), "B0": (3, 0), "B2": (3, 2), "C": (1.5, 1)}
"""Due paline a 0 e 3 m con i segni a terra e a 2 m, e un punto di controllo in mezzo."""


def _px(x: float, y: float) -> tuple[float, float]:
    return tuple(float(v) for v in applica_omografia(VERA, [(x, y)])[0])


@pytest.fixture
def analisi(video_di_prova, cache):
    return Analisi.da_video(video_di_prova, **cache)


# --------------------------------------------------------------------------- i riferimenti


def test_i_riferimenti_si_scrivono_con_le_misure_e_si_mettono_sul_video(analisi):
    moto = Piano.MOTO
    assert riferimenti(analisi, moto) == [] and stato_del_piano(analisi, moto) == (False, "non calibrato")
    assert conto(analisi, moto) == "NESSUNO" and nome_libero(analisi) == "R1"
    assert aggiungi_riferimento(analisi, moto, " A0 ", 0, 0) == "A0"
    assert "A0" in analisi.vocabolario_liberi.fissi and nome_libero(analisi) == "R1"
    assert (
        stato_del_piano(analisi, moto) == (False, "da mettere sul video: A0")
        and conto(analisi, moto) == "0 DI 4"
    )
    with pytest.raises(ValueError, match="già fra i riferimenti"):
        aggiungi_riferimento(analisi, moto, "A0", 1, 1)
    with pytest.raises(ValueError, match="un altro punto"):
        aggiungi_riferimento(analisi, moto, "anca dx", 1, 1)
    with pytest.raises(ValueError, match="serve un nome"):
        aggiungi_riferimento(analisi, moto, "  ", 1, 1)

    prima = analisi.punto_corrente
    metti_riferimento(analisi, "A0", *_px(0, 0))
    assert analisi.punto_corrente == prima  # il punto scelto nell'elenco resta quello
    (a0,) = riferimenti(analisi, moto)
    assert a0.messo and a0.posto == pytest.approx(_px(0, 0))
    for nome, (x, y) in list(SEGNI.items())[1:]:
        aggiungi_riferimento(analisi, moto, nome, x, y, controllo=nome == "C")
    assert prossimo_da_mettere(analisi, moto) == "A2"
    assert stato_del_piano(analisi, moto) == (False, "da mettere sul video: A2, B0, B2, C")
    for nome, (x, y) in list(SEGNI.items())[1:]:
        metti_riferimento(analisi, nome, *_px(x, y))
    assert prossimo_da_mettere(analisi, moto) is None
    assert stato_del_piano(analisi, moto) == (True, "4 punti + 1 di controllo, errore 0.0 cm")
    assert conto(analisi, moto) == "CALIBRATO" and analisi.calibrazione(moto) is not None

    # Le misure si cambiano nella riga; un punto di controllo può entrare nel calcolo.
    scrivi_riferimento(analisi, moto, "B2", x=3.2)
    assert analisi.righe_calibrazione(moto)[3] == ("B2", 3.2, 2.0, False)
    assert analisi.calibrazione(moto).errore_m > 0.01  # il segno non è più dove dice la misura
    scrivi_riferimento(analisi, moto, "B2", x=3)
    scrivi_riferimento(analisi, moto, "C", controllo=False)
    assert stato_del_piano(analisi, moto) == (True, "5 punti, margine non quantificato")
    togli_riferimento(analisi, moto, "A0")
    togli_riferimento(analisi, moto, "A2")
    assert stato_del_piano(analisi, moto) == (
        False,
        "servono almeno 4 riferimenti non di controllo: per ora 3 riferimenti",
    )
    assert "A0" in analisi.vocabolario_liberi.fissi  # il punto resta, con il suo clic
    with pytest.raises(ValueError, match="non è un riferimento"):
        scrivi_riferimento(analisi, moto, "A0", x=1)

    # Un segno a terra vale anche per il terreno: lo stesso punto, già messo.
    aggiungi_riferimento(analisi, Piano.TERRENO, "A0", 0, 0)
    (a0,) = riferimenti(analisi, Piano.TERRENO)
    assert a0.messo and stato_del_piano(analisi, Piano.TERRENO)[0] is False
    for nome in ("B0", "B2", "C"):
        togli_riferimento(analisi, moto, nome)
    assert analisi.ricetta_calibrazione(moto) is None  # senza riferimenti la ricetta non resta


FOCALE, CENTRO_OTTICO = 420.0, (160.0, 90.0)
PALINE = {"A0": (0, 0), "A1": (0, 1), "A2": (0, 2), "B0": (4, 0), "B1": (4, 1), "B2": (4, 2)}


def _vista_dalla_camera(punti) -> np.ndarray:
    """Una camera di fianco, a 7 metri dal piano della corsa e alta 1,1."""
    pan, tilt = np.radians(6.0), np.radians(-2.0)
    di_fianco = np.array([[1.0, 0, 0], [0, -1, 0], [0, 0, -1]])
    giro = np.array([[np.cos(pan), 0, np.sin(pan)], [0, 1, 0], [-np.sin(pan), 0, np.cos(pan)]])
    su = np.array([[1, 0, 0], [0, np.cos(tilt), -np.sin(tilt)], [0, np.sin(tilt), np.cos(tilt)]])
    rotazione = su @ giro @ di_fianco
    nella_camera = np.asarray(punti, dtype=float) @ rotazione.T - rotazione @ np.array([2.0, 1.1, 7.0])
    return nella_camera[:, :2] / nella_camera[:, 2:3] * FOCALE + CENTRO_OTTICO


def test_la_scena_e_pronta_con_il_piano_della_corsa_e_la_camera_dice_dove_sta(analisi):
    assert not scena_pronta(analisi) and posizione_della_camera(analisi) is None
    errore = Valore(0.3, Provenienza.MISURATO_AUTOMATICO, "scacchiera")
    analisi.imposta_profilo_ottico(
        ProfiloOttico(FOCALE, FOCALE, *CENTRO_OTTICO, (0.0, 0.0, 0.0, 0.0, 0.0), errore, 320, 180)
    )
    for nome, (x, y) in PALINE.items():
        aggiungi_riferimento(analisi, Piano.MOTO, nome, x, y)
        metti_riferimento(analisi, nome, *_vista_dalla_camera([(x, y, 0.0)])[0])
    assert scena_pronta(analisi)
    assert posizione_della_camera(analisi) == "a 7,0 m dalla corsa, alta 1,10 m, dal profilo ottico"
    analisi.imposta_ripresa("distanza_m", 7.5)
    analisi.imposta_ripresa("altezza_m", 1.2)
    assert posizione_della_camera(analisi) == (
        "a 7,0 m dalla corsa, alta 1,10 m, dal profilo ottico (la ripresa dice: a 7,5 m, alta 1,2 m)"
    )
    assert stato_della_prospettiva(analisi).corretta  # la camera del profilo vale anche per la prospettiva


TERRA = {"T1": (0.0, -1.0), "T2": (4.0, -1.0), "T3": (0.0, 1.0), "T4": (4.0, 1.0), "T5": (2.0, 0.0)}
"""Segni a terra (x, z), di qua e di là dalla linea di corsa: la z in più verso la destra dell'atleta, che
qui è dalla parte della camera."""


@pytest.mark.parametrize("girata", [False, True], ids=["come la regola", "al contrario"])
def test_sul_terreno_la_seconda_misura_e_la_z_e_il_programma_dice_se_va_al_contrario(analisi, girata):
    """Gli assi dell'ISB (scelta dell'utente del 15/12/2026): sul terreno x e z, con la z verso la destra
    dell'atleta. Se il coach la misura al contrario, il terreno stesso lo dice."""
    for nome, (x, z) in TERRA.items():
        aggiungi_riferimento(analisi, Piano.TERRENO, nome, x, -z if girata else z)
        metti_riferimento(analisi, nome, *_vista_dalla_camera([(x, 0.0, z)])[0])
    pronto, stato = stato_del_piano(analisi, Piano.TERRENO)
    assert pronto and z_al_contrario(analisi) is girata
    assert (Z_AL_CONTRARIO in stato) is girata


# --------------------------------------------------------------------------- la prospettiva


def _calibra_la_corsa(analisi):
    for nome, (x, y) in SEGNI.items():
        aggiungi_riferimento(analisi, Piano.MOTO, nome, x, y, controllo=nome == "C")
        metti_riferimento(analisi, nome, *_px(x, y))


def test_la_prospettiva_si_corregge_quando_si_sa_dove_sta_la_camera(analisi):
    stato = stato_della_prospettiva(analisi)
    assert (stato.corretta, stato.titolo, stato.testo) == (
        False, "! non corretta", "Serve il piano della corsa calibrato."
    )  # fmt: skip
    assert not stato.calibra_il_terreno and not stato.scrivi_la_ripresa
    _calibra_la_corsa(analisi)
    stato = stato_della_prospettiva(analisi)
    assert not stato.corretta and stato.calibra_il_terreno and stato.scrivi_la_ripresa
    assert stato.testo == (
        "Calibra anche il terreno con due segni di traverso, oppure scrivi la distanza e l&#x27;altezza "
        "della camera."
    )
    assert posizione_della_camera(analisi) is None and analisi.prospettiva() is None

    analisi.imposta_ripresa("distanza_m", 6.5)
    analisi.imposta_ripresa("altezza_m", 1.2)
    stato = stato_della_prospettiva(analisi)
    assert stato.corretta and stato.titolo == "✓ corretta" and "Lato vicino alla camera: <b>" in stato.testo
    assert posizione_della_camera(analisi) == "a 6,5 m dalla corsa, alta 1,20 m, dalla ripresa"
    assert analisi.prospettiva() is analisi.prospettiva()  # la stessa, finché niente cambia

    analisi.imposta_tipo_analisi("misure_3d")  # l'atleta sulla pedana che gira: non corre di fianco
    stato = stato_della_prospettiva(analisi)
    assert (stato.corretta, stato.titolo, stato.scrivi_la_ripresa) == (False, "non si corregge", False)
    assert "non corre di fianco" in stato.testo and analisi.prospettiva() is None


def test_la_correzione_vale_per_i_punti_del_corpo_e_non_per_la_scena(analisi):
    _calibra_la_corsa(analisi)
    for indice in range(6):  # le due caviglie nello stesso pixel: sul piano della corsa, lo stesso punto
        analisi.vai(indice)
        for punto in ("caviglia dx", "caviglia sx"):
            analisi.punto_corrente = punto
            analisi.tocca(*_px(0.5 + 0.2 * indice, 0.1))
    destra, sinistra = analisi.moto_di("caviglia dx"), analisi.moto_di("caviglia sx")
    assert destra.metri == pytest.approx(sinistra.metri)

    analisi.imposta_ripresa("distanza_m", 6.5)  # ora si sa dov'è la camera: ognuna torna sul suo piano
    analisi.imposta_ripresa("altezza_m", 1.2)
    prospettiva = analisi.prospettiva()
    assert prospettiva is not None
    destra, sinistra = analisi.moto_di("caviglia dx"), analisi.moto_di("caviglia sx")
    scarto = destra.metri - sinistra.metri
    assert np.abs(scarto).max() > 0.005  # qualche centimetro, non zero
    vicina = "caviglia dx" if prospettiva.lato_vicino == "destro" else "caviglia sx"
    lontana = "caviglia sx" if vicina == "caviglia dx" else "caviglia dx"
    # Visto dalla camera, che è più in alto del piede, il piede vicino sta più in alto di dove sembra.
    assert analisi.moto_di(vicina).metri[0, 1] > analisi.moto_di(lontana).metri[0, 1]

    # I riferimenti della scena stanno davvero sul piano: lì niente cambia.
    pixel = np.array([_px(0, 0)])
    assert analisi.in_metri_sul_piano(pixel, analisi.calibrazione(Piano.MOTO), "A0")[0] == pytest.approx(
        [0.0, 0.0], abs=1e-6
    )
    # Un disegno agganciato a un punto del corpo misura sul suo piano; libero, sul piano della corsa.
    analisi.vai(0)
    piede = analisi.traccia_punti("caviglia dx").xy[0]
    libero = analisi.valore_disegno(TipoDisegno.DISTANZA, [_px(0, 0), tuple(piede)])
    agganciato = analisi.valore_disegno(
        TipoDisegno.DISTANZA, [_px(0, 0), tuple(piede)], [None, "caviglia dx"]
    )
    assert libero.valore != pytest.approx(agganciato.valore, abs=1e-4)


def test_dal_clic_destro_un_riferimento_si_scrive_e_si_mette_in_un_colpo(analisi):
    moto = Piano.MOTO
    assert metti_qui(analisi, moto, "  ", 0, 0, False, _px(0, 0)) == "R1"  # senza nome, il primo libero
    (r1,) = riferimenti(analisi, moto)
    assert (r1.x, r1.y, r1.controllo) == (0, 0, False) and r1.posto == pytest.approx(_px(0, 0))
    aggiungi_riferimento(analisi, moto, "A2", 0, 2)  # scritto nel pannello, non ancora sul video
    assert metti_qui(analisi, moto, "A2", 0, 2.1, True, _px(0, 2)) == "A2"
    a2 = riferimenti(analisi, moto)[1]
    assert (a2.x, a2.y, a2.controllo) == (0, 2.1, True) and a2.posto == pytest.approx(_px(0, 2))
    metti_qui(analisi, moto, "A2", 0, 2, False, None)  # sul riferimento stesso: solo le misure
    a2 = riferimenti(analisi, moto)[1]
    assert (a2.y, a2.controllo) == (2, False) and a2.posto == pytest.approx(_px(0, 2))
    with pytest.raises(ValueError, match="un altro punto"):
        metti_qui(analisi, moto, "anca dx", 1, 1, False, _px(1, 1))
    assert [r.nome for r in riferimenti(analisi, moto)] == ["R1", "A2"]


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
def finestra(applicazione, tmp_path, analisi):
    QSettings().clear()
    QSettings().setValue("vista/passo", "scena")
    finestra = Finestra(analisi, cartella_proxy=tmp_path / "proxy")
    finestra.resize(1400, 900)
    finestra.show()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def _schermo(finestra, x, y):
    vista = finestra.vista
    return vista._a_widget(vista._adattamento(), float(x), float(y))


def _clic(finestra, x, y):
    QTest.mouseClick(finestra.vista, Qt.MouseButton.LeftButton, pos=_schermo(finestra, x, y).toPoint())
    finestra._registra_storia()  # fra un clic e l'altro passa del tempo: ognuno è un passo da annullare


def _scrivi(campo, testo):
    campo.setFocus()
    campo.selectAll()
    QTest.keyClick(campo, Qt.Key.Key_Delete)
    QTest.keyClicks(campo, testo)
    QTest.keyClick(campo, Qt.Key.Key_Return)


def test_nel_passo_scena_un_riferimento_si_scrive_e_si_mette_con_un_clic(finestra):
    vista, analisi, piani = finestra.vista, finestra.analisi, finestra.scheda_piani
    schede = finestra.pagine.currentWidget()
    assert schede.tabText(schede.currentIndex()) == "Camera e piani" and vista.solo_scena
    assert piani.conto.text() == "NESSUNO" and piani.nome_nuovo.placeholderText() == "R1"
    _clic(finestra, 160, 90)  # un clic a vuoto, nel passo Scena, non mette un punto del corpo
    assert analisi.punti_nel_frame() == []

    # Prima le misure: con la x sola non si comincia; con la y il riferimento è in mano.
    _scrivi(piani.x_nuovo, "0")
    assert "Prima scrivi le misure" in finestra.statusBar().currentMessage()
    assert vista.riferimento_in_mano is None and piani.y_nuovo.hasFocus()
    _scrivi(piani.y_nuovo, "0")
    QApplication.processEvents()  # la riga nuova prende posto
    assert vista.riferimento_in_mano == "R1" and piani._righe["R1"].dove.isVisible()
    assert "R1: un clic sul suo segno" in finestra.statusBar().currentMessage()
    finestra._registra_storia()
    _clic(finestra, *_px(0, 0))
    assert vista.riferimento_in_mano is None
    (r1,) = riferimenti(analisi, Piano.MOTO)
    assert r1.messo and r1.posto == pytest.approx(_px(0, 0), abs=1.0)
    assert [p.punto for p in analisi.punti_nel_frame()] == ["R1"]  # il riferimento, e nessun punto del corpo

    # Gli altri scritti insieme: «Metti» sul primo, e poi si prendono in mano uno dopo l'altro.
    for nome, (x, y) in list(SEGNI.items())[1:]:
        aggiungi_riferimento(analisi, Piano.MOTO, nome, x, y, controllo=nome == "C")
    finestra._aggiorna()
    assert piani.conto.text() == "1 DI 5"
    QTest.mouseClick(piani._righe["A2"].metti, Qt.MouseButton.LeftButton)
    for nome, (x, y) in list(SEGNI.items())[1:]:
        assert vista.riferimento_in_mano == nome
        _clic(finestra, *_px(x, y))
    assert vista.riferimento_in_mano is None and piani.conto.text() == "CALIBRATO"
    assert "✓" in piani.esito.text() and "errore" in piani.esito.text()
    assert piani.pulsanti_piano[Piano.MOTO].text() == "piano della corsa ✓"
    assert "scena" in finestra._passi_fatti() and "Non serve" in piani.testo_verso.text()

    # Le misure si correggono nella riga; un punto di controllo si sceglie con la casella.
    _scrivi(piani._righe["R1"].x, "0,5")
    assert analisi.righe_calibrazione(Piano.MOTO)[0] == ("R1", 0.5, 0.0, False)
    _scrivi(piani._righe["R1"].x, "0")
    piani._righe["C"].controllo.click()
    assert analisi.righe_calibrazione(Piano.MOTO)[-1] == ("C", 1.5, 1.0, False)
    piani._righe["C"].controllo.click()
    # Nella scheda Misure, della calibrazione resta una riga.
    assert "piano della corsa: 4 punti + 1 di controllo" in finestra.testo_metri.text()
    QTest.mouseClick(piani._righe["R1"].togli, Qt.MouseButton.LeftButton)
    assert "R1" not in piani._righe and riferimenti(analisi, Piano.MOTO)[0].nome == "A2"
    assert "servono almeno 4 riferimenti" in piani.esito.text()

    # Esc lascia stare; il terreno ha i suoi riferimenti.
    QTest.mouseClick(piani._righe["A2"].metti, Qt.MouseButton.LeftButton)
    assert vista.riferimento_in_mano == "A2"
    QTest.keyClick(vista, Qt.Key.Key_Escape)
    assert vista.riferimento_in_mano is None
    piani.pulsanti_piano[Piano.TERRENO].click()
    assert piani.titolo.text() == "<b>Terreno</b>" and piani._righe == {} and piani.conto.text() == "NESSUNO"
    assert piani.testa_seconda.text() == "<small>z (m)</small>" and piani.y_nuovo.placeholderText() == "z"
    assert "z: di traverso, in più verso la destra" in piani.aiuto.text()


def test_un_riferimento_si_trascina_con_la_lente_e_si_annulla(finestra):
    vista, analisi = finestra.vista, finestra.analisi
    aggiungi_riferimento(analisi, Piano.MOTO, "A0", 0, 0)
    metti_riferimento(analisi, "A0", *_px(0, 0))
    finestra._aggiorna()
    finestra._registra_storia()
    punto_scelto = analisi.punto_corrente

    da, a = _schermo(finestra, *_px(0, 0)), _schermo(finestra, *_px(0.3, 0.3))
    QTest.mousePress(vista, Qt.MouseButton.LeftButton, pos=da.toPoint())
    QTest.mouseMove(vista, ((da + a) / 2).toPoint())
    QTest.mouseMove(vista, a.toPoint())
    assert vista._preso is not None and vista._preso[0] == "A0" and vista._spostato_a is not None
    # La lente sta in alto a sinistra del punto, o dall'altra parte se lì non c'è posto: il suo bordo
    # chiaro si vede da una parte o dall'altra.
    lontano = RAGGIO_LENTE_OGGETTO + SCARTO_LENTE_OGGETTO
    immagine = vista.grab().toImage()
    x = a.x() - lontano if a.x() - lontano - RAGGIO_LENTE_OGGETTO >= 0 else a.x() + lontano
    y = a.y() - lontano if a.y() - lontano - RAGGIO_LENTE_OGGETTO >= 0 else a.y() + lontano
    assert immagine.pixelColor(round(x + RAGGIO_LENTE_OGGETTO), round(y - 3)).lightness() > 150
    QTest.mouseRelease(vista, Qt.MouseButton.LeftButton, pos=a.toPoint())
    finestra._registra_storia()
    (a0,) = riferimenti(analisi, Piano.MOTO)
    assert a0.posto == pytest.approx(_px(0.3, 0.3), abs=1.0)
    assert analisi.punto_corrente == punto_scelto  # spostare un riferimento non cambia il punto scelto
    assert "A0 spostato" in finestra.statusBar().currentMessage()

    finestra._annulla()
    (a0,) = riferimenti(finestra.analisi, Piano.MOTO)
    assert a0.posto == pytest.approx(_px(0, 0), abs=1.0)


def test_il_verso_di_corsa_e_il_passo_scena_dalla_scheda_misure(finestra):
    analisi, piani = finestra.analisi, finestra.scheda_piani
    piani.pulsanti_verso[Verso.SINISTRA].click()
    assert analisi.orientamento.verso.valore is Verso.SINISTRA
    assert (
        piani.pulsanti_verso[Verso.SINISTRA].isChecked()
        and not piani.pulsanti_verso[Verso.DESTRA].isChecked()
    )
    finestra._scegli_passo("analizza")
    assert "piano della corsa: non calibrato" in finestra.testo_metri.text()
    assert not finestra.vista.solo_scena  # fuori dal passo Scena i clic tornano a mettere i punti
    finestra._scegli_passo("scena")
    assert finestra.vista.solo_scena and finestra.titolo_passo.text() == "Dove stanno le cose"


def test_la_riga_della_prospettiva_dice_che_cosa_fare_e_porta_dove_si_fa(finestra):
    analisi, piani = finestra.analisi, finestra.scheda_piani
    _calibra_la_corsa(analisi)
    finestra._aggiorna()
    assert "! non corretta" in piani.testo_prospettiva.text()
    assert piani.calibra_terreno.isVisible() and piani.scrivi_ripresa.isVisible()

    QTest.mouseClick(piani.calibra_terreno, Qt.MouseButton.LeftButton)
    assert piani.piano is Piano.TERRENO and piani.pulsanti_piano[Piano.TERRENO].isChecked()

    QTest.mouseClick(piani.scrivi_ripresa, Qt.MouseButton.LeftButton)
    assert finestra._passo_corrente() == "prova"
    for voce, valore in (("distanza_m", 6.5), ("altezza_m", 1.2)):  # scritte nei campi della ripresa
        campo = finestra.campi_ripresa[voce]
        campo.setValue(valore)
        campo.editingFinished.emit()
    assert analisi.ripresa() == {"distanza_m": 6.5, "altezza_m": 1.2}
    QTest.mouseClick(finestra.pulsante_avanti, Qt.MouseButton.LeftButton)  # «Avanti: Scena»
    QApplication.processEvents()
    assert finestra._passo_corrente() == "scena"
    testo = piani.testo_prospettiva.text()  # senza altro da fare: la finestra si è già ridisegnata
    assert "✓ corretta" in testo and "Lato vicino alla camera" in testo
    assert not piani.calibra_terreno.isVisible() and not piani.scrivi_ripresa.isVisible()
    assert "a 6,5 m dalla corsa, alta 1,20 m, dalla ripresa" in piani.testo_camera.text()


def _clic_destro(finestra, x, y):
    QTest.mouseClick(finestra.vista, Qt.MouseButton.RightButton, pos=_schermo(finestra, x, y).toPoint())
    QApplication.processEvents()


def test_un_clic_destro_sul_video_apre_la_scheda_e_il_riferimento_si_mette_li(finestra):
    vista, analisi, scheda = finestra.vista, finestra.analisi, finestra.scheda_riferimento
    aggiungi_riferimento(analisi, Piano.MOTO, "A0", 0, 0)
    metti_riferimento(analisi, "A0", *_px(0, 0))
    aggiungi_riferimento(analisi, Piano.MOTO, "A2", 0, 2)
    finestra._aggiorna()
    assert not scheda.isVisible()

    # Sul segno di A2, scritto e non ancora messo: la scheda lo propone con le sue misure, Invio lo mette.
    _clic_destro(finestra, *_px(0, 2))
    assert scheda.isVisible() and scheda.nome.currentText() == "A2"
    assert (scheda.x.text(), scheda.y.text()) == ("0.00", "2.00") and scheda.x.hasFocus()
    assert "non ancora sul video" in scheda.stato.text() and scheda.metti.text() == "Metti qui ↵"
    assert scheda.lente.pixmap() is not None and not scheda.lente.pixmap().isNull()
    assert vista.rect().contains(scheda.geometry())
    QTest.keyClick(scheda.x, Qt.Key.Key_Return)
    assert not scheda.isVisible()
    assert riferimenti(analisi, Piano.MOTO)[1].posto == pytest.approx(_px(0, 2), abs=1.0)
    assert finestra.statusBar().currentMessage().startswith("A2 messo")
    assert finestra.scheda_piani._righe["A2"].metti.text() == "Sposta"

    # Su A0, già messo: le sue misure, «Salva», e il punto resta dov'è anche se il clic è un po' accanto.
    vicino = _schermo(finestra, *_px(0, 0)) + QPointF(3, -2)
    QTest.mouseClick(vista, Qt.MouseButton.RightButton, pos=vicino.toPoint())
    assert scheda.nome.currentText() == "A0" and scheda.metti.text() == "Salva ↵" and scheda.togli.isVisible()
    _scrivi(scheda.y, "0,1")
    (a0, _a2) = riferimenti(analisi, Piano.MOTO)
    assert a0.y == pytest.approx(0.1) and a0.posto == pytest.approx(_px(0, 0), abs=0.01)
    assert finestra.statusBar().currentMessage().startswith("A0: misure scritte")

    # Un punto vuoto: un riferimento nuovo. Senza misure non si mette; il terreno chiede la z.
    finestra._registra_storia()
    _clic_destro(finestra, *_px(1, 1))
    assert scheda.nome.currentText() == "" and scheda.nome.lineEdit().placeholderText() == "R1"
    assert scheda.x.text() == "" and "nuovo del piano della corsa" in scheda.stato.text()
    QTest.keyClick(scheda.x, Qt.Key.Key_Return)
    assert scheda.isVisible() and "Scrivi le misure, x e y" in scheda.errore.text()
    scheda.pulsanti_piano[Piano.TERRENO].click()
    assert scheda.nome_seconda.text() == "z" and "z verso la destra" in scheda.unita.text()
    scheda.pulsanti_piano[Piano.MOTO].click()
    QTest.keyClicks(scheda.x, "1")
    QTest.keyClick(scheda.x, Qt.Key.Key_Tab)
    QTest.keyClicks(scheda.y, "1")
    QTest.keyClick(scheda.y, Qt.Key.Key_Return)
    assert [r.nome for r in riferimenti(analisi, Piano.MOTO)] == ["A0", "A2", "R1"]
    assert riferimenti(analisi, Piano.MOTO)[2].posto == pytest.approx(_px(1, 1), abs=1.0)
    finestra._registra_storia()
    finestra._annulla()  # le misure e il clic sono un passo solo
    assert [r.nome for r in riferimenti(finestra.analisi, Piano.MOTO)] == ["A0", "A2"]


def test_la_scheda_del_clic_destro_si_chiude_toglie_e_non_si_apre_trascinando(finestra):
    vista, analisi, scheda = finestra.vista, finestra.analisi, finestra.scheda_riferimento
    piani = finestra.scheda_piani
    for nome, (x, y) in (("A0", (0, 0)), ("A2", (0, 2))):
        aggiungi_riferimento(analisi, Piano.MOTO, nome, x, y)
    metti_riferimento(analisi, "A0", *_px(0, 0))
    finestra._aggiorna()

    # Trascinare con il destro sposta il video: non apre niente.
    da = _schermo(finestra, *_px(1, 1))
    QTest.mousePress(vista, Qt.MouseButton.RightButton, pos=da.toPoint())
    QTest.mouseMove(vista, (da + QPointF(30, 10)).toPoint())
    QTest.mouseRelease(vista, Qt.MouseButton.RightButton, pos=(da + QPointF(30, 10)).toPoint())
    assert not scheda.isVisible()

    # Con un riferimento in mano, il clic destro lo lascia e la scheda lo propone.
    QTest.mouseClick(piani._righe["A2"].metti, Qt.MouseButton.LeftButton)
    assert vista.riferimento_in_mano == "A2"
    _clic_destro(finestra, *_px(1, 1))
    assert vista.riferimento_in_mano is None and scheda.nome.currentText() == "A2"
    QTest.keyClick(scheda.x, Qt.Key.Key_Up)  # i tasti restano nella scheda: il frame non cambia
    assert analisi.indice == 0
    QTest.keyClick(scheda.x, Qt.Key.Key_Escape)
    assert not scheda.isVisible() and not riferimenti(analisi, Piano.MOTO)[1].messo

    # Un clic sinistro sul video la chiude, e basta.
    _clic_destro(finestra, *_px(1, 1))
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=_schermo(finestra, *_px(0, 0)).toPoint())
    assert not scheda.isVisible() and vista._preso is None

    # «Togli» toglie il riferimento dal piano, come × nel pannello.
    _clic_destro(finestra, *_px(0, 0))
    assert scheda.nome.currentText() == "A0"
    QTest.mouseClick(scheda.togli, Qt.MouseButton.LeftButton)
    assert not scheda.isVisible() and [r.nome for r in riferimenti(analisi, Piano.MOTO)] == ["A2"]
    assert "A0 tolto dai riferimenti del piano della corsa" in finestra.statusBar().currentMessage()

    # Fuori dal passo Scena il clic destro non apre niente.
    _clic_destro(finestra, *_px(1, 1))
    assert scheda.isVisible()
    finestra._scegli_passo("segna")
    assert not scheda.isVisible()
    _clic_destro(finestra, *_px(1, 1))
    assert not scheda.isVisible()


def test_nella_scheda_del_clic_destro_il_punto_si_affina_con_la_lente_e_con_alt(finestra):
    vista, analisi, scheda = finestra.vista, finestra.analisi, finestra.scheda_riferimento
    aggiungi_riferimento(analisi, Piano.MOTO, "A0", 0, 0)
    metti_riferimento(analisi, "A0", *_px(0, 0))
    finestra._aggiorna()
    punto_scelto = analisi.punto_corrente
    scala = vista._adattamento().scala

    # Su A0 già messo, un clic nella lente sposta il punto: allora «Salva» diventa «Metti qui».
    _clic_destro(finestra, *_px(0, 0))
    assert scheda.metti.text() == "Salva ↵"
    prima = scheda.dove
    centro = scheda.lente.width() / 2
    in_lente = QPointF(centro + 2 * scala * INGRANDIMENTO_DELLA_LENTE, centro)  # 2 pixel del video a destra
    QTest.mouseClick(scheda.lente, Qt.MouseButton.LeftButton, pos=in_lente.toPoint())
    assert scheda.dove[0] - prima[0] == pytest.approx(2, abs=0.3)
    assert scheda.dove[1] == pytest.approx(prima[1])
    assert scheda.metti.text() == "Metti qui ↵" and "si sposta qui" in scheda.stato.text()

    # Alt e una freccia: un pixel del video per volta. Le frecce restano nella scheda.
    dopo_la_lente = scheda.dove
    QTest.keyClick(scheda.x, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
    QTest.keyClick(scheda.x, Qt.Key.Key_Left, Qt.KeyboardModifier.AltModifier)
    assert scheda.dove == pytest.approx((dopo_la_lente[0] - 1, dopo_la_lente[1] - 1), abs=0.01)
    QTest.keyClick(scheda.x, Qt.Key.Key_Down)
    assert analisi.punto_corrente == punto_scelto and analisi.indice == 0
    QTest.keyClick(scheda.x, Qt.Key.Key_Return)
    (a0,) = riferimenti(analisi, Piano.MOTO)
    assert a0.posto == pytest.approx((dopo_la_lente[0] - 1, dopo_la_lente[1] - 1), abs=0.01)
    assert finestra.statusBar().currentMessage().startswith("A0 messo")
