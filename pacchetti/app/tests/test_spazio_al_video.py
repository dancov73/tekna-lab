"""Spazio al video: lo zoom a passi piccoli (rotella, due dita, + e −), «segui l'atleta», la barra
spaziatrice che sposta l'immagine, la striscia che apre e chiude i pezzi della finestra, gli strati
«Sul video» e la vista 3D nel video esportato. Solo video e dati inventati."""

import os
import time

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QSettings, Qt
from PySide6.QtGui import QColor, QImage, QNativeGestureEvent, QPointingDevice, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit

from tva_app import pannelli
from tva_app.controllo import Analisi
from tva_app.esportazione import DialogoEsportaVideo, Esportatore, OpzioniVideo
from tva_app.finestra import Finestra
from tva_app.pannelli import STRATI, scambia_tutto, scritta_sul_video
from tva_app.vista import PASSO_ZOOM, PASSO_ZOOM_TASTI
from tva_core import Montaggio, Pezzo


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
def finestra(applicazione, video_di_prova, cache, tmp_path):
    QSettings().setValue("vista/passo", "segna")
    finestra = Finestra(Analisi.da_video(video_di_prova, **cache), cartella_proxy=tmp_path / "proxy")
    finestra.resize(1200, 700)
    finestra.show()
    finestra.activateWindow()
    assert QTest.qWaitForWindowActive(finestra)
    assert _attendi(lambda: finestra.vista.tap_possibile)
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def _rotella(vista, scatti: float, ctrl: bool = True) -> None:
    centro = QPointF(vista.width() / 2, vista.height() / 2)
    evento = QWheelEvent(
        centro, vista.mapToGlobal(centro), QPoint(), QPoint(0, round(120 * scatti)),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.ControlModifier if ctrl else Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase, False,
    )  # fmt: skip
    QApplication.sendEvent(vista, evento)


def _pizzico(vista, valore: float) -> None:
    centro = QPointF(vista.width() / 2, vista.height() / 2)
    evento = QNativeGestureEvent(
        Qt.NativeGestureType.ZoomNativeGesture, QPointingDevice.primaryPointingDevice(), 2, centro, centro,
        vista.mapToGlobal(centro), valore, QPointF(),
    )  # fmt: skip
    QApplication.sendEvent(vista, evento)


# --------------------------------------------------------------------------- lo zoom


def test_lo_zoom_va_a_passi_piccoli_con_la_rotella_le_dita_e_i_tasti(finestra):
    vista = finestra.vista
    assert vista.percentuale.text() == f"{vista.percentuale_di_zoom()}%"
    intera = vista.percentuale_di_zoom()
    esatta = vista._adattamento().scala * 100  # non arrotondata: si arrotonda solo alla fine
    _rotella(vista, 1)  # uno scatto di rotella con Ctrl
    assert vista.inquadratura.zoom == pytest.approx(PASSO_ZOOM)
    _rotella(vista, 0.25)  # il trackpad manda pezzi di scatto: lo zoom segue le dita
    assert vista.inquadratura.zoom == pytest.approx(PASSO_ZOOM**1.25)
    _pizzico(vista, 0.5)  # le due dita che si allargano
    assert vista.inquadratura.zoom == pytest.approx(PASSO_ZOOM**1.25 * 1.5)
    assert vista.percentuale.text() == f"{round(esatta * vista.inquadratura.zoom)}%"

    vista.azzera_zoom()
    QTest.keyClick(finestra, Qt.Key.Key_Plus)
    assert vista.inquadratura.zoom == pytest.approx(PASSO_ZOOM_TASTI)
    QTest.keyClick(finestra, Qt.Key.Key_Equal)  # sulla tastiera italiana + è con Maiusc: va anche =
    assert vista.inquadratura.zoom == pytest.approx(PASSO_ZOOM_TASTI**2)
    QTest.keyClick(finestra, Qt.Key.Key_Minus)
    assert vista.inquadratura.zoom == pytest.approx(PASSO_ZOOM_TASTI)
    # Un clic sulla percentuale: un pixel del video su uno dello schermo, se l'intero non è già più grande
    # (il video inventato è piccolo: intero è già sopra il 100%).
    vista.percentuale.click()
    assert vista.percentuale.text() == f"{max(100, intera)}%" and intera > 100
    QTest.keyClick(finestra, Qt.Key.Key_0)
    assert vista.inquadratura.zoom == 1.0 and vista.percentuale.text() == f"{intera}%"
    _rotella(vista, 1, ctrl=False)  # senza Ctrl la rotella scorre i fotogrammi, come prima
    assert vista.inquadratura.zoom == 1.0


def test_segui_l_atleta_lo_tiene_al_centro(finestra):
    vista, analisi = finestra.vista, finestra.analisi
    for indice, x in ((0, 60.0), (5, 250.0)):  # l'atleta inventato: una caviglia che va da sinistra a destra
        finestra._vai(indice)
        analisi.punto_corrente = "caviglia dx"
        analisi.tocca(x, 90.0)
    finestra._vai(0)
    vista.zooma_al_centro(3.0)  # ingrandita, qualunque sia la misura della vista
    assert not vista.pulsante_segui.isChecked()
    vista.pulsante_segui.click()
    assert vista.segui and QSettings().value(pannelli.CHIAVE_SEGUI, type=bool)
    assert vista.inquadratura.centro == pytest.approx((60.0, 90.0))
    finestra._vai(5)
    assert _attendi(lambda: vista.indice_immagine == 5)
    assert vista.inquadratura.centro == pytest.approx((250.0, 90.0))

    # Chi sposta l'immagine a mano decide lui dove guardare: «segui» si spegne.
    centro = QPoint(vista.width() // 2, vista.height() // 2)
    QTest.mousePress(vista, Qt.MouseButton.RightButton, pos=centro)
    QTest.mouseMove(vista, centro + QPoint(30, 0))
    QTest.mouseRelease(vista, Qt.MouseButton.RightButton, pos=centro + QPoint(30, 0))
    assert not vista.segui and not vista.pulsante_segui.isChecked()
    assert not QSettings().value(pannelli.CHIAVE_SEGUI, type=bool)


def test_la_barra_spaziatrice_tenuta_giu_sposta_l_immagine(finestra):
    vista = finestra.vista
    vista.zooma_al_centro(3.0)
    prima = vista.inquadratura.centro
    centro = QPoint(vista.width() // 2, vista.height() // 2)
    QTest.keyPress(vista, Qt.Key.Key_Space)
    assert vista.mano_di_passaggio and vista.cursor().shape() == Qt.CursorShape.OpenHandCursor
    QTest.mousePress(vista, Qt.MouseButton.LeftButton, pos=centro)
    QTest.mouseMove(vista, centro + QPoint(40, 20))
    QTest.mouseRelease(vista, Qt.MouseButton.LeftButton, pos=centro + QPoint(40, 20))
    QTest.keyRelease(vista, Qt.Key.Key_Space)
    assert vista.inquadratura.centro != prima  # l'immagine si è spostata
    assert finestra.analisi.punti_nel_frame() == []  # e il clic non ha messo un punto
    assert not finestra.riproduzione.attiva  # e lasciando la barra non parte il video
    assert not vista.mano_di_passaggio and vista.cursor().shape() == Qt.CursorShape.CrossCursor

    QTest.keyClick(vista, Qt.Key.Key_Space)  # premuta e lasciata: riproduce, come sempre
    assert finestra.riproduzione.attiva
    QTest.keyClick(vista, Qt.Key.Key_Space)
    assert not finestra.riproduzione.attiva

    # Con uno strumento di disegno: lasciato il tasto, l'immagine non resta attaccata al mouse.
    finestra._scegli_strumento("linea")
    QTest.keyPress(vista, Qt.Key.Key_Space)
    QTest.mousePress(vista, Qt.MouseButton.LeftButton, pos=centro)
    QTest.mouseMove(vista, centro + QPoint(-30, 0))
    QTest.mouseRelease(vista, Qt.MouseButton.LeftButton, pos=centro + QPoint(-30, 0))
    QTest.keyRelease(vista, Qt.Key.Key_Space)
    fermo = vista.inquadratura.centro
    QTest.mouseMove(vista, centro + QPoint(10, 10))
    assert vista._trascinamento is None and vista.inquadratura.centro == fermo
    assert finestra.analisi.sessione.disegni == {}  # e non si è disegnata una linea
    finestra._scegli_strumento("punti")

    # Lasciata con Ctrl giù, o con un'altra finestra davanti, la mano si spegne lo stesso.
    QTest.keyPress(vista, Qt.Key.Key_Space)
    QTest.keyRelease(vista, Qt.Key.Key_Space, Qt.KeyboardModifier.ControlModifier)
    assert not vista.mano_di_passaggio and not finestra.barra_spaziatrice.giu
    QTest.keyPress(vista, Qt.Key.Key_Space)
    QApplication.sendEvent(finestra, QEvent(QEvent.Type.WindowDeactivate))
    assert not vista.mano_di_passaggio and not finestra.riproduzione.attiva

    campo = QLineEdit(finestra.pannello_dei_passi)  # dove si scrive resta uno spazio
    campo.show()
    campo.setFocus()
    assert _attendi(campo.hasFocus)
    QTest.keyClicks(campo, " ")
    assert campo.text() == " " and not finestra.riproduzione.attiva


# --------------------------------------------------------------------------- la striscia


def test_la_striscia_apre_e_chiude_i_pezzi_e_se_li_ricorda(finestra):
    striscia = finestra.striscia
    assert striscia.isVisible() and striscia.width() == pannelli.LARGHEZZA_STRISCIA
    pannello, linea, strumenti = finestra.lati.widget(1), finestra.cursore, finestra.barra_strumenti
    assert pannello.isVisible() and linea.isVisible() and strumenti.isVisible()
    assert striscia.pulsanti["pannello"].isChecked() and striscia.pulsanti["linea"].isChecked()
    # Senza sensori, canali o modello: i grafici e la vista 3D non hanno niente da mostrare.
    assert not striscia.pulsanti["grafici"].isEnabled() and not striscia.pulsanti["3d"].isEnabled()
    assert "scheda Muscoli" in finestra.azioni_pezzi["3d"].toolTip()

    QTest.keyClick(finestra, Qt.Key.Key_F2)
    assert not pannello.isVisible() and not striscia.pulsanti["pannello"].isChecked()
    assert striscia.isVisible()  # la striscia resta: è da lì che si riapre
    striscia.pulsanti["linea"].click()
    assert not linea.isVisible()
    QTest.keyClick(finestra, Qt.Key.Key_F6)
    assert not strumenti.isVisible()
    assert pannelli.aperti() == {"grafici"}  # ricordato: anche la prossima volta si apre così

    QTest.keyClick(finestra, Qt.Key.Key_F2)
    QTest.keyClick(finestra, Qt.Key.Key_F4)
    assert pannello.isVisible() and linea.isVisible() and not strumenti.isVisible()

    # F10: solo il video; di nuovo F10, com'era.
    QTest.keyClick(finestra, Qt.Key.Key_F10)
    assert not pannello.isVisible() and not linea.isVisible() and pannelli.aperti() == set()
    assert "F10" in finestra.statusBar().currentMessage()
    QTest.keyClick(finestra, Qt.Key.Key_F10)
    assert pannello.isVisible() and linea.isVisible() and not strumenti.isVisible()
    assert pannelli.aperti() == {"pannello", "grafici", "linea"}

    # Lo schermo intero toglie il pannello, e l'interruttore lo dice; F2 lo apre anche lì, senza
    # cambiare la scelta di fuori. Tornando, il pannello è com'era.
    finestra._schermo_intero()
    assert not pannello.isVisible() and not striscia.pulsanti["pannello"].isChecked()
    QTest.keyClick(finestra, Qt.Key.Key_F2)
    assert pannello.isVisible() and striscia.pulsanti["pannello"].isChecked()
    QTest.keyClick(finestra, Qt.Key.Key_F2)
    finestra._schermo_intero()
    assert pannello.isVisible() and "pannello" in pannelli.aperti()
    QTest.keyClick(finestra, Qt.Key.Key_F2)
    finestra._schermo_intero()
    finestra._schermo_intero()
    assert not pannello.isVisible()

    # Aperti solo i grafici, che qui non hanno niente da mostrare: F10 non ha niente da chiudere, e
    # riapre quello che c'era prima.
    pannelli.ricorda_aperti({"grafici"})
    finestra._metti_i_pezzi()
    pannelli.ricorda_prima_del_solo_video({"pannello", "strumenti"})
    assert not striscia.pulsanti["grafici"].isChecked()  # spento: non si vede
    QTest.keyClick(finestra, Qt.Key.Key_F10)
    assert pannello.isVisible() and strumenti.isVisible() and not linea.isVisible()


def test_gli_strumenti_chiusi_restano_chiusi_con_la_scena_a_parte(finestra):
    QTest.keyClick(finestra, Qt.Key.Key_F6)
    assert not finestra.barra_strumenti.isVisible()
    finestra._stacca_scena(True)
    try:
        assert finestra.barra_strumenti.window() is finestra.finestra_scena
        assert finestra.barra_strumenti.isHidden() and not finestra.striscia.pulsanti["strumenti"].isChecked()
    finally:
        finestra._stacca_scena(False)
    assert finestra.barra_strumenti.window() is finestra and finestra.barra_strumenti.isHidden()
    QTest.keyClick(finestra, Qt.Key.Key_F6)
    assert finestra.barra_strumenti.isVisible()


# --------------------------------------------------------------------------- sul video


def test_gli_strati_si_spengono_uno_per_uno_o_tutti_insieme():
    tutti = {chiave for chiave, _, _ in STRATI}
    assert scritta_sul_video(set()) == "Sul video ▾"
    assert scritta_sul_video({"punti"}) == "Sul video · 1 spento ▾"
    assert scritta_sul_video({"punti", "misure"}) == "Sul video · 2 spenti ▾"
    assert scritta_sul_video(tutti) == "Sul video · tutto spento ▾"
    pannelli.ricorda_spenti({"disegni"})
    assert scambia_tutto({"disegni"}) == tutti  # O: via tutto, ricordando che i disegni erano spenti
    assert scambia_tutto(tutti) == {"disegni"}  # di nuovo O: com'era
    pannelli.ricorda_spenti_prima(tutti)
    assert scambia_tutto(tutti) == set()  # se prima era già tutto spento, si riaccende tutto


def _quanto_diverse(prima: QImage, dopo: QImage) -> int:
    uno, due = (i.convertToFormat(QImage.Format.Format_RGB32) for i in (prima, dopo))
    a = np.frombuffer(bytes(uno.constBits()), np.uint8)
    b = np.frombuffer(bytes(due.constBits()), np.uint8)
    return int(np.count_nonzero(a != b))


def test_sul_video_spegne_i_punti_e_tutto_con_i_tasti(finestra):
    vista, analisi = finestra.vista, finestra.analisi
    analisi.punto_corrente = "caviglia dx"
    analisi.tocca(160.0, 90.0)
    finestra._aggiorna()
    chip = vista.pulsante_sul_video
    assert chip.isVisible() and chip.text() == "Sul video ▾"
    con_i_punti = vista.grab().toImage()

    QTest.keyClick(finestra, Qt.Key.Key_1)
    assert vista.spenti == {"punti"} and pannelli.spenti() == {"punti"}
    assert chip.text() == "Sul video · 1 spento ▾" and not finestra.azioni_strati["punti"].isChecked()
    senza = vista.grab().toImage()
    assert _quanto_diverse(con_i_punti, senza) > 0  # il punto non si vede più

    # Con i punti spenti un clic non mette né sposta punti: si dice perché.
    adattamento = vista._adattamento()
    wx, wy = adattamento.a_widget(60.0, 40.0)
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=QPoint(round(wx), round(wy)))
    assert [(p.x, p.y) for p in analisi.punti_nel_frame()] == [(160.0, 90.0)]
    assert "tasto 1" in finestra.statusBar().currentMessage()
    assert vista.punto_sotto(QPointF(*adattamento.a_widget(160.0, 90.0))) is None  # non si prende

    QTest.keyClick(finestra, Qt.Key.Key_O)  # tutto spento
    assert vista.spenti == {chiave for chiave, _, _ in STRATI}
    assert chip.text() == "Sul video · tutto spento ▾"
    assert finestra.azione_tutto_sul_video.text() == "Riaccendi com'era"
    QTest.keyClick(finestra, Qt.Key.Key_O)  # com'era: solo i punti spenti
    assert vista.spenti == {"punti"}
    QTest.keyClick(finestra, Qt.Key.Key_1)
    assert vista.spenti == set() and chip.text() == "Sul video ▾"
    assert _quanto_diverse(con_i_punti, vista.grab().toImage()) == 0

    # Il menu «Sul video» ha gli stessi comandi, con i loro tasti.
    voci = [a.text() for a in finestra.menu_sul_video.actions() if not a.isSeparator()]
    verticale = "asse del baricentro (la verticale del centro di massa)"
    assert voci == ["Spegni tutto", *(nome for _, nome, _ in STRATI), verticale]
    assert chip.menu() is finestra.menu_sul_video


def test_i_punti_della_scena_vanno_con_le_linee_guida(finestra):
    """I riferimenti che definiscono i piani si spengono con il tasto 7, non con i punti del corpo."""
    vista, analisi = finestra.vista, finestra.analisi
    analisi.aggiungi_punto_libero("angolo della corsia", fisso=True)
    analisi.punto_corrente = "angolo della corsia"
    analisi.tocca(60.0, 120.0)
    analisi.punto_corrente = "caviglia dx"
    analisi.tocca(160.0, 90.0)
    finestra._aggiorna()
    adattamento = vista._adattamento()
    scena, corpo = (QPointF(*adattamento.a_widget(x, y)) for x, y in ((60.0, 120.0), (160.0, 90.0)))

    def intorno(centro: QPointF) -> QImage:
        return vista.grab(QRect(round(centro.x()) - 12, round(centro.y()) - 12, 24, 24)).toImage()

    scena_accesa, corpo_acceso = intorno(scena), intorno(corpo)
    QTest.keyClick(finestra, Qt.Key.Key_1)  # via i punti del corpo: quelli della scena restano
    assert _quanto_diverse(intorno(scena), scena_accesa) == 0
    assert _quanto_diverse(intorno(corpo), corpo_acceso) > 0
    assert vista.punto_sotto(scena) == "angolo della corsia" and vista.punto_sotto(corpo) is None
    assert vista._riferimento_sotto(scena) == "angolo della corsia"

    QTest.keyClick(finestra, Qt.Key.Key_1)
    QTest.keyClick(finestra, Qt.Key.Key_7)  # via le linee guida: restano quelli del corpo
    assert _quanto_diverse(intorno(scena), scena_accesa) > 0
    assert _quanto_diverse(intorno(corpo), corpo_acceso) == 0
    assert vista.punto_sotto(scena) is None and vista._riferimento_sotto(scena) is None
    assert vista.punto_sotto(corpo) == "caviglia dx"

    # Un punto della scena non si mette dove non si vede, e si dice quale tasto lo riaccende.
    analisi.punto_corrente = "angolo della corsia"
    wx, wy = adattamento.a_widget(250.0, 40.0)
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=QPoint(round(wx), round(wy)))
    assert "tasto 7" in finestra.statusBar().currentMessage()
    assert {(p.x, p.y) for p in analisi.punti_nel_frame()} == {(60.0, 120.0), (160.0, 90.0)}


def test_nel_video_esportato_gli_strati_spenti_non_ci_sono(finestra):
    analisi, vista = finestra.analisi, finestra.vista
    analisi.punto_corrente = "caviglia dx"
    analisi.tocca(160.0, 90.0)
    montaggio = Montaggio((Pezzo(0.0, 0.1),))

    def fotogramma(spenti: set[str]) -> QImage:
        vista.imposta_spenti(spenti)
        esportatore = Esportatore(analisi, montaggio, OpzioniVideo(fps=30), vista)
        try:
            assert all(v.spenti == spenti for v in esportatore._viste.values())
            return esportatore.immagine(0)
        finally:
            esportatore.chiudi()

    con, senza = fotogramma(set()), fotogramma({"punti"})
    assert _quanto_diverse(con, senza) > 0  # il punto c'è solo dove i punti sono accesi
    assert _quanto_diverse(senza, fotogramma({"punti", "eventi"})) == 0  # non c'erano eventi


# --------------------------------------------------------------------------- il video della vista 3D


def _rosso(frame: int, larghezza: int, altezza: int) -> QImage:
    immagine = QImage(larghezza, altezza, QImage.Format.Format_RGB32)
    immagine.fill(QColor(200, 0, 0))
    return immagine


def test_la_vista_3d_accanto_o_da_sola_nel_video_esportato(applicazione, video_di_prova, cache):
    analisi = Analisi.da_video(video_di_prova, **cache)  # 320×180
    montaggio = Montaggio((Pezzo(0.0, 0.2),))
    chiesti = []
    camera = analisi.id_video

    def disegna(frame, larghezza, altezza):
        chiesti.append((frame, larghezza, altezza))
        return _rosso(frame, larghezza, altezza)

    accanto = Esportatore(analisi, montaggio, OpzioniVideo(fps=30, vista_3d="accanto"), None, disegna, camera)
    assert accanto.dimensioni == (320 + 180, 180)  # a destra, alta quanto il video e larga quanto è alta
    immagine = accanto.immagine(0)
    assert immagine.pixelColor(320 + 90, 90) == QColor(200, 0, 0)
    assert immagine.pixelColor(160, 90) != QColor(200, 0, 0)  # a sinistra il video
    assert chiesti[-1][1:] == (180, 180)
    accanto.chiudi()

    sola = Esportatore(analisi, montaggio, OpzioniVideo(fps=30, vista_3d="sola"), None, disegna, camera)
    assert sola.dimensioni == (320, 180)
    assert sola.immagine(3).pixelColor(160, 90) == QColor(200, 0, 0)
    assert chiesti[-1] == (sola.camere[camera].frame_al(sola.uscite[3][1]), 320, 180)
    assert sola._chiave(3) != sola._chiave(4)  # ogni fotogramma il suo modello
    sola.chiudi()

    # Nel ralenti lo stesso fotogramma si ripete, e il modello con lui: si disegna una volta sola.
    lento = Montaggio((Pezzo(0.0, 0.2, velocita=0.25),))
    ralenti = Esportatore(analisi, lento, OpzioniVideo(fps=30, vista_3d="sola"), None, disegna, camera)
    assert ralenti._chiave(0) == ralenti._chiave(1)
    ralenti.chiudi()

    senza = Esportatore(analisi, montaggio, OpzioniVideo(fps=30, vista_3d="accanto"), None, None)
    assert senza.dimensioni == (320, 180) and senza.vista_3d == "niente"  # senza modello niente 3D
    senza.chiudi()


def test_il_dialogo_propone_la_vista_3d_solo_con_il_modello(applicazione):
    senza = DialogoEsportaVideo("1 pezzo · 1,0 s", False)
    assert not senza.vista_3d.isEnabled() and senza.opzioni().vista_3d == "niente"
    con = DialogoEsportaVideo("1 pezzo · 1,0 s", False, con_il_3d=True, vista_3d="sola")
    assert con.vista_3d.isEnabled() and con.opzioni().vista_3d == "sola"
    con._ricorda()  # dal pulsante del riquadro 3D: «da sola» non diventa la scelta di sempre
    assert DialogoEsportaVideo("", False, con_il_3d=True).opzioni().vista_3d == "niente"
    scelta = DialogoEsportaVideo("", False, con_il_3d=True)
    scelta.vista_3d.setCurrentIndex(scelta.vista_3d.findData("accanto"))
    scelta._ricorda()
    assert DialogoEsportaVideo("", False, con_il_3d=True).opzioni().vista_3d == "accanto"
    QSettings().remove("esportazione/vista3d")
