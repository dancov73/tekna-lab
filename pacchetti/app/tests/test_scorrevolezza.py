"""Scorrere i frame e modificare la sessione senza rifare ogni volta tutti i calcoli e tutti i disegni.

Qui non si misurano i tempi (cambiano da un PC all'altro): si controlla che il lavoro pesante si faccia
una volta sola e che i risultati tenuti in memoria non restino mai vecchi.
"""

import os
import time

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPointF, QSettings, Qt
from PySide6.QtGui import QMouseEvent, QPolygonF
from PySide6.QtWidgets import QApplication

from tva_app import decodifica
from tva_app.controllo import PUNTI, TEMPI, Analisi
from tva_app.decodifica import ORIGINALE, PROXY, Decodificatore
from tva_app.finestra import Finestra
from tva_app.geometria import penna_sottile, spezzata
from tva_core import Montaggio, Pezzo, TipoDisegno
from tva_io import genera_proxy
from tva_io.sintetici import genera_video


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
    finestra = Finestra(Analisi.da_video(video_di_prova, **cache), cartella_proxy=tmp_path / "proxy")
    finestra.resize(1200, 700)
    finestra.show()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


@pytest.fixture
def analisi(video_di_prova, cache):
    return Analisi.da_video(video_di_prova, **cache)


def _tocca(analisi, punto, x, y):
    analisi.punto_corrente = punto
    analisi.tocca(x, y)


# --------------------------------------------------------------------------- scorrere


def test_scorrendo_si_muove_subito_il_video_e_i_pannelli_quando_ci_si_ferma(finestra):
    analisi = finestra.analisi
    aggiornamenti = []
    originale = finestra._aggiorna
    finestra._aggiorna = lambda: (aggiornamenti.append(analisi.indice), originale())[1]
    finestra.timer_aggiorna.timeout.disconnect()
    finestra.timer_aggiorna.timeout.connect(finestra._aggiorna)

    for _ in range(5):
        finestra._sposta(1)  # frecce, rotella
    assert analisi.indice == 5 and "frame 6 /" in finestra.posizione.text()  # la posizione è già quella
    assert aggiornamenti == [] and finestra.timer_aggiorna.isActive()  # elenchi e pannelli aspettano
    finestra.cursore.setValue(9)  # la linea del tempo
    assert analisi.indice == 9 and aggiornamenti == []
    assert _attendi(lambda: aggiornamenti == [9], 2)  # una volta sola, sul frame dove ci si è fermati
    assert not finestra.timer_aggiorna.isActive()

    finestra._vai(12)  # un salto diretto aggiorna tutto subito
    assert aggiornamenti == [9, 12] and not finestra.timer_aggiorna.isActive()
    finestra._sposta(1)
    analisi.punto_corrente = "anca dx"
    finestra._tap(100, 40)  # una modifica non aspetta lo scorrimento
    assert aggiornamenti[-1] == 13 and not finestra.timer_aggiorna.isActive()


def test_il_cursore_trascinato_segue_solo_l_ultimo_movimento(finestra):
    linea, analisi = finestra.cursore, finestra.analisi
    cambi = []
    linea.valueChanged.connect(cambi.append)

    def mouse(tipo, x, pulsante, premuti):
        posizione = QPointF(x, 6)
        evento = QMouseEvent(
            tipo, posizione, linea.mapToGlobal(posizione), pulsante, premuti, Qt.KeyboardModifier.NoModifier
        )
        QApplication.sendEvent(linea, evento)

    sinistro, nessuno = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
    mouse(QEvent.Type.MouseButtonPress, linea._x(2), sinistro, sinistro)
    assert analisi.indice == 2 and cambi == [2]  # il clic vale subito
    for indice in (5, 9, 14, 20):  # quattro movimenti prima che il programma torni a guardare
        mouse(QEvent.Type.MouseMove, linea._x(indice), nessuno, sinistro)
    assert analisi.indice == 2
    QApplication.processEvents()
    assert analisi.indice == 20 and cambi == [2, 20]  # uno spostamento solo, all'ultimo punto
    mouse(QEvent.Type.MouseMove, linea._x(25), nessuno, sinistro)
    mouse(QEvent.Type.MouseButtonRelease, linea._x(25), sinistro, nessuno)
    assert analisi.indice == 25  # lasciando il tasto, l'ultimo movimento vale subito


def test_fondi_della_linea_del_tempo_e_del_montaggio_disegnati_una_volta(finestra):
    analisi, linea = finestra.analisi, finestra.cursore
    finestra._mostra_montaggio(True)
    traccia = finestra.pannello_montaggio.traccia
    QApplication.processEvents()
    linea.grab(), traccia.grab()
    fondi = (linea.fondi_disegnati, traccia.fondi_disegnati)
    for indice in (3, 8, 15):  # cambia solo il frame: si muovono cursore e testina
        finestra._vai(indice)
        linea.grab(), traccia.grab()
    assert (linea.fondi_disegnati, traccia.fondi_disegnati) == fondi

    analisi.punto_corrente = "anca dx"
    finestra._tap(100, 40)  # un punto: la linea del tempo non cambia, le corsie del montaggio sì
    linea.grab(), traccia.grab()
    assert linea.fondi_disegnati == fondi[0] and traccia.fondi_disegnati == fondi[1] + 1
    finestra._evento("contatto dx")  # un evento: un segno in più sulla linea e sulle corsie
    linea.grab(), traccia.grab()
    assert linea.fondi_disegnati == fondi[0] + 1 and traccia.fondi_disegnati == fondi[1] + 2
    # Il fondo tenuto da parte è uguale a quello ridisegnato da capo.
    tenuto = traccia.grab().toImage()
    traccia._fondo = None
    assert traccia.grab().toImage() == tenuto
    tenuto = linea.grab().toImage()
    linea._fondo = None
    assert linea.grab().toImage() == tenuto


def test_annulla_senza_ricostruire_la_finestra(finestra, tmp_path):
    from tva_io import importa_segnale, leggi_anteprima, proponi_mappa

    analisi, vista = finestra.analisi, finestra.vista
    analisi.punto_corrente = "anca dx"
    finestra._tap(100, 40)
    finestra._registra_storia()
    finestra._evento("contatto dx")
    finestra._registra_storia()
    finestra.azione_annulla.trigger()  # via l'evento: cambiano solo i contenuti
    assert analisi.eventi() == [] and finestra.vista is vista
    assert "nessuno" in finestra.testo_eventi.text()  # i pannelli sono aggiornati
    finestra.azione_annulla.trigger()
    assert analisi.punti_nel_frame() == [] and finestra.vista is vista
    finestra.azione_ripeti.trigger()
    assert [p.punto for p in analisi.punti_nel_frame()] == ["anca dx"] and finestra.vista is vista

    # Un sensore aggiunto cambia la struttura della sessione: lì la finestra si ricostruisce.
    file = tmp_path / "imu.csv"
    file.write_text(
        "t (s),ax (g),ay (g),az (g)\n" + "\n".join(f"{1000 + i / 200:.4f},0,0,1" for i in range(200)) + "\n"
    )
    analisi.aggiungi_segnale(importa_segnale(file, proponi_mappa(leggi_anteprima(file)), "imu").sorgente)
    finestra._riempi_segnali(None)
    finestra._registra_storia()
    finestra.azione_annulla.trigger()
    assert analisi.sorgenti_segnale == [] and finestra.vista is not vista
    assert finestra.elenco_segnali.count() == 0


# --------------------------------------------------------------------------- calcoli tenuti in memoria


def test_una_modifica_rifa_solo_i_calcoli_che_tocca(analisi):
    conti = {"punti": 0, "tempi": 0, "tutto": 0}

    def chiedi():
        for nome, dipende in (("punti", PUNTI), ("tempi", TEMPI), ("tutto", None)):
            analisi._ricorda((nome,), lambda nome=nome: conti.__setitem__(nome, conti[nome] + 1), dipende)

    chiedi()
    chiedi()
    assert conti == {"punti": 1, "tempi": 1, "tutto": 1}
    revisione, tempi = analisi.revisione, analisi.revisione_dei_tempi
    _tocca(analisi, "anca dx", 100, 50)  # un punto: non tocca eventi, appoggi, sincronizzazioni
    chiedi()
    assert conti == {"punti": 2, "tempi": 1, "tutto": 2}
    assert analisi.revisione == revisione + 1 and analisi.revisione_dei_tempi == tempi
    analisi.aggiungi_evento("contatto dx")  # un evento: non tocca centro di massa e misure
    chiedi()
    assert conti == {"punti": 2, "tempi": 2, "tutto": 3} and analisi.revisione_dei_tempi == tempi + 1
    analisi.aggiungi_disegno(TipoDisegno.LINEA, [(1, 1), (9, 9)])  # un disegno: solo come si presenta
    analisi.imposta_montaggio(Montaggio((Pezzo(0.0, 0.5),)))
    chiedi()
    assert conti == {"punti": 2, "tempi": 2, "tutto": 4}
    analisi.modificata = True  # non si sa che cosa è cambiato: tutto
    chiedi()
    assert conti == {"punti": 3, "tempi": 3, "tutto": 5}
    analisi.modificata = False  # salvare non cambia nulla
    chiedi()
    assert conti == {"punti": 3, "tempi": 3, "tutto": 5}


def test_misure_e_centro_di_massa_mai_vecchi(corsa):
    from tva_app.controllo import PREFISSO_LIBERA, TIPI_MISURA_LIBERA

    analisi = corsa.analisi
    corsa.corpo_nei_voli(analisi)
    analisi.vai(3)  # un frame di volo, con tutti i punti del corpo
    for punto, (x, y) in {
        "anca dx": (100, 50),
        "ginocchio dx": (100, 100),
        "caviglia dx": (150, 100),
    }.items():
        _tocca(analisi, punto, x, y)
    analisi.aggiungi_misura_libera("tibia", TIPI_MISURA_LIBERA[0], ["ginocchio dx", "caviglia dx"])
    angolo = analisi.nome_misura("angolo interno ginocchio dx")
    tibia = analisi.nome_misura(PREFISSO_LIBERA + "tibia")
    centro_di_massa = analisi.nome_centro_di_massa

    def nel_frame(nome):
        misura = analisi._misura_calcolata(nome)
        return float(misura.valori[np.flatnonzero(misura.pts == analisi.pts_corrente)[0]])

    misura, centro = analisi._misura_calcolata(angolo), analisi._punto_calcolato(centro_di_massa)
    assert analisi._misura_calcolata(angolo) is misura  # in memoria
    prima = analisi.centro_di_massa_nel_frame()

    # Un punto che la misura non usa (ma il centro di massa sì): la misura resta quella, il centro no.
    _tocca(analisi, "polso sx", 10.0, 20.0)
    assert analisi._misura_calcolata(angolo) is misura
    assert analisi._punto_calcolato(centro_di_massa) is not centro
    dopo = analisi.centro_di_massa_nel_frame()
    assert (dopo.x, dopo.y) != (prima.x, prima.y)

    # Un punto libero non entra nel centro di massa: resta quello.
    centro = analisi._punto_calcolato(centro_di_massa)
    analisi.aggiungi_punto_libero("cono", fisso=True)
    _tocca(analisi, "cono", 5.0, 5.0)
    assert analisi._punto_calcolato(centro_di_massa) is centro

    # Un punto della misura: si ricalcola, e il valore nel frame è quello nuovo, come dal calcolo da capo.
    vecchio = nel_frame(angolo)
    _tocca(analisi, "caviglia dx", 180.0, 60.0)
    assert analisi._misura_calcolata(angolo) is not misura and nel_frame(angolo) != pytest.approx(vecchio)
    da_capo = analisi.sessione.calcola_misura(angolo)
    assert np.array_equal(analisi._misura_calcolata(angolo).valori, da_capo.valori)
    mostrato = next(m.valore for m in analisi.misure_nel_frame() if m.nome == "angolo interno ginocchio dx")
    assert mostrato == nel_frame(angolo)

    # Tolta la calibrazione le misure tornano in pixel: non resta in memoria quella in metri.
    in_metri = analisi._misura_calcolata(tibia)
    assert in_metri.unita == "m"
    analisi.rimuovi_calibrazione(next(iter(analisi.sessione.calibrazioni))[1])
    assert analisi._misura_calcolata(tibia).unita == "px"
    assert nel_frame(tibia) == pytest.approx(float(np.hypot(180 - 100, 60 - 100)))


def test_eventi_e_tracce_mai_vecchi(due_camere):
    analisi, id_a, id_b = due_camere
    analisi.sincronizza_da_zona_comune(id_b, id_a)
    assert analisi.eventi() == [] and analisi.eventi_uniti() == []
    analisi.vai(40)
    analisi.aggiungi_evento("contatto dx")
    assert analisi.eventi() == [(40, "contatto dx")]
    assert [e.etichetta for e in analisi.eventi_uniti()] == ["contatto dx"]
    traccia = next(t for t in analisi.tracce_camere() if t.id_video == analisi.id_video)
    assert [etichetta for _s, etichetta in traccia.eventi] == ["contatto dx"]
    lista = analisi.eventi()
    lista.append((0, "non entra nella memoria"))  # chi riceve l'elenco può cambiarlo: è una copia
    assert analisi.eventi() == [(40, "contatto dx")]
    assert analisi.cancella_eventi_nel_frame() == 1
    assert analisi.eventi() == [] and analisi.eventi_uniti() == []
    # Spostare una camera cambia i tempi di tutti i suoi frame.
    prima = analisi.secondi_camera(id_b).copy()
    analisi.sposta_camera(id_b, 50_000_000)
    assert analisi.secondi_camera(id_b)[0] == pytest.approx(prima[0] + 0.05)


# --------------------------------------------------------------------------- disegno e decodifica


def test_spezzata_e_penna_sottile(applicazione):
    x, y = np.linspace(0, 50, 300), np.sin(np.linspace(0, 9, 300)) * 20
    poligono = spezzata(x, y)
    assert isinstance(poligono, QPolygonF) and poligono.size() == 300
    assert all((poligono[i].x(), poligono[i].y()) == (x[i], y[i]) for i in range(300))
    assert spezzata(np.empty(0), np.empty(0)).size() == 0
    assert spezzata([1, 2], [3, 4])[1] == QPointF(2, 4)  # anche da elenchi
    penna = penna_sottile("#FF9900")
    assert penna.isCosmetic() and penna.widthF() == 1.0


def test_originale_rimandato_solo_a_chi_scorre(applicazione, tmp_path, monkeypatch):
    """Il proxy arriva subito; la lettura lunga dell'originale parte solo se il coach si ferma."""
    pts = [i * 3000 for i in range(150)]
    video = genera_video(tmp_path / "gop.mp4", pts, codec="mpeg4", larghezza=64, altezza=48, gop=50)
    analisi = Analisi.da_video(video, cartella_cache=tmp_path / "cache")
    proxy = genera_proxy(video, analisi.sorgente.impronta.sha256, tmp_path / "proxy")
    monkeypatch.setattr(decodifica, "ATTESA_ORIGINALE_S", 0.6)
    lettore = Decodificatore(video, analisi.video, 0)
    arrivi = []
    lettore.immagine_pronta.connect(lambda indice, _immagine, tipo: arrivi.append((indice, tipo)))
    try:
        lettore.usa_proxy(proxy)
        lettore.richiedi(0)
        assert _attendi(lambda: (0, ORIGINALE) in arrivi)
        arrivi.clear()

        # Scorrendo: 45 frame dal keyframe sono una lettura lunga. Arriva il proxy, l'originale aspetta.
        inizio = time.monotonic()
        lettore.richiedi(45, scorrendo=True)
        assert _attendi(lambda: (45, PROXY) in arrivi)
        lettore.richiedi(48, scorrendo=True)  # il coach è già altrove: l'originale del 45 non parte
        assert _attendi(lambda: (48, ORIGINALE) in arrivi)
        assert (45, ORIGINALE) not in arrivi and time.monotonic() - inizio >= 0.6
        arrivi.clear()

        # Un passo avanti è una lettura breve: l'originale arriva senza aspettare.
        inizio = time.monotonic()
        lettore.richiedi(49, scorrendo=True)
        assert _attendi(lambda: (49, ORIGINALE) in arrivi) and time.monotonic() - inizio < 0.5
        # Un salto diretto (non scorrendo) non aspetta nemmeno se la lettura è lunga.
        inizio = time.monotonic()
        lettore.richiedi(140)
        assert _attendi(lambda: (140, ORIGINALE) in arrivi) and time.monotonic() - inizio < 0.5
        # Chi scorre e poi si ferma su una lettura lunga: l'originale arriva dopo l'attesa.
        inizio = time.monotonic()
        lettore.richiedi(95, scorrendo=True)
        assert _attendi(lambda: (95, ORIGINALE) in arrivi) and time.monotonic() - inizio >= 0.6
    finally:
        lettore.chiudi()
