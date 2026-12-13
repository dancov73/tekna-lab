"""Prepara la ripresa: una scena da fare preparata senza video, la finestra che la prepara e la scena da fare
che si completa con i clic della prima prova. Ottiche, scene e corsa inventate; nessun dato vero."""

import os
import time
from dataclasses import replace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from tva_app.finestra import Finestra
from tva_app.libreria import DALLA_LIBRERIA
from tva_app.oggetti import SCENA
from tva_app.prepara import (
    FinestraPrepara,
    Palina,
    _leggi_altezze,
    pianta_della_preparazione,
    preparazione_dalla_scena,
    preparazione_vuota,
    scena_dalla_preparazione,
)
from tva_core import Piano, Provenienza, Valore
from tva_core.calibrazione import ProfiloOttico
from tva_core.come_farla import Ottica
from tva_core.pianta import Pista, Segno
from tva_io.scene import elenca_la_libreria, leggi_dalla_libreria, salva_in_libreria

PROFILO = ProfiloOttico(
    1450.0,
    1450.0,
    960.0,
    540.0,
    (0.0,) * 5,
    Valore(0.3, Provenienza.MISURATO_AUTOMATICO),
    1920,
    1080,
    "finto",
)
OTTICA = Ottica.dal_profilo(PROFILO, 1920, "Telefono di prova", "abc1")


def _preparata() -> object:
    vuota = preparazione_vuota("blocchi", OTTICA)
    return replace(
        vuota,
        camera=replace(vuota.camera, x_m=3.5, z_m=7.0, alta_m=1.15),
        paline=(Palina(0.0, (0.0, 1.0, 2.0)), Palina(4.0, (0.0, 1.0, 2.0))),
        segni=(Segno("cono", 2.0, 0.61, "linea"),),
    )


def test_la_pista_vuota_ha_la_camera_appena_fuori_dalla_pista_e_niente_da_calibrare():
    vuota = preparazione_vuota("blocchi", OTTICA)
    assert vuota.camera.x_m == 5.0 and vuota.camera.z_m == pytest.approx(6.5) and vuota.paline == ()
    fatta = pianta_della_preparazione(vuota)
    assert fatta.origine == "dalla linea di partenza" and [c.tipo for c in fatta.cose] == ["linea"]
    assert any("servono almeno 2 paline" in a for a in fatta.avvisi)
    assert fatta.camera.visto is not None  # con l'ottica del telefono il cono c'è
    senza = pianta_della_preparazione(preparazione_vuota("blocchi"))
    assert senza.camera.visto is None and any("senza un'ottica" in a for a in senza.avvisi)


def test_le_altezze_si_scrivono_con_il_punto_e_virgola():
    assert _leggi_altezze("0; 1; 2") == (0.0, 1.0, 2.0)
    assert _leggi_altezze("1,5 m; 0;0") == (0.0, 1.5)
    assert _leggi_altezze("") == ()
    assert _leggi_altezze("uno") is None and _leggi_altezze("-1") is None


def test_la_scena_da_fare_ha_le_paline_come_riferimenti_in_metri_e_nessun_clic():
    scena = scena_dalla_preparazione(_preparata(), "Partenza 10 m", "p1", "2026-12-02T10:00:00")
    assert scena.da_fare and not scena.con_i_clic and scena.tipo == "blocchi"
    (camera,) = scena.camere
    riferimenti = camera.piani[Piano.MOTO]
    assert [r.nome for r in riferimenti] == ["R1", "R2", "R3", "R4", "R5", "R6"]
    assert [r.reale for r in riferimenti][:3] == [(0.0, 0.0), (0.0, 1.0), (0.0, 2.0)]
    assert (
        camera.verso == "destra"
        and camera.profilo == PROFILO
        and (camera.larghezza, camera.altezza)
        == (
            1920,
            1080,
        )
    )
    assert camera.ripresa == {"distanza_m": 7.0, "altezza_m": 1.15}
    assert camera.piazzata == {
        "avanti_m": 3.5,
        "girata_gradi": 0.0,
        "da": "linea",
        "preparata": "senza video",
    }
    assert scena.segni == ({"nome": "cono", "x_m": 2.0, "z_m": 0.61, "da": "linea"},)
    assert scena.anteprima["camera_prima"] is None and scena.anteprima["origine"] == "dalla linea di partenza"


def test_una_scena_da_fare_si_riapre_com_era():
    p = _preparata()
    scena = scena_dalla_preparazione(p, "Partenza 10 m", "p1", "2026-12-02T10:00:00")
    riaperta = preparazione_dalla_scena(scena)
    assert riaperta.paline == p.paline and riaperta.segni == p.segni and riaperta.pista == p.pista
    camera = riaperta.camera
    assert (camera.x_m, camera.z_m, camera.alta_m, camera.girata_gradi) == (3.5, 7.0, 1.15, 0.0)
    assert camera.ottica.profilo == PROFILO and camera.tratto() == pytest.approx(p.camera.tratto())
    rifatta = scena_dalla_preparazione(riaperta, "Partenza 10 m", "p1", "2026-12-02T11:00:00", base=scena)
    assert rifatta.camere[0].piani == scena.camere[0].piani


# --------------------------------------------------------------------------- la finestra


@pytest.fixture(scope="module")
def applicazione(tmp_path_factory):
    applicazione = QApplication.instance() or QApplication([])
    QApplication.setOrganizationName("tva-test")
    QSettings.setPath(
        QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path_factory.mktemp("qt"))
    )
    QSettings().clear()
    return applicazione


def _scrivi_numero(campo, numero: str) -> None:
    campo.setFocus()
    campo.selectAll()
    QTest.keyClicks(campo, numero.replace(",", campo.locale().decimalPoint()))
    QTest.keyClick(campo, Qt.Key.Key_Return)


def _scrivi_testo(campo, testo: str) -> None:
    campo.setFocus()
    campo.selectAll()
    QTest.keyClicks(campo, testo)
    QTest.keyClick(campo, Qt.Key.Key_Return)


def _pixel_di(disegno):
    disegno.grab()
    sinistra, da, scala, z_0, z_min = disegno._misure
    return lambda x, z: QPoint(round(sinistra + (x - da) * scala), round(z_0 + (z - z_min) * scala))


def test_nella_finestra_si_prepara_e_si_salva_una_scena_da_fare(applicazione, tmp_path):
    finestra = FinestraPrepara("blocchi", tmp_path / "libreria", [OTTICA])
    finestra.resize(1500, 900)
    finestra.show()
    assert finestra.ottica.currentText() == "Telefono di prova"
    finestra.aggiungi_palina.click()
    _scrivi_testo(finestra.altezze, "0; 1; 2")
    finestra.aggiungi_palina.click()  # la seconda propone i segni della prima, due metri più avanti
    assert finestra.prep.paline == (Palina(0.0, (0.0, 1.0, 2.0)), Palina(2.0, (0.0, 1.0, 2.0)))
    _scrivi_numero(finestra.x_palina, "4")
    _scrivi_numero(finestra.z_camera, "7")
    assert finestra.prep.paline[1].x == 4.0 and finestra.prep.camera.z_m == 7.0
    assert "la palina a 0,0 m resta fuori" in finestra.vedrai.text()  # da 5 m avanti la camera vede da 0,4

    disegno = finestra.disegno
    pixel = _pixel_di(disegno)
    presa = pixel(finestra.prep.camera.x_m, 7.0)
    metro = round(disegno._misure[2])
    QTest.mousePress(disegno, Qt.MouseButton.LeftButton, pos=presa)
    QTest.mouseMove(disegno, presa - QPoint(metro, 0))
    QTest.mouseRelease(disegno, Qt.MouseButton.LeftButton, pos=presa - QPoint(metro, 0))
    assert finestra.prep.camera.x_m == pytest.approx(4.0, abs=0.05)
    assert "le paline a 0,0 e 4,0 m" in finestra.vedrai.text()  # un metro indietro: entra anche lei

    _scrivi_testo(finestra.nome, "Partenza 10 m · pista di casa")
    finestra.salva.click()
    (scena,) = elenca_la_libreria(tmp_path / "libreria")
    assert scena.nome == "Partenza 10 m · pista di casa" and scena.da_fare and finestra.salvata.id == scena.id
    assert len(scena.camere[0].piani[Piano.MOTO]) == 6


def test_si_parte_da_una_scena_e_una_scena_da_fare_si_risalva_al_suo_posto(
    applicazione, tmp_path, monkeypatch
):
    cartella = tmp_path / "libreria"
    vecchia = scena_dalla_preparazione(_preparata(), "Lanciati", "v1", "2026-12-01T10:00:00")
    salva_in_libreria(replace(vecchia, usata=3), cartella)
    vecchia = leggi_dalla_libreria("v1", cartella)

    nuova = FinestraPrepara("blocchi", cartella, [OTTICA], scene=[vecchia])
    nuova.parti_da.setCurrentIndex(1)
    nuova.parti_da.activated.emit(1)
    assert nuova.prep.paline == _preparata().paline and nuova.prep.camera.z_m == 7.0
    assert "niente" in nuova.cambia.text() and nuova.cambia.isVisibleTo(nuova)

    modifica = FinestraPrepara("blocchi", cartella, [OTTICA], modifica=vecchia)
    assert not modifica.riga_parti_da.isVisibleTo(modifica) and modifica.nome.text() == "Lanciati"
    _scrivi_numero(modifica.alta_camera, "1,3")
    assert "alta 1,15 → 1,30 m" in modifica.cambia.text()
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.No)
    modifica.reject()  # chiudere senza salvare si chiede: «No» la lascia aperta
    assert modifica.result() == 0 and modifica.salvata is None
    modifica.salva.click()
    (risalvata,) = elenca_la_libreria(cartella)
    assert risalvata.id == "v1" and risalvata.usata == 3 and risalvata.camere[0].ripresa["altezza_m"] == 1.3


# --------------------------------------------------------------------------- la scena da fare diventa vera


def _attendi(condizione, secondi=10.0):
    fine = time.monotonic() + secondi
    while time.monotonic() < fine:
        QApplication.processEvents()
        if condizione():
            return True
        time.sleep(0.01)
    return False


def test_calibrata_la_prima_prova_la_scena_da_fare_si_completa_con_i_suoi_clic(applicazione, tmp_path, corsa):
    cartella = tmp_path / "libreria"
    da_fare = scena_dalla_preparazione(_preparata(), "Partenza 10 m", "f1", "2026-12-01T10:00:00")
    salva_in_libreria(replace(da_fare, usata=1), cartella)
    analisi = corsa.analisi  # calibrata, come dopo aver messo i riferimenti della scena sul video
    analisi.sessione.impostazioni.setdefault(SCENA, {})[DALLA_LIBRERIA] = {
        "id": "f1", "nome": "Partenza 10 m", "da_fare": True
    }  # fmt: skip
    QSettings().clear()
    finestra = Finestra(analisi, cartella_proxy=tmp_path / "proxy", cartella_libreria=cartella)
    finestra.resize(1400, 900)
    finestra.show()
    assert _attendi(lambda: finestra.barra_da_completare.isVisible())
    assert "era da fare" in finestra.barra_da_completare.testo.text()
    finestra.barra_da_completare.aggiorna.click()
    completata = leggi_dalla_libreria("f1", cartella)
    assert completata.con_i_clic and not completata.da_fare and completata.usata == 1
    assert completata.camere[0].piazzata == da_fare.camere[0].piazzata and completata.nome == "Partenza 10 m"
    finestra._aggiorna()
    assert not finestra.barra_da_completare.isVisible()  # una volta sola
    finestra.analisi.modificata = False
    finestra.close()


def test_la_pagina_iniziale_ha_prepara_la_ripresa(applicazione, tmp_path):
    QSettings().clear()
    finestra = Finestra(None, cartella_proxy=tmp_path / "proxy", cartella_libreria=tmp_path / "libreria")
    pagina = finestra.centralWidget()
    assert any("Prepara la ripresa" in p.text() for p in pagina.pulsanti_apri)
    finestra.close()


# --------------------------------------------------------------------------- i casi della revisione


def test_riaperta_ogni_palina_tiene_le_sue_altezze_anche_senza_segni_e_fuori_ordine():
    p = replace(_preparata(), paline=(Palina(6.0, (0.0, 1.0, 2.0)), Palina(2.0, ()), Palina(4.0, (0.0, 0.5))))
    riaperta = preparazione_dalla_scena(
        scena_dalla_preparazione(p, "Fuori ordine", "o1", "2026-12-02T10:00:00")
    )
    assert riaperta.paline == p.paline
    assert any("la palina a 2,0 m non ha segni" in a for a in pianta_della_preparazione(p).avvisi)


def test_per_calibrare_servono_due_paline_con_due_segni_ad_altezze_diverse():
    def avvisa(*paline):
        p = replace(_preparata(), paline=paline)
        return any("servono almeno 2 paline" in a for a in pianta_della_preparazione(p).avvisi)

    assert avvisa(Palina(0.0, (0.0, 0.5, 1.0, 2.0)))  # quattro segni su una palina sola
    assert avvisa(Palina(0.0, (0.0, 1.0, 2.0)), Palina(4.0, (1.0,)))  # tre e uno
    assert avvisa(
        Palina(0.0, (0.0,)), Palina(2.0, (0.0,)), Palina(4.0, (0.0,)), Palina(6.0, (0.0,))
    )  # a terra
    assert not avvisa(Palina(0.0, (0.0, 1.0)), Palina(4.0, (0.0, 2.0)))


def test_la_girata_si_ritrova_anche_da_una_scena_con_il_profilo_ottico():
    from tva_app.pianta import CameraNellaPianta, Pianta, pianta_in_dict
    from tva_core.come_farla import CameraDaFare
    from tva_core.libreria_scene import CameraDellaScena, ScenaDellaLibreria

    girata = CameraDaFare(3.0, 7.0, 1.2, 20.0, OTTICA)
    vista = CameraNellaPianta(3.0, 7.0, 1.2, "dai due piani", "", girata.tratto(), girata.mm_per_pixel())
    anteprima = pianta_in_dict(Pianta(Pista(), True, "dalla linea di partenza", -2.0, 12.0, (), vista))
    camera = CameraDellaScena(1920, 1080, 0, PROFILO, "destra", 0.0, {"distanza_m": 7.0, "altezza_m": 1.2})
    scena = ScenaDellaLibreria("g1", "Girata", "corsa", "2026-12-02T10:00:00", (camera,), anteprima=anteprima)
    riaperta = preparazione_dalla_scena(scena)
    assert riaperta.camera.girata_gradi == pytest.approx(20.0, abs=0.1)
    assert riaperta.camera.tratto() == pytest.approx(girata.tratto(), abs=0.01)


def test_da_una_scena_di_una_prova_lo_zero_dalla_partenza_non_passa_e_non_si_modifica(corsa):
    from tva_app.come_farla import copia, scrivi_copia
    from tva_app.libreria import scena_da_fare

    analisi = corsa.analisi
    analisi.imposta_ripresa("distanza_m", 6.0)
    analisi.imposta_ripresa("altezza_m", 1.2)
    scrivi_copia(analisi, replace(copia(analisi), camera=replace(copia(analisi).camera, alta_m=1.5)))
    dalla_prova = replace(
        scena_da_fare(analisi, "Da una prova", "q1", "2026-12-02T10:00:00"), zero_dalla_partenza_m=13.0
    )
    assert dalla_prova.da_fare and not dalla_prova.preparata_senza_video  # «Modifica…» non vale per lei
    assert dalla_prova.camere[0].paline_da_fare  # le paline pianificate, con i loro segni
    partenza = preparazione_dalla_scena(dalla_prova)
    nuova = scena_dalla_preparazione(partenza, "Nuova", "n1", "2026-12-02T11:00:00", base=dalla_prova)
    assert nuova.zero_dalla_partenza_m is None and nuova.preparata_senza_video


def _attendi_che(condizione, secondi=10.0):
    return _attendi(condizione, secondi)


def test_la_striscia_si_toglie_se_la_calibrazione_non_c_e_piu_e_un_errore_si_puo_riprovare(
    applicazione, tmp_path, corsa, monkeypatch
):
    cartella = tmp_path / "libreria"
    salva_in_libreria(
        scena_dalla_preparazione(_preparata(), "Da fare", "f2", "2026-12-01T10:00:00"), cartella
    )
    analisi = corsa.analisi
    analisi.sessione.impostazioni.setdefault(SCENA, {})[DALLA_LIBRERIA] = {
        "id": "f2", "nome": "Da fare", "da_fare": True
    }  # fmt: skip
    QSettings().clear()
    finestra = Finestra(analisi, cartella_proxy=tmp_path / "proxy", cartella_libreria=cartella)
    finestra.resize(1400, 900)
    finestra.show()
    barra = finestra.barra_da_completare
    assert _attendi(lambda: barra.isVisible())
    (cartella / "f2.json").unlink()  # la scena se ne va dalla libreria intanto
    avvisi = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: avvisi.append(a[2]))
    barra.aggiorna.click()
    assert avvisi and "f2" not in finestra._da_completare_chieste  # niente è stato fatto: si può riprovare
    finestra._aggiorna()
    assert barra.isHidden()  # non c'è più da completare
    finestra.analisi.modificata = False
    finestra.close()


def test_una_scena_da_fare_toglie_la_striscia_della_scena_di_prima(applicazione, tmp_path, corsa):
    QSettings().clear()
    finestra = Finestra(corsa.analisi, cartella_proxy=tmp_path / "proxy", cartella_libreria=tmp_path / "lib")
    finestra.show()
    corsa.analisi.sessione.impostazioni.setdefault(SCENA, {})[DALLA_LIBRERIA] = {
        "id": "x",
        "nome": "Di prima",
    }
    finestra._dopo_la_scena(("Scena di prima", []))
    assert finestra.barra_scena.isVisible() and finestra._scena_da_verificare == "Scena di prima"
    corsa.analisi.sessione.impostazioni.setdefault(SCENA, {})[DALLA_LIBRERIA] = {
        "id": "z", "nome": "Da fare", "da_fare": True
    }  # fmt: skip
    finestra._dopo_la_scena(("Da fare", []))
    assert finestra._scena_da_verificare is None and finestra.barra_scena.isHidden()
    finestra.analisi.modificata = False
    finestra.close()


def test_una_scena_completata_non_si_modifica_e_una_vecchia_di_come_farla_tiene_le_paline_nella_pianta(corsa):
    from tva_app.come_farla import copia, scrivi_copia
    from tva_app.libreria import scena_completata, scena_da_fare
    from tva_app.oggetti import scrivi_zero

    analisi = corsa.analisi
    analisi.imposta_ripresa("distanza_m", 6.0)
    analisi.imposta_ripresa("altezza_m", 1.2)
    da_fare = scena_dalla_preparazione(_preparata(), "Da fare", "c1", "2026-12-01T10:00:00")
    completata = scena_completata(analisi, da_fare, "2026-12-02T10:00:00")
    assert completata.preparata_senza_video and not completata.da_fare  # «Modifica…» vale solo da fare

    scrivi_zero(analisi, 10.0)  # la pianta della prova conta dalla partenza: le paline a 10, 11,5 e 13 m
    scrivi_copia(analisi, replace(copia(analisi), camera=replace(copia(analisi).camera, alta_m=1.5)))
    vecchia = scena_da_fare(analisi, "Vecchia", "c2", "2026-12-02T10:00:00")
    vecchia = replace(vecchia, camere=(replace(vecchia.camere[0], paline_da_fare=()),))  # come prima di oggi
    xs = [p.x for p in preparazione_dalla_scena(vecchia).paline]
    assert xs == pytest.approx([10.0, 11.5, 13.0])
