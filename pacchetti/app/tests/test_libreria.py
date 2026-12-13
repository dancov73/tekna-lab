"""La libreria delle scene nel programma: la scena di una prova calibrata si salva, e un'altra prova (un altro
atleta, la stessa camera) la riceve con i clic della calibrazione. Scene e video inventati."""

import os
import time

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from tva_app.benvenuto import Benvenuto
from tva_app.controllo import SCENA, Analisi
from tva_app.finestra import Finestra
from tva_app.libreria import (
    DALLA_LIBRERIA,
    DialogoLibreriaScene,
    scena_della_prova,
    scena_usata,
    usa_la_scena,
)
from tva_app.oggetti import messi, metti, scrivi_distanza
from tva_app.piani import aggiungi_riferimento, metti_riferimento
from tva_app.pianta import pianta_da_dict, pista, scrivi_pista, scrivi_segni, segni
from tva_core import LINEA, Piano
from tva_core.pianta import FormaPista, Pista, Segno
from tva_io.scene import elenca_la_libreria, salva_in_libreria
from tva_io.sintetici import genera_video


def _px(analisi, x_m, y_m=0.0):
    x, y = analisi.calibrazione(Piano.MOTO).in_pixel([(x_m, y_m)])[0]
    return float(x), float(y)


@pytest.fixture
def prova_fatta(corsa):
    """Il primo ragazzo: la partenza calibrata, la linea, i blocchi, la pista e la ripresa."""
    analisi = corsa.analisi
    analisi.imposta_tipo_analisi("blocchi")
    metti(analisi, LINEA, *_px(analisi, 1.0))
    scrivi_distanza(analisi, "blocco_davanti", 0.55)
    scrivi_pista(analisi, Pista(FormaPista.INDOOR_RETTILINEO, corsia_atleta=3))
    analisi.imposta_ripresa("distanza_m", 6.0)
    analisi.imposta_ripresa("altezza_m", 1.15)
    analisi.imposta_ripresa("nota", "una nota con un nome dentro")
    return analisi


def _altra_prova(tmp_path, larghezza=320, altezza=180, nome="altro.mov"):
    video = genera_video(tmp_path / nome, [i * 3000 for i in range(30)], larghezza=larghezza, altezza=altezza)
    analisi = Analisi.da_video(video, cartella_cache=tmp_path / "cache-altro")
    analisi.sessione.tipo_analisi = "blocchi"
    return analisi


def test_la_scena_tiene_quello_che_resta_e_lascia_quello_dell_atleta(prova_fatta):
    scena = scena_della_prova(prova_fatta, "  Test 30 m · corsia 3  ", "a1b2c3", "2026-12-01T10:00:00")
    assert scena.nome == "Test 30 m · corsia 3" and scena.tipo == "blocchi" and len(scena.camere) == 1
    camera = scena.camere[0]
    assert (camera.larghezza, camera.altezza) == (320, 180) and camera.con_i_clic and scena.con_i_clic
    assert dict(camera.ripresa) == {"distanza_m": 6.0, "altezza_m": 1.15}  # la nota no
    nomi = [r.nome for r in camera.piani[Piano.MOTO]]
    assert nomi == ["A0", "A1", "A2", "B0", "B1", "B2", "C"]
    assert set(scena.oggetti) == {LINEA} and "0" in scena.oggetti[LINEA].posti  # i blocchi no
    assert scena.pista == {"forma": "indoor_rettilineo", "corsia_atleta": 3}
    anteprima = pianta_da_dict(scena.anteprima)
    assert anteprima is not None and anteprima.origine == "dalla linea di partenza"
    assert not any(c.chiave.startswith("blocco") for c in anteprima.cose)


def test_un_altra_prova_riceve_la_scena_con_i_clic(prova_fatta, tmp_path):
    scena = scena_della_prova(prova_fatta, "Test 30 m", "a1b2c3", "2026-12-01T10:00:00")
    salva_in_libreria(scena)  # e si rilegge dal disco, come succederà davvero
    (dal_disco,) = elenca_la_libreria()
    altra = _altra_prova(tmp_path)
    altra.imposta_ripresa("nota", "la nota di questa prova")
    scrivi_distanza(altra, "blocco_davanti", 0.60)  # i blocchi di questo atleta
    assert usa_la_scena(altra, dal_disco) == []

    prima, dopo = prova_fatta.calibrazione(Piano.MOTO), altra.calibrazione(Piano.MOTO)
    assert dopo is not None and np.allclose(dopo.omografia, prima.omografia, atol=1e-9)
    assert altra.ripresa() == {"distanza_m": 6.0, "altezza_m": 1.15, "nota": "la nota di questa prova"}
    assert pista(altra) == Pista(FormaPista.INDOOR_RETTILINEO, corsia_atleta=3)
    oggetti, clic_di_prima = messi(altra), messi(prova_fatta)[LINEA].posti[prova_fatta.id_video]
    assert oggetti[LINEA].posti == {altra.id_video: clic_di_prima}  # sul video del nuovo atleta
    assert oggetti["blocco_davanti"].x_m == pytest.approx(-0.60)  # restano quelli dell'atleta
    assert scena_usata(altra) == ("a1b2c3", "Test 30 m")
    assert altra.sessione.impostazioni[SCENA][DALLA_LIBRERIA] == {"id": "a1b2c3", "nome": "Test 30 m"}


def test_con_un_video_di_un_altra_grandezza_restano_i_metri_e_i_clic_si_rifanno(prova_fatta, tmp_path):
    scena = scena_della_prova(prova_fatta, "Test 30 m", "a1b2c3", "2026-12-01T10:00:00")
    altra = _altra_prova(tmp_path, 64, 48, "piccolo.mov")
    avvisi = usa_la_scena(altra, scena)
    assert len(avvisi) == 1 and "un'altra grandezza (64×48, la scena 320×180)" in avvisi[0]
    assert altra.calibrazione(Piano.MOTO) is None  # i riferimenti ci sono, in metri: da mettere sul video
    assert [r[0] for r in altra.righe_calibrazione(Piano.MOTO)] == ["A0", "A1", "A2", "B0", "B1", "B2", "C"]
    assert LINEA not in messi(altra)  # il clic della linea era su un video di un'altra grandezza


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
def benvenuto(applicazione, tmp_path):
    """La finestra senza prova, sulla pagina iniziale, con il tipo «Partenza dai blocchi»."""
    QSettings().clear()
    QSettings().setValue("tipo/ultimo", "blocchi")
    finestra = Finestra(cartella_proxy=tmp_path / "proxy")
    finestra.resize(1400, 850)
    finestra.show()
    yield finestra
    if finestra.analisi is not None:
        finestra.analisi.modificata = False
    finestra.close()


def test_la_libreria_si_gestisce_nella_sua_finestra(applicazione, prova_fatta, monkeypatch):
    nomi = iter(["Test 30 m · corsia 3", "Test 30 m · pista di casa"])
    monkeypatch.setattr(QInputDialog, "getText", lambda *_a, **_k: (next(nomi), True))
    dialogo = DialogoLibreriaScene(None, prova_fatta)
    assert dialogo.elenco.count() == 0 and not dialogo.usa.isEnabled() and dialogo.salva.isEnabled()
    dialogo.salva.click()
    assert dialogo.elenco.count() == 1 and dialogo.titolo.text() == "Test 30 m · corsia 3"
    assert dialogo.disegno.pianta is not None and "calibrazione con i clic" in dialogo.dettagli.text()
    assert dialogo.usa.isEnabled()  # la prova aperta è dello stesso tipo
    dialogo.rinomina.click()
    assert [s.nome for s in elenca_la_libreria()] == ["Test 30 m · pista di casa"]
    dialogo.duplica.click()
    assert dialogo.elenco.count() == 2 and dialogo.scena_scelta().nome.endswith("(copia)")
    monkeypatch.setattr(QMessageBox, "question", lambda *_a, **_k: QMessageBox.StandardButton.No)
    dialogo.elimina.click()
    assert dialogo.elenco.count() == 2  # senza conferma non si elimina niente
    monkeypatch.setattr(QMessageBox, "question", lambda *_a, **_k: QMessageBox.StandardButton.Yes)
    dialogo.elimina.click()
    assert [s.nome for s in elenca_la_libreria()] == ["Test 30 m · pista di casa"]


def test_all_apertura_la_scena_scelta_entra_nella_prova_e_si_controlla_con_la_griglia(
    benvenuto, prova_fatta, tmp_path
):
    salva_in_libreria(scena_della_prova(prova_fatta, "Test 30 m", "a1b2c3", "2026-12-01T10:00:00"))
    pagina = benvenuto.centralWidget()
    pagina.scegli("blocchi")
    assert pagina.riquadro_scena.isVisible() and pagina.scena() is None  # mai usata: nessuna già scelta
    pagina.scelte_scena["a1b2c3"].setChecked(True)
    video = genera_video(tmp_path / "ragazzo2.mov", [i * 3000 for i in range(30)], larghezza=320, altezza=180)
    benvenuto.apri_video(video, chiedi=False)
    assert _attendi(lambda: benvenuto.vista.tap_possibile)
    analisi = benvenuto.analisi
    assert analisi.calibrazione(Piano.MOTO) is not None and scena_usata(analisi) == ("a1b2c3", "Test 30 m")
    assert benvenuto.barra_scena.isVisible() and "Test 30 m" in benvenuto.barra_scena.testo.text()
    assert benvenuto.vista.mostra_griglia  # la griglia di verifica, accesa
    (usata,) = elenca_la_libreria()
    assert usata.usata == 1 and usata.usata_il is not None

    benvenuto.barra_scena.va_bene.click()
    assert not benvenuto.barra_scena.isVisible() and not benvenuto.vista.mostra_griglia

    pagina_nuova = Benvenuto(
        apri=(), riprendi=("", "", lambda: None), scene=lambda t: elenca_la_libreria(tipo=t)
    )
    pagina_nuova.scegli("blocchi", ricorda=False)
    assert pagina_nuova.scena() == "a1b2c3"  # la volta dopo è già scelta: è l'ultima usata


def test_ricalibra_toglie_i_clic_e_porta_ai_riferimenti(benvenuto, prova_fatta, tmp_path):
    salva_in_libreria(scena_della_prova(prova_fatta, "Test 30 m", "a1b2c3", "2026-12-01T10:00:00"))
    pagina = benvenuto.centralWidget()
    pagina.scegli("blocchi")
    pagina.scelte_scena["a1b2c3"].setChecked(True)
    video = genera_video(tmp_path / "ragazzo3.mov", [i * 3000 for i in range(30)], larghezza=320, altezza=180)
    benvenuto.apri_video(video, chiedi=False)
    assert _attendi(lambda: benvenuto.vista.tap_possibile)
    benvenuto.barra_scena.ricalibra.click()
    analisi = benvenuto.analisi
    assert analisi.calibrazione(Piano.MOTO) is None  # i metri restano, i clic si rimettono
    assert len(analisi.righe_calibrazione(Piano.MOTO)) == 7
    assert benvenuto._passo_corrente() == "scena" and benvenuto.vista.riferimento_in_mano == "A0"
    assert not benvenuto.barra_scena.isVisible()


def _apri_con_la_scena(finestra, tmp_path, nome_video):
    pagina = finestra.centralWidget()
    pagina.scegli("blocchi")
    pagina.scelte_scena["a1b2c3"].setChecked(True)
    video = genera_video(tmp_path / nome_video, [i * 3000 for i in range(30)], larghezza=320, altezza=180)
    finestra.apri_video(video, chiedi=False)
    assert _attendi(lambda: finestra.vista.tap_possibile)


def test_la_striscia_e_della_prova_che_viene_dalla_scena(benvenuto, prova_fatta, tmp_path):
    salva_in_libreria(scena_della_prova(prova_fatta, "Test 30 m", "a1b2c3", "2026-12-01T10:00:00"))
    _apri_con_la_scena(benvenuto, tmp_path, "r4.mov")
    assert benvenuto.barra_scena.isVisible()
    benvenuto.carica(prova_fatta)  # un'altra prova, senza scena: la striscia non la segue
    assert not benvenuto.barra_scena.isVisible() and not benvenuto.vista.mostra_griglia


def test_dopo_ctrl_z_della_scena_la_striscia_se_ne_va(
    applicazione, prova_fatta, tmp_path, monkeypatch, video_di_prova, cache
):
    salva_in_libreria(scena_della_prova(prova_fatta, "Test 30 m", "a1b2c3", "2026-12-01T10:00:00"))
    QSettings().clear()
    analisi = Analisi.da_video(video_di_prova, **cache)
    analisi.sessione.tipo_analisi = "blocchi"
    finestra = Finestra(analisi, cartella_proxy=tmp_path / "proxy")
    finestra.show()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    monkeypatch.setattr(DialogoLibreriaScene, "exec", lambda dialogo: dialogo._usa())
    finestra._libreria_delle_scene()
    assert analisi.calibrazione(Piano.MOTO) is not None and finestra.barra_scena.isVisible()
    finestra._annulla()
    assert _attendi(lambda: not finestra.barra_scena.isVisible())
    assert scena_usata(finestra.analisi) is None
    finestra.analisi.modificata = False
    finestra.close()


def test_ricalibra_toglie_anche_i_clic_degli_oggetti_e_poi_passa_al_terreno(benvenuto, prova_fatta, tmp_path):
    aggiungi_riferimento(prova_fatta, Piano.TERRENO, "A0", 0.0, 0.0)  # un segno a terra in comune
    aggiungi_riferimento(prova_fatta, Piano.TERRENO, "G1", 3.0, 1.0)
    metti_riferimento(prova_fatta, "G1", 250.0, 160.0)
    salva_in_libreria(scena_della_prova(prova_fatta, "Test 30 m", "a1b2c3", "2026-12-01T10:00:00"))
    _apri_con_la_scena(benvenuto, tmp_path, "r5.mov")
    analisi = benvenuto.analisi
    assert analisi.id_video in messi(analisi)[LINEA].posti
    benvenuto.barra_scena.ricalibra.click()
    assert LINEA not in messi(analisi) or analisi.id_video not in messi(analisi)[LINEA].posti
    assert benvenuto.scheda_piani.piano is Piano.MOTO and benvenuto.vista.riferimento_in_mano == "A0"
    for nome, (x, y) in zip(["A0", "A1", "A2", "B0", "B1", "B2", "C"], [(30, 150)] * 7, strict=True):
        benvenuto._metti_riferimento(nome, x + 10 * len(nome), y)
    assert benvenuto.scheda_piani.piano is Piano.TERRENO and benvenuto.vista.riferimento_in_mano == "G1"
    benvenuto._metti_riferimento("G1", 250.0, 160.0)
    assert "rimetti sul video, nella scheda «Oggetti»: linea" in benvenuto.statusBar().currentMessage()


def test_usare_una_scena_di_una_camera_lascia_i_clic_della_seconda(prova_fatta, tmp_path):
    scena = scena_della_prova(prova_fatta, "Test 30 m", "a1b2c3", "2026-12-01T10:00:00")
    altra = _altra_prova(tmp_path)
    seconda = genera_video(
        tmp_path / "seconda.mov", [i * 3000 for i in range(31)], larghezza=320, altezza=180
    )
    id_seconda = altra.aggiungi_video(seconda)
    altra.scegli_video(id_seconda)
    metti(altra, LINEA, 120.0, 140.0)  # la linea cliccata sulla seconda camera
    altra.scegli_video(altra.video_della_sessione[0])
    assert usa_la_scena(altra, scena) == []
    posti = messi(altra)[LINEA].posti
    assert posti[id_seconda] == (120.0, 140.0) and altra.video_della_sessione[0] in posti


def test_i_segni_vanno_nella_scena_e_tornano(prova_fatta, tmp_path):
    scrivi_segni(prova_fatta, [Segno("cono", 5.0, 0.61, "linea")])
    scena = scena_della_prova(prova_fatta, "Test", "a1", "2026-12-01T10:00:00")
    assert scena.segni == ({"nome": "cono", "x_m": 5.0, "z_m": 0.61, "da": "linea"},)
    salva_in_libreria(scena)
    (dal_disco,) = elenca_la_libreria()
    altra = _altra_prova(tmp_path)
    usa_la_scena(altra, dal_disco)
    assert segni(altra) == [Segno("cono", 5.0, 0.61, "linea")]
