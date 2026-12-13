"""La scena vista dall'alto, nel passo Scena: la pista nella sessione, la pianta di com'è stata la ripresa
(paline, linea, blocchi, camera e quello che vede) e la scheda «Dall'alto». Scene inventate."""

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tva_app import oggetti
from tva_app.controllo import Analisi
from tva_app.dall_alto import DisegnoDellaPianta
from tva_app.finestra import Finestra
from tva_app.oggetti import SCENA, come_l_ultima_volta, metti, scrivi_distanza, scrivi_zero
from tva_app.pianta import (
    PISTA,
    pianta,
    pista,
    pista_detta,
    scrivi_pista,
    scrivi_segni,
    segni,
)
from tva_core import LINEA, Piano
from tva_core.pianta import FormaPista, Pista, Segno
from tva_core.ultima_scena import ScenaRicordata
from tva_io.sintetici import genera_fotocellule, genera_video

VISTO_DALLA_CORSA = (-2 / 3, 279 / 56.81)
"""Con l'omografia VERA della corsa di prova (`conftest.py`) la riga a terra y = 0 entra nell'immagine, larga
320 pixel, da u = 0 a x = −2/3 m e ne esce a u = 319 a x = 279 / 56,81 m."""


@pytest.fixture
def analisi(video_di_prova, cache):
    return Analisi.da_video(video_di_prova, **cache)


def _px(analisi, x_m: float, y_m: float = 0.0) -> tuple[float, float]:
    x, y = analisi.calibrazione(Piano.MOTO).in_pixel([(x_m, y_m)])[0]
    return float(x), float(y)


# --------------------------------------------------------------------------- nella sessione


def test_la_pista_sta_nella_scena_e_quella_di_partenza_non_lascia_niente(analisi):
    assert pista(analisi) == Pista() and not pista_detta(analisi)
    scrivi_pista(analisi, Pista(FormaPista.INDOOR_ANELLO, corsie=5, larghezza_m=1.0))
    detta = analisi.sessione.impostazioni[SCENA][PISTA]
    assert detta == {"forma": "indoor_anello", "corsie": 5, "larghezza_m": 1.0}
    assert pista_detta(analisi) and pista(analisi).larghezza_della_corsia_m == 1.0
    scrivi_pista(analisi, Pista())
    assert SCENA not in analisi.sessione.impostazioni


def test_come_l_ultima_volta_lascia_la_pista_e_i_segni_di_questa_prova(analisi, monkeypatch):
    analisi.imposta_tipo_analisi("blocchi")
    scrivi_pista(analisi, Pista(FormaPista.SU_MISURA, larghezza_m=1.25))
    scrivi_segni(analisi, [Segno("cono", 3.0)])
    numeri = {"oggetti": {"blocco_davanti": {"x_m": -0.5}}}
    ricordata = ScenaRicordata("blocchi", None, "2026-11-01T10:00:00", numeri)
    monkeypatch.setattr(oggetti, "ultima_volta", lambda _analisi: ricordata)
    assert come_l_ultima_volta(analisi) is ricordata
    scena = analisi.sessione.impostazioni[SCENA]
    assert scena[PISTA] == {"forma": "su_misura", "larghezza_m": 1.25}
    assert "blocco_davanti" in scena["oggetti"]
    assert segni(analisi) == [Segno("cono", 3.0)]


# --------------------------------------------------------------------------- la pianta


def test_senza_calibrazione_la_pianta_dice_che_cosa_manca(analisi):
    fatta = pianta(analisi)
    assert not fatta.calibrata and fatta.camera is None and fatta.cose == ()
    assert any("calibra il piano della corsa" in a for a in fatta.avvisi)
    assert (fatta.da_m, fatta.a_m) == (-2.0, 12.0)


def test_la_corsa_calibrata_ha_le_paline_e_la_camera_della_ripresa_con_quello_che_vede(corsa):
    analisi = corsa.analisi
    fatta = pianta(analisi)
    paline = [c for c in fatta.cose if c.tipo == "palina"]
    assert [c.x for c in paline] == pytest.approx([0.0, 1.5, 3.0]) and all(c.sul_video for c in paline)
    assert paline[0].misure == "x 0,00 m · segni a 0,0, 1,0, 2,0 m"
    assert fatta.camera is None and any("dove sta la camera" in a for a in fatta.avvisi)

    analisi.imposta_ripresa("distanza_m", 6.0)
    analisi.imposta_ripresa("altezza_m", 1.2)
    fatta = pianta(analisi)
    camera = fatta.camera
    assert camera is not None and camera.fonte == "dalla ripresa"
    assert abs(camera.z) == pytest.approx(6.0, abs=0.05) and camera.alta_m == pytest.approx(1.2)
    assert camera.visto == pytest.approx(VISTO_DALLA_CORSA, abs=0.02)
    assert camera.mm_per_pixel is not None and camera.mm_per_pixel > 0
    assert fatta.da_m <= camera.visto[0] and fatta.a_m >= camera.visto[1]
    assert fatta.origine == "dallo zero della calibrazione"


def test_la_linea_e_i_blocchi_stanno_dove_dicono_i_metri(corsa):
    analisi = corsa.analisi
    analisi.imposta_tipo_analisi("blocchi")
    metti(analisi, LINEA, *_px(analisi, 1.0))  # la linea a un metro dallo zero della calibrazione
    scrivi_distanza(analisi, "blocco_davanti", 0.55)
    scrivi_distanza(analisi, "blocco_dietro", 0.85)
    fatta = pianta(analisi)
    assert fatta.origine == "dalla linea di partenza"
    cose = {c.chiave: c for c in fatta.cose}
    assert cose[LINEA].x == pytest.approx(0.0, abs=0.01) and cose[LINEA].stato == "✓ sul video"
    assert cose["blocco_davanti"].x == pytest.approx(-0.55, abs=0.01)
    assert cose["blocco_dietro"].x == pytest.approx(-0.85, abs=0.01)
    assert cose["blocco_dietro"].stato == "solo in metri" and not cose["blocco_dietro"].sul_video
    paline = sorted(c.x for c in fatta.cose if c.tipo == "palina")
    assert paline == pytest.approx([-1.0, 0.5, 2.0], abs=0.01)  # i metri si contano dalla linea


def test_un_oggetto_di_cui_si_sa_solo_la_distanza_sta_sulla_pianta_solo_se_si_sa_da_dove(corsa):
    analisi = corsa.analisi
    analisi.imposta_tipo_analisi("blocchi")
    scrivi_distanza(analisi, "blocco_davanti", 0.55)  # la linea non è sul video: non si sa dove sta
    fatta = pianta(analisi)
    blocco = next(c for c in fatta.cose if c.chiave == "blocco_davanti")
    assert not blocco.sulla_pianta and blocco.misure == "0,55 m dalla linea"
    assert blocco.stato == "fuori pianta: la linea non è sul video"
    assert fatta.da_m > -2.0  # non allarga il campo

    analisi.imposta_tipo_analisi("ostacoli")
    scrivi_distanza(analisi, "ostacolo_1", 13.0)  # dalla partenza: sulla pianta se la partenza è detta
    assert not next(c for c in pianta(analisi).cose if c.chiave == "ostacolo_1").sulla_pianta
    scrivi_zero(analisi, 0.0)  # la calibrazione conta i metri dalla partenza
    ostacolo = next(c for c in pianta(analisi).cose if c.chiave == "ostacolo_1")
    assert ostacolo.sulla_pianta and ostacolo.x == pytest.approx(13.0) and ostacolo.stato == "solo in metri"


def test_le_porte_delle_fotocellule_importate_stanno_ai_loro_metri_dalla_partenza(tmp_path):
    video = genera_video(tmp_path / "v.mov", [i * 375 for i in range(200)], larghezza=64, altezza=48)
    analisi = Analisi.da_video(video, cartella_cache=tmp_path / "cache")
    file = genera_fotocellule(
        tmp_path / "prove.xlsx", [("2026-10-09 16:20", "Atleta Uno", [(1.37, 3), (0.37, 2), (0.74, 5)])]
    )
    analisi.aggiungi_fotocellule(file, 2)  # la prima prova del foglio, sotto l'intestazione
    porte = [c for c in pianta(analisi).cose if c.tipo == "fotocellula"]
    assert [c.nome for c in porte] == ["Fotocellula a 3 m", "Fotocellula a 5 m", "Fotocellula a 10 m"]
    assert not any(c.sulla_pianta for c in porte)  # i metri dalla partenza, e la partenza non è detta
    assert porte[0].stato == "fuori pianta: la partenza non è detta"
    scrivi_zero(analisi, 0.0)  # la calibrazione conta dalla partenza
    porte = [c for c in pianta(analisi).cose if c.tipo == "fotocellula"]
    assert all(c.sulla_pianta for c in porte) and [c.x for c in porte] == pytest.approx([3.0, 5.0, 10.0])
    assert porte[-1].misure == "10,00 m dalla partenza" and porte[-1].stato == "dalle fotocellule"


def test_il_campo_di_analisi_detto_vale_su_quello_che_c_e(corsa):
    scrivi_pista(corsa.analisi, Pista(campo_da_m=-5.0, campo_a_m=30.0))
    fatta = pianta(corsa.analisi)
    assert (fatta.da_m, fatta.a_m) == (-5.0, 30.0)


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
def finestra(applicazione, tmp_path, corsa):
    QSettings().clear()
    QSettings().setValue("vista/passo", "scena")
    finestra = Finestra(corsa.analisi, cartella_proxy=tmp_path / "proxy")
    finestra.resize(1400, 900)
    finestra.show()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def test_nel_passo_scena_la_terza_scheda_e_la_scena_vista_dall_alto(finestra):
    schede = finestra.pagine.currentWidget()
    assert [schede.tabText(i) for i in range(schede.count())] == ["Camera e piani", "Oggetti", "Dall'alto"]
    scheda = finestra.scheda_dall_alto
    assert not scheda.isVisible()
    schede.setCurrentIndex(2)
    assert _attendi(lambda: scheda.disegno.pianta is not None)
    assert scheda.elenco.topLevelItemCount() >= 4  # l'asse e le tre paline
    assert not scheda.larga.isEnabled()  # all'aperto la larghezza è quella della regola
    scheda.disegno.grab()  # si disegna senza errori

    scheda.forma.setCurrentIndex(scheda.forma.findData("indoor_anello"))
    analisi = finestra.analisi
    assert pista(analisi).forma is FormaPista.INDOOR_ANELLO
    assert scheda.larga.isEnabled() and "scrivi quanto sono larghe" in scheda.avvisi.text()
    scheda.larga.setValue(1.05)
    assert pista(analisi).larghezza_m == 1.05 and "scrivi quanto sono larghe" not in scheda.avvisi.text()
    assert scheda.disegno.pianta.pista.larghezza_della_corsia_m == 1.05

    scheda.senza.setChecked(True)
    assert pista(analisi).senza_corsie and not scheda.corsie.isEnabled()
    assert scheda.larghezza_campo.isEnabled()
    scheda.disegno.grab()

    _scrivi_numero(scheda.campo_da, "-4")
    assert pista(analisi).campo_da_m == -4.0 and scheda.disegno.pianta.da_m == -4.0

    voce = scheda.elenco.topLevelItem(1)
    scheda.elenco.setCurrentItem(voce)
    assert scheda.disegno.scelta == voce.data(0, 256)  # Qt.UserRole: la cosa scelta si accende nella pianta


def _scrivi_numero(campo, numero: str) -> None:
    """Come il coach: seleziona tutto, scrive il numero con la virgola del suo sistema e lascia il campo."""
    campo.setFocus()
    campo.selectAll()
    QTest.keyClicks(campo, numero.replace(",", campo.locale().decimalPoint()))
    QTest.keyClick(campo, Qt.Key.Key_Return)


def test_i_numeri_scritti_a_mano_valgono_interi_e_la_scheda_si_rilegge_quando_torna(finestra):
    schede = finestra.pagine.currentWidget()
    schede.setCurrentIndex(2)
    scheda, analisi = finestra.scheda_dall_alto, finestra.analisi
    assert _attendi(lambda: scheda.disegno.pianta is not None)
    scheda.forma.setCurrentIndex(scheda.forma.findData("su_misura"))
    _scrivi_numero(scheda.larga, "1,05")
    assert pista(analisi).larghezza_m == 1.05 and scheda.larga.value() == pytest.approx(1.05)
    scheda.senza.setChecked(True)
    _scrivi_numero(scheda.larghezza_campo, "2,5")
    assert pista(analisi).larghezza_campo_m == 2.5

    finestra._schermo_intero()  # il pannello sparisce: intanto la pista cambia (come con Ctrl+Z)
    scrivi_pista(analisi, Pista(corsia_atleta=6))
    finestra._schermo_intero()
    assert _attendi(lambda: scheda.corsia.value() == 6)
    assert scheda.forma.currentData() == "aperto" and not scheda.senza.isChecked()


def test_dall_alto_la_pianta_grande_prende_il_posto_del_video_solo_nel_passo_scena(finestra):
    assert finestra.interruttore_dall_alto.isVisible() and finestra.pulsante_video.isChecked()
    assert finestra.viste.indexOf(finestra.vista) >= 0 and finestra.vista.isVisible()

    finestra.pulsante_dall_alto.click()
    grande = finestra.pianta_grande
    assert finestra.dall_alto and grande is not None and finestra.viste.indexOf(grande) >= 0
    assert _attendi(lambda: grande.isVisible() and not finestra.vista.isVisible())
    schede, posto = finestra._posto_dall_alto
    assert schede.currentIndex() == posto  # nel pannello, la scheda con la pista e le misure
    assert grande.disegno.pianta is not None and "metri dallo zero della calibrazione" in grande.testo.text()
    grande.disegno.resize(1180, 700)
    grande.disegno.grab()

    scheda = finestra.scheda_dall_alto
    assert _attendi(lambda: scheda.elenco.topLevelItemCount() > 1)
    voce = scheda.elenco.topLevelItem(1)
    scheda.elenco.setCurrentItem(voce)
    assert grande.disegno.scelta == voce.data(0, 256)  # la riga scelta si accende anche nella pianta grande

    finestra._scegli_passo("sincronizza")  # fuori dalla Scena torna il video
    assert not finestra.dall_alto and finestra.vista.isVisible()
    assert not finestra.interruttore_dall_alto.isVisible()
    assert finestra.viste.indexOf(grande) < 0
    finestra._scegli_passo("scena")
    assert finestra.pulsante_video.isChecked() and finestra.vista.isVisible()


def test_i_segni_stanno_sulla_pianta_se_contano_da_dove_conta_lei(corsa):
    analisi = corsa.analisi
    scrivi_segni(analisi, [Segno("cono", 3.0, 0.61, "zero"), Segno("nastro", 5.0, 0.0, "linea")])
    cono, nastro = [c for c in pianta(analisi).cose if c.tipo == "contrassegno"]
    assert (
        cono.sulla_pianta and (cono.x, cono.z) == (3.0, 0.61) and cono.misure == "x 3,00 m · 0,61 m a destra"
    )
    assert not nastro.sulla_pianta and nastro.stato == "fuori pianta: contato dalla linea di partenza"
    assert nastro.misure == "x 5,00 m · sull'asse"
    scrivi_segni(analisi, [])
    assert "segni" not in analisi.sessione.impostazioni.get(SCENA, {})


def test_un_segno_si_aggiunge_si_corregge_si_trascina_e_si_toglie(finestra):
    schede = finestra.pagine.currentWidget()
    schede.setCurrentIndex(2)
    scheda, analisi = finestra.scheda_dall_alto, finestra.analisi
    assert _attendi(lambda: scheda.disegno.pianta is not None)
    scheda.aggiungi_segno.click()
    (segno,) = segni(analisi)
    assert segno.nome == "segno 1" and segno.da == "zero" and scheda.riga_segno.isVisible()
    _scrivi_numero(scheda.x_segno, "2,5")
    assert segni(analisi)[0].x_m == 2.5

    disegno = scheda.disegno
    pixel = _pixel_di(disegno)
    lasciato = pixel(3.52, 0.47)
    fuori_passo = disegno._in_metri(lasciato)
    assert any(abs(v / 0.05 - round(v / 0.05)) > 0.05 for v in fuori_passo)  # il pixel non cade sul passo
    _trascina(disegno, pixel(2.5, 0.0), lasciato)
    spostato = segni(analisi)[0]
    assert spostato.x_m == pytest.approx(3.5, abs=0.06) and spostato.z_m == pytest.approx(0.5, abs=0.06)
    for valore in (spostato.x_m, spostato.z_m):  # si ferma ogni 5 cm, avanti e di traverso
        assert valore == pytest.approx(round(valore / 0.05) * 0.05, abs=1e-9)

    scheda.togli_segno.click()
    assert segni(analisi) == [] and not scheda.riga_segno.isVisible()


def _pixel_di(disegno):
    """Da metri a pixel, come l'ultimo disegno (il disegno sa da dove a dove va)."""
    disegno.grab()
    sinistra, da, scala, z_0, z_min = disegno._misure
    return lambda x, z: QPoint(round(sinistra + (x - da) * scala), round(z_0 + (z - z_min) * scala))


def _trascina(disegno, da: QPoint, a: QPoint | None = None) -> None:
    QTest.mousePress(disegno, Qt.MouseButton.LeftButton, pos=da)
    if a is not None:
        QTest.mouseMove(disegno, a)
    QTest.mouseRelease(disegno, Qt.MouseButton.LeftButton, pos=a or da)


def _scheda_con_due_segni(finestra):
    schede = finestra.pagine.currentWidget()
    schede.setCurrentIndex(2)
    scheda, analisi = finestra.scheda_dall_alto, finestra.analisi
    scrivi_segni(analisi, [Segno("A", 1.0, 0.0, "zero"), Segno("B", 3.0, 0.0, "zero")])
    scheda.aggiorna(analisi)
    assert _attendi(lambda: scheda.disegno.pianta is not None)
    return scheda, analisi


def test_toccare_un_segno_lo_sceglie_senza_cambiare_la_sessione(finestra):
    scheda, analisi = _scheda_con_due_segni(finestra)
    analisi.modificata = False
    _trascina(scheda.disegno, _pixel_di(scheda.disegno)(3.0, 0.0))  # premuto e lasciato, fermo
    assert scheda.scelta() == "contrassegno 1" and scheda.nome_segno.text() == "B"
    assert not analisi.modificata
    scheda.nome_segno.setFocus()
    scheda.conferma()  # prima di salvare: nella riga non è cambiato niente
    assert not analisi.modificata


def test_togli_toglie_solo_il_segno_scelto_e_i_nomi_nuovi_non_si_ripetono(finestra):
    scheda, analisi = _scheda_con_due_segni(finestra)
    scheda._scegli_la_chiave("contrassegno 0")
    scheda.togli_segno.click()
    assert [s.nome for s in segni(analisi)] == ["B"]
    assert scheda.scelta() is None and not scheda.riga_segno.isVisible()  # un secondo clic non toglie B
    for _ in range(3):
        scheda.aggiungi_segno.click()
    scheda._scegli_la_chiave("contrassegno 1")
    scheda.togli_segno.click()  # via «segno 1»
    scheda.aggiungi_segno.click()
    nomi = [s.nome for s in segni(analisi)]
    assert len(nomi) == len(set(nomi)) == 4


def test_sulla_pianta_grande_il_segno_va_alla_prova_di_adesso_e_la_riga_segue(finestra):
    _scheda_con_due_segni(finestra)
    finestra.pulsante_dall_alto.click()
    finestra._ricarica()  # la finestra si rifà (rotazione, Ctrl+Z, un'altra camera): la pianta grande resta
    scheda = finestra.scheda_dall_alto
    assert _attendi(lambda: finestra.pianta_grande.disegno.pianta is not None)
    assert _attendi(lambda: scheda.elenco.topLevelItemCount() > 0)
    scheda._scegli_la_chiave("contrassegno 0")
    scheda.nome_segno.setFocus()
    scheda.nome_segno.selectAll()
    QTest.keyClicks(scheda.nome_segno, "nastro")  # scritto e non confermato
    grande = finestra.pianta_grande.disegno
    grande.resize(1180, 700)
    pixel = _pixel_di(grande)
    _trascina(grande, pixel(3.0, 0.0), pixel(5.0, 0.0))
    assert [(s.nome, s.x_m) for s in segni(finestra.analisi)] == [("nastro", 1.0), ("B", 5.0)]
    assert scheda.scelta() == "contrassegno 1" and scheda.nome_segno.text() == "B"
    assert scheda.x_segno.value() == pytest.approx(5.0)
    scheda.conferma()
    assert [s.nome for s in segni(finestra.analisi)] == ["nastro", "B"]


def test_un_segno_di_fianco_alla_pista_si_vede_e_trascinato_resta_nel_disegno(applicazione, corsa):
    analisi = corsa.analisi
    scrivi_pista(analisi, Pista(senza_corsie=True))
    scrivi_segni(analisi, [Segno("cono", 2.0, 2.5, "zero")])
    disegno = DisegnoDellaPianta()
    disegno.resize(440, 300)
    spostati = []
    disegno.al_sposta = lambda *dove: spostati.append(dove)
    disegno.mostra(pianta(analisi))
    pixel = _pixel_di(disegno)
    dove = pixel(2.0, 2.5)
    assert 0 <= dove.y() < disegno.height()  # la pianta si allarga fino ai segni
    _trascina(disegno, dove, QPoint(dove.x(), disegno.height() + 200))
    ((_chiave, (_x, z)),) = spostati
    assert z < disegno._dentro[3] + 0.05  # si lascia dove si vede, non fuori dal disegno

    anteprima = DisegnoDellaPianta()  # quella della libreria: si guarda e basta
    anteprima.resize(440, 300)
    anteprima.mostra(pianta(analisi))
    QTest.mousePress(anteprima, Qt.MouseButton.LeftButton, pos=_pixel_di(anteprima)(2.0, 2.5))
    assert anteprima._presa is None


def test_un_tocco_che_trema_sceglie_il_segno_e_non_lo_sposta(finestra):
    scheda, analisi = _scheda_con_due_segni(finestra)
    analisi.modificata = False
    disegno = scheda.disegno
    vicino = _pixel_di(disegno)(3.0, 0.0) + QPoint(7, 6)  # premuto un po' di lato, dentro i 10 pixel
    _trascina(disegno, vicino, vicino + QPoint(1, 0))
    assert segni(analisi)[1] == Segno("B", 3.0, 0.0, "zero") and not analisi.modificata
    assert scheda.scelta() == "contrassegno 1"
    _trascina(disegno, vicino, vicino + QPoint(round(disegno._misure[2]), 0))  # un metro più avanti
    assert segni(analisi)[1].x_m == pytest.approx(4.0) and segni(analisi)[1].z_m == 0.0


def test_la_riga_segue_la_sessione_nei_campi_che_il_coach_non_sta_scrivendo(finestra):
    scheda, analisi = _scheda_con_due_segni(finestra)
    assert _attendi(lambda: not finestra._registrazione_in_attesa)  # i due segni sono un passo della storia
    scheda._scegli_la_chiave("contrassegno 0")
    _scrivi_numero(scheda.x_segno, "2,5")  # Invio: il cursore resta nel campo
    assert segni(analisi)[0].x_m == 2.5 and scheda.x_segno.hasFocus()
    assert _attendi(lambda: finestra.azione_annulla.isEnabled() and not finestra._registrazione_in_attesa)
    finestra.azione_annulla.trigger()  # dalla barra o dal menu: il cursore resta dov'è
    assert segni(analisi)[0].x_m == 1.0 and scheda.x_segno.value() == pytest.approx(1.0)
    scheda.conferma()
    assert segni(analisi)[0].x_m == 1.0  # Annulla non torna indietro

    finestra.pulsante_dall_alto.click()
    grande = finestra.pianta_grande.disegno
    grande.resize(1180, 700)
    pixel = _pixel_di(grande)
    _trascina(grande, pixel(1.0, 0.0), pixel(4.0, 0.0))  # la pianta grande non prende il cursore
    assert scheda.x_segno.hasFocus() and scheda.x_segno.value() == pytest.approx(4.0)
    scheda.conferma()
    assert segni(analisi)[0].x_m == pytest.approx(4.0)


def test_lasciare_un_numero_con_un_clic_su_un_altra_riga_sceglie_quella_riga(finestra):
    scheda, analisi = _scheda_con_due_segni(finestra)
    scheda._scegli_la_chiave("contrassegno 0")
    scheda.x_segno.setFocus()
    scheda.x_segno.selectAll()
    QTest.keyClicks(scheda.x_segno, "4" + scheda.x_segno.locale().decimalPoint() + "5")  # senza Invio
    riga_b = next(
        scheda.elenco.topLevelItem(i)
        for i in range(scheda.elenco.topLevelItemCount())
        if scheda.elenco.topLevelItem(i).data(0, 256) == "contrassegno 1"
    )
    centro = scheda.elenco.visualItemRect(riga_b).center()
    QTest.mouseClick(scheda.elenco.viewport(), Qt.MouseButton.LeftButton, pos=centro)
    assert _attendi(lambda: segni(analisi)[0].x_m == 4.5)  # il numero va al segno per cui era scritto
    assert scheda.scelta() == "contrassegno 1" and scheda.nome_segno.text() == "B"


def _scrivi_senza_invio(campo, testo: str) -> None:
    campo.setFocus()
    campo.selectAll()
    QTest.keyClicks(campo, testo)


def test_toccare_il_segno_che_si_sta_scrivendo_tiene_quello_che_e_scritto(finestra):
    scheda, analisi = _scheda_con_due_segni(finestra)
    scheda._scegli_la_chiave("contrassegno 0")
    _scrivi_senza_invio(scheda.x_segno, "7")
    finestra.pulsante_dall_alto.click()
    grande = finestra.pianta_grande.disegno
    grande.resize(1180, 700)
    _trascina(grande, _pixel_di(grande)(1.0, 0.0))  # toccato e lasciato, fermo
    assert segni(analisi)[0].x_m == 7.0 and scheda.x_segno.value() == pytest.approx(7.0)


def test_un_numero_scritto_per_un_altro_segno_non_sposta_quello_che_si_trascina(finestra):
    scheda, analisi = _scheda_con_due_segni(finestra)
    scheda._scegli_la_chiave("contrassegno 0")
    _scrivi_senza_invio(scheda.z_segno, "2")  # A di fianco alla pista: la pianta si rifà più alta
    disegno = scheda.disegno
    pixel = _pixel_di(disegno)
    metro = round(disegno._misure[2])
    presa = pixel(3.0, 0.0)
    disegno.setFocus()  # premere sulla pianta lascia il campo: il numero va ad A mentre si tiene B
    QTest.mousePress(disegno, Qt.MouseButton.LeftButton, pos=presa)
    assert _attendi(lambda: segni(analisi)[0].z_m == 2.0)
    QTest.mouseMove(disegno, presa + QPoint(metro, 0))
    QTest.mouseRelease(disegno, Qt.MouseButton.LeftButton, pos=presa + QPoint(metro, 0))
    assert segni(analisi)[1].x_m == pytest.approx(4.0) and segni(analisi)[1].z_m == 0.0


def test_un_numero_riscritto_uguale_non_torna_dopo_annulla(finestra):
    scheda, analisi = _scheda_con_due_segni(finestra)
    assert _attendi(lambda: not finestra._registrazione_in_attesa)
    scheda._scegli_la_chiave("contrassegno 0")
    _scrivi_numero(scheda.x_segno, "2,5")
    _scrivi_senza_invio(scheda.x_segno, "2,5")  # lo stesso numero, poi si lascia il campo
    scheda.elenco.setFocus()
    assert _attendi(lambda: not scheda._toccati and not finestra._registrazione_in_attesa)
    finestra.azione_annulla.trigger()
    assert segni(analisi)[0].x_m == 1.0 and scheda.x_segno.value() == pytest.approx(1.0)
    scheda._scegli_la_chiave("contrassegno 1")
    assert segni(analisi)[0].x_m == 1.0


def test_annulla_con_un_nome_scritto_a_meta_annulla_prima_quel_nome(finestra):
    scheda, analisi = _scheda_con_due_segni(finestra)
    assert _attendi(lambda: not finestra._registrazione_in_attesa)  # i due segni, un passo della storia
    scheda._scegli_la_chiave("contrassegno 0")
    scheda.togli_segno.click()
    assert _attendi(lambda: not finestra._registrazione_in_attesa)
    scheda._scegli_la_chiave("contrassegno 0")
    _scrivi_senza_invio(scheda.nome_segno, "cono")
    finestra.azione_annulla.trigger()  # il nome scritto conta: si annulla quello
    assert [s.nome for s in segni(analisi)] == ["B"]
    QTest.keyClick(scheda.nome_segno, Qt.Key.Key_Return)
    finestra.azione_annulla.trigger()  # poi «Togli»
    assert [s.nome for s in segni(analisi)] == ["A", "B"]


def test_annulla_e_ripeti_con_il_cursore_nel_campo_di_analisi(finestra):
    schede = finestra.pagine.currentWidget()
    schede.setCurrentIndex(2)
    scheda, analisi = finestra.scheda_dall_alto, finestra.analisi
    assert _attendi(lambda: scheda.disegno.pianta is not None)
    scheda.aggiungi_segno.click()
    assert _attendi(lambda: not finestra._registrazione_in_attesa)
    _scrivi_numero(scheda.campo_da, "-3")  # Invio: il cursore resta nel campo
    assert pista(analisi).campo_da_m == -3.0 and scheda.campo_da.hasFocus()
    assert _attendi(lambda: not finestra._registrazione_in_attesa)
    finestra.azione_annulla.trigger()
    assert pista(analisi).campo_da_m is None and scheda.campo_da.text() == ""
    finestra.azione_annulla.trigger()  # poi il segno: non si resta fermi sul campo
    assert segni(analisi) == []
    finestra.azione_ripeti.trigger()
    finestra.azione_ripeti.trigger()
    assert len(segni(analisi)) == 1 and pista(analisi).campo_da_m == -3.0


def test_il_campo_mostrato_con_un_decimale_non_riscrive_il_numero_della_sessione(finestra):
    schede = finestra.pagine.currentWidget()
    schede.setCurrentIndex(2)
    scheda, analisi = finestra.scheda_dall_alto, finestra.analisi
    assert _attendi(lambda: scheda.disegno.pianta is not None)
    scrivi_pista(analisi, Pista(campo_da_m=-1.25))
    scheda.aggiorna(analisi)
    scheda.campo_da.setFocus()  # entrato e non scritto
    scheda.corsie.setValue(6)
    scheda.conferma()
    assert pista(analisi).campo_da_m == -1.25 and pista(analisi).quante_corsie == 6


def test_il_segno_trascinato_va_dove_lo_si_lascia_anche_con_i_suoi_metri_scritti(finestra):
    scheda, analisi = _scheda_con_due_segni(finestra)
    scheda._scegli_la_chiave("contrassegno 0")
    _scrivi_senza_invio(scheda.nome_segno, "cono")
    _scrivi_senza_invio(scheda.x_segno, "7")  # lasciando il nome, il nome va al segno; i metri no
    assert segni(analisi)[0] == Segno("cono", 1.0, 0.0, "zero")
    finestra.pulsante_dall_alto.click()
    grande = finestra.pianta_grande.disegno
    grande.resize(1180, 700)
    pixel = _pixel_di(grande)
    _trascina(grande, pixel(1.0, 0.0), pixel(2.0, 0.0))
    assert segni(analisi)[0] == Segno("cono", 2.0, 0.0, "zero")  # il nome scritto resta
    assert scheda.x_segno.value() == pytest.approx(2.0)


def test_solo_il_tasto_sinistro_lascia_il_segno(applicazione, corsa):
    analisi = corsa.analisi
    scrivi_segni(analisi, [Segno("cono", 2.0, 0.0, "zero")])
    disegno = DisegnoDellaPianta()
    disegno.resize(440, 300)
    lasciati = []
    disegno.al_sposta = lambda chiave, dove: lasciati.append(dove)
    disegno.mostra(pianta(analisi))
    pixel = _pixel_di(disegno)
    QTest.mousePress(disegno, Qt.MouseButton.LeftButton, pos=pixel(2.0, 0.0))
    QTest.mouseMove(disegno, pixel(3.0, 0.0))
    QTest.mouseClick(disegno, Qt.MouseButton.RightButton, pos=pixel(3.0, 0.0))
    QTest.mouseMove(disegno, pixel(4.0, 0.0))
    QTest.mouseRelease(disegno, Qt.MouseButton.LeftButton, pos=pixel(4.0, 0.0))
    assert len(lasciati) == 1 and lasciati[0][0] == pytest.approx(4.0, abs=0.06)


def test_cambiare_la_forma_tiene_il_campo_che_si_sta_scrivendo(finestra):
    schede = finestra.pagine.currentWidget()
    schede.setCurrentIndex(2)
    scheda, analisi = finestra.scheda_dall_alto, finestra.analisi
    assert _attendi(lambda: scheda.disegno.pianta is not None)
    _scrivi_senza_invio(scheda.campo_da, "-4")
    scheda.forma.setCurrentIndex(scheda.forma.findData("indoor_rettilineo"))  # la rotella: il cursore resta
    assert pista(analisi).forma is FormaPista.INDOOR_RETTILINEO and pista(analisi).campo_da_m == -4.0
    assert scheda.campo_da.text().startswith("-4")  # il numero scritto resta nel campo


def test_trascinato_e_riportato_dov_era_il_segno_resta_al_centimetro(finestra):
    scheda, analisi = _scheda_con_due_segni(finestra)
    scrivi_segni(analisi, [Segno("cono", 1.03, 0.42, "zero"), Segno("B", 3.0, 0.0, "zero")])
    scheda.aggiorna(analisi)
    analisi.modificata = False
    disegno = scheda.disegno
    presa = _pixel_di(disegno)(1.03, 0.42)
    QTest.mousePress(disegno, Qt.MouseButton.LeftButton, pos=presa)
    QTest.mouseMove(disegno, presa + QPoint(40, 0))
    QTest.mouseMove(disegno, presa)
    QTest.mouseRelease(disegno, Qt.MouseButton.LeftButton, pos=presa)
    assert segni(analisi)[0] == Segno("cono", 1.03, 0.42, "zero") and not analisi.modificata


def test_annulla_mentre_si_tiene_un_segno_lascia_la_presa(finestra):
    scheda, analisi = _scheda_con_due_segni(finestra)
    assert _attendi(lambda: not finestra._registrazione_in_attesa)
    scheda._scegli_la_chiave("contrassegno 0")
    scheda.togli_segno.click()  # resta B, che ora è il segno 0
    assert _attendi(lambda: not finestra._registrazione_in_attesa)
    disegno = scheda.disegno
    pixel = _pixel_di(disegno)
    QTest.mousePress(disegno, Qt.MouseButton.LeftButton, pos=pixel(3.0, 0.0))
    QTest.mouseMove(disegno, pixel(4.0, 0.0))
    finestra.azione_annulla.trigger()  # torna A, che ora è il segno 0
    QTest.mouseMove(disegno, pixel(5.0, 0.0))
    QTest.mouseRelease(disegno, Qt.MouseButton.LeftButton, pos=pixel(5.0, 0.0))
    assert [(s.nome, s.x_m) for s in segni(analisi)] == [("A", 1.0), ("B", 3.0)]
