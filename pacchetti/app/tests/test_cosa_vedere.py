"""Tavola AU1: ogni cosa sul video con la sua regola (anche «intorno a» un evento o a un fotogramma) e la sua
riga nella linea del tempo, e «Cosa vedere», che sceglie le righe. Video e punti inventati."""

import os
from dataclasses import replace

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QPointF, QSettings, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tva_app.controllo import CENTRO_DI_MASSA, Analisi
from tva_app.cosa_vedere import CosaVedere, RiquadroQuando
from tva_app.finestra import Finestra
from tva_app.quando import (
    A_TRATTI,
    APPOGGIO,
    COSA_CENTRO,
    COSA_VERTICALE,
    INTORNO,
    SEMPRE,
    Quando,
    cosa_disegno,
    cosa_freccia,
)
from tva_app.timeline import ALTEZZA_CORSIA, ALTEZZA_SEMPLICE, CORSIE_MASSIME, RIGHE_DELLA_BARRA
from tva_core.disegni import TipoDisegno

GINOCCHIO = "angolo interno ginocchio dx"
EVENTI = [(6, "contatto dx"), (12, "stacco dx"), (15, "contatto sx"), (19, "stacco sx"), (24, "contatto dx")]


POSA = {
    "orecchio dx": (160, 20), "spalla dx": (160, 40), "spalla sx": (155, 40),
    "gomito dx": (175, 55), "gomito sx": (140, 55), "polso dx": (185, 70), "polso sx": (130, 70),
    "anca dx": (160, 90), "anca sx": (155, 90), "ginocchio dx": (180, 115), "ginocchio sx": (140, 120),
    "caviglia dx": (172, 140), "caviglia sx": (125, 140), "metatarso dx": (182, 146),
    "metatarso sx": (122, 150),
}  # fmt: skip
"""I punti che servono al centro di massa, in un fotogramma."""


def _attendi(condizione, volte=600):
    for _ in range(volte):
        QApplication.processEvents()
        if condizione():
            return True
        QTest.qWait(5)
    return False


@pytest.fixture(scope="module")
def applicazione(tmp_path_factory):
    applicazione = QApplication.instance() or QApplication([])
    QApplication.setOrganizationName("tva-test")
    QSettings.setPath(
        QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path_factory.mktemp("qt"))
    )
    return applicazione


@pytest.fixture
def analisi(video_di_prova, cache):
    """30 fotogrammi inventati, la gamba destra in ognuno, due appoggi destri (il secondo aperto) e uno
    sinistro."""
    analisi = Analisi.da_video(video_di_prova, **cache)
    for frame in range(30):
        analisi.indice = frame
        for punto, (x, y) in {
            "anca dx": (100, 40),
            "ginocchio dx": (110, 100),
            "caviglia dx": (160, 110),
        }.items():
            analisi.punto_corrente = punto
            analisi.tocca(x + frame, y)
    for frame, etichetta in EVENTI:
        analisi.indice = frame
        analisi.aggiungi_evento(etichetta)
    analisi.indice = 0
    return analisi


@pytest.fixture
def finestra(applicazione, analisi, tmp_path):
    QSettings().clear()
    analisi.modificata = False
    finestra = Finestra(analisi, cartella_proxy=tmp_path / "proxy")
    finestra.resize(1400, 900)
    finestra.show()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def _visti(analisi, chiave=GINOCCHIO):
    return [f for f in range(analisi.n_frame) if analisi.si_vede_adesso(chiave, f)]


def _intorno(analisi, evento="", frame=None, prima=2, dura=5):
    pts = None if frame is None else int(analisi.video.pts[frame])
    return Quando(INTORNO, evento=evento, pts=pts, video=analisi.id_video, prima=prima, dura=dura)


# ----------------------------------------------------------------------- la regola


def test_intorno_a_un_evento_ogni_volta_che_torna(analisi):
    analisi.imposta_quando(GINOCCHIO, _intorno(analisi, "contatto dx"))
    # Da due fotogrammi prima, per cinque in tutto: al 6 e al 24.
    assert _visti(analisi) == [4, 5, 6, 7, 8, 22, 23, 24, 25, 26]
    mostrate = [f for f in range(30) if GINOCCHIO in {m.nome for m in analisi.misure_da_mostrare(f)}]
    assert mostrate == _visti(analisi)
    assert analisi.testo_del_quando(GINOCCHIO) == "intorno a contatto dx"
    analisi.imposta_quando(GINOCCHIO, _intorno(analisi, "contatto", prima=0, dura=1))
    assert _visti(analisi) == [6, 15, 24] and analisi.testo_del_quando(GINOCCHIO) == "intorno a ogni contatto"
    # Alla fine del video si ferma lì; un evento nuovo vale subito, uno tolto non più.
    analisi.imposta_quando(GINOCCHIO, _intorno(analisi, "contatto dx", prima=0, dura=20))
    assert _visti(analisi) == list(range(6, 30))
    analisi.imposta_quando(GINOCCHIO, _intorno(analisi, "stacco sx", prima=1, dura=2))
    assert _visti(analisi) == [18, 19]
    analisi.indice = 19
    analisi.cancella_eventi_nel_frame()
    assert _visti(analisi) == []


def test_intorno_a_un_fotogramma(analisi):
    analisi.imposta_quando(GINOCCHIO, _intorno(analisi, frame=10, prima=3, dura=4))
    assert _visti(analisi) == [7, 8, 9, 10]
    assert analisi.testo_del_quando(GINOCCHIO) == "intorno al fotogramma 11"
    analisi.imposta_quando(GINOCCHIO, _intorno(analisi, frame=0, prima=3, dura=4))
    assert _visti(analisi) == [0]  # prima del video non c'è niente
    with pytest.raises(ValueError):
        analisi.imposta_quando_si_vede(GINOCCHIO, "ogni tanto")


def test_la_regola_torna_dal_file_e_quello_che_non_si_capisce_vale_sempre(analisi, tmp_path, cache):
    regole = {
        GINOCCHIO: _intorno(analisi, "contatto dx", prima=1, dura=3),
        COSA_VERTICALE: Quando(APPOGGIO),
        COSA_CENTRO: _intorno(analisi, frame=10),
    }
    for chiave, quando in regole.items():
        analisi.imposta_quando(chiave, quando)
    percorso = tmp_path / "prova.tva.json"
    analisi.salva(percorso)
    riaperta = Analisi.da_file_sessione(percorso, **cache)
    assert {chiave: riaperta.quando(chiave) for chiave in regole} == regole
    senza_fotogramma = {"modo": "intorno"}
    for rovinata in (None, 3, {}, {"modo": "nuovo"}, senza_fotogramma, {**senza_fotogramma, "pts": "x"}):
        assert Quando.da_dict(rovinata) == Quando(SEMPRE)


def test_negli_appoggi_di_tutti_e_due_se_la_cosa_non_ha_un_lato(analisi):
    for chiave in (COSA_VERTICALE, cosa_freccia(CENTRO_DI_MASSA, "v")):
        analisi.imposta_quando(chiave, Quando(APPOGGIO))
        assert _visti(analisi, chiave) == [*range(6, 12), *range(15, 19), *range(24, 30)]
        assert analisi.testo_del_quando(chiave) == "negli appoggi"
    del_ginocchio = cosa_freccia("ginocchio dx", "v")
    analisi.imposta_quando(del_ginocchio, Quando(APPOGGIO))
    assert _visti(analisi, del_ginocchio) == [*range(6, 12), *range(24, 30)]
    assert analisi.testo_del_quando(del_ginocchio) == "nell'appoggio destro"


def test_le_frecce_seguono_la_loro_regola(analisi):
    analisi.accendi_freccia("ginocchio dx", "v")
    chiave = cosa_freccia("ginocchio dx", "v")
    prima = [f for f in range(30) if analisi.frecce_nel_frame(f)]
    analisi.imposta_quando(chiave, _intorno(analisi, "stacco dx", prima=1, dura=3))
    assert [f for f in range(30) if analisi.frecce_nel_frame(f)] == [f for f in (11, 12, 13) if f in prima]
    assert 12 in prima


def test_un_disegno_ha_una_regola_sola(analisi):
    """I fotogrammi del riquadro accanto al disegno e la regola della sua riga: vale l'ultima scelta."""
    analisi.indice = 10
    disegno = analisi.aggiungi_disegno(TipoDisegno.LINEA, [(10, 10), (50, 50)])
    chiave = cosa_disegno(disegno.id)

    def visibile():
        return [f for f in range(30) if analisi.disegni_da_mostrare(f)]

    assert visibile() == [10] and analisi.quando(chiave).modo == A_TRATTI  # solo in questo fotogramma
    analisi.imposta_quando(chiave, _intorno(analisi, "contatto dx", prima=0, dura=2))
    assert visibile() == [6, 7, 24, 25]
    assert analisi.dove_si_vede(analisi.sessione.disegni[disegno.id]) == 7
    analisi.modifica_disegno(disegno.id, da=3, a=5)
    assert visibile() == [3, 4, 5] and chiave not in analisi.sessione.presentazione["quando_si_vede"]
    # Un tratto solo, dalla linea del tempo, diventa i suoi fotogrammi.
    tempi = analisi.secondi_dei_frame()
    analisi.imposta_quando(chiave, Quando(A_TRATTI, ((float(tempi[8]), float(tempi[12])),)))
    cambiato = analisi.sessione.disegni[disegno.id]
    assert (cambiato.da, cambiato.a) == (8, 12) and visibile() == list(range(8, 13))
    due = ((float(tempi[1]), float(tempi[2])), (float(tempi[20]), float(tempi[21])))
    analisi.imposta_quando(chiave, Quando(A_TRATTI, due))
    assert visibile() == [1, 2, 20, 21]
    analisi.imposta_quando(chiave, Quando())
    assert visibile() == list(range(30))
    # Il numero di un disegno tolto si riusa: la regola no.
    analisi.imposta_quando(chiave, _intorno(analisi, "contatto dx"))
    analisi.togli_disegno(disegno.id)
    altro = analisi.aggiungi_disegno(TipoDisegno.LINEA, [(10, 10), (50, 50)])
    assert altro.id == disegno.id and visibile() == [10]


def test_in_un_altra_camera_vale_lo_stesso_tempo(due_camere):
    analisi, id_a, id_b = due_camere
    analisi.scegli_video(id_a)
    analisi.indice = 200
    analisi.aggiungi_evento("partenza")
    analisi.imposta_quando(COSA_CENTRO, _intorno(analisi, frame=200, prima=4, dura=9))
    analisi.scegli_video(id_b)  # non ancora sincronizzate: i tempi di A qui non dicono niente
    assert _visti(analisi, COSA_CENTRO) == []
    analisi.sincronizza_da_zona_comune(id_b, id_a)
    assert len(_visti(analisi, COSA_CENTRO)) in (7, 8, 9)
    analisi.scegli_video(id_a)
    quando = _intorno(analisi, "partenza", prima=4, dura=9)
    analisi.imposta_quando(COSA_VERTICALE, quando)
    assert _visti(analisi, COSA_VERTICALE) == list(range(196, 205))
    ((da, a),) = analisi.intervalli_della_cosa(COSA_VERTICALE)
    assert a - da == pytest.approx(9 / 240, abs=1e-6)
    analisi.scegli_video(id_b)  # a 200 fps: gli stessi 37 ms sono sette o otto fotogrammi
    ((da, a),) = analisi.intervalli_della_cosa(COSA_VERTICALE)
    tempi = analisi.secondi_dei_frame()
    visti = _visti(analisi, COSA_VERTICALE)
    assert len(visti) in (7, 8, 9)
    assert tempi[visti[0]] == pytest.approx(da, abs=1 / 200)
    assert tempi[visti[-1]] == pytest.approx(a, abs=1 / 200)
    uno = replace(quando, prima=0, dura=1)  # un fotogramma solo di una camera più veloce: qui almeno uno
    analisi.imposta_quando(COSA_VERTICALE, uno)
    assert 1 <= len(_visti(analisi, COSA_VERTICALE)) <= 2


def test_lo_stesso_per_tutte_le_misure_si_annulla_in_un_passo(finestra):
    analisi = finestra.analisi
    misure = [m for m in analisi.nomi_misure() if analisi.misura_sul_video(m)]
    assert len(misure) > 2
    finestra._registra_storia()
    finestra._regola_cambiata(GINOCCHIO, _intorno(analisi, "contatto dx"))
    finestra._registra_storia()
    finestra._stessa_regola(GINOCCHIO)
    finestra._registra_storia()
    assert {analisi.quando(m).evento for m in misure} == {"contatto dx"}
    assert analisi.lo_stesso_per_le_misure(GINOCCHIO) == 0  # già così: la sessione non cambia
    assert finestra.storia.annulla()
    modi = {m: finestra.analisi.quando(m).modo for m in misure}
    assert modi.pop(GINOCCHIO) == INTORNO and set(modi.values()) == {SEMPRE}


# ----------------------------------------------------------------------- le righe della linea del tempo


def test_ogni_cosa_sul_video_ha_la_sua_riga(finestra):
    analisi, linea = finestra.analisi, finestra.cursore
    finestra.mostra_verticale.setChecked(True)
    finestra._aggiorna()
    assert COSA_CENTRO not in {c.chiave for c in linea.corsie}  # senza i punti del modello il centro non c'è
    analisi.indice = 3
    for punto, dove in POSA.items():
        analisi.punto_corrente = punto
        analisi.tocca(*dove)
    analisi.accendi_freccia("ginocchio dx", "v")
    analisi.indice = 10
    disegno = analisi.aggiungi_disegno(TipoDisegno.LINEA, [(10, 10), (50, 50)])
    finestra._aggiorna()
    nomi = {c.chiave: c.titolo for c in linea.corsie}
    assert nomi[GINOCCHIO] == GINOCCHIO
    assert nomi[COSA_CENTRO] == "centro di massa"
    assert nomi[COSA_VERTICALE] == "verticale del centro di massa"
    assert nomi[cosa_freccia("ginocchio dx", "v")] == "velocità · ginocchio dx"
    assert nomi[cosa_disegno(disegno.id)] == "disegno: linea 1"
    # «Togli dal video»: ognuna a modo suo.
    finestra._togli_dal_video(COSA_VERTICALE)
    assert not finestra.mostra_verticale.isChecked() and finestra.mostra_centro.isChecked()
    finestra._togli_dal_video(cosa_freccia("ginocchio dx", "v"))
    finestra._togli_dal_video(cosa_disegno(disegno.id))
    finestra._togli_dal_video(GINOCCHIO)
    rimaste = {c.chiave for c in linea.corsie}
    assert COSA_CENTRO in rimaste and not analisi.disegni() and not analisi.misura_sul_video(GINOCCHIO)
    assert rimaste.isdisjoint(
        {COSA_VERTICALE, cosa_freccia("ginocchio dx", "v"), cosa_disegno(disegno.id), GINOCCHIO}
    )


def test_trascinando_i_bordi_di_intorno_a_cambiano_i_fotogrammi(finestra):
    analisi, linea = finestra.analisi, finestra.cursore
    finestra._regola_cambiata(GINOCCHIO, _intorno(analisi, "contatto dx", prima=2, dura=5))
    y = round(linea._y_corsie() + ALTEZZA_CORSIA / 2)

    def trascina(da: float, a: float) -> Quando:
        prima = analisi.quando(GINOCCHIO)
        QTest.mousePress(linea, Qt.MouseButton.LeftButton, pos=QPoint(round(linea._x(da)), y))
        QTest.mouseMove(linea, QPoint(round(linea._x(a)), y))
        QTest.mouseRelease(linea, Qt.MouseButton.LeftButton, pos=QPoint(round(linea._x(a)), y))
        _attendi(lambda: analisi.quando(GINOCCHIO) != prima, volte=20)
        return analisi.quando(GINOCCHIO)

    # La barra del primo contatto va dal fotogramma 4 all'8 (dal bordo 3,5 all'8,5).
    dopo = trascina(8.5, 10.5)
    assert (dopo.prima, dopo.dura) == (2, 7)  # la fine, due più in là: per tutti e due i contatti
    assert _visti(analisi) == [*range(4, 11), *range(22, 29)]
    dopo = trascina(3.5, 2.5)
    assert (dopo.prima, dopo.dura) == (3, 8)  # l'inizio, uno prima: la fine resta
    dopo = trascina(6, 7)
    assert (dopo.prima, dopo.dura) == (2, 8)  # dal mezzo si sposta tutta
    # Dove non ci sono barre la regola non si perde.
    assert trascina(14, 17) == dopo and linea._tratti_in_modifica is None


def test_il_riquadro_quando_si_vede(finestra):
    analisi, linea = finestra.analisi, finestra.cursore
    linea.apri_le_corsie(True)
    n = [c.chiave for c in linea.corsie_mostrate()].index(GINOCCHIO)
    y = round(linea._y_corsie() + n * (ALTEZZA_CORSIA + 2) + ALTEZZA_CORSIA / 2)
    QTest.mouseClick(linea, Qt.MouseButton.LeftButton, pos=QPoint(30, y))  # il nome, nella colonna
    riquadro = linea.riquadro
    assert isinstance(riquadro, RiquadroQuando) and riquadro.isVisible()
    assert finestra.analisi.indice == linea.value()  # sui nomi il video non si muove
    assert riquadro.scelte[SEMPRE].isChecked() and not riquadro.prima.isEnabled()
    riquadro.scelte[INTORNO].click()
    quando = analisi.quando(GINOCCHIO)
    assert (quando.modo, quando.evento, quando.prima, quando.dura) == (INTORNO, "contatto dx", 2, 9)
    assert "2 volte nella prova" in riquadro.spiega.text()
    riquadro.dura.setValue(4)
    riquadro.prima.setValue(0)
    assert _visti(analisi) == [*range(6, 10), *range(24, 28)]
    riquadro.evento.setCurrentIndex(riquadro.evento.findData("stacco sx"))
    riquadro.evento.activated.emit(riquadro.evento.currentIndex())
    assert _visti(analisi) == [19, 20, 21, 22] and "una volta" in riquadro.spiega.text()
    riquadro.evento.setCurrentIndex(riquadro.evento.count() - 1)  # questo fotogramma
    riquadro.evento.activated.emit(riquadro.evento.currentIndex())
    assert analisi.quando(GINOCCHIO).pts == int(analisi.video.pts[analisi.indice])
    riquadro.scelte[A_TRATTI].click()
    assert analisi.quando(GINOCCHIO).modo == A_TRATTI and _visti(analisi) == [0, 1, 2, 3]  # da com'era
    riquadro.scelte[APPOGGIO].click()
    assert _visti(analisi) == [*range(6, 12), *range(24, 30)]
    riquadro.close()
    assert linea.riquadro is None
    # I numeri scritti si ripropongono per la cosa dopo.
    altra = next(c for c in linea.corsie if c.chiave != GINOCCHIO)
    linea.apri_la_regola(altra)
    assert (linea.riquadro.prima.value(), linea.riquadro.dura.value()) == (0, 4)
    linea.riquadro.togli.click()
    assert altra.chiave not in {c.chiave for c in linea.corsie}


def test_cosa_vedere_sceglie_le_righe(finestra):
    linea = finestra.cursore
    tutta = linea.height()
    linea.cosa_vedere.click()
    menu = linea.riquadro
    assert isinstance(menu, CosaVedere) and menu.isVisible()
    assert not menu.caselle["camere"].isEnabled() and menu.note["camere"].text() == "una sola camera"
    assert menu.caselle["fascia"].isChecked() and not menu.caselle["appoggi"].isChecked()
    menu.caselle["fascia"].click()
    assert not linea.con_fascia and linea.height() == tutta - ALTEZZA_CORSIA - 2  # la barra si abbassa
    menu.caselle["appoggi"].click()  # non si era scelto da dove: dagli eventi, che ci sono
    assert linea.fonte_appoggi == "eventi" and finestra.fonte_appoggi.currentData() == "eventi"
    assert menu.note["appoggi"].text() == "dagli eventi"
    menu.caselle["sempre"].click()
    assert linea.corsie_mostrate() == linea.corsie and linea.corsie
    com_era = linea.height()
    menu.solo_appoggi.click()
    assert linea.nascoste == set(RIGHE_DELLA_BARRA) - {"appoggi"} and not linea.corsie
    assert linea.height() < com_era and linea._y_corsie() == linea.height()
    menu.com_era.click()
    assert linea.height() == com_era and linea.nascoste == {"fascia"} and not menu.com_era.isEnabled()
    menu.tutte.click()
    assert linea.nascoste == set() and linea.con_fascia
    menu.com_era.click()
    menu.close()
    # La scelta si ricorda: la prossima linea del tempo parte così.
    from tva_app.timeline import Timeline

    nuova = Timeline(finestra.analisi)
    assert nuova.nascoste == {"fascia"} and nuova.corsie_aperte
    nuova.deleteLater()
    # Quello che cambia mentre una riga è spenta non si perde.
    linea.mostra_nella_barra("video", False)
    finestra._aggiorna()
    assert linea.corsie == [] and linea.height() < com_era
    linea.mostra_nella_barra("video", True)
    assert GINOCCHIO in {c.chiave for c in linea.corsie}


def test_gli_appoggi_spenti_lasciano_i_segni_degli_eventi(finestra):
    """Senza le fasce nella barra, contatti e stacchi tornano segni sulla linea."""
    linea = finestra.cursore
    finestra.fonte_appoggi.setCurrentIndex(finestra.fonte_appoggi.findData("eventi"))

    def segno(indice: int) -> bool:
        linea.grab()
        fondo, scala = linea._fondo[1].toImage(), linea.devicePixelRatioF()
        x, y = round(linea._x(indice) * scala), round((ALTEZZA_SEMPLICE / 2 + 4 - 5) * scala)
        return any(fondo.pixelColor(x + dx, y).alpha() > 60 for dx in (-1, 0, 1))

    assert not segno(6)
    linea.mostra_nella_barra("appoggi", False)
    assert segno(6) and finestra.fonte_appoggi.currentData() == "eventi"  # grafici e video restano com'erano


# ----------------------------------------------------------------------- casi difficili della regola


def _frame_del_file(analisi, frame):
    """I fotogrammi nel file intero: non cambiano con il ritaglio."""
    return [int(analisi.video.pts[f]) for f in frame]


def test_con_due_camere_una_regola_vale_per_tutta_la_prova(due_camere):
    """Scritta lavorando su A, vede anche gli eventi ripresi solo da B."""
    analisi, id_a, id_b = due_camere
    analisi.sincronizza_da_zona_comune(id_b, id_a)
    analisi.scegli_video(id_b)
    dopo_a = int(np.searchsorted(analisi.secondi_dei_frame(), 1.40))  # A è già finita
    analisi.indice = dopo_a
    analisi.aggiungi_evento("contatto sx")
    analisi.scegli_video(id_a)
    analisi.imposta_quando(COSA_VERTICALE, _intorno(analisi, "contatto sx", prima=2, dura=12))
    assert analisi.volte_dell_evento("contatto sx") == 1 and _visti(analisi, COSA_VERTICALE) == []
    analisi.scegli_video(id_b)
    visti = _visti(analisi, COSA_VERTICALE)
    assert dopo_a in visti and len(visti) in (9, 10, 11)  # 12 a 240 al secondo, qui a 200
    # L'appoggio che resta aperto vale nelle due camere, non solo dove è segnato.
    analisi.scegli_video(id_a)
    analisi.indice = 250
    analisi.aggiungi_evento("contatto dx")
    analisi.imposta_quando(COSA_VERTICALE, Quando(APPOGGIO))
    assert 250 in _visti(analisi, COSA_VERTICALE) and _visti(analisi, COSA_VERTICALE)[-1] == 299
    da = analisi.secondi_dei_frame()[250]
    analisi.scegli_video(id_b)
    tempi = analisi.secondi_dei_frame()
    assert tempi[_visti(analisi, COSA_VERTICALE)[0]] == pytest.approx(da, abs=1 / 200)


def test_tolta_la_camera_la_regola_resta_allo_stesso_istante(due_camere):
    analisi, id_a, id_b = due_camere
    analisi.sincronizza_da_zona_comune(id_b, id_a)
    analisi.scegli_video(id_b)
    analisi.imposta_quando(COSA_VERTICALE, _intorno(analisi, frame=100, prima=0, dura=1))
    istante = analisi.secondi_dei_frame()[100]
    analisi.rimuovi_video(id_b)
    (visto,) = _visti(analisi, COSA_VERTICALE)
    assert analisi.secondi_dei_frame()[visto] == pytest.approx(istante, abs=1 / 240)


def test_con_il_ritaglio_tratti_e_disegni_restano_sul_loro_fotogramma(analisi):
    tempi = analisi.secondi_dei_frame()
    analisi.imposta_quando(GINOCCHIO, Quando(A_TRATTI, ((float(tempi[14]), float(tempi[18])),)))
    analisi.indice = 20
    disegno = analisi.aggiungi_disegno(TipoDisegno.LINEA, [(10, 10), (50, 50)])

    def disegnati():
        return [f for f in range(analisi.n_frame) if analisi.disegni_da_mostrare(f)]

    prima = _frame_del_file(analisi, _visti(analisi)), _frame_del_file(analisi, disegnati())
    analisi.comincia_da(analisi.tempo_master_ns(10))
    assert analisi.n_frame == 20
    assert (_frame_del_file(analisi, _visti(analisi)), _frame_del_file(analisi, disegnati())) == prima
    # Fuori dal ritaglio non si vede, e «vai al disegno» non sbaglia; rimesso tutto, torna dov'era.
    analisi.imposta_quando(cosa_disegno(disegno.id), _intorno(analisi, "contatto dx", prima=0, dura=1))
    analisi.finisci_a(analisi.tempo_master_ns(8))
    assert 0 <= analisi.dove_si_vede(analisi.sessione.disegni[disegno.id]) < analisi.n_frame
    analisi.rimetti_tracce()
    assert _frame_del_file(analisi, _visti(analisi)) == prima[0] and analisi.n_frame == 30


def test_un_momento_chiamato_stacco_senza_lato(analisi):
    analisi.indice = 27
    analisi.aggiungi_evento("stacco")
    voci = [voce for voce in analisi.eventi_per_intorno() if voce[0] == "stacco"]
    assert len(voci) == 1 and voci[0][2] == 3  # dx, sx e quello senza lato: una voce sola
    analisi.imposta_quando(GINOCCHIO, _intorno(analisi, "stacco", prima=0, dura=1))
    assert _visti(analisi) == [12, 19, 27] and analisi.volte_dell_evento("stacco") == 3


def test_un_disegno_sempre_si_puo_mettere_a_tratti(finestra):
    analisi, linea = finestra.analisi, finestra.cursore
    disegno = analisi.aggiungi_disegno(TipoDisegno.LINEA, [(10, 10), (50, 50)])
    chiave = cosa_disegno(disegno.id)
    analisi.imposta_quando(chiave, Quando())
    finestra._aggiorna()
    linea.apri_le_corsie(True)
    linea.apri_la_regola(next(c for c in linea.corsie if c.chiave == chiave))
    linea.riquadro.scelte[A_TRATTI].click()
    assert analisi.quando(chiave).modo == A_TRATTI and linea.riquadro.scelte[A_TRATTI].isChecked()
    linea.riquadro.close()


# ----------------------------------------------------------------------- casi difficili delle righe


def test_tanti_disegni_non_alzano_la_barra(finestra):
    analisi, linea = finestra.analisi, finestra.cursore
    finestra._aggiorna()
    chiusa = linea.height()
    for frame in range(20):
        analisi.indice = frame
        analisi.aggiungi_disegno(TipoDisegno.LINEA, [(10, 10), (50, 50 + frame)])
    finestra._aggiorna()
    assert linea.height() == chiusa and linea.corsie_mostrate() == []  # ognuno ha solo il suo fotogramma
    linea.apri_le_corsie(True)
    assert len(linea.corsie_mostrate()) > 20 and len(linea.corsie_in_vista()) == CORSIE_MASSIME
    assert linea.height() <= chiusa + CORSIE_MASSIME * (ALTEZZA_CORSIA + 2) and linea.scorri.isVisible()
    # La rotella sui nomi scorre; sul video no.
    prima, indice = linea.corsie_in_vista()[0], linea.value()
    y = round(linea._y_corsie() + ALTEZZA_CORSIA / 2)
    _rotella(linea, QPoint(30, y), -120)
    assert linea.corsie_in_vista()[0] == linea.corsie_mostrate()[1] != prima and linea.value() == indice
    QTest.mouseClick(linea, Qt.MouseButton.LeftButton, pos=QPoint(30, y))  # il nome è quello che si vede
    assert linea.riquadro.chiave == linea.corsie_mostrate()[1].chiave
    linea.riquadro.close()
    linea.scorri.setValue(1000)
    assert linea.corsie_in_vista()[-1] == linea.corsie_mostrate()[-1]
    linea.grab()
    linea.apri_le_corsie(False)
    assert linea.height() == chiusa and not linea.scorri.isVisible()
    # Con una regola sua la riga si vede anche a gruppo chiuso.
    ultimo = max(analisi.sessione.disegni)
    finestra._regola_cambiata(cosa_disegno(ultimo), _intorno(analisi, "contatto dx"))
    assert [c.chiave for c in linea.corsie_mostrate()] == [cosa_disegno(ultimo)]


def _rotella(widget, dove, quanto):
    evento = QWheelEvent(
        QPointF(dove), QPointF(widget.mapToGlobal(dove)), QPoint(), QPoint(0, quanto),
        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False,
    )  # fmt: skip
    QApplication.sendEvent(widget, evento)


def _trascina(linea, da_x: float, a_x: float, y: int) -> None:
    QTest.mousePress(linea, Qt.MouseButton.LeftButton, pos=QPoint(round(da_x), y))
    QTest.mouseMove(linea, QPoint(round(a_x), y))
    QTest.mouseRelease(linea, Qt.MouseButton.LeftButton, pos=QPoint(round(a_x), y))
    QApplication.processEvents()


def test_di_una_barra_stretta_si_prende_anche_la_fine(finestra):
    analisi, linea = finestra.analisi, finestra.cursore
    tempi = [float(t) for t in analisi.secondi_dei_frame()]
    y = round(linea._y_corsie() + ALTEZZA_CORSIA / 2)

    def tratto(da: float, a: float) -> tuple[float, float]:
        finestra._regola_cambiata(GINOCCHIO, Quando(A_TRATTI, ((da, a),)))
        return linea._x_dai_secondi(da), linea._x_dai_secondi(a)

    x0, x1 = tratto(tempi[10], tempi[10] + 0.004)  # pochi punti dello schermo
    assert x1 - x0 < 6
    _trascina(linea, (x0 + x1) / 2, linea._x(16), y)
    ((da, a),) = analisi.quando(GINOCCHIO).tratti
    assert da == pytest.approx(tempi[10]) and a > tempi[14]  # tirata a destra: la fine
    x0, x1 = tratto(tempi[10], tempi[10] + 0.004)
    _trascina(linea, (x0 + x1) / 2, linea._x(5), y)
    ((da, a),) = analisi.quando(GINOCCHIO).tratti
    assert da < tempi[6] and a == pytest.approx(tempi[10] + 0.004)  # a sinistra: l'inizio
    # Una che sporge dal video si sposta di quanto si tira, non salta dentro.
    tratto(tempi[0] - 0.5, tempi[12])
    _trascina(linea, linea._x(6), linea._x(8), y)
    ((da, a),) = analisi.quando(GINOCCHIO).tratti
    assert a - da == pytest.approx(tempi[12] - tempi[0] + 0.5) and da < tempi[0] - 0.3


def test_aperto_il_riquadro_dal_nome_la_linea_torna_a_scorrere(finestra):
    """Il rilascio del mouse va al riquadro appena aperto: la linea del tempo non lo vede."""
    analisi, linea = finestra.analisi, finestra.cursore
    linea.apri_le_corsie(True)
    y = round(linea._y_corsie() + ALTEZZA_CORSIA / 2)
    QTest.mousePress(linea, Qt.MouseButton.LeftButton, pos=QPoint(30, y))
    linea.riquadro.close()
    QTest.mouseClick(linea, Qt.MouseButton.LeftButton, pos=QPoint(round(linea._x(20)), 20))
    QApplication.processEvents()
    assert analisi.indice == 20


def test_il_numero_scritto_vale_per_tutte_le_misure(finestra):
    analisi, linea = finestra.analisi, finestra.cursore
    finestra._regola_cambiata(GINOCCHIO, _intorno(analisi, "contatto dx", prima=2, dura=5))
    linea.apri_la_regola(next(c for c in linea.corsie if c.chiave == GINOCCHIO))
    riquadro = linea.riquadro
    riquadro.dura.lineEdit().selectAll()
    QTest.keyClicks(riquadro.dura, "8")
    riquadro._per_tutte()
    altre = [m for m in analisi.nomi_misure() if analisi.misura_sul_video(m)]
    assert len(altre) > 2 and {analisi.quando(m).dura for m in altre} == {8}


def test_il_riquadro_dice_il_vero_se_resta_un_piede_solo(finestra):
    """«Ogni contatto» con i soli contatti destri: non è nell'elenco, ma vale ancora."""
    analisi, linea = finestra.analisi, finestra.cursore
    finestra._regola_cambiata(GINOCCHIO, _intorno(analisi, "contatto", prima=0, dura=1))
    analisi.indice = 15
    analisi.cancella_eventi_nel_frame()
    finestra._aggiorna()
    linea.apri_la_regola(next(c for c in linea.corsie if c.chiave == GINOCCHIO))
    riquadro = linea.riquadro
    assert riquadro.evento.currentText() == "ogni contatto · 2 volte" and "non c'è più" not in (
        riquadro.evento.currentText()
    )
    assert "2 volte nella prova" in riquadro.spiega.text()
    riquadro.close()


def test_cosa_vedere_ricorda_com_era_prima_del_primo_pulsante(finestra):
    linea = finestra.cursore
    finestra._prendi_gli_appoggi("eventi")
    linea.mostra_nella_barra("fascia", False)
    com_era = set(linea.nascoste)
    linea.cosa_vedere.click()
    menu = linea.riquadro
    menu.solo_appoggi.click()
    menu.tutte.click()
    menu.com_era.click()
    assert linea.nascoste == com_era and finestra.fonte_appoggi.currentData() == "eventi"
    # Spenti gli appoggi dai pulsanti, «com'era» li rimette com'erano; dopo una scelta a mano non c'è più.
    menu.solo_appoggi.click()
    finestra._prendi_gli_appoggi("nessuna")
    menu.com_era.click()
    assert finestra.fonte_appoggi.currentData() == "eventi"
    menu.solo_appoggi.click()
    menu.caselle["fascia"].click()
    assert not linea.si_puo_com_era()
    menu.close()


def test_senza_contatti_gli_appoggi_accesi_si_possono_spegnere(finestra):
    analisi, linea = finestra.analisi, finestra.cursore
    for frame, _etichetta in EVENTI:
        analisi.indice = frame
        analisi.cancella_eventi_nel_frame()
    analisi.indice = 3
    analisi.aggiungi_evento("partenza")  # un evento c'è, ma non dice niente degli appoggi
    finestra._prendi_gli_appoggi("nessuna")
    finestra._aggiorna()
    linea.cosa_vedere.click()
    menu = linea.riquadro
    assert not menu.caselle["appoggi"].isEnabled() and menu.note["appoggi"].text() == "nessuno segnato"
    menu.close()
    finestra._accendi_gli_appoggi()
    assert finestra.fonte_appoggi.currentData() == "eventi"  # di IMU non ce ne sono
    linea.cosa_vedere.click()
    menu = linea.riquadro
    assert menu.caselle["appoggi"].isEnabled() and menu.caselle["appoggi"].isChecked()
    menu.caselle["appoggi"].click()
    assert "appoggi" in linea.nascoste or linea.fonte_appoggi == "nessuna"
    menu.close()
