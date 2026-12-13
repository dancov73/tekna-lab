"""Quando si vede una misura sul video (sempre, nell'appoggio, a tratti), le corsie nella linea del tempo e la
fascia delle immagini chiave nel video esportato (tavole AO2 e AO4). Video e punti inventati."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tva_app.controllo import Analisi, unisci_tratti
from tva_app.esportazione import (
    DialogoEsportaVideo,
    Esportatore,
    OpzioniVideo,
    immagini_chiave_nel_montaggio,
)
from tva_app.timeline import ALTEZZA_CORSIA, CorsiaMisura, Timeline
from tva_core import Montaggio, Pezzo

GINOCCHIO = "angolo interno ginocchio dx"


@pytest.fixture(scope="module")
def applicazione(tmp_path_factory):
    applicazione = QApplication.instance() or QApplication([])
    QApplication.setOrganizationName("tva-test")
    QSettings.setPath(
        QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path_factory.mktemp("qt"))
    )
    QSettings().clear()
    return applicazione


def _con_la_gamba(video_di_prova, cache):
    """Un video inventato di 30 fotogrammi (1 s) con anca, ginocchio e caviglia destri in ogni fotogramma,
    un appoggio destro (contatto al 6, stacco al 12) e un momento chiave al 20."""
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
    for frame, etichetta in ((6, "contatto dx"), (12, "stacco dx"), (20, "momento chiave")):
        analisi.indice = frame
        analisi.aggiungi_evento(etichetta)
    analisi.indice = 0
    return analisi


def _si_vede(analisi, frame):
    return GINOCCHIO in {m.nome for m in analisi.misure_da_mostrare(frame)}


def test_sempre_nell_appoggio_e_a_tratti(applicazione, video_di_prova, cache):
    analisi = _con_la_gamba(video_di_prova, cache)
    assert analisi.quando_si_vede(GINOCCHIO) == ("sempre", [])
    assert all(_si_vede(analisi, f) for f in (0, 8, 25))
    assert (
        analisi.lato_della_misura(GINOCCHIO) == "dx"
        and analisi.lato_della_misura("inclinazione busto") is None
    )

    analisi.imposta_quando_si_vede(GINOCCHIO, "appoggio")
    tempi = analisi.secondi_dei_frame()
    ((contatto, stacco),) = analisi.appoggi_del_lato("dx")
    assert (
        tempi[5] < contatto < tempi[6] and tempi[11] < stacco < tempi[12]
    )  # gli eventi stanno fra due frame
    # Dal contatto all'ultimo fotogramma a terra: lo stacco segnato al 12 vuol dire in aria dal 12.
    assert [f for f in range(30) if _si_vede(analisi, f)] == list(range(6, 12))

    analisi.imposta_quando_si_vede(
        GINOCCHIO, "tratti", [(tempi[2], tempi[4]), (tempi[3], tempi[5]), (tempi[20], tempi[21])]
    )
    modo, tratti = analisi.quando_si_vede(GINOCCHIO)
    assert modo == "tratti" and len(tratti) == 2  # i due che si toccavano sono uno
    assert [f for f in range(30) if _si_vede(analisi, f)] == [2, 3, 4, 5, 20, 21]
    assert analisi.sessione.presentazione["quando_si_vede"][GINOCCHIO]["modo"] == "tratti"  # nella sessione

    analisi.imposta_quando_si_vede(GINOCCHIO, "sempre")
    assert GINOCCHIO not in analisi.sessione.presentazione["quando_si_vede"]
    with pytest.raises(ValueError):
        analisi.imposta_quando_si_vede(GINOCCHIO, "ogni tanto")
    assert unisci_tratti([(3, 4), (1, 2), (2, 2.5), (5, 5)]) == [(1, 2.5), (3, 4)]


def test_la_fascia_delle_immagini_chiave(applicazione, video_di_prova, cache):
    analisi = _con_la_gamba(video_di_prova, cache)
    assert analisi.immagini_chiave() == [] and not analisi.nella_fascia(6)
    analisi.scambia_nella_fascia(20)
    assert analisi.nella_fascia(20) and [v[2] for v in analisi.immagini_chiave()] == ["momento chiave"]
    analisi.scambia_nella_fascia(20)
    assert not analisi.nella_fascia(20)
    analisi.scambia_nella_fascia(3)  # nessun evento lì: niente
    assert analisi.immagini_chiave() == []
    analisi.metti_nella_fascia("appoggi")
    assert [v[2] for v in analisi.immagini_chiave()] == ["contatto dx", "stacco dx"]
    analisi.metti_nella_fascia("momenti")
    assert [v[2] for v in analisi.immagini_chiave()] == ["momento chiave"]
    analisi.metti_nella_fascia("nessuno")
    assert analisi.immagini_chiave() == []


def test_le_corsie_nella_linea_del_tempo(applicazione, video_di_prova, cache):
    analisi = _con_la_gamba(video_di_prova, cache)
    linea = Timeline(analisi)
    linea.setRange(0, 29)
    linea.resize(800, linea.height())
    linea.show()
    prima = linea.height()
    linea.imposta_corsie([CorsiaMisura(GINOCCHIO, "#FF9900", "sempre")], con_fascia=True)
    # La corsia delle immagini chiave e la riga del gruppo «sul video», chiuso: la corsia «sempre» non c'è.
    assert not linea.corsie_aperte and linea.corsie_mostrate() == []
    assert linea.height() == prima + 2 * (ALTEZZA_CORSIA + 2) + 2
    QTest.mouseClick(linea, Qt.MouseButton.LeftButton, pos=QPoint(60, round(linea._y_gruppo() + 7)))
    assert linea.corsie_aperte and QSettings().value("vista/corsie_aperte", type=bool)  # si ricorda
    assert linea.height() == prima + 3 * (ALTEZZA_CORSIA + 2) + 2
    linea.resize(800, linea.height())

    # Un clic su un evento nella corsia delle immagini chiave lo manda alla fascia.
    scelti = []
    linea.al_fascia = scelti.append
    y_fascia = round(linea._y_fascia() + ALTEZZA_CORSIA / 2)
    QTest.mouseClick(linea, Qt.MouseButton.LeftButton, pos=QPoint(round(linea._x(20)), y_fascia))
    assert scelti == [20]

    # Trascinando sulla corsia si fa un tratto: dal fotogramma 10 al 15 circa.
    tratti = []
    linea.al_tratti = lambda chiave, nuovi: tratti.append((chiave, nuovi))
    y = round(linea._y_corsie() + ALTEZZA_CORSIA / 2)
    QTest.mousePress(linea, Qt.MouseButton.LeftButton, pos=QPoint(round(linea._x(10)), y))
    QTest.mouseMove(linea, QPoint(round(linea._x(15)), y))
    QTest.mouseRelease(linea, Qt.MouseButton.LeftButton, pos=QPoint(round(linea._x(15)), y))
    assert _attendi(lambda: tratti)
    tempi = analisi.secondi_dei_frame()
    chiave, nuovi = tratti[0]
    assert chiave == GINOCCHIO and len(nuovi) == 1
    assert nuovi[0][0] == pytest.approx(tempi[10], abs=0.02) and nuovi[0][1] == pytest.approx(
        tempi[15], abs=0.02
    )

    # Un clic senza trascinare porta solo lì.
    QTest.mouseClick(linea, Qt.MouseButton.LeftButton, pos=QPoint(round(linea._x(25)), y))
    assert linea.value() == 25 and len(tratti) == 1

    # Chiuso il gruppo, una corsia a tratti resta: si vede quello che non è «sempre».
    linea.apri_le_corsie(False)
    linea.imposta_corsie([CorsiaMisura(GINOCCHIO, "#FF9900", "tratti", tuple(nuovi))], con_fascia=True)
    assert [c.chiave for c in linea.corsie_mostrate()] == [GINOCCHIO]
    linea.close()


def _attendi(condizione, volte=200):
    for _ in range(volte):
        QApplication.processEvents()
        if condizione():
            return True
        QTest.qWait(5)
    return False


def test_la_fascia_nel_video_esportato(applicazione, video_di_prova, cache):
    analisi = _con_la_gamba(video_di_prova, cache)
    analisi.metti_nella_fascia("appoggi")
    montaggio = Montaggio((Pezzo(0.0, 0.9),))
    chiavi = immagini_chiave_nel_montaggio(analisi, montaggio)
    # Lo stacco è segnato nel primo fotogramma in aria: la sua immagine è l'ultimo a terra, l'11.
    assert [(c.frame, c.etichetta) for c in chiavi] == [(6, "contatto dx"), (11, "stacco dx")]
    assert immagini_chiave_nel_montaggio(analisi, Montaggio((Pezzo(0.5, 0.9),))) == []  # fuori dal montaggio

    senza = Esportatore(analisi, montaggio, OpzioniVideo(), None)
    assert senza.dimensioni == (320, 180) and senza.fascia[0] == 0  # senza la scelta, niente fascia
    senza.chiudi()
    con = Esportatore(analisi, montaggio, OpzioniVideo(fascia=True), None)
    altezza, righe, per_riga, casella_w, casella_h, spazio = con.fascia
    assert righe == 1 and per_riga == 8 and con.dimensioni == (320, 180 + altezza)
    assert con.arrivate(0) == 0 and con.arrivate(len(con) - 1) == 2
    k = next(k for k in range(len(con)) if con.arrivate(k) == 1)
    immagine = con.immagine(k)
    centro = QPoint(round(spazio + casella_w / 2), round(180 + spazio + casella_h / 2))
    vuota = QPoint(round(spazio * 2 + casella_w * 1.5), round(180 + spazio + casella_h / 2))
    assert immagine.pixelColor(centro) != QColor(14, 14, 14)  # la prima immagine chiave c'è
    assert immagine.pixelColor(vuota) == QColor(14, 14, 14)  # la seconda non ancora
    bordo = immagine.pixelColor(QPoint(round(spazio), round(180 + spazio + casella_h / 2)))
    assert bordo.red() > 200 and bordo.green() > 100 and bordo.blue() < 80  # l'ultima arrivata, in arancione
    assert con._chiave(k) != con._chiave(k - 1) or con.arrivate(k) == con.arrivate(k - 1)
    con.chiudi()


def test_il_dialogo_propone_la_fascia_solo_con_le_immagini_chiave(applicazione):
    senza = DialogoEsportaVideo("1 pezzo · 1,0 s", False)
    assert not senza.fascia.isEnabled() and not senza.opzioni().fascia
    con = DialogoEsportaVideo("1 pezzo · 1,0 s", False, immagini_chiave=3)
    assert con.fascia.isEnabled() and con.opzioni().fascia and "(3)" in con.fascia.currentText()
    con.fascia.setCurrentIndex(0)
    assert not con.opzioni().fascia


def test_quello_che_il_revisore_ha_trovato(applicazione, video_di_prova, cache):
    from tva_app import storia

    analisi = _con_la_gamba(video_di_prova, cache)
    tempi = analisi.secondi_dei_frame()

    # Rifare la stessa scelta non cambia la sessione; e annullare queste scelte non ricarica la finestra.
    analisi.modificata = False
    analisi.imposta_quando_si_vede(GINOCCHIO, "sempre")
    analisi.metti_nella_fascia("nessuno")
    assert not analisi.modificata
    assert {"quando_si_vede", "fascia"} <= set(storia.PRESENTAZIONE_DEI_CONTENUTI)

    # Cambiato l'evento, la scelta di prima non vale più: il quadratino si spegne.
    analisi.scambia_nella_fascia(20)
    assert analisi.nella_fascia(20)
    analisi.indice = 20
    analisi.cancella_eventi_nel_frame()
    analisi.aggiungi_evento("arrivo")
    assert not analisi.nella_fascia(20)

    # «Tutti i momenti chiave»: un contatto con un altro nome resta un contatto.
    analisi.indice = 25
    analisi.aggiungi_evento("contatto dx 2")
    analisi.metti_nella_fascia("momenti")
    assert [v[2] for v in analisi.immagini_chiave()] == ["arrivo"]

    # Un contatto senza lo stacco dopo: l'appoggio arriva alla fine del video.
    appoggi = analisi.appoggi_del_lato("dx")
    assert len(appoggi) == 2 and appoggi[1][1] == pytest.approx(tempi[-1])

    # Un'immagine chiave alla fine esatta del montaggio arriva nell'ultima uscita.
    montaggio = Montaggio((Pezzo(0.0, float(tempi[20])),))
    esportatore = Esportatore(analisi, montaggio, OpzioniVideo(fascia=True), None)
    assert [c.frame for c in esportatore.immagini_chiave] == [20]
    assert esportatore.arrivate(len(esportatore) - 1) == 1
    esportatore.chiudi()

    # Trascinando un tratto nuovo, quelli fuori da questa camera restano com'erano.
    linea = Timeline(analisi)
    linea.setRange(0, 29)
    linea.apri_le_corsie(True)
    altrove = (5.0, 6.0)
    linea.imposta_corsie([CorsiaMisura(GINOCCHIO, "#FF9900", "tratti", (altrove,))], con_fascia=False)
    linea.resize(800, linea.height())
    linea.show()
    tratti = []
    linea.al_tratti = lambda chiave, nuovi: tratti.append(nuovi)
    y = round(linea._y_corsie() + ALTEZZA_CORSIA / 2)
    QTest.mousePress(linea, Qt.MouseButton.LeftButton, pos=QPoint(round(linea._x(10)), y))
    QTest.mouseMove(linea, QPoint(round(linea._x(14)), y))
    QTest.mouseRelease(linea, Qt.MouseButton.LeftButton, pos=QPoint(round(linea._x(14)), y))
    assert _attendi(lambda: tratti)
    assert altrove in tratti[0] and len(tratti[0]) == 2
    linea.close()
