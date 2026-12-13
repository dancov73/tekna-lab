"""Il video rallentato a piacere: una velocità per tutto quando si esporta (tavola AV1), la velocità che si
vuole per ogni pezzo nel montaggio (tavola AV2). Video inventati."""

import os

import av
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QLocale, QPoint, QPointF, QSettings, Qt, QTimer
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tva_app.controllo import Analisi
from tva_app.esportazione import DialogoEsportaVideo, Esportatore, OpzioniVideo
from tva_app.finestra import Finestra
from tva_app.grafici import FINESTRE
from tva_app.impostazioni import decimale
from tva_app.montaggio import PannelloMontaggio
from tva_app.velocita import (
    PASSI_DEL_CURSORE,
    NumeroCorto,
    SceltaVelocita,
    _cursore_di,
    _dal_cursore,
    durata_in_parole,
    percento,
    scritta,
)
from tva_core import Montaggio, Pezzo


@pytest.fixture(scope="module")
def applicazione(tmp_path_factory):
    applicazione = QApplication.instance() or QApplication([])
    QApplication.setOrganizationName("tva-test")
    QSettings.setPath(
        QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path_factory.mktemp("qt"))
    )
    return applicazione


@pytest.fixture(autouse=True)
def impostazioni_vuote(applicazione):
    QSettings().clear()


def test_come_si_legge_una_velocita():
    assert [scritta(v) for v in (1.0, 0.5, 0.25, 0.125, 1 / 16)] == ["1×", "½×", "¼×", "⅛×", "1/16×"]
    assert [scritta(v) for v in (0.2, 0.185, 0.02, 0.1 * 0.5, 2.0)] == ["20%", "18,5%", "2%", "5%", "2×"]
    assert percento(0.125) == "12,5%"
    assert [durata_in_parole(s) for s in (4.6, 99.9, 100)] == ["4,6 s", "99,9 s", "1 min 40 s"]
    assert [durata_in_parole(s) for s in (320, 600)] == ["5 min 20 s", "10 min"]


def test_il_cursore_va_dal_due_al_cento_e_cade_sulle_velocita_di_sempre(applicazione):
    assert _dal_cursore(0) == 0.02 and _dal_cursore(PASSI_DEL_CURSORE) == 1.0
    assert all(_dal_cursore(_cursore_di(v)) == v for v in (1.0, 0.5, 0.25, 0.125, 1 / 16, 0.2, 0.03))
    assert _dal_cursore(_cursore_di(0.125) + 7) == 0.125
    scelta = SceltaVelocita()
    dette, in_corso = [], []
    scelta.cambiata.connect(dette.append)
    scelta.in_corso.connect(in_corso.append)
    scelta.imposta(0.2)
    assert (
        dette == []
        and scelta.numero.value() == 20
        and not any(p.isChecked() for p in scelta.pulsanti.values())
    )
    scelta.pulsanti[0.25].click()
    assert dette == [0.25] and scelta.numero.text() == "25" and scelta.pulsanti[0.25].isChecked()
    scelta.numero.setValue(12.5)
    assert dette == [0.25, 0.125] and scelta.pulsanti[0.125].isChecked()
    # Trascinando si vede la velocità; vale quando si lascia.
    scelta.cursore.setSliderDown(True)
    scelta.cursore.setSliderPosition(_cursore_di(0.4))
    assert in_corso == [0.4] and dette == [0.25, 0.125] and scelta.numero.value() == 40
    scelta.cursore.setSliderDown(False)
    assert dette[-1] == 0.4


def test_tutto_il_video_alla_velocita_scelta(applicazione, video_di_prova, cache, tmp_path):
    analisi = Analisi.da_video(video_di_prova, **cache)  # 30 fotogrammi in un secondo
    montaggio = Montaggio((Pezzo(0.0, 0.5, velocita=0.5), Pezzo(0.5, 0.5, fermo_s=0.4), Pezzo(0.5, 1.0)))
    esportatore = Esportatore(analisi, montaggio, OpzioniVideo(fps=30, velocita=0.2), None)
    # Mezzo secondo al 10%, il fermo com'era, mezzo secondo al 20%.
    assert len(esportatore) == 150 + 12 + 75
    camera = esportatore.camere[analisi.id_video]
    visti = [camera.frame_al(t) for _i, t in esportatore.uscite]
    assert set(visti) == set(range(30)) and visti == sorted(visti)  # tutti i fotogrammi veri, in ordine
    percorso = tmp_path / "lento.mp4"
    assert esportatore.scrivi(percorso)
    esportatore.chiudi()
    with av.open(str(percorso)) as contenitore:
        assert sum(1 for _ in contenitore.decode(video=0)) == 237
    assert analisi.montaggio.durata_s == pytest.approx(1.0, abs=0.05)  # il montaggio della sessione no


def test_alla_soglia_si_vedono_tutti_i_fotogrammi_veri(applicazione, tmp_path):
    """A 240 al secondo, in un video a 30: al 12,5% un fotogramma vero per ogni fotogramma del video. La
    sessione comincia mezzo fotogramma prima del primo: lui resta due volte, l'ultimo può mancare."""
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location("finti_lento", Path(__file__).with_name("conftest.py"))
    finti = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(finti)
    video = finti.genera_video(tmp_path / "a.mov", [i * 375 for i in range(48)], larghezza=160, altezza=90)
    analisi = Analisi.da_video(video, cartella_cache=tmp_path / "cache")
    assert analisi.fps_della_ripresa() == pytest.approx(240, abs=0.01)
    esportatore = Esportatore(analisi, analisi.montaggio, OpzioniVideo(fps=30, velocita=0.125), None)
    camera = esportatore.camere[analisi.id_video]
    visti = [camera.frame_al(t) for _i, t in esportatore.uscite]
    esportatore.chiudi()
    assert visti == [0, *range(len(visti) - 1)] and len(visti) == 48


def test_la_finestra_dice_quanto_dura_e_ricorda(applicazione):
    montaggio = Montaggio((Pezzo(0.0, 4.6),))
    dialogo = DialogoEsportaVideo("1 pezzo", False, montaggio=montaggio, ripresa_fps=240.0)
    assert dialogo.opzioni().velocita == 1.0
    assert "Il video dura 4,6 s" in dialogo.durata.text() and "invece" not in dialogo.durata.text()
    dialogo.velocita_video.numero.setValue(20)
    testo = dialogo.durata.text()
    assert "Il video dura 23,0 s</b> invece di 4,6 s" in testo
    assert "Ripreso a 240 fotogrammi al secondo: dal 12,5% in giù si vedono tutti" in testo
    dialogo.fps.setCurrentIndex(dialogo.fps.findData(60))
    assert "dal 25% in giù" in dialogo.durata.text()
    assert dialogo.opzioni().velocita == 0.2
    dialogo._ricorda()
    a_pezzi = Montaggio((Pezzo(0.0, 1.0), Pezzo(1.0, 1.0, fermo_s=2.0), Pezzo(1.0, 2.0, velocita=0.5)))
    altro = DialogoEsportaVideo("3 pezzi", False, montaggio=a_pezzi, ripresa_fps=30.0)
    assert altro.opzioni().velocita == 0.2  # l'ultima scelta
    testo = altro.durata.text()
    assert "17,0 s</b> invece di 5,0 s" in testo and "rallentano ancora" in testo
    assert (
        "fermi immagine durano quanto prima" in testo and "fotogrammi al secondo: si vedono tutti;" in testo
    )
    assert not DialogoEsportaVideo("1 pezzo", False).durata.isVisibleTo(None)


@pytest.fixture
def pannello(applicazione, video_di_prova, cache):
    """Il pannello del montaggio da solo, su un secondo di video diviso in tre pezzi e un fermo."""
    analisi = Analisi.da_video(video_di_prova, **cache)
    pannello = PannelloMontaggio(analisi)
    storia = []

    def cambia(montaggio):
        storia.append(montaggio)
        analisi.imposta_montaggio(montaggio)

    pannello.al_cambia = cambia
    pannello.al_vai = lambda t, _camera: analisi.vai(analisi.indice_dai_secondi_sessione(t))
    fine = analisi.estremi_sessione()[1]
    pannello.cambia(
        Montaggio((Pezzo(0.0, 0.2), Pezzo(0.2, 0.6), Pezzo(0.6, 0.6, fermo_s=2.0), Pezzo(0.6, fine)))
    )
    pannello.storia = storia
    pannello.resize(1300, 300)
    pannello.show()
    QApplication.processEvents()
    yield pannello
    pannello.close()


def test_la_velocita_del_pezzo_scelto(pannello):
    analisi = pannello.analisi
    altezza = pannello.sizeHint().height()
    assert not pannello.velocita.isVisible() and "Scegli un pezzo" in pannello.titolo_del_pezzo.text()
    pannello.scegli(1)
    assert pannello.velocita.isVisible() and pannello.sizeHint().height() == altezza  # niente salti
    pannello.velocita.numero.setValue(20)
    assert [p.velocita for p in analisi.montaggio.pezzi] == [1.0, 0.2, 1.0, 1.0]
    assert pannello.durata_pezzo.value() == pytest.approx(2.0)
    # «Oppure dura»: la velocità si calcola da sola, e resta fra il 2 e il 100%.
    pannello.durata_pezzo.setValue(1.6)
    assert analisi.montaggio.pezzi[1].velocita == pytest.approx(0.25)
    assert pannello.velocita.pulsanti[0.25].isChecked()
    pannello.durata_pezzo.setValue(0.01)
    assert analisi.montaggio.pezzi[1].velocita == 1.0 and pannello.durata_pezzo.value() == pytest.approx(0.4)
    pannello.durata_pezzo.setValue(1000)
    assert analisi.montaggio.pezzi[1].velocita == pytest.approx(0.02)
    # «A tutti i pezzi»: il fermo resta com'era.
    pannello.velocita.numero.setValue(50)
    assert pannello.a_tutti.isEnabled()
    pannello.a_tutti.click()
    assert [p.velocita for p in analisi.montaggio.pezzi] == [0.5, 0.5, 1.0, 0.5]
    assert analisi.montaggio.pezzi[2].fermo_s == 2.0 and not pannello.a_tutti.isEnabled()
    assert pannello.riassunto.text().startswith("4 pezzi · nel video ")
    pannello.scegli(2)  # il fermo: la sua durata, non la velocità
    assert pannello.durata_fermo.isVisible() and not pannello.velocita.isVisible()


def test_trascinando_il_cursore_il_montaggio_cambia_solo_alla_fine(pannello):
    pannello.scegli(1)
    volte = len(pannello.storia)
    cursore = pannello.velocita.cursore
    cursore.setSliderDown(True)
    for velocita in (0.6, 0.4, 0.3):
        cursore.setSliderPosition(_cursore_di(velocita))
    assert len(pannello.storia) == volte  # un passo solo da annullare
    assert pannello.traccia.montaggio.pezzi[1].velocita == 0.3  # ma la corsia «nel video» si muove
    assert pannello.durata_pezzo.value() == pytest.approx(0.4 / 0.3, abs=0.01)
    cursore.setSliderDown(False)
    assert len(pannello.storia) == volte + 1 and pannello.analisi.montaggio.pezzi[1].velocita == 0.3
    assert pannello.traccia._anteprima is None


def test_la_corsia_nel_video(pannello):
    """Quanto posto prende ogni pezzo nel video finito; un clic sceglie il pezzo e va al suo istante."""
    analisi, traccia = pannello.analisi, pannello.traccia
    pannello.scegli(1)
    pannello.velocita.numero.setValue(20)
    durate = analisi.montaggio.durate
    posti = traccia._posti_nel_video()
    larghezze = [b - a for a, b in posti]
    assert larghezze == pytest.approx([d / sum(durate) * sum(larghezze) for d in durate])
    y = round(traccia._y_corsie()[("video", "")][0] + 8)
    assert traccia.corsie()[-1][0] == "video" and y < traccia.height()
    meta = posti[1][0] + (posti[1][1] - posti[1][0]) / 2
    assert traccia.nel_video(meta) == (1, pytest.approx(0.4))
    pannello.scegli(0)
    QTest.mouseClick(traccia, Qt.MouseButton.LeftButton, pos=QPoint(round(meta), y))
    assert pannello.scelto == 1 and analisi.indice == 12
    QTest.mouseClick(
        traccia, Qt.MouseButton.LeftButton, pos=QPoint(round((posti[2][0] + posti[2][1]) / 2), y)
    )
    assert pannello.scelto == 2 and analisi.montaggio.pezzi[2].fermo
    # Con la lama si taglia anche lì, nell'istante che si vede in quel punto del video.
    pannello.lama.setChecked(True)
    QTest.mouseClick(traccia, Qt.MouseButton.LeftButton, pos=QPoint(round(meta), y))
    assert len(analisi.montaggio.pezzi) == 5
    assert analisi.montaggio.pezzi[1].fine_s == pytest.approx(0.4, abs=0.01)
    traccia.grab()


def test_nel_menu_anche_la_velocita_scritta_a_mano(pannello):
    pannello.scegli(1)
    pannello.velocita.numero.setValue(20)
    voci = {a.text(): a for a in pannello.menu(0.4).actions()}
    velocita = {a.text(): a for a in voci["Velocità"].menu().actions()}
    assert list(velocita) == ["1×", "½×", "¼×", "⅛×", "20%"] and velocita["20%"].isChecked()


# ----------------------------------------------------------------------- i numeri scritti a mano


def _scrivi(campo, testo, invio=False):
    """Come con la tastiera: si sceglie il numero e si scrive sopra."""
    campo.setFocus()
    campo.lineEdit().selectAll()
    QTest.keyClicks(campo, testo)
    if invio:
        QTest.keyClick(campo, Qt.Key.Key_Return)


def _velocita(analisi):
    return [p.velocita for p in analisi.montaggio.pezzi]


def _clic(traccia, corsia, x):
    y = traccia._y_corsie()[corsia][0] + 8
    QTest.mouseClick(traccia, Qt.MouseButton.LeftButton, pos=QPoint(round(x), round(y)))


@pytest.mark.parametrize("lingua", [QLocale.Language.Italian, QLocale.Language.English])
def test_il_numero_si_scrive_con_il_punto_o_con_la_virgola(applicazione, lingua):
    campo = NumeroCorto()
    campo.setLocale(QLocale(lingua))
    campo.setRange(0.0, 100.0)
    for testo in ("2.5", "2,5"):
        campo.setValue(0.0)
        _scrivi(campo, testo, invio=True)
        assert campo.value() == 2.5
    assert campo.text() == ("2,5" if lingua == QLocale.Language.Italian else "2.5")


def test_la_rotella_sposta_di_un_punto(applicazione):
    scelta = SceltaVelocita()
    scelta.resize(500, 30)
    scelta.show()
    dette = []
    scelta.cambiata.connect(dette.append)

    def gira(scatti):
        centro = QPointF(scelta.cursore.rect().center())
        evento = QWheelEvent(
            centro, scelta.cursore.mapToGlobal(centro), QPoint(), QPoint(0, 120 * scatti),
            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False,
        )  # fmt: skip
        QApplication.sendEvent(scelta.cursore, evento)

    gira(1)  # in cima: non cambia niente, e non lo dice a nessuno
    assert scelta.valore == 1.0 and dette == []
    for _ in range(3):
        gira(-1)
    assert dette == [0.99, 0.98, 0.97] and scelta.numero.value() == 97
    scelta.imposta(0.03)
    gira(-5)
    assert scelta.valore == 0.02 and dette[-1] == 0.02
    scelta.close()


def test_il_numero_scritto_vale_anche_senza_invio(pannello):
    """I pulsanti e le corsie non prendono la tastiera: il numero si conferma quando li si usa."""
    analisi, traccia = pannello.analisi, pannello.traccia
    pannello.scegli(1)
    assert not pannello.a_tutti.isEnabled()
    _scrivi(pannello.velocita.numero, "20")
    assert _velocita(analisi) == [1.0, 1.0, 1.0, 1.0] and pannello.a_tutti.isEnabled()
    QTest.mouseClick(pannello.a_tutti, Qt.MouseButton.LeftButton)
    assert _velocita(analisi) == [0.2, 0.2, 1.0, 0.2]
    # Un altro pezzo: vale per quello di prima, e la tastiera torna al video.
    pannello.scegli(1)
    _scrivi(pannello.velocita.numero, "50")
    _clic(traccia, ("pezzi", ""), traccia.x(0.1))
    assert pannello.scelto == 0 and _velocita(analisi) == [0.2, 0.5, 1.0, 0.2]
    assert not pannello.velocita.numero.hasFocus()
    _scrivi(pannello.durata_pezzo, "0.4")
    _clic(traccia, ("pezzi", ""), traccia.x(0.4))
    assert pannello.scelto == 1 and _velocita(analisi)[0] == pytest.approx(0.5)
    pannello.scegli(2)
    _scrivi(pannello.durata_fermo, "3")
    _clic(traccia, ("pezzi", ""), traccia.x(0.4))
    assert analisi.montaggio.pezzi[2].fermo_s == 3.0


def test_oppure_dura_al_minimo_e_il_tempo_vero(pannello):
    """Il campo è al centesimo di secondo: in fondo c'è 1×, non 99,43%."""
    analisi = pannello.analisi
    for lungo in (0.4375, 0.0042, 0.123):
        pannello.cambia(Montaggio((Pezzo(0.0, lungo, velocita=0.5), Pezzo(0.5, 0.9))))
        pannello.scegli(0)
        campo = pannello.durata_pezzo
        assert campo.minimum() > 0
        campo.setValue(campo.maximum())
        assert _velocita(analisi)[0] == 0.02
        campo.setValue(campo.minimum())
        assert _velocita(analisi)[0] == 1.0 and pannello.velocita.pulsanti[1.0].isChecked()


def test_se_la_finestra_si_aggiorna_il_cursore_resta_sotto_il_dito(pannello):
    """Lo scheletro che finisce mentre si trascina fa aggiornare tutto: la velocità scelta non si perde."""
    pannello.scegli(1)
    cursore = pannello.velocita.cursore
    cursore.setSliderDown(True)
    cursore.setSliderPosition(_cursore_di(0.3))
    pannello.aggiorna()
    assert pannello.velocita.numero.value() == 30
    assert pannello.durata_pezzo.value() == pytest.approx(0.4 / 0.3, abs=0.01)
    cursore.setSliderDown(False)
    assert pannello.analisi.montaggio.pezzi[1].velocita == 0.3


def test_la_lama_nel_video_taglia_dove_si_clicca(pannello):
    """Vicino a un evento è a pochi punti dello schermo in quella corsia, che dove è rallentato è larga."""
    analisi, traccia = pannello.analisi, pannello.traccia
    analisi.indice = 12  # a 0,4 s
    analisi.aggiungi_evento("contatto dx")
    evento = float(analisi.secondi_dei_frame()[12])
    pannello.scegli(1)
    pannello.velocita.numero.setValue(10)
    intero = analisi.montaggio

    def taglia(t):
        analisi.imposta_montaggio(intero)
        pannello.aggiorna()
        pannello.lama.setChecked(True)
        a, b = traccia._posti_nel_video()[1]
        _clic(traccia, ("video", ""), a + (t - 0.2) / 0.4 * (b - a))
        assert len(analisi.montaggio.pezzi) == 5
        return analisi.montaggio.pezzi[1].fine_s, 0.4 / (b - a)

    for t in (0.22, 0.3, 0.37, 0.45, 0.58):
        tagliato, punto = taglia(t)
        assert tagliato == pytest.approx(t, abs=1.5 * punto)
    _tagliato, punto = taglia(0.3)
    assert taglia(evento + 5 * punto)[0] == evento  # a cinque punti dall'evento ci cade sopra


# ----------------------------------------------------------------------- nella finestra


@pytest.fixture
def finestra(applicazione, video_di_prova, cache, tmp_path):
    analisi = Analisi.da_video(video_di_prova, **cache)
    fine = analisi.estremi_sessione()[1]
    analisi.imposta_montaggio(
        Montaggio((Pezzo(0.0, 0.3), Pezzo(0.3, 0.3, fermo_s=2.0), Pezzo(0.3, 0.6), Pezzo(0.6, fine)))
    )
    analisi.modificata = False
    QSettings().setValue("vista/montaggio", True)
    finestra = Finestra(analisi, cartella_proxy=tmp_path / "proxy")
    finestra.resize(1400, 900)
    finestra.show()
    finestra.activateWindow()
    QTest.qWait(50)
    finestra.ora = 100.0
    finestra.orologio = lambda: finestra.ora
    yield finestra
    finestra._ferma_anteprima()
    finestra.analisi.modificata = False
    finestra.close()


def test_dopo_invio_la_tastiera_torna_al_video(finestra):
    pannello = finestra.pannello_montaggio
    pannello.scegli(2)
    numero = pannello.velocita.numero
    QTest.mouseClick(numero.lineEdit(), Qt.MouseButton.LeftButton)
    assert numero.hasFocus()  # cliccato per scriverci, resta lì
    QTest.mouseClick(numero, Qt.MouseButton.LeftButton, pos=QPoint(numero.width() - 5, numero.height() - 5))
    assert numero.value() == 99 and not numero.hasFocus()  # la freccetta no
    _scrivi(pannello.velocita.numero, "20", invio=True)
    assert _velocita(finestra.analisi)[2] == 0.2 and not pannello.velocita.numero.hasFocus()
    _scrivi(pannello.durata_pezzo, "0,6", invio=True)
    assert _velocita(finestra.analisi)[2] == pytest.approx(0.5) and not pannello.durata_pezzo.hasFocus()


def test_esportazione_e_salvataggio_prendono_il_numero_scritto(finestra, monkeypatch):
    analisi, pannello = finestra.analisi, finestra.pannello_montaggio
    pannello.scegli(2)
    _scrivi(pannello.velocita.numero, "20")
    visti = []

    def guarda():
        dialogo = QApplication.activeModalWidget()
        visti.append(dialogo.montaggio.pezzi[2].velocita)
        dialogo.reject()

    QTimer.singleShot(100, guarda)
    finestra._esporta_video()
    assert visti == [0.2]
    _scrivi(pannello.velocita.numero, "40")
    finestra._conferma_ripresa()  # prima di salvare, di chiudere, di annullare
    assert _velocita(analisi)[2] == 0.4
    _scrivi(pannello.velocita.numero, "10")
    finestra._anteprima_montaggio()
    assert finestra._anteprima[0].pezzi[2].velocita == 0.1


def test_l_anteprima_segue_il_montaggio_e_attraversa_il_fermo(finestra):
    analisi, pannello = finestra.analisi, finestra.pannello_montaggio
    finestra._vai(0)
    finestra._anteprima_montaggio()
    for passati in (0.5, 1.0, 1.9):
        finestra.ora = 100.0 + passati
        finestra._passo_anteprima()
        assert pannello.traccia.tempo_in_anteprima == pytest.approx(passati, abs=0.02)  # anche nel fermo
    finestra.ora = 102.45  # dentro il terzo pezzo, da 2,3 s: si vede l'istante 0,45
    finestra._passo_anteprima()
    _pezzo, istante = analisi.montaggio.tempo_sessione_al(2.45)
    pannello.scegli(2)
    pannello.velocita.pulsanti[0.5].click()  # provata mentre gira: continua da lì, più piano
    montaggio, partenza, avvio = finestra._anteprima
    assert montaggio == analisi.montaggio and avvio == finestra.ora
    assert montaggio.tempo_sessione_al(partenza) == (2, pytest.approx(istante))
    finestra._ferma_anteprima()
    assert pannello.traccia.tempo_in_anteprima is None


# ----------------------------------------------------------------------- il dialogo


def test_nel_dialogo_la_durata_si_vede_mentre_si_scrive(applicazione):
    a_pezzi = Montaggio((Pezzo(0.0, 1.0), Pezzo(1.0, 1.0, fermo_s=2.0), Pezzo(1.0, 2.0, velocita=0.5)))
    dialogo = DialogoEsportaVideo("3 pezzi", False, montaggio=a_pezzi, ripresa_fps=240.0)
    dialogo.show()
    QApplication.processEvents()
    chiusi = []
    dialogo.finished.connect(chiusi.append)
    numero = dialogo.velocita_video.numero
    _scrivi(numero, "20")
    assert "Il video dura 17,0 s" in dialogo.durata.text()
    # Invio conferma il numero, non anche il dialogo; e tutte le righe ci stanno.
    QTest.keyClick(numero, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert chiusi == [] and dialogo.isVisible() and dialogo.velocita_video.valore == 0.2
    assert dialogo.durata.text().count("<br>") == 3
    assert dialogo.durata.height() >= dialogo.durata.heightForWidth(dialogo.durata.width())
    _scrivi(numero, "30")
    dialogo._ricorda()  # «Scegli il file…» senza Invio
    assert dialogo.opzioni().velocita == 0.3
    dialogo.close()


@pytest.mark.parametrize("velocita", [1.0, 0.125, 0.02])
def test_le_immagini_chiave_arrivano_quando_arriva_l_evento(applicazione, video_di_prova, cache, velocita):
    analisi = Analisi.da_video(video_di_prova, **cache)
    for frame, etichetta in ((10, "contatto dx"), (20, "contatto sx"), (29, "partenza")):
        analisi.indice = frame
        analisi.aggiungi_evento(etichetta)
        analisi.scambia_nella_fascia(frame)
    opzioni = OpzioniVideo(fps=30, velocita=velocita, fascia=True)
    esportatore = Esportatore(analisi, analisi.montaggio, opzioni, None)
    camera = esportatore.camere[analisi.id_video]
    chiavi = [c.frame for c in esportatore.immagini_chiave]
    assert chiavi == [10, 20, 29]
    for chiave, arrivo in zip(chiavi, esportatore._arrivi, strict=True):
        visto = camera.frame_al(esportatore.uscite[arrivo][1])
        assert visto in (chiave - 1, chiave)  # al più il fotogramma del video appena prima
        si_vede = [k for k, (_i, t) in enumerate(esportatore.uscite) if camera.frame_al(t) == chiave]
        if si_vede:  # l'ultimo fotogramma, al tempo vero, può restare fuori
            assert si_vede[0] - arrivo <= 1
    esportatore.chiudi()


def test_i_decimali_ricordati_tornano_come_erano(applicazione):
    """Riaprendo il programma il numero arriva dal file come testo: «type=float» di Qt ne leggeva sette cifre,
    e la finestra dei grafici da 0,1 s non si riconosceva più."""
    QSettings().setValue("prove/decimale", "0.1")
    assert decimale("prove/decimale", 1.0) == 0.1 and 0.1 in FINESTRE
    QSettings().setValue("prove/decimale", "boh")
    assert decimale("prove/decimale", 1.0) == 1.0
    QSettings().remove("prove/decimale")
    assert decimale("prove/decimale", 0.125) == 0.125
