"""Prova di fumo dell'interfaccia, senza schermo (piattaforma Qt "offscreen")."""

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tva_app.controllo import Analisi
from tva_app.decodifica import ORIGINALE
from tva_app.finestra import Finestra
from tva_app.lingua_qt import proposto


@pytest.fixture(scope="module")
def applicazione(tmp_path_factory):
    applicazione = QApplication.instance() or QApplication([])
    # Le impostazioni dei test non devono finire nella configurazione dell'utente.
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
    QSettings().setValue("vista/passo", "segna")  # ogni prova comincia dal passo di sempre
    finestra = Finestra(Analisi.da_video(video_di_prova, **cache), cartella_proxy=tmp_path / "proxy")
    finestra.resize(1200, 700)
    finestra.show()
    yield finestra
    finestra.analisi.modificata = False  # niente domanda di salvataggio alla chiusura
    finestra.close()


def test_tap_solo_sull_originale_e_angolo(finestra):
    vista, analisi = finestra.vista, finestra.analisi
    assert _attendi(lambda: vista.tap_possibile), "l'originale non è arrivato"
    assert _attendi(lambda: finestra.stato_proxy.text() == "Proxy pronto", 20)

    for punto, (x, y) in {
        "anca dx": (100, 40),
        "ginocchio dx": (100, 100),
        "caviglia dx": (160, 100),
    }.items():
        analisi.punto_corrente = punto
        adattamento = vista._adattamento()
        wx, wy = adattamento.a_widget(x, y)
        QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=QPoint(round(wx), round(wy)))
    punti = {p.punto: (p.x, p.y) for p in analisi.punti_nel_frame()}
    for punto, atteso in {
        "anca dx": (100, 40),
        "ginocchio dx": (100, 100),
        "caviglia dx": (160, 100),
    }.items():
        assert punti[punto] == pytest.approx(atteso, abs=1.0)  # un pixel di schermo
    testi = [riga.testo for riga in finestra.elenco_misure.righe]
    assert any(t.startswith("angolo interno ginocchio dx: ") and "—" not in t for t in testi)


def test_navigazione_e_indicatore(finestra):
    vista, analisi = finestra.vista, finestra.analisi
    assert _attendi(lambda: vista.tap_possibile)
    QTest.keyClick(finestra, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
    assert analisi.indice == 10
    assert not vista.tap_possibile  # finché non arriva l'originale del nuovo frame
    assert _attendi(lambda: vista.tap_possibile and vista.indice_immagine == 10)
    assert vista.tipo_immagine == ORIGINALE
    assert "frame 11 / 30" in finestra.posizione.text()
    QTest.keyClick(finestra, Qt.Key.Key_End)
    assert analisi.indice == 29


def test_tap_preciso_con_l_immagine_ingrandita(finestra):
    vista, analisi = finestra.vista, finestra.analisi
    assert _attendi(lambda: vista.tap_possibile)
    immagine, widget = vista._dimensioni()
    vista.inquadratura.zooma(6.0, widget[0] / 3, widget[1] / 3, immagine, widget)
    analisi.punto_corrente = "metatarso dx"
    wx, wy = vista._adattamento().a_widget(70.25, 40.5)
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=QPoint(round(wx), round(wy)))
    (punto,) = analisi.punti_nel_frame()
    assert (punto.x, punto.y) == pytest.approx(
        (70.25, 40.5), abs=0.2
    )  # a zoom 6 l'errore scende sotto il pixel


def test_passo_indietro_dalla_memoria(finestra):
    vista = finestra.vista
    finestra._vai(25)
    assert _attendi(lambda: vista.tap_possibile and vista.indice_immagine == 25)
    prima = finestra.decodificatore.dalla_memoria
    for indice in (24, 23, 22):
        QTest.keyClick(finestra, Qt.Key.Key_Left)
        assert _attendi(lambda i=indice: vista.tap_possibile and vista.indice_immagine == i)
    assert finestra.decodificatore.dalla_memoria - prima == 3


def test_maiusc_clic_segna_un_punto_nascosto(finestra):
    from tva_core import Provenienza

    vista, analisi = finestra.vista, finestra.analisi
    assert _attendi(lambda: vista.tap_possibile)
    analisi.punto_corrente = "ginocchio sx"
    wx, wy = vista._adattamento().a_widget(120, 90)
    QTest.mouseClick(
        vista, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ShiftModifier, QPoint(round(wx), round(wy))
    )
    (punto,) = analisi.punti_nel_frame()
    assert punto.provenienza is Provenienza.DEDOTTO


def test_scelta_del_modello(finestra):
    finestra.scelta_modello.setCurrentIndex(2)
    assert finestra.analisi.modello == "de-leva-1996-femmine"
    assert "mancano" in finestra.testo_centro_di_massa.text()


def _pixel_magenta(widget):
    immagine = widget.grab().toImage()
    conteggio = 0
    for y in range(0, immagine.height(), 2):
        for x in range(immagine.width()):
            colore = immagine.pixelColor(x, y)
            conteggio += colore.red() > 230 and colore.green() < 110 and colore.blue() > 190
    return conteggio


def test_interruttori_del_centro_di_massa(finestra):
    from tva_core import Verso

    vista, analisi = finestra.vista, finestra.analisi
    assert _attendi(lambda: vista.tap_possibile)
    posa = {
        "orecchio dx": (160, 20), "spalla dx": (158, 40), "gomito dx": (170, 60), "gomito sx": (145, 58),
        "polso dx": (185, 52), "polso sx": (138, 75), "anca dx": (152, 90), "ginocchio dx": (178, 105),
        "ginocchio sx": (140, 120), "caviglia dx": (172, 140), "caviglia sx": (125, 140),
        "metatarso dx": (182, 146), "metatarso sx": (122, 150),
    }  # fmt: skip
    for punto, (x, y) in posa.items():
        analisi.punto_corrente = punto
        finestra._tap(x, y)
    assert analisi.centro_di_massa_nel_frame() is not None
    assert finestra.mostra_centro.isChecked() and not finestra.mostra_verticale.isChecked()
    analisi.imposta_posto_del_riquadro("spento")  # il riquadro dei numeri coprirebbe la linea
    solo_centro = _pixel_magenta(vista)
    assert solo_centro > 0

    finestra.scheda_piani.pulsanti_verso[Verso.DESTRA].click()
    finestra.mostra_verticale.setChecked(True)
    con_la_verticale = _pixel_magenta(vista)
    assert con_la_verticale > solo_centro  # la linea attraversa l'immagine

    # «Sul video»: la verticale va con il centro di massa (4), non con la griglia e le guide (7).
    QTest.keyClick(finestra, Qt.Key.Key_7)
    assert _pixel_magenta(vista) == con_la_verticale
    QTest.keyClick(finestra, Qt.Key.Key_4)
    assert _pixel_magenta(vista) == 0
    QTest.keyClick(finestra, Qt.Key.Key_4)
    QTest.keyClick(finestra, Qt.Key.Key_7)
    assert vista.spenti == set()

    # L'asse del baricentro è una cosa a sé: resta anche senza il punto, e si spegne dal menu «Sul video».
    finestra.mostra_centro.setChecked(False)
    assert solo_centro < _pixel_magenta(vista) < con_la_verticale
    assert finestra.azione_verticale.isChecked()
    finestra.azione_verticale.trigger()
    assert not finestra.mostra_verticale.isChecked() and _pixel_magenta(vista) == 0
    assert QSettings().value("vista/centro_di_massa", type=bool) is False  # la scelta si ricorda


def test_misure_libere_nella_finestra(finestra):
    from tva_app.controllo import TIPI_MISURA_LIBERA
    from tva_app.dialoghi import DialogoMisura, DialogoSerie

    analisi = finestra.analisi
    dialogo = DialogoMisura(analisi.tutti_i_punti, finestra)
    dialogo.tipo.setCurrentIndex(0)  # distanza tra due punti
    dialogo.scelte[0].setCurrentText("anca dx")
    dialogo.scelte[1].setCurrentText("caviglia dx")
    assert dialogo.nome_scelto == "distanza tra due punti: anca dx, caviglia dx"
    rette = next(
        i for i, t in enumerate(TIPI_MISURA_LIBERA) if t.etichetta.startswith("angolo tra due rette")
    )
    dialogo.tipo.setCurrentIndex(rette)  # quattro punti
    assert len(dialogo.scelte) == len(TIPI_MISURA_LIBERA[rette].ruoli) == 4

    analisi.aggiungi_misura_libera("gamba", TIPI_MISURA_LIBERA[0], ["ginocchio dx", "caviglia dx"])
    finestra._riempi_elenco_misure()
    testi = [riga.testo for riga in finestra.elenco_misure.righe]
    assert "✎ gamba: —" in testi  # definita, ma nel frame non ci sono ancora i punti
    for indice in (3, 6):
        finestra._vai(indice)
        for punto, xy in {"ginocchio dx": (100, 50), "caviglia dx": (100, 90 + indice)}.items():
            analisi.punto_corrente = punto
            finestra._tap(*xy)
    tabella = DialogoSerie(analisi, analisi.nomi_misure(), finestra._vai, finestra)
    tabella.scelta.setCurrentText("misura: gamba")
    assert tabella.tabella.rowCount() == 2
    assert tabella.tabella.item(1, 2).text() == "46.00"
    tabella._vai_alla_riga(0, 0)
    assert analisi.indice == 3


def test_dialogo_della_visibilita(finestra):
    from tva_app.dialoghi import DialogoVisibilita
    from tva_app.visibilita import Durata, Visibilita

    dialogo = DialogoVisibilita("caviglia dx", Visibilita(Durata.SECONDI, 0.25), ["contatto dx"], finestra)
    assert dialogo.regola == Visibilita(Durata.SECONDI, 0.25)
    dialogo.scelte[Durata.FINO_A_EVENTO].setChecked(True)
    dialogo.evento.setCurrentText("stacco sx")
    assert dialogo.regola == Visibilita(Durata.FINO_A_EVENTO, evento="stacco sx")
    dialogo.scelte[Durata.FRAME].setChecked(True)
    dialogo.frame.setValue(12)
    assert dialogo.regola == Visibilita(Durata.FRAME, 12)


def test_punto_tenuto_disegnato_sbiadito(finestra):
    from tva_app.visibilita import Durata, Visibilita

    vista, analisi = finestra.vista, finestra.analisi
    assert _attendi(lambda: vista.tap_possibile)
    analisi.punto_corrente = "ginocchio dx"
    finestra._tap(160, 90)
    analisi.imposta_visibilita("punto:ginocchio dx", Visibilita(Durata.SEMPRE))
    finestra._vai(12)
    assert _attendi(lambda: vista.tap_possibile and vista.indice_immagine == 12)
    (punto,) = analisi.punti_da_mostrare()
    assert punto.tenuto and analisi.punti_nel_frame() == []
    vista.grab()  # il disegno con opacità ridotta non deve fallire


def test_calibrazione_nel_passo_scena_e_griglia(finestra):
    """La calibrazione si fa nel passo Scena: i riferimenti con le loro misure, un clic ciascuno sul video."""
    import numpy as np

    from tva_core import Piano, applica_omografia

    vista, analisi, piani = finestra.vista, finestra.analisi, finestra.scheda_piani
    finestra._scegli_passo("scena")
    assert _attendi(lambda: vista.tap_possibile)
    vera = np.array([[60.0, 4.0, 60.0], [-2.0, -55.0, 150.0], [0.01, 0.02, 1.0]])
    segni = {"A0": (0, 0), "A2": (0, 2), "B0": (3, 0), "B2": (3, 2), "C": (1.5, 1)}
    for nome, reale in segni.items():
        piani.nome_nuovo.setText(nome)
        piani.x_nuovo.setText(str(reale[0]))
        piani.y_nuovo.setText(str(reale[1]).replace(".", ","))  # con la virgola o con il punto
        piani.controllo_nuovo.setChecked(nome == "C")
        piani.aggiungi.click()
        assert vista.riferimento_in_mano == nome
        punto = vista._a_widget(vista._adattamento(), *applica_omografia(vera, [reale])[0])
        QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=punto.toPoint())
    assert vista.riferimento_in_mano is None
    assert analisi.righe_calibrazione(Piano.MOTO) == [
        (nome, float(x), float(y), nome == "C") for nome, (x, y) in segni.items()
    ]
    assert analisi.calibrazione(Piano.MOTO) is not None and piani.conto.text() == "CALIBRATO"
    assert "4 punti + 1 di controllo" in piani.esito.text()
    assert "4 punti + 1 di controllo" in finestra.testo_metri.text()  # nella scheda Misure, una riga
    assert "scena" in finestra._passi_fatti()  # il passo ha il suo ✓ (si vede quando non è quello aperto)
    # Con la prospettiva la verticale vera cambia da un punto all'altro dell'immagine.
    sinistra, destra = vista._direzione(70, 120, "su"), vista._direzione(250, 120, "su")
    assert abs(np.degrees(np.arctan2(*sinistra) - np.arctan2(*destra))) > 0.5
    assert "Non serve" in piani.testo_verso.text()

    finestra.mostra_griglia.setChecked(True)
    immagine = vista.grab().toImage()
    ciano = sum(
        1
        for y in range(0, immagine.height(), 2)
        for x in range(immagine.width())
        if (c := immagine.pixelColor(x, y)).blue() > 200 and c.green() > 180 and c.red() < 140
    )
    assert ciano > 0  # la griglia del piano di moto è disegnata


def test_segui_dalla_finestra(finestra):
    from tva_core import Provenienza

    vista, analisi = finestra.vista, finestra.analisi
    finestra._vai(4)
    assert _attendi(lambda: vista.tap_possibile and vista.indice_immagine == 4)
    analisi.punto_corrente = "metatarso dx"
    finestra._tap(34.0, 14.0)  # l'angolo del quadrato di prova
    finestra._segui(avanti=True)
    assert _attendi(lambda: finestra.inseguimento is None, 30)
    traccia = analisi.traccia_punti("metatarso dx")
    assert traccia.provenienze.count(Provenienza.MISURATO_AUTOMATICO) == 25
    assert "25 frame seguiti" in finestra.testo_inseguimento.text()


def test_cronometri_nella_finestra(finestra, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from tva_app.cronometri import Arrivo, Partenza
    from tva_app.dialoghi import DialogoCronometro

    vista, analisi = finestra.vista, finestra.analisi
    assert _attendi(lambda: vista.tap_possibile)
    senza = vista.grab().toImage()
    finestra._vai(2)
    finestra._cronometro_da_qui()
    finestra._vai(8)
    assert _attendi(lambda: vista.tap_possibile and vista.indice_immagine == 8)
    assert finestra.elenco_cronometri.item(0).text().startswith("cronometro 1: ▶ 0.200 s")
    finestra._vai(0)
    assert _attendi(lambda: vista.tap_possibile and vista.indice_immagine == 0)
    assert vista.grab().toImage() == senza  # prima della partenza non si vede
    finestra._vai(8)
    assert _attendi(lambda: vista.tap_possibile and vista.indice_immagine == 8)

    dialogo = DialogoCronometro(analisi, finestra._etichette_eventi(), None, finestra)
    assert dialogo.nome.text() == proposto("cronometro 2")
    assert dialogo.cronometro.nome == "cronometro 2"  # nel file il nome resta in italiano
    dialogo.partenza.setCurrentIndex(list(Partenza).index(Partenza.OGNI_EVENTO))
    assert not dialogo.frame_partenza.parentWidget().isEnabled()
    dialogo.evento_partenza.setCurrentText("contatto dx")
    dialogo.arrivo.setCurrentIndex(list(Arrivo).index(Arrivo.EVENTO))
    dialogo.evento_arrivo.setCurrentText("stacco dx")
    dialogo.accept()
    assert dialogo.result() == DialogoCronometro.DialogCode.Accepted
    contatto = analisi.cronometri[1]
    assert contatto.partenza is Partenza.OGNI_EVENTO and contatto.evento_arrivo == "stacco dx"

    avvisi = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *argomenti: avvisi.append(argomenti[-1]))
    modifica = DialogoCronometro(analisi, [], analisi.cronometri[0], finestra)
    modifica.arrivo.setCurrentIndex(list(Arrivo).index(Arrivo.FRAME))
    modifica.frame_arrivo.setValue(1)  # prima della partenza (frame 3)
    modifica.accept()
    assert avvisi and analisi.cronometri[0].arrivo is Arrivo.MAI
    modifica.frame_arrivo.setValue(20)
    modifica.accept()
    assert analisi.cronometri[0].arrivo is Arrivo.FRAME
    finestra._aggiorna()
    assert "fino al frame 20" in finestra.elenco_cronometri.item(0).text()


def test_marker_nella_finestra(applicazione, video_con_marker, cache, tmp_path):
    import numpy as np
    from PySide6.QtGui import QImage

    from tva_app.dialoghi import DialogoMarker, salva_foglio_aruco
    from tva_core import Provenienza
    from tva_vision import TipoMarker

    scena = video_con_marker
    finestra = Finestra(Analisi.da_video(scena.percorso, **cache), cartella_proxy=tmp_path / "proxy")
    finestra.resize(1200, 700)
    finestra.show()
    vista, analisi = finestra.vista, finestra.analisi
    try:
        finestra._vai(6)
        assert _attendi(lambda: vista.tap_possibile and vista.indice_immagine == 6)
        assert "nessun marker" in finestra.testo_marker.text()

        # La finestra dei marker: un adesivo rosso e un ArUco con il codice 3 sulla caviglia.
        dialogo = DialogoMarker(analisi, finestra._prova_marker, finestra)
        dialogo._nuovo()
        dialogo.nome.setText("rossi")
        dialogo.tinta.setCurrentText("rosso")
        dialogo._nuovo()
        dialogo.nome.setText("aruco")
        dialogo.tipo.setCurrentIndex(list(TipoMarker).index(TipoMarker.ARUCO))
        assert not dialogo.forma.isVisibleTo(dialogo)
        dialogo._aggiungi_codice(3, "caviglia dx")
        dialogo._prova_sul_frame()
        assert dialogo.esito_prova.text() == "Nel frame corrente: «rossi» 1, «aruco» 2"
        dialogo.accept()
        assert [d.nome for d in analisi.definizioni_marker] == ["rossi", "aruco"]
        assert analisi.definizioni_marker[1].punti_per_codice == {3: "caviglia dx"}
        finestra._marker_cambiati()
        assert _attendi(lambda: finestra._marker is not None)
        assert len(vista.marker) == 3 and "«rossi» 1" in finestra.testo_marker.text()
        vista.grab()  # anelli ed etichette degli ArUco

        # Un tap accanto all'adesivo si aggancia al suo centro; poi lo si segue come marker.
        x, y = scena.centro_rosso(6)
        analisi.punto_corrente = "ginocchio dx"
        finestra._tap(x + 2.5, y + 1.5)
        traccia = analisi.traccia_punti("ginocchio dx")
        assert np.hypot(traccia.xy[0][0] - x, traccia.xy[0][1] - y) < 0.4
        assert traccia.provenienze[0] is Provenienza.MISURATO_AUTOMATICO
        finestra._segui(avanti=True)
        assert _attendi(lambda: finestra.inseguimento is None, 30)
        assert "23 frame seguiti" in finestra.testo_inseguimento.text()
        traccia = analisi.traccia_punti("ginocchio dx")
        assert all(m.startswith(("tap sul marker", "centro del marker «rossi»")) for m in traccia.metodi)

        finestra.aggancia_marker.setChecked(False)  # senza aggancio il tap resta dov'è
        analisi.punto_corrente = "anca dx"
        finestra._tap(x + 2.5, y + 1.5)
        assert tuple(analisi.traccia_punti("anca dx").xy[0]) == (x + 2.5, y + 1.5)

        finestra._riconosci_aruco()
        assert _attendi(lambda: finestra.riconoscimento is None, 30)
        assert "«caviglia dx»: 30 frame" in finestra.testo_inseguimento.text()
        assert "codici senza punto: 5" in finestra.testo_inseguimento.text()
        assert len(analisi.frame_con_punto("caviglia dx")) == 30
    finally:
        analisi.modificata = False
        finestra.close()

    (foglio,) = salva_foglio_aruco(tmp_path / "aruco.png", "DICT_4X4_50", [3, 5], 40)
    stampato = QImage(str(foglio))
    assert stampato.width() == 2480 and round(stampato.dotsPerMeterX() * 0.0254) == 300


def test_anagrafica_e_forze_nella_finestra(applicazione, corsa, tmp_path, monkeypatch):
    from datetime import date

    from PySide6.QtCore import QDate
    from PySide6.QtWidgets import QMessageBox

    from tva_app.dialoghi import DialogoAnagrafica, DialogoMisuraAtleta
    from tva_core import MisuraAtleta
    from tva_io import elenca_atleti

    analisi = corsa.analisi
    cartella = analisi.cartella_atleti
    finestra = Finestra(analisi, cartella_proxy=tmp_path / "proxy", cartella_atleti=cartella)
    finestra.resize(1200, 700)
    finestra.show()
    vista = finestra.vista
    try:
        assert "nessun atleta" in finestra.testo_atleta.text()
        assert "massa" in finestra.testo_forze.text()

        # Anagrafica: un atleta nuovo con massa e statura, salvato subito su disco.
        dialogo = DialogoAnagrafica(cartella, None, finestra)
        dialogo._nuovo()
        dialogo.nome.setText("Verdi Sara")
        dialogo.nome.editingFinished.emit()
        dialogo.sesso.setCurrentIndex(1)
        misura = DialogoMisuraAtleta([], dialogo)
        misura.grandezza.setCurrentText("massa")
        assert misura.unita.text() == "kg" and misura.unita.isReadOnly()
        misura.grandezza.setCurrentText("salto in lungo da fermo")
        assert not misura.unita.isReadOnly()  # grandezza libera: l'unità la sceglie il coach
        misura.grandezza.setCurrentText("massa")
        misura.valore.setValue(corsa.massa)
        misura.data.setDate(QDate(2026, 9, 1))
        dialogo.aggiungi_misura(misura.misura)
        dialogo.aggiungi_misura(MisuraAtleta("statura", 1.70, "m", date(2026, 9, 1)))
        assert dialogo.misure.rowCount() == 2
        dialogo._usa()
        (salvato,) = elenca_atleti(cartella)
        assert salvato.nome == "Verdi Sara" and salvato.sesso == "F" and len(salvato.misure) == 2
        analisi.scegli_atleta(dialogo.scelto)  # come fa la finestra dopo "Usa per questa sessione"

        finestra.scarpe.setValue(corsa.scarpe)
        finestra.scarpe.editingFinished.emit()
        assert analisi.equipaggiamento_kg == corsa.scarpe
        corsa.corpo_nei_voli(analisi)
        finestra._aggiorna()
        assert "Verdi Sara" in finestra.testo_atleta.text() and "1.7 m" in finestra.testo_atleta.text()
        assert finestra.tabella_forze.rowCount() == 2
        assert "in volo g = 9.8" in finestra.testo_forze.text()
        assert "aria" not in finestra.testo_forze.text()  # con la statura l'aria è compresa

        # La freccia sul piede durante l'appoggio.
        finestra._vai(40)
        assert _attendi(lambda: vista.tap_possibile and vista.indice_immagine == 40)
        analisi.punto_corrente = "metatarso dx"
        finestra._tap(150.0, 140.0)
        con_freccia = vista.grab().toImage()
        finestra.mostra_forza.setChecked(False)
        assert vista.grab().toImage() != con_freccia
        finestra.mostra_forza.setChecked(True)
        assert finestra.tabella_forze.selectedItems()[0].text() == "dx"  # l'appoggio in corso
        finestra._vai_all_appoggio(1, 0)
        assert analisi.indice == 76

        # Atleta eliminato dall'anagrafica: la sessione tiene la sua copia della massa.
        monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Yes)
        dialogo = DialogoAnagrafica(cartella, analisi.sessione.atleta, finestra)
        assert dialogo.elenco.currentRow() == 0
        dialogo._elimina()
        assert elenca_atleti(cartella) == []
        analisi.atleta_cambiato()
        finestra._aggiorna()
        assert "non trovato" in finestra.testo_atleta.text()
        assert finestra.tabella_forze.rowCount() == 2
    finally:
        analisi.modificata = False
        finestra.close()


def test_segnali_nella_finestra(applicazione, tmp_path, monkeypatch):
    import numpy as np
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QInputDialog

    from tva_app.dialoghi import DialogoImportaSegnale
    from tva_core import OrigineTimestamp
    from tva_io import elenca_profili
    from tva_io.sintetici import genera_video

    video = genera_video(tmp_path / "salto.mov", [i * 375 for i in range(600)], larghezza=64, altezza=48)
    righe = ["t (s),ax (g),ay (g),az (g),wz (deg/s)"]
    for i in range(700):
        righe.append(f"{1000 + i / 200:.3f},0,0,{9.0 if i == 247 else 1.0},{i / 20:.2f}")  # impatto a 1,235 s
    imu = tmp_path / "imu.csv"
    imu.write_text("\n".join(righe) + "\n")
    finestra = Finestra(
        Analisi.da_video(video, cartella_cache=tmp_path / "cache"),
        cartella_proxy=tmp_path / "proxy",
        cartella_profili=tmp_path / "profili",
    )
    finestra.resize(1200, 800)
    finestra.show()
    analisi, grafici = finestra.analisi, finestra.grafici
    try:
        assert not grafici.isVisible()  # senza segnali il pannello non c'è
        dialogo = DialogoImportaSegnale(imu, "imu", tmp_path / "profili", finestra)
        assert dialogo.tempo.currentData() == "t (s)" and dialogo.canali.rowCount() == 4
        dialogo.origine.setCurrentIndex(list(OrigineTimestamp).index(OrigineTimestamp.DISPOSITIVO))
        dialogo.dispositivo.setText("IMU di prova sul sacro")
        monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("IMU di prova", True))
        dialogo._salva_profilo()
        assert list(elenca_profili(tmp_path / "profili")) == ["IMU di prova"]
        dialogo.accept()
        finestra.segnale_importato(dialogo.risultato)
        assert grafici.isVisible() and finestra.elenco_segnali.item(0).text().startswith(
            "⚠ imu — 4 canali, 200 Hz"
        )
        # I 4 canali del file più il modulo dell'accelerazione, calcolato: mostrato lui, non i tre assi.
        assert finestra.elenco_canali.count() == 5 and "modulo" in finestra.elenco_canali.item(4).text()
        assert analisi.canali_visibili() == [("imu", 4)]
        finestra.elenco_canali.item(3).setCheckState(Qt.CheckState.Checked)  # anche wz
        assert (("imu", 3) in analisi.canali_visibili()) and analisi.modificata

        # Frame 400 (1,667 s): l'impatto, provvisoriamente a 1,235 s, è nella finestra di ±1 s.
        finestra._vai(400)
        QApplication.processEvents()
        grafici.grab()  # il disegno calcola le corsie
        corsia, _, _ = grafici._corsie[0]
        da, a = grafici._intervallo()
        x = grafici._x(1.235 + 0.015, da, a)
        QTest.mouseClick(grafici, Qt.MouseButton.LeftButton, pos=QPoint(round(x), round(corsia.center().y())))
        assert grafici.punto_scelto is not None and "punto scelto in «imu»" in finestra.testo_punto.text()
        finestra._picco_vicino()
        assert grafici.punto_scelto == ("imu", 1_001_235_000_000)
        finestra.descrizione_evento.setText("impatto del salto")
        finestra._aggancia()
        assert (
            analisi.sincronizzato("imu")
            and finestra.elenco_coppie.item(0).text() == "frame 401 ↔ impatto del salto"
        )
        assert analisi.sessione.in_master("imu", 1_001_235_000_000)[0] == analisi.video.tempi_ns[400]
        assert not finestra.elenco_segnali.item(0).text().startswith("⚠")
        immagine = grafici.grab().toImage()
        assert immagine.width() > 0

        # Doppio clic: il video va all'istante cliccato; Ctrl+rotella allarga la finestra.
        x = grafici._x(1.5, *grafici._intervallo())
        QTest.mouseDClick(
            grafici, Qt.MouseButton.LeftButton, pos=QPoint(round(x), round(corsia.center().y()))
        )
        assert abs(analisi.indice - 360) <= 1
        grafici.imposta_finestra(1.0)

        def rotella(delta, modificatori=Qt.KeyboardModifier.NoModifier):
            evento = QWheelEvent(
                QPointF(100, 50), QPointF(100, 50), QPoint(), QPoint(0, delta), Qt.MouseButton.NoButton,
                modificatori, Qt.ScrollPhase.NoScrollPhase, False,
            )  # fmt: skip
            QApplication.sendEvent(grafici, evento)

        rotella(-120, Qt.KeyboardModifier.ControlModifier)
        assert grafici.mezza_finestra_s == 2.0
        assert np.isclose(grafici._intervallo()[1] - grafici._intervallo()[0], 4.0)
        # Dal touchpad arrivano frazioni di scatto: otto da 15 fanno un passo solo.
        for _ in range(8):
            rotella(15, Qt.KeyboardModifier.ControlModifier)
        assert grafici.mezza_finestra_s == 1.0
        # Senza Ctrl la rotella scorre i frame, come sul video.
        prima = analisi.indice
        rotella(-120)
        assert analisi.indice == prima + 1 and grafici.mezza_finestra_s == 1.0
        # La scala verticale: fissa su tutta la registrazione, oppure sui valori visibili.
        id_imu, canali = grafici._corsie[0][1], grafici._corsie[0][2]
        visibili = np.array([[0.0], [0.1]])
        fissa = grafici.estremi_della_scala(id_imu, canali, visibili)
        grafici.imposta_scala("adattata")
        adattata = grafici.estremi_della_scala(id_imu, canali, visibili)
        assert fissa[1] - fissa[0] > adattata[1] - adattata[0] and adattata[1] < 0.2
        grafici.imposta_scala("fissa")

        finestra._togli_segnale()
        assert not grafici.isVisible() and analisi.sorgenti_segnale == []
    finally:
        analisi.modificata = False
        finestra.close()


def test_profilo_ottico_dalla_ripresa_della_scacchiera(applicazione, tmp_path, monkeypatch):
    import numpy as np
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QFileDialog

    from tva_app.dialoghi import DialogoNuovoProfilo, DialogoProfiliOttici
    from tva_io import elenca_dispositivi
    from tva_io.sintetici import genera_video
    from tva_vision import Bersaglio, TipoBersaglio
    from tva_vision.sintetici import fotografa_bersaglio, pose_di_prova

    matrice = np.array([[500.0, 0, 320.0], [0, 500.0, 180.0], [0, 0, 1]])
    distorsione = np.array([-0.24, 0.07, 0.0, 0.0, 0.0])
    bersaglio = Bersaglio(TipoBersaglio.SCACCHIERA, 10, 7, 25.0)
    viste = [
        fotografa_bersaglio(bersaglio, matrice, distorsione, rvec, centro, 640, 360, sovra=1)
        for rvec, centro in pose_di_prova(16, 640, 360, matrice, 520.0)
    ]
    ripresa = genera_video(
        tmp_path / "scacchiera.mov", [i * 3000 for i in range(16)], larghezza=640, altezza=360,
        immagini=lambda i, *_: np.repeat(viste[i][:, :, None], 3, axis=2),
    )  # fmt: skip
    sessione = genera_video(tmp_path / "corsa.mov", [i * 3000 for i in range(10)], larghezza=640, altezza=360)
    libreria = tmp_path / "dispositivi"
    finestra = Finestra(
        Analisi.da_video(sessione, cartella_cache=tmp_path / "cache"),
        cartella_proxy=tmp_path / "proxy", cartella_dispositivi=libreria,
    )  # fmt: skip
    analisi = finestra.analisi
    try:
        assert "nessuno" in finestra.scheda_piani.testo_profilo.text()
        nuovo = DialogoNuovoProfilo(libreria, finestra)
        nuovo.carica_video(ripresa)
        assert nuovo.stato.text() == "640×360, 16 frame, 30 fps"
        nuovo.dispositivo.setText("Telefono di prova")
        nuovo._analizza()
        assert _attendi(lambda: nuovo._lavoro is None, 60)
        assert "viste diverse usate" in nuovo.stato.text(), nuovo.stato.text()
        assert nuovo.risultato.fx == pytest.approx(500, rel=0.02)
        assert nuovo.risultato.distorsione[0] == pytest.approx(-0.24, abs=0.03)

        destinazione = tmp_path / "bersaglio.png"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(destinazione), ""))
        nuovo._stampa()
        assert round(QImage(str(destinazione)).dotsPerMeterX() * 0.0254) == 300

        nuovo._salva()
        (salvato,) = elenca_dispositivi(libreria)
        assert salvato.nome == "Telefono di prova — principale, 640×360, 30 fps" and salvato.viste >= 12

        scelta = DialogoProfiliOttici(libreria, analisi, finestra)
        assert scelta.elenco.item(0).text().startswith("✓") and scelta.usa.isEnabled()
        scelta._usa()
        assert analisi.profilo_ottico == salvato.profilo_ottico
        finestra._aggiorna()
        assert "Telefono di prova" in finestra.scheda_piani.testo_profilo.text()
        scelta._nessuno()
        assert analisi.profilo_ottico is None
    finally:
        analisi.modificata = False
        finestra.close()


def test_riproduzione_continua(finestra):
    from tva_app.riproduzione import VELOCITA

    analisi = finestra.analisi  # 30 frame a 30 fps
    orologio = [100.0]
    finestra.orologio = lambda: orologio[0]
    finestra.scelta_velocita.setCurrentIndex(VELOCITA.index(0.5))
    finestra._vai(2)
    finestra._riproduci()
    assert finestra.riproduzione.attiva and finestra.pulsante_play.text() == "⏸"
    assert finestra.timer_riproduzione.isActive()
    orologio[0] += 0.2  # a ½× passano 0,1 s di video: 3 frame
    finestra._passo_riproduzione()
    assert analisi.indice == 5 and "▶ ½× (15 frame/s)" in finestra.posizione.text()

    finestra._vai(10)  # navigare a mano ferma la riproduzione
    assert not finestra.riproduzione.attiva and finestra.pulsante_play.text() == "▶"
    finestra._riproduci()
    orologio[0] += 100
    finestra._passo_riproduzione()
    assert analisi.indice == 29 and not finestra.riproduzione.attiva  # arrivata alla fine

    finestra._vai(5)
    finestra._segna_tratto(inizio=True)
    finestra._vai(15)
    finestra._segna_tratto(inizio=False)
    assert finestra.ciclo.isChecked() and finestra.testo_tratto.text() == "<small>6-16</small>"
    finestra._riproduci()  # dalla fine del tratto si riparte dal suo inizio
    assert analisi.indice == 15
    orologio[0] += 2 * (10 / 30) + 2 * 0.1  # un giro intero del tratto, più 0,1 s di video
    finestra._passo_riproduzione()
    assert analisi.indice == 8 and finestra.riproduzione.attiva

    finestra.activateWindow()  # le scorciatoie valgono nella finestra attiva
    assert QTest.qWaitForWindowActive(finestra)
    QTest.keyClick(finestra.vista, Qt.Key.Key_Space)  # la barra spaziatrice mette in pausa
    assert not finestra.riproduzione.attiva
    QTest.keyClick(finestra.vista, Qt.Key.Key_Space)
    assert finestra.riproduzione.attiva
    finestra._tap(10.0, 10.0)  # un tap ferma la riproduzione
    assert not finestra.riproduzione.attiva and not finestra.timer_riproduzione.isActive()
    assert _attendi(lambda: finestra.vista.tap_possibile)  # in pausa arriva l'originale del frame


def test_piu_camere_nella_finestra(applicazione, due_camere, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from tva_app.dialoghi import DialogoSerie

    analisi, id_a, id_b = due_camere
    analisi.scegli_video(id_a)
    finestra = Finestra(analisi, cartella_proxy=tmp_path / "proxy")
    finestra.resize(1200, 800)
    finestra.show()
    try:
        assert finestra.scelta_camera.isVisibleTo(finestra) and finestra.scelta_camera.count() == 2
        assert finestra.scelta_camera.itemText(1).endswith("⚠")  # B da sincronizzare
        finestra._camere()
        camere = finestra.dialogo_camere
        assert camere.isVisible() and not camere.isModal()
        camere.elenco.setCurrentRow(1)
        assert camere.riferimento.currentData() == id_a
        camere._zona_comune()
        assert "ritardo +0.3000 s" in camere.esito.text() and not finestra.scelta_camera.itemText(1).endswith(
            "⚠"
        )

        # Cambiare camera tiene l'istante: frame 133 di A (0,55 s) ↔ frame 51 di B.
        finestra._vai(132)
        finestra._mostra_camera(id_b)
        assert (
            analisi.id_video == id_b and analisi.indice == 50 and finestra.scelta_camera.currentData() == id_b
        )
        assert "sessione 550.0 ms" in finestra.posizione.text()
        assert _attendi(lambda: finestra.vista.tap_possibile)
        assert "▶ camera 2" in camere.elenco.item(1).text()
        assert not finestra.pulsante_passaggio.isHidden()  # offerto con più camere
        finestra._passaggio()  # B segue già anca e caviglia: niente da riprendere
        assert "c'è già in questa camera" in finestra.testo_inseguimento.text()

        # I punti di A riportati su B, nella zona comune.
        finestra._vai(40)
        assert _attendi(lambda: finestra.vista.tap_possibile and finestra.vista.indice_immagine == 40)
        assert {p for p, *_ in analisi.punti_altre_camere()} >= {"anca dx", "caviglia dx"}
        con_altre = finestra.vista.grab().toImage()
        camere.altre.setChecked(False)
        assert finestra.vista.grab().toImage() != con_altre

        # Tabella unita: doppio clic su una riga della camera A torna ad A, allo stesso istante.
        tabella = DialogoSerie(analisi, analisi.nomi_misure(), finestra._vai, finestra, finestra._vai_istante)
        tabella.unite.setChecked(True)
        tabella.scelta.setCurrentText("x di anca dx")
        riga_a = next(
            r
            for r in range(tabella.tabella.rowCount())
            if tabella.tabella.item(r, 0).text().startswith("camera 1")
        )
        tabella._vai_alla_riga(riga_a, 0)
        assert analisi.id_video == id_a and analisi.indice == riga_a

        # Togliere la camera B.
        monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Yes)
        camere.elenco.setCurrentRow(1)
        camere._rimuovi()
        assert analisi.video_della_sessione == [id_a] and not finestra.scelta_camera.isVisibleTo(finestra)
        assert finestra.pulsante_passaggio.isHidden()
    finally:
        analisi.modificata = False
        finestra.close()


def test_viste_affiancate_e_tracce_delle_camere(applicazione, due_camere, tmp_path):
    """Le altre camere accanto nello stesso istante, una traccia per camera sotto la linea del tempo;
    la camera B si allinea a vista facendola scorrere, e un clic la rende la camera su cui lavorare."""
    from tva_app.timeline import ALTEZZA_TRACCIA_CAMERA

    analisi, id_a, id_b = due_camere
    analisi.scegli_video(id_a)
    QSettings().setValue("vista/disposizione", "una")
    finestra = Finestra(analisi, cartella_proxy=tmp_path / "proxy")
    finestra.resize(1200, 800)
    finestra.show()
    try:
        assert not finestra.anteprime and finestra.vista.etichetta_camera is None
        assert [t.id_video for t in finestra.cursore.tracce] == [id_a, id_b]
        assert finestra.scelta_disposizione.isVisibleTo(finestra)

        finestra.scelta_disposizione.setCurrentIndex(finestra.scelta_disposizione.findData("affiancate"))
        finestra._disposizione_cambiata(finestra.scelta_disposizione.currentIndex())
        assert (
            list(finestra.anteprime) == [id_b] and finestra.viste.orientation() == Qt.Orientation.Horizontal
        )
        assert finestra.viste.indexOf(finestra.vista) == 0 and finestra.vista.attiva
        anteprima = finestra.anteprime[id_b]
        finestra._vai(132)
        assert (anteprima.indice_anteprima, anteprima.fuori) == (110, False)
        assert anteprima.etichetta_camera == "camera 2 · frame 111 · ⚠ da sincronizzare"
        assert _attendi(lambda: anteprima.immagine is not None and anteprima.indice_immagine == 110)

        for _ in range(6):
            anteprima.pulsanti_scorri[0].click()  # ◀◀: dieci frame indietro, nello stesso istante
        assert anteprima.indice_anteprima == 50 and analisi.camera_sincronizzata(id_b)
        assert (
            not finestra.scelta_camera.itemText(1).endswith("⚠") and finestra.cursore.tracce[1].sincronizzata
        )
        finestra._vai(10)
        assert anteprima.fuori  # B non è ancora partita

        # La traccia di B trascinata di 40 pixel: B cade più tardi di 40 pixel di tempo.
        linea = finestra.cursore
        y = round(linea._y_camere() + ALTEZZA_TRACCIA_CAMERA + 2 + ALTEZZA_TRACCIA_CAMERA / 2)
        inizio = finestra.cursore.tracce[1].inizio_s
        atteso = 40 * linea._secondi_per_pixel()
        QTest.mousePress(linea, Qt.MouseButton.LeftButton, pos=QPoint(400, y))
        QTest.mouseMove(linea, QPoint(420, y))
        QTest.mouseMove(linea, QPoint(440, y))
        QTest.mouseRelease(linea, Qt.MouseButton.LeftButton, pos=QPoint(440, y))
        assert _attendi(lambda: abs(finestra.cursore.tracce[1].inizio_s - inizio - atteso) < 0.002)
        assert finestra.analisi.indice == 10  # trascinare una traccia non sposta il cursore

        # Un clic sull'anteprima: B è la camera su cui si lavora, A le sta accanto.
        anteprima = finestra.anteprime[id_b]
        QTest.mouseClick(anteprima, Qt.MouseButton.LeftButton, pos=QPoint(100, 60))
        assert _attendi(lambda: analisi.id_video == id_b)
        assert list(finestra.anteprime) == [id_a] and finestra.viste.indexOf(finestra.vista) == 1
        # Un clic sulla traccia di A: si torna ad A.
        linea = finestra.cursore
        y = round(linea._y_camere() + ALTEZZA_TRACCIA_CAMERA / 2)
        QTest.mouseClick(linea, Qt.MouseButton.LeftButton, pos=QPoint(300, y))
        assert _attendi(lambda: analisi.id_video == id_a)

        finestra.scelta_disposizione.setCurrentIndex(finestra.scelta_disposizione.findData("sovrapposte"))
        finestra._disposizione_cambiata(finestra.scelta_disposizione.currentIndex())
        assert finestra.viste.orientation() == Qt.Orientation.Vertical and list(finestra.anteprime) == [id_b]
    finally:
        QSettings().setValue("vista/disposizione", "una")
        analisi.modificata = False
        finestra.close()


def test_apri_video_con_una_sessione_aperta(applicazione, tmp_path, monkeypatch):
    """Con una sessione aperta, Apri video chiede: un'altra camera della sessione, o una sessione nuova."""
    from PySide6.QtWidgets import QFileDialog

    from tva_io.sintetici import genera_video

    primo = genera_video(tmp_path / "vicina.mov", [i * 375 for i in range(60)], larghezza=64, altezza=48)
    secondo = genera_video(tmp_path / "lontana.mov", [i * 750 for i in range(40)], larghezza=64, altezza=48)
    QSettings().setValue("vista/disposizione", "una")
    finestra = Finestra(Analisi.da_video(primo, cartella_cache=tmp_path / "c"), cartella_proxy=tmp_path / "p")
    finestra.show()
    try:
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(secondo), ""))
        monkeypatch.setattr(Finestra, "_come_aprire", lambda *_: None)
        finestra._apri_video()  # annullato: niente cambia
        assert len(finestra.analisi.video_della_sessione) == 1

        monkeypatch.setattr(Finestra, "_come_aprire", lambda *_: "aggiungi")
        monkeypatch.setattr(Finestra, "_camere", lambda *_: None)
        finestra._apri_video()
        analisi = finestra.analisi
        assert len(analisi.video_della_sessione) == 2 and analisi.id_video == analisi.video_della_sessione[1]
        # Il primo video non sparisce: le viste si affiancano.
        assert QSettings().value("vista/disposizione") == "affiancate"
        assert list(finestra.anteprime) == [analisi.video_della_sessione[0]]

        monkeypatch.setattr(Finestra, "_come_aprire", lambda *_: "nuova")
        monkeypatch.setattr(Finestra, "_conferma_chiusura", lambda *_: True)
        finestra._apri_video()
        assert len(finestra.analisi.video_della_sessione) == 1 and finestra.analisi is not analisi
        assert not finestra.anteprime
    finally:
        QSettings().setValue("vista/disposizione", "una")
        finestra.analisi.modificata = False
        finestra.close()


def test_registrazione_witmotion_nella_finestra(applicazione, tmp_path, monkeypatch):
    import numpy as np
    from PySide6.QtWidgets import QFileDialog, QMessageBox

    from tva_io.sintetici import genera_video, genera_wplay

    video = genera_video(tmp_path / "corsa.mov", [i * 375 for i in range(100)], larghezza=64, altezza=48)
    tempi = [1_785_568_504_000 + 5 * i for i in range(400)]  # 200 Hz
    interi = np.zeros((400, 9), dtype=np.int16)
    interi[:, 2] = 2048
    wplay = genera_wplay(tmp_path / "WT901BLE67(AA_BB_CC_DD_EE_01).wplay", tempi, interi)
    finestra = Finestra(
        Analisi.da_video(video, cartella_cache=tmp_path / "cache"), cartella_proxy=tmp_path / "p"
    )
    finestra.show()
    avvisi = []
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(wplay), ""))
    monkeypatch.setattr(QMessageBox, "information", lambda _f, _t, testo: avvisi.append(testo))
    try:
        finestra._aggiungi_segnale()  # niente mappa delle colonne: il formato è noto
        (sorgente,) = finestra.analisi.sorgenti_segnale
        assert sorgente.dispositivo.valore.startswith("WitMotion WT901BLE67")
        assert len(sorgente.tracce[0].canali) == 9 and finestra.grafici.isVisible()
    finally:
        finestra.analisi.modificata = False
        finestra.close()


def test_punti_scelti_e_trascinati(finestra):
    vista, analisi = finestra.vista, finestra.analisi
    assert _attendi(lambda: vista.tap_possibile)
    for punto, xy in {"anca dx": (100, 40), "caviglia dx": (160, 100)}.items():
        analisi.punto_corrente = punto
        finestra._tap(*xy)
    analisi.punto_corrente = "anca dx"

    def schermo(x, y):
        wx, wy = vista._adattamento().a_widget(x, y)
        return QPoint(round(wx), round(wy))

    # Un clic sul punto lo sceglie, senza spostarlo.
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=schermo(160, 100))
    assert (
        analisi.punto_corrente == "caviglia dx"
        and "caviglia dx" in finestra.elenco_punti.currentItem().text()
    )
    punti = {p.punto: (p.x, p.y) for p in analisi.punti_nel_frame()}
    assert punti["caviglia dx"] == pytest.approx((160, 100), abs=1.0)

    # Trascinato, si sposta: è un nuovo tap del coach.
    scala = vista._adattamento().scala
    QTest.mousePress(vista, Qt.MouseButton.LeftButton, pos=schermo(100, 40))
    QTest.mouseMove(vista, schermo(100, 40) + QPoint(40, 20))
    QTest.mouseRelease(vista, Qt.MouseButton.LeftButton, pos=schermo(100, 40) + QPoint(40, 20))
    punti = {p.punto: (p.x, p.y) for p in analisi.punti_nel_frame()}
    assert analisi.punto_corrente == "anca dx"
    assert punti["anca dx"] == pytest.approx((100 + 40 / scala, 40 + 20 / scala), abs=1.0)
    assert punti["caviglia dx"] == pytest.approx((160, 100), abs=1.0)

    # Con Ctrl il clic sopra un altro punto mette lì il punto corrente; Canc lo toglie.
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier, schermo(160, 100))
    punti = {p.punto: (p.x, p.y) for p in analisi.punti_nel_frame()}
    assert punti["anca dx"] == pytest.approx((160, 100), abs=1.0)
    finestra._cancella_punto()
    assert "anca dx" not in {p.punto for p in analisi.punti_nel_frame()}


def test_momenti_chiave_sulla_linea_del_tempo(finestra, monkeypatch):
    from PySide6.QtWidgets import QInputDialog

    linea = finestra.cursore
    for indice, etichetta in ((5, "partenza"), (20, "10 m")):
        finestra._vai(indice)
        monkeypatch.setattr(QInputDialog, "getItem", lambda *_a, e=etichetta: (e, True))
        finestra._momento_chiave()
    finestra._vai(12)
    finestra._evento("contatto dx")
    assert linea.segni() == {5: ["partenza"], 12: ["contatto dx"], 20: ["10 m"]}

    finestra._vai(0)
    finestra._vai_al_segno(1)
    assert finestra.analisi.indice == 5 and "partenza" in finestra.statusBar().currentMessage()
    finestra._vai_al_segno(1)
    finestra._vai_al_segno(1)
    assert finestra.analisi.indice == 20
    finestra._vai_al_segno(-1)
    assert finestra.analisi.indice == 12

    # Un clic vicino al segno porta esattamente al suo frame; lontano, dove si clicca.
    QTest.mouseClick(
        linea, Qt.MouseButton.LeftButton, pos=QPoint(round(linea._x(5)) + 3, linea.height() // 2)
    )
    assert finestra.analisi.indice == 5
    QTest.mouseClick(linea, Qt.MouseButton.LeftButton, pos=QPoint(round(linea._x(28)), linea.height() // 2))
    assert finestra.analisi.indice == 28


def test_salva_immagine_del_frame(finestra, monkeypatch, tmp_path):
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QFileDialog

    vista, analisi = finestra.vista, finestra.analisi
    assert _attendi(lambda: vista.tap_possibile)
    analisi.punto_corrente = "anca dx"
    finestra._tap(100, 40)
    salvati = []
    for nome, con_disegni in (("con.png", True), ("senza.jpg", False)):
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a, n=nome: (str(tmp_path / n), ""))
        finestra._salva_immagine(con_disegni)
        salvati.append(QImage(str(tmp_path / nome)))
    con, senza = salvati
    assert (con.width(), con.height()) == (320, 180) and (senza.width(), senza.height()) == (320, 180)
    # Il punto disegnato c'è solo nella prima: il bordo del cerchio, 5 pixel a destra del centro.
    assert con.pixelColor(105, 40) != senza.pixelColor(105, 40)
    assert "320×180" in finestra.statusBar().currentMessage()


def test_comandi_anche_con_i_pulsanti(finestra, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QFileDialog, QInputDialog, QToolBar, QWidgetAction

    (barra,) = finestra.findChildren(QToolBar)  # gli strumenti a sinistra del video
    testi = [a.iconText() for a in barra.actions() if a.iconText()]
    for atteso in ("Momento chiave", "◀ Segno", "Segno ▶", "Togli punto", "Griglia"):
        assert atteso in testi
    azioni = [a for a in barra.actions() if not a.isSeparator() and not isinstance(a, QWidgetAction)]
    assert all(not a.icon().isNull() for a in azioni)
    assert "(M)" in finestra.azione_momento.toolTip()
    esporta = [a.iconText() for a in finestra.pulsante_esporta.menu().actions()]
    assert esporta == ["Esporta video", "Salva immagine", "Salva immagine senza disegni"]

    # Pulsante e tasto fanno la stessa cosa, senza scorciatoie in conflitto.
    monkeypatch.setattr(QInputDialog, "getItem", lambda *_: ("sparo", True))
    finestra._vai(3)
    finestra.azione_momento.trigger()
    finestra.activateWindow()
    assert QTest.qWaitForWindowActive(finestra)
    finestra._vai(9)
    QTest.keyClick(finestra, Qt.Key.Key_M)
    assert finestra.cursore.segni() == {3: ["sparo"], 9: ["sparo"]}
    QTest.keyClick(finestra, Qt.Key.Key_Left, Qt.KeyboardModifier.ControlModifier)
    assert finestra.analisi.indice == 3

    # I pulsanti frame per frame accanto a ▶.
    passi = {
        b.text(): b for b in finestra.findChildren(type(finestra.pulsante_play)) if b.text() in ("+1", "+10")
    }
    passi["+10"].click()
    passi["+1"].click()
    assert finestra.analisi.indice == 14

    # "Esporta" in alto: l'immagine senza disegni.
    assert _attendi(lambda: finestra.vista.tap_possibile)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(tmp_path / "f.png"), ""))
    finestra.pulsante_esporta.menu().actions()[2].trigger()
    assert (tmp_path / "f.png").is_file()


def test_passi_del_lavoro(finestra):
    """In alto i sei passi; ognuno apre le sue schede nel pannello a destra e si ricorda."""
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QTabWidget

    from tva_app.finestra import PASSI

    finestra._scegli_passo("prova")
    assert finestra.pagine.currentIndex() == 0 and finestra.titolo_passo.text() == PASSI[0][2]
    assert finestra.pulsanti_passo["prova"].property("passo") == "attivo"
    assert finestra.testo_camere.text() == "• camera 1 · prova"
    finestra.pulsante_avanti.click()
    assert QSettings().value("vista/passo") == "scena"
    assert finestra.pulsanti_passo["prova"].property("passo") == "fatto"
    assert finestra.pulsanti_passo["prova"].text().startswith("✓")
    # Scena: la camera e i piani; la scheda degli oggetti c'è solo dove il tipo di analisi ne ha.
    schede = finestra.pagine.currentWidget()
    assert finestra.titolo_passo.text() == "Dove stanno le cose"
    visibili = [schede.tabText(i) for i in range(schede.count()) if schede.isTabVisible(i)]
    assert visibili == ["Camera e piani", "Dall'alto"]  # «Oggetti» solo con un tipo che ha oggetti
    assert finestra.pulsanti_passo["scena"].text() == "2  Scena"
    finestra.pulsante_avanti.click()
    assert QSettings().value("vista/passo") == "sincronizza"

    # Segna: eventi e punti; il primo evento segna il passo come fatto.
    finestra._scegli_passo("segna")
    schede = finestra.pagine.currentWidget()
    assert isinstance(schede, QTabWidget)
    assert [schede.tabText(i) for i in range(schede.count()) if schede.isTabVisible(i)] == ["Eventi", "Punti"]
    finestra._evento("contatto dx")
    finestra._scegli_passo("racconta")
    assert finestra.pulsanti_passo["segna"].property("passo") == "fatto"
    assert not finestra.pulsante_avanti.isVisible()


def test_tema_senza_errori(applicazione, video_di_prova, cache, tmp_path):
    """Il tema scuro: il foglio di stile si legge senza avvisi di Qt, Rubik si carica, le icone ci sono."""
    from PySide6.QtCore import qInstallMessageHandler

    from tva_app.tema import applica_tema, carica_caratteri, icona

    avvisi = []
    precedente = qInstallMessageHandler(lambda _tipo, _contesto, messaggio: avvisi.append(messaggio))
    stile, tavolozza, carattere = applicazione.style().name(), applicazione.palette(), applicazione.font()
    try:
        applica_tema(applicazione)
        finestra = Finestra(Analisi.da_video(video_di_prova, **cache), cartella_proxy=tmp_path / "proxy")
        finestra.show()
        QTest.qWait(50)
        finestra.analisi.modificata = False  # niente domanda di salvataggio alla chiusura
        finestra.close()
        assert not [a for a in avvisi if "style" in a.lower() or "parse" in a.lower()], avvisi
    finally:
        qInstallMessageHandler(precedente)
        applicazione.setStyleSheet("")
        applicazione.setStyle(stile)
        applicazione.setPalette(tavolozza)
        applicazione.setFont(carattere)
    assert carica_caratteri() == "Rubik"
    assert not icona("momento").isNull()


def test_video_con_la_registrazione_tekna_cam_lab(applicazione, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from tva_io.sintetici import genera_registrazione_lab

    js = genera_registrazione_lab(tmp_path)
    domande, avvisi = [], []
    monkeypatch.setattr(
        QMessageBox, "question", lambda *a: domande.append(a[2]) or QMessageBox.StandardButton.Yes
    )
    monkeypatch.setattr(QMessageBox, "information", lambda _f, _t, testo: avvisi.append(testo))
    finestra = Finestra(None, cartella_proxy=tmp_path / "proxy")
    finestra.show()
    try:
        finestra.apri_video(js.with_suffix(".mp4"))  # come da "Apri con" o da File → Apri video
        assert "Tekna-Cam Lab" in domande[0]
        assert len(finestra.analisi.sorgenti_segnale) == 2 and _attendi(finestra.grafici.isVisible)
        assert "non trasmetteva" in avvisi[0]
        assert finestra.elenco_segnali.count() == 2
    finally:
        if finestra.analisi is not None:
            finestra.analisi.modificata = False
        finestra.close()


def test_rotella_scorre_i_frame(finestra):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QWheelEvent

    vista, linea, analisi = finestra.vista, finestra.cursore, finestra.analisi

    def rotella(widget, delta, modificatori=Qt.KeyboardModifier.NoModifier):
        evento = QWheelEvent(
            QPointF(100, 20), QPointF(100, 20), QPoint(), QPoint(0, delta), Qt.MouseButton.NoButton,
            modificatori, Qt.ScrollPhase.NoScrollPhase, False,
        )  # fmt: skip
        QApplication.sendEvent(widget, evento)

    finestra._vai(10)
    rotella(vista, -120)  # giù: avanti
    assert analisi.indice == 11
    rotella(vista, 120)
    rotella(vista, 120)
    assert analisi.indice == 9
    rotella(vista, -120, Qt.KeyboardModifier.ShiftModifier)
    assert analisi.indice == 19
    for _ in range(3):  # il touchpad manda frazioni di scatto: si sommano
        rotella(vista, -40)
    assert analisi.indice == 20
    rotella(linea, -240)  # anche sulla linea del tempo
    assert analisi.indice == 22

    assert _attendi(lambda: vista.immagine is not None)
    rotella(vista, 120, Qt.KeyboardModifier.ControlModifier)  # Ctrl: zoom, il frame resta
    assert vista.inquadratura.zoom > 1 and analisi.indice == 22


def test_traccia_trascinata_e_imu_sul_video(applicazione, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from tva_app.controllo import METODO_A_MANO
    from tva_io.sintetici import genera_registrazione_lab

    js = genera_registrazione_lab(tmp_path)
    monkeypatch.setattr(QMessageBox, "information", lambda *_: None)  # gli avvisi dell'apertura
    finestra = Finestra(None, cartella_proxy=tmp_path / "proxy")
    finestra.resize(1200, 800)
    finestra.show()
    try:
        finestra.apri_registrazione_lab(js)
        analisi, grafici = finestra.analisi, finestra.grafici
        id_sorgente = analisi.sorgenti_segnale[0].id
        analisi.mostra_canale(id_sorgente, "acc z", True)
        finestra._riempi_segnali(id_sorgente)
        assert _attendi(grafici.isVisible)
        grafici.resize(1000, 300)
        grafici.repaint()
        corsia, *_ = grafici._corsie[0]
        y = round(corsia.center().y())
        campione = int(analisi.segnale(id_sorgente).tempi_ns[200])

        def secondi():
            return float(
                analisi.secondi_dal_primo_frame(analisi.sessione.in_master(id_sorgente, campione)[0])
            )

        prima, ns_per_pixel = secondi(), grafici._ns_per_pixel()
        QTest.mousePress(grafici, Qt.MouseButton.LeftButton, pos=QPoint(400, y))
        QTest.mouseMove(grafici, QPoint(460, y))
        assert grafici.scorrimento is not None  # anteprima mentre si trascina
        QTest.mouseRelease(grafici, Qt.MouseButton.LeftButton, pos=QPoint(460, y))
        assert secondi() - prima == pytest.approx(60 * ns_per_pixel / 1e9, rel=0.02)
        assert METODO_A_MANO in [c.metodo for c in analisi.coppie_sincronizzazione(id_sorgente)]
        assert grafici.punto_scelto is None  # trascinare non sceglie un istante
        finestra._sposta_segnale_scelto(1)
        assert secondi() - prima == pytest.approx(60 * ns_per_pixel / 1e9 + 0.001, rel=0.02)

        # Il sensore sul video: preso dal vassoio e messo con un clic fra due punti del corpo.
        from tva_core import Verso

        analisi.dichiara_verso(Verso.DESTRA)
        finestra._scegli_passo("segna")
        finestra._vai(100)
        assert _attendi(lambda: finestra.vista.tap_possibile)
        for punto, (x, y) in {"anca dx": (30.0, 20.0), "ginocchio dx": (34.0, 40.0)}.items():
            analisi.punto_corrente = punto
            finestra._tap(x, y)
        assert finestra.vassoio.isVisible() and id_sorgente in finestra.vassoio.gettoni
        finestra.vassoio.prendi(id_sorgente)
        assert (
            finestra.vista.posa == id_sorgente
            and "clic sul corpo" in finestra.vassoio.gettoni[id_sorgente].text()
        )
        finestra._metti_sensore(id_sorgente, 32.0, 30.0)
        assert finestra.vista.posa is None
        sensore = analisi.sensore_sul_corpo(id_sorgente)
        assert sensore.dove() == "fra anca e ginocchio dx" and analisi.vettore_imu(id_sorgente) is not None
        assert finestra.riquadro_punto.isVisible() and finestra.riquadro_punto.chi == sensore.chi
        con = finestra.vista.grab().toImage()
        finestra.mostra_imu.setChecked(False)
        assert finestra.vista.grab().toImage() != con and not finestra.vassoio.isVisible()
    finally:
        if finestra.analisi is not None:
            finestra.analisi.modificata = False
        finestra.close()


def test_dialogo_appoggi_dagli_imu(applicazione, tmp_path):
    import numpy as np

    from tva_app.dialoghi import DialogoAppoggiImu
    from tva_io import importa_segnale, leggi_anteprima, proponi_mappa
    from tva_io.sintetici import genera_video

    t = np.arange(0, 2.5, 0.005)
    righe = ["t (s),ax (g),ay (g),az (g),gx (deg/s),gy (deg/s),gz (deg/s)"]
    for x in t:
        impatto = sum(14 * np.exp(-(((x - c) / 0.008) ** 2)) for c in (0.3, 0.77, 1.24, 1.71))
        spinta = sum(-950 * np.exp(-(((x - c - 0.15) / 0.025) ** 2)) for c in (0.3, 0.77, 1.24, 1.71))
        frustata = sum(11 * np.exp(-(((x - c - 0.15) / 0.008) ** 2)) for c in (0.3, 0.77, 1.24, 1.71))
        righe.append(f"{x:.3f},0,{frustata:.4f},{1 + impatto:.4f},{spinta:.2f},0,0")
    imu = tmp_path / "imu-piede-sx.csv"
    imu.write_text("\n".join(righe) + "\n")
    video = genera_video(tmp_path / "v.mov", [i * 375 for i in range(600)], larghezza=64, altezza=48)
    finestra = Finestra(
        Analisi.da_video(video, cartella_cache=tmp_path / "cache"), cartella_proxy=tmp_path / "p"
    )
    finestra.show()
    try:
        analisi = finestra.analisi
        analisi.aggiungi_segnale(
            importa_segnale(imu, proponi_mappa(leggi_anteprima(imu)), "piede-sx").sorgente
        )
        for c in (0.3, 0.77, 1.24):
            analisi.vai(int(np.ceil((c - 0.03) * 240)))
            analisi.aggiungi_evento("contatto sx")
        finestra._appoggi_imu()
        dialogo = finestra.dialogo_appoggi_imu
        assert isinstance(dialogo, DialogoAppoggiImu) and dialogo.lato.currentText() == "sx"
        assert dialogo.tabella.rowCount() == 4
        assert "IMU +30 ms in mediana" in dialogo.riepilogo.text().replace("+31", "+30").replace("+29", "+30")
        # Senza uno stacco segnato il ritardo non si misura (l'impatto si confonde con la frustata).
        assert not dialogo.allinea.isEnabled() and "non misurabile" in dialogo.riepilogo.text()
        assert dialogo.aggiungi.isEnabled()
        analisi.vai(int(np.ceil((0.3 + 0.15 - 0.03) * 240)))
        analisi.aggiungi_evento("stacco sx")
        dialogo.aggiorna()
        testo = dialogo.riepilogo.text().replace("+31", "+30").replace("+29", "+30")
        assert dialogo.allinea.isEnabled() and "segue il video di +30 ms" in testo
        assert not dialogo.aggiungi.isEnabled() and "allinealo prima" in dialogo.aggiungi.toolTip()
        dialogo._vai(1, 0)
        assert analisi.indice == int(np.ceil(0.77 * 240))
        dialogo._allinea()
        assert "spostata di -3" in dialogo.riepilogo.text() and dialogo.aggiungi.isEnabled()
        dialogo.close()
    finally:
        finestra.analisi.modificata = False
        finestra.close()


def test_appoggi_sulla_linea_del_tempo_nei_grafici_e_sul_video(applicazione, tmp_path):

    from tva_io import importa_segnale, leggi_anteprima, proponi_mappa
    from tva_io.sintetici import genera_video

    video = genera_video(tmp_path / "v.mov", [i * 375 for i in range(600)], larghezza=64, altezza=48)
    finestra = Finestra(
        Analisi.da_video(video, cartella_cache=tmp_path / "cache"), cartella_proxy=tmp_path / "p"
    )
    finestra.resize(1200, 800)
    finestra.show()
    try:
        analisi, linea = finestra.analisi, finestra.cursore
        for frame, etichetta in (
            (24, "contatto dx"),
            (48, "stacco dx"),
            (78, "contatto sx"),
            (102, "stacco sx"),
        ):
            analisi.vai(frame)
            analisi.aggiungi_evento(etichetta)
        righe = ["t (s),az (g)"] + [f"{i / 200:.3f},1" for i in range(500)]
        imu = tmp_path / "sacro.csv"
        imu.write_text("\n".join(righe) + "\n")
        analisi.aggiungi_segnale(importa_segnale(imu, proponi_mappa(leggi_anteprima(imu)), "sacro").sorgente)
        finestra._riempi_segnali("sacro")
        finestra._vai(36)
        assert _attendi(lambda: finestra.vista.tap_possibile)
        prima_video, prima_grafici = finestra.vista.grab().toImage(), finestra.grafici.grab().toImage()

        finestra.fonte_appoggi.setCurrentIndex(finestra.fonte_appoggi.findData("eventi"))
        assert linea.height() > 34  # le due strisce sotto la linea
        x = linea._x_dai_secondi(analisi.fasi_di_appoggio("eventi")[0].inizio_s) + 4
        y = linea._y_riga(0) + 2
        fase, volo = linea.fase_sotto(x, y)
        assert fase.lato == "dx" and volo is not None and volo[1] - volo[0] == pytest.approx(30 / 240)
        assert linea.fase_sotto(x, linea._y_riga(1) + 2) is None  # nella striscia del sinistro, lì è volo
        QTest.mouseClick(linea, Qt.MouseButton.LeftButton, pos=QPoint(round(x), round(y)))
        assert analisi.indice == 24  # un clic sulla fascia porta al contatto
        finestra._vai(36)
        assert finestra.grafici.grab().toImage() != prima_grafici  # lo sfondo degli appoggi

        finestra.mostra_fase.setChecked(True)
        assert analisi.fase_nel_frame("eventi").tipo == "appoggio"
        assert finestra.vista.grab().toImage() != prima_video
        finestra.fonte_appoggi.setCurrentIndex(finestra.fonte_appoggi.findData("nessuna"))
        # Senza le strisce degli appoggi resta la corsia delle immagini chiave (ci sono eventi): 34 + 18.
        assert linea.height() == 34 + 18 and not finestra.mostra_fase.isEnabled()
    finally:
        finestra.analisi.modificata = False
        finestra.close()


def test_modulo_e_segni_del_rilevamento_nei_grafici(applicazione, tmp_path):
    import numpy as np

    from tva_io import importa_segnale, leggi_anteprima, proponi_mappa
    from tva_io.sintetici import genera_video

    t = np.arange(0, 2.5, 0.005)
    righe = ["t (s),ax (g),ay (g),az (g),gx (deg/s),gy (deg/s),gz (deg/s)"]
    for x in t:  # sensore montato di lato: l'impatto è soprattutto sull'asse y
        impatto = sum(14 * np.exp(-(((x - c) / 0.008) ** 2)) for c in (0.3, 0.77, 1.24))
        spinta = sum(-950 * np.exp(-(((x - c - 0.15) / 0.025) ** 2)) for c in (0.3, 0.77, 1.24))
        righe.append(f"{x:.3f},{0.2 * impatto:.4f},{1 + impatto:.4f},{0.4 * impatto:.4f},{spinta:.2f},0,0")
    imu = tmp_path / "piede-dx.csv"
    imu.write_text("\n".join(righe) + "\n")
    video = genera_video(tmp_path / "v.mov", [i * 375 for i in range(600)], larghezza=64, altezza=48)
    finestra = Finestra(
        Analisi.da_video(video, cartella_cache=tmp_path / "cache"), cartella_proxy=tmp_path / "p"
    )
    finestra.resize(1200, 800)
    finestra.show()
    try:
        analisi = finestra.analisi
        analisi.aggiungi_segnale(
            importa_segnale(imu, proponi_mappa(leggi_anteprima(imu)), "piede-dx").sorgente
        )
        finestra._riempi_segnali("piede-dx")
        finestra._vai(round(0.5 * 240))
        assert analisi.canali_visibili() == [("piede-dx", 6)]  # il modulo
        assert len(analisi.appoggi_imu("piede-dx", "dx")) == 3
        assert _attendi(finestra.grafici.isVisible)
        con_segni = finestra.grafici.grab().toImage()
        analisi.imposta_parametri_appoggi_imu("piede-dx", 30.0, None)  # nessun impatto sopra 30 g
        assert analisi.appoggi_imu("piede-dx", "dx") == []
        assert finestra.grafici.grab().toImage() != con_segni
    finally:
        finestra.analisi.modificata = False
        finestra.close()


# --------------------------------------------------------------------------- disegni


def _schermo(vista, x, y):
    """Dal frame codificato al widget (video non ruotato)."""
    wx, wy = vista._adattamento().a_widget(x, y)
    return QPoint(round(wx), round(wy))


def _trascina(vista, da, a, modificatori=Qt.KeyboardModifier.NoModifier):
    QTest.mousePress(vista, Qt.MouseButton.LeftButton, modificatori, _schermo(vista, *da))
    QTest.mouseMove(vista, (_schermo(vista, *da) + _schermo(vista, *a)) / 2)
    QTest.mouseMove(vista, _schermo(vista, *a))
    QTest.mouseRelease(vista, Qt.MouseButton.LeftButton, modificatori, _schermo(vista, *a))


def test_freccia_disegnata_cambiata_e_tolta(finestra):
    from tva_core import TipoDisegno

    vista, analisi = finestra.vista, finestra.analisi
    assert _attendi(lambda: vista.tap_possibile)
    finestra._vai(5)
    assert _attendi(lambda: vista.tap_possibile)
    finestra.azioni_strumento["freccia"].trigger()
    assert (
        vista.strumento == "freccia"
        and finestra.pulsanti_famiglia["frecce"].defaultAction().text() == "Freccia"
    )
    _trascina(vista, (60, 60), (200, 120))
    (disegno,) = analisi.disegni()
    assert disegno.tipo is TipoDisegno.FRECCIA and disegno.ancore == ()
    assert [c for xy in disegno.punti for c in xy] == pytest.approx([60, 60, 200, 120], abs=1.0)
    assert (disegno.da, disegno.a, disegno.frame) == (5, 5, 5)  # libero: solo in questo fotogramma
    assert vista.selezionato == disegno.id and vista.opzioni.isVisible()
    assert (
        finestra.elenco_disegni.count() == 1
        and "solo nel fotogramma 6" in finestra.elenco_disegni.item(0).text()
    )

    # Accanto al disegno: colore, poi «sempre». Il disegno dopo riprende lo stile.
    blu = next(b for b in vista.opzioni.colori.buttons() if b.toolTip() == "#4FB3F0")
    blu.click()
    assert analisi.sessione.disegni[disegno.id].stile.colore == "#4FB3F0"
    sempre = vista.opzioni.quando.findText("sempre")
    vista.opzioni.quando.activated.emit(sempre)
    assert (analisi.sessione.disegni[disegno.id].da, analisi.sessione.disegni[disegno.id].a) == (None, None)
    finestra.azioni_strumento["cerchio"].trigger()
    _trascina(vista, (160, 90), (180, 90))
    cerchio = analisi.disegni()[-1]
    assert cerchio.tipo is TipoDisegno.CERCHIO and cerchio.stile.colore == "#4FB3F0"

    # Seleziona: si prende la freccia e si sposta; Canc la toglie.
    finestra.azioni_strumento["seleziona"].trigger()
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=_schermo(vista, 130, 90))  # sulla freccia
    assert vista.selezionato == disegno.id
    _trascina(vista, (130, 90), (140, 100))
    spostata = analisi.sessione.disegni[disegno.id]
    assert spostata.punti[0][0] > 60 + 5 and spostata.punti[1][1] > 120 + 5
    finestra.azione_togli_punto.trigger()
    assert disegno.id not in analisi.sessione.disegni and not vista.opzioni.isVisible()


def test_disegno_agganciato_segue_il_punto(finestra):
    vista, analisi = finestra.vista, finestra.analisi
    assert _attendi(lambda: vista.tap_possibile)
    analisi.punto_corrente = "anca dx"
    finestra._tap(100, 40)
    finestra.azioni_strumento["linea"].trigger()
    _trascina(vista, (101, 41), (220, 40))  # il primo vertice cade sull'anca: la segue
    (linea,) = analisi.disegni()
    assert linea.ancore == ("anca dx", None) and (linea.da, linea.a) == (None, None)
    # In un altro frame l'anca è altrove: la linea parte da lì.
    finestra._vai(8)
    assert _attendi(lambda: vista.tap_possibile)
    finestra._tap(120, 60)
    (nel_frame,) = analisi.disegni_da_mostrare()
    assert nel_frame.punti[0] == pytest.approx((120, 60)) and nel_frame.punti[1] == pytest.approx(
        (220, 40), abs=1
    )
    # Con Alt il vertice resta libero.
    _trascina(vista, (120, 60), (200, 150), Qt.KeyboardModifier.AltModifier)
    assert analisi.disegni()[-1].ancore == ()


def test_angolo_sui_punti_diventa_misura(finestra):
    vista, analisi = finestra.vista, finestra.analisi
    assert _attendi(lambda: vista.tap_possibile)
    for punto, xy in {"spalla dx": (100, 30), "anca dx": (110, 90), "ginocchio dx": (170, 110)}.items():
        analisi.punto_corrente = punto
        finestra._tap(*xy)
    finestra.azioni_strumento["angolo"].trigger()
    for xy in ((100, 30), (110, 90), (170, 110)):
        QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=_schermo(vista, *xy))
    assert analisi.disegni() == []
    assert "misura: angolo anca dx" in analisi.nomi_misure()
    assert "angolo anca dx" in finestra.statusBar().currentMessage()
    # Lo stesso angolo una seconda volta: c'è già.
    for xy in ((170, 110), (110, 90), (100, 30)):
        QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=_schermo(vista, *xy))
    assert "C'è già" in finestra.statusBar().currentMessage()
    # Con un vertice libero resta un disegno, con il suo valore nel frame.
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=_schermo(vista, 100, 30))
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=_schermo(vista, 110, 90))
    QTest.mouseClick(
        vista, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.AltModifier, _schermo(vista, 250, 90)
    )
    (nel_frame,) = analisi.disegni_da_mostrare()
    assert nel_frame.valore.unita == "gradi" and 0 < nel_frame.valore.valore < 180


def test_polilinea_matita_testo_e_numeri(finestra, monkeypatch):
    from PySide6.QtWidgets import QInputDialog

    from tva_core import TipoDisegno

    vista, analisi = finestra.vista, finestra.analisi
    assert _attendi(lambda: vista.tap_possibile)
    finestra.azioni_strumento["polilinea"].trigger()
    for xy in ((40, 40), (80, 100), (120, 60)):
        QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=_schermo(vista, *xy))
    QTest.mouseDClick(vista, Qt.MouseButton.LeftButton, pos=_schermo(vista, 120, 60))
    assert analisi.disegni()[-1].tipo is TipoDisegno.POLILINEA and len(analisi.disegni()[-1].punti) == 3
    # La matita: tanti punti, semplificati.
    finestra.azioni_strumento["matita"].trigger()
    QTest.mousePress(vista, Qt.MouseButton.LeftButton, pos=_schermo(vista, 30, 150))
    for x in range(32, 200, 4):
        QTest.mouseMove(vista, _schermo(vista, x, 150 - (x - 30) * 0.3))
    QTest.mouseRelease(vista, Qt.MouseButton.LeftButton, pos=_schermo(vista, 200, 99))
    matita = analisi.disegni()[-1]
    assert matita.tipo is TipoDisegno.MATITA and 2 <= len(matita.punti) < 10  # una retta: pochi punti
    # Etichetta e numeri.
    monkeypatch.setattr(QInputDialog, "getText", lambda *_a, **_k: ("spinta", True))
    finestra.azioni_strumento["etichetta"].trigger()
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=_schermo(vista, 250, 30))
    assert analisi.disegni()[-1].testo == "spinta"
    finestra.azioni_strumento["numero"].trigger()
    for xy in ((260, 120), (280, 140)):
        QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=_schermo(vista, *xy))
    assert [d.testo for d in analisi.disegni() if d.tipo is TipoDisegno.NUMERO] == ["1", "2"]
    # Esc annulla un disegno a metà.
    finestra.azioni_strumento["polilinea"].trigger()
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=_schermo(vista, 40, 40))
    QTest.keyClick(vista, Qt.Key.Key_Escape)
    assert vista._tracciato == []


def test_disegni_salvati_e_nell_immagine(finestra, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    from tva_app.controllo import Analisi as AnalisiDaFile

    vista, analisi = finestra.vista, finestra.analisi
    assert _attendi(lambda: vista.tap_possibile)
    finestra.azioni_strumento["rettangolo"].trigger()
    _trascina(vista, (40, 40), (150, 120))
    con, senza = vista.immagine_da_salvare(True), vista.immagine_da_salvare(False)
    assert con.pixelColor(40, 80) != senza.pixelColor(40, 80)  # il lato sinistro del rettangolo
    sessione = tmp_path / "prova.tva.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a, **_k: (str(sessione), ""))
    assert finestra._salva()
    riletta = AnalisiDaFile.da_file_sessione(sessione)
    assert list(riletta.sessione.disegni.values()) == analisi.disegni()


# --------------------------------------------------------------------------- montaggio


def test_montaggio_ed_esportazione(finestra, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QPushButton

    from tva_app.esportazione import DialogoEsportaVideo
    from tva_core import Montaggio

    analisi, pannello = finestra.analisi, finestra.pannello_montaggio
    secondi = analisi.secondi_camera(analisi.id_video)
    inizio, fine = analisi.estremi_sessione()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    finestra._mostra_montaggio(False)
    # X con il montaggio chiuso: si apre e taglia all'istante corrente, su tutte le tracce.
    finestra._vai(10)
    finestra.azione_taglia.trigger()
    assert pannello.isVisible() and QSettings().value("vista/montaggio", type=bool)
    pezzi = analisi.montaggio.pezzi
    assert [(p.inizio_s, p.fine_s) for p in pezzi] == [(inizio, secondi[10]), (secondi[10], fine)]
    assert pannello.scelto == 1
    # Il pezzo scelto a un quarto, poi un fermo immagine al fotogramma 15.
    pannello.velocita.pulsanti[0.25].click()
    assert analisi.montaggio.pezzi[1].velocita == 0.25
    finestra._vai(15)
    finestra.azione_fermo.trigger()
    assert [(p.velocita, p.fermo) for p in analisi.montaggio.pezzi] == [
        (1.0, False),
        (0.25, False),
        (1.0, True),
        (0.25, False),
    ]
    assert analisi.montaggio.pezzi[2].inizio_s == pytest.approx(secondi[15])
    assert pannello.durata_fermo.isVisibleTo(pannello)
    pannello.durata_fermo.setValue(1.0)
    assert analisi.montaggio.pezzi[2].fermo_s == 1.0
    # Un clic sul primo pezzo lo sceglie e porta il video lì; Maiusc+Canc lo toglie: resta velato.
    traccia = pannello.traccia
    y_pezzi = traccia._y_corsie()[("pezzi", "")][0] + 10
    QTest.mouseClick(
        traccia, Qt.MouseButton.LeftButton, pos=QPoint(round(traccia.x(secondi[4])), round(y_pezzi))
    )
    assert pannello.scelto == 0 and analisi.indice == 4
    finestra.azione_togli_pezzo.trigger()
    assert len(analisi.montaggio.pezzi) == 3 and analisi.montaggio.tolti(inizio, fine) == [
        (inizio, secondi[10])
    ]
    # Il bordo destro dell'ultimo pezzo, trascinato indietro, lo accorcia.
    ultimo = analisi.montaggio.pezzi[2]
    QTest.mouseClick(
        traccia, Qt.MouseButton.LeftButton, pos=QPoint(round(traccia.x(secondi[25])), round(y_pezzi))
    )
    assert pannello.scelto == 2
    da = QPoint(round(traccia.x(ultimo.fine_s)), round(y_pezzi))
    QTest.mousePress(traccia, Qt.MouseButton.LeftButton, pos=da)
    QTest.mouseMove(traccia, da - QPoint(60, 0))
    QTest.mouseRelease(traccia, Qt.MouseButton.LeftButton, pos=da - QPoint(60, 0))
    assert secondi[15] < analisi.montaggio.pezzi[2].fine_s < ultimo.fine_s
    # Ristretto al montaggio, la parte tolta non ha più posto.
    pannello.ristretto.setChecked(True)
    assert traccia.x(secondi[5]) is None and traccia.x(secondi[20]) is not None
    pannello.ristretto.setChecked(False)

    # Esporta: il video c'è e la sessione tiene il montaggio.
    monkeypatch.setattr(DialogoEsportaVideo, "exec", lambda _self: 1)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a, **_k: (str(tmp_path / "corsa"), ""))
    finestra._esporta_video()
    assert (tmp_path / "corsa.mp4").stat().st_size > 0
    assert "Video esportato: corsa.mp4" in finestra.statusBar().currentMessage()
    sessione = tmp_path / "montaggio.tva.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a, **_k: (str(sessione), ""))
    assert finestra._salva()
    assert Analisi.da_file_sessione(sessione).montaggio == analisi.montaggio
    # «Tutta la sessione» ricomincia.
    next(b for b in pannello.findChildren(QPushButton) if b.text() == "Tutta la sessione").click()
    assert analisi.montaggio == Montaggio.intero(inizio, fine)


def test_anteprima_del_montaggio(finestra):
    analisi, pannello = finestra.analisi, finestra.pannello_montaggio
    assert _attendi(lambda: finestra.vista.tap_possibile)
    finestra._vai(10)
    finestra.azione_taglia.trigger()
    pannello.scegli(0)
    pannello._cambia_scelto(velocita=0.25)  # il primo pezzo, fino al fotogramma 10, a un quarto
    finestra._vai(0)
    orologio = [100.0]
    finestra.orologio = lambda: orologio[0]
    finestra.azione_anteprima.trigger()
    assert finestra._anteprima is not None and pannello.anteprima.text().startswith("⏸")
    # 0,6 s di anteprima a un quarto: 0,15 s veri dall'inizio del pezzo, mezzo fotogramma prima di 0.
    orologio[0] += 0.6
    finestra._passo_anteprima()
    assert analisi.indice == 4
    # Alla fine si ferma sull'ultimo istante.
    orologio[0] += 10.0
    finestra._passo_anteprima()
    assert finestra._anteprima is None and analisi.indice == 29 and pannello.anteprima.text().startswith("▶")
    # Navigare a mano la ferma.
    finestra.azione_anteprima.trigger()
    assert finestra._anteprima is not None
    finestra._vai(5)
    assert finestra._anteprima is None


# --------------------------------------------------------------------------- come si vede il video


def test_zoom_specchio_e_rotazione(finestra):
    vista, analisi = finestra.vista, finestra.analisi
    assert _attendi(lambda: vista.tap_possibile)
    (wi, hi), (ww, hw) = vista._dimensioni()
    vista.zoom_a("riempi")
    assert vista.inquadratura.zoom == pytest.approx(max(ww / wi, hw / hi) / min(ww / wi, hw / hi))
    vista.zoom_a("adatta")
    assert vista.inquadratura.zoom == 1.0
    assert vista.comandi is not None and vista.comandi.isVisible()

    analisi.punto_corrente = "anca dx"
    finestra._tap(100, 40)
    # Specchiato: il punto si vede dall'altra parte, e un clic lì lo prende ancora.
    finestra._specchia_vista()
    assert analisi.specchio() and vista.specchio
    adattamento = vista._adattamento()
    assert vista._a_widget(adattamento, 100, 40).x() == pytest.approx(adattamento.a_widget(319 - 100, 40)[0])
    analisi.punto_corrente = "caviglia dx"
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=_schermo(vista, 319 - 100, 40))
    assert analisi.punto_corrente == "anca dx"
    analisi.punto_corrente = "caviglia dx"
    QTest.mouseClick(vista, Qt.MouseButton.LeftButton, pos=_schermo(vista, 319 - 160, 100))
    caviglia = next(p for p in analisi.punti_nel_frame() if p.punto == "caviglia dx")
    assert (caviglia.x, caviglia.y) == pytest.approx((160, 100), abs=1.0)  # nel frame codificato, come sempre
    finestra._specchia_vista()
    assert not analisi.specchio()

    # Ruotata di 90°: la vista si ricostruisce; i punti non cambiano.
    finestra._ruota_vista()
    assert analisi.quarti_vista() == 3 and finestra.vista.quarti == 3
    assert analisi.sessione.presentazione["vista_video"][analisi.id_video]["quarti"] == 3
    assert _attendi(lambda: finestra.vista.tap_possibile)
    assert (finestra.vista.immagine.width(), finestra.vista.immagine.height()) == (180, 320)
    anca = next(p for p in analisi.punti_nel_frame() if p.punto == "anca dx")
    assert (anca.x, anca.y) == pytest.approx((100, 40))


def test_riflettore_lente_griglia_e_schermo_intero(finestra):
    from tva_core import TipoDisegno

    vista, analisi = finestra.vista, finestra.analisi
    assert _attendi(lambda: vista.tap_possibile)
    finestra.azioni_strumento["riflettore"].trigger()
    _trascina(vista, (200, 90), (240, 90))
    finestra.azioni_strumento["lente"].trigger()
    _trascina(vista, (60, 60), (90, 60))
    assert [d.tipo for d in analisi.disegni()] == [TipoDisegno.RIFLETTORE, TipoDisegno.LENTE]
    con, senza = vista.immagine_da_salvare(True), vista.immagine_da_salvare(False)
    # Fuori dal riflettore l'immagine è più scura; dentro, uguale.
    assert con.pixelColor(300, 170).lightness() < senza.pixelColor(300, 170).lightness() - 30
    assert abs(con.pixelColor(205, 92).lightness() - senza.pixelColor(205, 92).lightness()) < 8
    # Nella lente, ingrandita: a 20 pixel dal centro si vede quello che sta a 10.
    assert abs(con.pixelColor(80, 75).lightness() - senza.pixelColor(70, 67).lightness()) < 12
    prima = finestra.mostra_griglia.isChecked()  # l'impostazione si ricorda fra una prova e l'altra
    finestra.azione_griglia.trigger()
    assert finestra.mostra_griglia.isChecked() != prima and vista.mostra_griglia != prima
    finestra.azione_griglia.trigger()
    assert vista.mostra_griglia == prima
    finestra._schermo_intero()
    assert not finestra.lati.widget(1).isVisible() and not finestra.menuWidget().isVisible()
    finestra._schermo_intero()
    assert finestra.lati.widget(1).isVisible() and finestra.menuWidget().isVisible()


# --------------------------------------------------------------------------- annulla e ripeti


def test_annulla_e_ripeti(finestra):
    vista, analisi = finestra.vista, finestra.analisi
    assert _attendi(lambda: vista.tap_possibile)
    assert not finestra.azione_annulla.isEnabled() and not finestra.azione_ripeti.isEnabled()

    def punti():
        return {p.punto: (p.x, p.y) for p in analisi.punti_nel_frame()}

    analisi.punto_corrente = "anca dx"
    finestra._tap(100, 40)
    finestra._registra_storia()
    finestra._evento("contatto dx")
    finestra._registra_storia()
    finestra.azioni_strumento["linea"].trigger()
    _trascina(vista, (20, 150), (200, 150))
    finestra._registra_storia()
    assert len(finestra.storia.indietro) == 3 and finestra.azione_annulla.isEnabled()

    finestra.azione_annulla.trigger()  # via la linea
    assert analisi.disegni() == [] and analisi.eventi() and "anca dx" in punti()
    finestra.azione_annulla.trigger()  # via l'evento
    assert analisi.eventi() == [] and "anca dx" in punti()
    finestra.azione_annulla.trigger()  # via il punto
    assert "anca dx" not in punti() and not finestra.azione_annulla.isEnabled()
    assert finestra.azione_ripeti.isEnabled() and "Annullata" in finestra.statusBar().currentMessage()

    QTest.keyClick(
        finestra, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
    )
    assert punti()["anca dx"] == pytest.approx((100, 40))
    finestra.azione_ripeti.trigger()
    assert analisi.eventi() and analisi.disegni() == []
    # Una modifica nuova dopo un annulla cancella i passi da rifare.
    analisi.punto_corrente = "caviglia dx"
    finestra._tap(150, 120)
    finestra._registra_storia()
    assert not finestra.azione_ripeti.isEnabled()
    assert [d.tipo for d in analisi.disegni()] == []
    finestra.azione_annulla.trigger()
    assert "caviglia dx" not in punti() and analisi.eventi()


def test_annulla_ripristina_le_sorgenti(applicazione, video_di_prova, cache, tmp_path):
    """Un sensore aggiunto e tolto con annulla: la sorgente torna quella di prima, senza rileggere il file."""
    from tva_app.storia import Storia
    from tva_io import importa_segnale, leggi_anteprima, proponi_mappa

    analisi = Analisi.da_video(video_di_prova, **cache)
    storia = Storia(analisi)
    file = tmp_path / "imu.csv"
    file.write_text(
        "t (s),ax (g),ay (g),az (g)\n" + "\n".join(f"{1000 + i / 200:.4f},0,0,1" for i in range(200)) + "\n"
    )
    sorgente = importa_segnale(file, proponi_mappa(leggi_anteprima(file)), "imu").sorgente
    analisi.aggiungi_segnale(sorgente)
    assert storia.registra()
    assert storia.annulla() and analisi.sorgenti_segnale == []
    assert storia.ripeti() and analisi.sessione.sorgenti["imu"] is sorgente
    assert not storia.registra()  # rifare non è una modifica nuova
