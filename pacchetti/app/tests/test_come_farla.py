"""Come farla: la copia della scena su cui si prepara la prossima ripresa, nella sessione, nella pianta, nella
scheda «Dall'alto» e nella libreria delle scene. Corsa inventata (`conftest.py`), nessun dato vero."""

import os
import time
from dataclasses import replace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog

from tva_app.come_farla import (
    COME_FARLA,
    che_cosa_cambia,
    controlli,
    copia,
    copia_dalla_prova,
    copia_scritta,
    pianta_da_fare,
    scrivi_copia,
)
from tva_app.finestra import Finestra
from tva_app.libreria import scena_da_fare
from tva_app.oggetti import SCENA
from tva_app.pianta import pianta, scrivi_segni
from tva_core import Piano
from tva_core.pianta import Segno
from tva_io.scene import elenca_la_libreria

VISTO_DALLA_CORSA = (-2 / 3, 279 / 56.81)
"""Quello che la camera della corsa di prova vede dell'asse (`test_pianta.py`)."""


def _palina(da_fare, da: float, x: float):
    """Le paline della copia con quella che viene dalla palina della prova `da` spostata in `x`."""
    return tuple((d, x if d == da else vecchia) for d, vecchia in da_fare.paline)


@pytest.fixture
def corsa_ripresa(corsa):
    """La corsa di prova con la distanza e l'altezza della camera scritte: la pianta sa dove sta."""
    corsa.analisi.imposta_ripresa("distanza_m", 6.0)
    corsa.analisi.imposta_ripresa("altezza_m", 1.2)
    return corsa.analisi


def test_la_copia_parte_da_com_e_stata(corsa_ripresa):
    analisi = corsa_ripresa
    scrivi_segni(analisi, [Segno("cono", 2.0, 0.61, "zero")])
    da_fare = copia(analisi)
    assert da_fare == copia_dalla_prova(analisi) and not copia_scritta(analisi)
    camera = da_fare.camera
    assert abs(camera.z_m) == pytest.approx(6.0, abs=0.05) and camera.alta_m == pytest.approx(1.2)
    assert camera.ottica is not None and camera.ottica.nome == "dalla ripresa di questa prova"
    assert camera.tratto() == pytest.approx(VISTO_DALLA_CORSA, abs=0.05)  # vede quello che vedeva
    assert [x for _da, x in da_fare.paline] == pytest.approx([0.0, 1.5, 3.0]) and da_fare.segni == (
        Segno("cono", 2.0, 0.61, "zero"),
    )


def test_la_copia_si_scrive_solo_quando_cambia_e_la_prova_resta_com_era(corsa_ripresa):
    analisi = corsa_ripresa
    prima = pianta(analisi)
    da_fare = copia(analisi)
    lato = 1.0 if da_fare.camera.z_m > 0 else -1.0
    spostata = replace(da_fare, camera=replace(da_fare.camera, x_m=3.0, z_m=lato * 8.0))
    scrivi_copia(analisi, spostata)
    assert copia_scritta(analisi) and copia(analisi) == spostata
    assert COME_FARLA in analisi.sessione.impostazioni[SCENA]
    assert pianta(analisi).camera == prima.camera  # com'è stata non cambia
    assert (
        che_cosa_cambia(analisi)[0].startswith("Camera: avanti")
        and "dall'asse 6,0 → 8,0 m" in (che_cosa_cambia(analisi)[0])
    )
    scrivi_copia(analisi, copia_dalla_prova(analisi))  # uguale a com'è stata: la voce si toglie
    assert not copia_scritta(analisi) and che_cosa_cambia(analisi) == []


def test_la_pianta_da_fare_ha_la_camera_nuova_e_quella_di_prima_tratteggiata(corsa_ripresa):
    analisi = corsa_ripresa
    da_fare = copia(analisi)
    scrivi_copia(
        analisi, replace(da_fare, camera=replace(da_fare.camera, x_m=2.0), paline=_palina(da_fare, 3.0, 5.0))
    )
    fatta = pianta_da_fare(analisi)
    assert fatta.camera.x == 2.0 and fatta.camera_prima == pianta(analisi).camera
    paline = [c for c in fatta.cose if c.tipo == "palina"]
    assert [c.chiave for c in paline] == ["palina da fare 0", "palina da fare 1", "palina da fare 2"]
    assert [c.x for c in paline] == [0.0, 1.5, 5.0] and paline[0].stato == "da mettere in pista"
    vista = fatta.camera.visto
    assert vista[1] - vista[0] == pytest.approx(VISTO_DALLA_CORSA[1] - VISTO_DALLA_CORSA[0], abs=0.05)
    testi = [c.testo for c in controlli(analisi)]
    assert testi[0].endswith("fuori dalla corsia 8") or "in pista" in testi[0]
    assert "la palina a 5,0 m resta fuori" in testi  # da 2,0 m la camera vede fino a 4,5 m
    assert any(t.startswith("sull'asse si vede da") and "com'è stata" in t for t in testi)


def test_senza_ottica_la_pianta_lo_dice_e_non_disegna_il_cono(corsa_ripresa):
    analisi = corsa_ripresa
    da_fare = copia(analisi)
    scrivi_copia(analisi, replace(da_fare, camera=replace(da_fare.camera, ottica=None)))
    fatta = pianta_da_fare(analisi)
    assert fatta.camera.visto is None and any("senza un'ottica" in a for a in fatta.avvisi)
    assert [c.testo for c in controlli(analisi)][1:] == []


def test_la_scena_da_fare_va_nella_libreria_con_la_camera_piazzata_e_senza_clic(corsa_ripresa):
    analisi = corsa_ripresa
    da_fare = copia(analisi)
    lato = 1.0 if da_fare.camera.z_m > 0 else -1.0
    scrivi_copia(
        analisi,
        replace(
            da_fare,
            camera=replace(da_fare.camera, x_m=2.5, z_m=lato * 7.0),
            paline=_palina(da_fare, 3.0, 4.0),
        ),
    )
    scena = scena_da_fare(analisi, "Da fare: prova", "id1", "2026-12-02T10:00:00")
    assert scena.da_fare and not scena.con_i_clic and len(scena.camere) == 1
    camera = scena.camere[0]
    assert camera.piazzata["avanti_m"] == 2.5 and camera.ripresa["distanza_m"] == 7.0
    assert all(r.clic is None for riferimenti in camera.piani.values() for r in riferimenti)
    verso = (
        1 if pianta(analisi).camera is None else (1 if True else -1)
    )  # lo zero è quello della calibrazione
    xs = sorted({round(r.reale[0], 2) for r in camera.piani[Piano.MOTO]})
    assert xs in ([0.0, 1.5, 4.0], [-4.0, -1.5, 0.0]) and verso
    assert scena.anteprima["camera"]["x"] == 2.5 and scena.anteprima["camera_prima"] is None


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
def finestra(applicazione, tmp_path, corsa_ripresa):
    QSettings().clear()
    QSettings().setValue("vista/passo", "scena")
    finestra = Finestra(
        corsa_ripresa, cartella_proxy=tmp_path / "proxy", cartella_libreria=tmp_path / "libreria"
    )
    finestra.resize(1400, 900)
    finestra.show()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    finestra.pagine.currentWidget().setCurrentIndex(2)
    assert _attendi(lambda: finestra.scheda_dall_alto.disegno.pianta is not None)
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def _pixel_di(disegno):
    disegno.grab()
    sinistra, da, scala, z_0, z_min = disegno._misure
    return lambda x, z: QPoint(round(sinistra + (x - da) * scala), round(z_0 + (z - z_min) * scala))


def _scrivi_numero(campo, numero: str) -> None:
    campo.setFocus()
    campo.selectAll()
    QTest.keyClicks(campo, numero.replace(",", campo.locale().decimalPoint()))
    QTest.keyClick(campo, Qt.Key.Key_Return)


def test_nella_scheda_come_farla_si_scrive_la_camera_e_la_prova_non_cambia(finestra):
    scheda, analisi = finestra.scheda_dall_alto, finestra.analisi
    assert not scheda.riquadro_farla.isVisible()
    prima = pianta(analisi).camera
    scheda.interruttore.farla.click()
    assert scheda.farla and scheda.riquadro_farla.isVisible()
    assert scheda.disegno.pianta.camera_prima == prima and "camera" in scheda.disegno.trascinabili
    assert scheda.ottica_camera.currentText() == "dalla ripresa di questa prova"
    lato = 1.0 if copia(analisi).camera.z_m > 0 else -1.0
    _scrivi_numero(scheda.z_camera, f"{lato * 8:.0f}")
    assert copia(analisi).camera.z_m == lato * 8.0 and pianta(analisi).camera == prima
    assert "dall'asse 6,0 → 8,0 m" in scheda.cambia.text() and scheda.rimetti.isEnabled()
    assert "Quello che vedrai" in scheda.vedrai.text()

    assert _attendi(lambda: not finestra._registrazione_in_attesa)
    finestra.azione_annulla.trigger()  # Ctrl+Z vale anche per la copia
    assert not copia_scritta(analisi) and scheda.z_camera.value() == pytest.approx(
        copia(analisi).camera.z_m, abs=0.005
    )
    finestra.azione_ripeti.trigger()
    assert copia(analisi).camera.z_m == lato * 8.0
    scheda.rimetti.click()
    assert not copia_scritta(analisi)

    scheda.interruttore.stata.click()
    assert not scheda.farla and scheda.disegno.pianta.camera_prima is None
    assert scheda.disegno.trascinabili == frozenset({"contrassegno"})


def test_la_camera_e_le_paline_si_trascinano_sulla_pianta_grande(finestra):
    scheda, analisi = finestra.scheda_dall_alto, finestra.analisi
    finestra.pulsante_dall_alto.click()
    grande = finestra.pianta_grande
    grande.interruttore.farla.click()  # l'interruttore sopra la pianta grande vale anche per la scheda
    assert scheda.farla and grande.disegno.pianta.camera_prima is not None
    grande.disegno.resize(1180, 700)
    pixel = _pixel_di(grande.disegno)
    camera = copia(analisi).camera
    presa = pixel(camera.x_m, camera.z_m)
    QTest.mousePress(grande.disegno, Qt.MouseButton.LeftButton, pos=presa)
    metro = round(grande.disegno._misure[2])
    QTest.mouseMove(grande.disegno, presa + QPoint(metro, 0))
    QTest.mouseRelease(grande.disegno, Qt.MouseButton.LeftButton, pos=presa + QPoint(metro, 0))
    spostata = copia(analisi).camera
    assert spostata.x_m == pytest.approx(camera.x_m + 1.0, abs=0.05)
    assert spostata.z_m == pytest.approx(camera.z_m, abs=0.05)  # trascinata, si ferma sui 5 cm
    assert scheda.x_camera.value() == pytest.approx(spostata.x_m)

    pixel = _pixel_di(grande.disegno)
    QTest.mousePress(grande.disegno, Qt.MouseButton.LeftButton, pos=pixel(3.0, 0.0))
    QTest.mouseMove(grande.disegno, pixel(4.0, 0.3))
    QTest.mouseRelease(grande.disegno, Qt.MouseButton.LeftButton, pos=pixel(4.0, 0.3))
    xs = [x for _da, x in copia(analisi).paline]
    assert xs == pytest.approx([0.0, 1.5, 4.0], abs=0.05)  # la palina resta sull'asse
    assert pianta(analisi).camera.x == pytest.approx(camera.x_m, abs=0.01)


def test_si_salva_nella_libreria_come_scena_da_fare(finestra, tmp_path, monkeypatch):
    scheda = finestra.scheda_dall_alto
    scheda.interruttore.farla.click()
    _scrivi_numero(scheda.x_camera, "2,5")
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Da fare: rettilineo", True))
    scheda.salva_da_fare.click()
    (scena,) = elenca_la_libreria(tmp_path / "libreria")
    assert scena.nome == "Da fare: rettilineo" and scena.da_fare
    assert scena.camere[0].piazzata["avanti_m"] == 2.5
    assert scheda.foglio.isEnabled() and scheda.foglio.menu() is not None  # il foglio per il campo


def test_una_scena_da_fare_usata_per_un_altra_prova_scrive_i_metri_da_mettere_sul_video(
    corsa_ripresa, video_di_prova, cache
):
    from tva_app.controllo import Analisi
    from tva_app.libreria import usa_la_scena

    analisi = corsa_ripresa
    da_fare = copia(analisi)
    lato = 1.0 if da_fare.camera.z_m > 0 else -1.0
    scrivi_copia(
        analisi,
        replace(da_fare, camera=replace(da_fare.camera, z_m=lato * 7.0), paline=_palina(da_fare, 3.0, 4.0)),
    )
    scena = scena_da_fare(analisi, "Da fare: prova", "id2", "2026-12-02T10:00:00")
    altra = Analisi.da_video(video_di_prova, **cache)
    altra.imposta_tipo_analisi(analisi.tipo_analisi)
    usa_la_scena(altra, scena)
    assert altra.ripresa()["distanza_m"] == 7.0 and altra.ripresa()["altezza_m"] == pytest.approx(1.2)
    assert altra.calibrazione(Piano.MOTO) is None  # i riferimenti ci sono, in metri, ma vanno messi sul video


# --------------------------------------------------------------------------- i casi della revisione


def test_la_copia_sta_dove_sta_in_pista_anche_se_la_pianta_conta_da_un_altra_parte(corsa_ripresa):
    from tva_app.oggetti import scrivi_zero

    analisi = corsa_ripresa
    da_fare = copia(analisi)
    scrivi_copia(analisi, replace(da_fare, camera=replace(da_fare.camera, alta_m=1.5)))
    scrivi_zero(analisi, 2.0)  # adesso la pianta conta dalla partenza, due metri più indietro
    assert pianta(analisi).origine == "dalla partenza"
    assert che_cosa_cambia(analisi) == ["Camera: alta 1,20 → 1,50 m"]  # niente si è spostato
    scena = scena_da_fare(analisi, "Da fare", "id3", "2026-12-02T10:00:00")
    xs = sorted({round(r.reale[0], 2) for r in scena.camere[0].piani[Piano.MOTO]})
    assert xs == [0.0, 1.5, 3.0] and scena.camere[0].piazzata["da"] == "partenza"


def test_le_paline_della_copia_si_riconoscono_dalla_palina_della_prova(corsa_ripresa):
    analisi = corsa_ripresa
    da_fare = copia(analisi)
    voci = analisi.sessione.impostazioni.setdefault(SCENA, {})
    voci[COME_FARLA] = {
        "camera": replace(da_fare.camera, alta_m=1.5).in_dict(),  # zero e verso: quelli della calibrazione
        "paline": [{"da": 9.0, "x": 9.5}, {"da": 1.5, "x": 2.0}],  # una tolta nella prova, una spostata
    }
    assert copia(analisi).paline == ((0.0, 0.0), (1.5, 2.0), (3.0, 3.0))  # quella nuova entra dove sta


def test_cambiare_un_numero_della_camera_e_rimetterlo_non_lascia_la_copia_scritta(finestra):
    scheda, analisi = finestra.scheda_dall_alto, finestra.analisi
    scheda.interruttore.farla.click()
    girata = copia(analisi).camera.girata_gradi
    _scrivi_numero(scheda.alta_camera, "1,5")
    assert copia(analisi).camera.alta_m == 1.5 and copia(analisi).camera.girata_gradi == girata
    _scrivi_numero(scheda.alta_camera, "1,2")
    assert not copia_scritta(analisi)


def test_un_numero_della_camera_riscritto_uguale_segue_annulla(finestra):
    scheda, analisi = finestra.scheda_dall_alto, finestra.analisi
    scheda.interruttore.farla.click()
    assert _attendi(lambda: not finestra._registrazione_in_attesa)
    _scrivi_numero(scheda.alta_camera, "1,5")
    assert _attendi(lambda: not finestra._registrazione_in_attesa)
    scheda.alta_camera.setFocus()
    scheda.alta_camera.selectAll()
    QTest.keyClicks(scheda.alta_camera, "1" + scheda.alta_camera.locale().decimalPoint() + "5")  # senza Invio
    finestra.azione_annulla.trigger()
    assert copia(analisi).camera.alta_m == pytest.approx(1.2) and scheda.alta_camera.value() == pytest.approx(
        1.2
    )


def test_la_scena_da_fare_non_porta_l_allineamento_ne_un_profilo_che_non_si_e_scelto(corsa_ripresa):
    analisi = corsa_ripresa
    analisi.imposta_ripresa("allineata_su", "linea di partenza")
    da_fare = copia(analisi)
    scrivi_copia(analisi, replace(da_fare, camera=replace(da_fare.camera, x_m=4.0, ottica=None)))
    camera = scena_da_fare(analisi, "Da fare", "id4", "2026-12-02T10:00:00").camere[0]
    assert "allineata_su" not in camera.ripresa and camera.profilo is None


def test_con_la_linea_fuori_dal_centimetro_le_cose_non_spostate_non_scivolano(corsa_ripresa):
    from tva_app.oggetti import metti
    from tva_core import LINEA

    analisi = corsa_ripresa
    analisi.imposta_tipo_analisi("blocchi")
    x, y = analisi.calibrazione(Piano.MOTO).in_pixel([(1.0037, 0.0)])[0]
    metti(analisi, LINEA, float(x), float(y))  # lo zero della pianta non sta sul centimetro
    da_fare = copia(analisi)
    scrivi_copia(analisi, replace(da_fare, camera=replace(da_fare.camera, alta_m=1.5)))
    scena = scena_da_fare(analisi, "Da fare", "id5", "2026-12-02T10:00:00")
    xs = sorted({round(r.reale[0], 3) for r in scena.camere[0].piani[Piano.MOTO]})
    assert xs == [0.0, 1.5, 3.0]  # le paline non spostate restano dov'erano, al millimetro
    scrivi_copia(analisi, replace(copia(analisi), camera=replace(copia(analisi).camera, alta_m=1.2)))
    assert not copia_scritta(analisi)  # rimessa com'era: la copia non resta scritta


def test_un_nome_appena_lasciato_vale_anche_se_subito_dopo_si_cambia_modo(finestra):
    scheda, analisi = finestra.scheda_dall_alto, finestra.analisi
    scrivi_segni(analisi, [Segno("cono", 2.0, 0.0, "zero")])
    scheda.aggiorna(analisi)
    scheda._scegli_la_chiave("contrassegno 0")
    scheda.nome_segno.setFocus()
    scheda.nome_segno.selectAll()
    QTest.keyClicks(scheda.nome_segno, "nastro")
    scheda.interruttore.farla.setFocus()  # il campo è lasciato: la riga si scriverebbe dopo un giro
    scheda.interruttore.farla.click()  # ma il modo cambia prima
    assert [s.nome for s in pianta(analisi).cose if s.tipo == "contrassegno"] == ["nastro"]
