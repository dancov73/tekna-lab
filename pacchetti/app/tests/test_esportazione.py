"""Esportazione del montaggio in MP4: fotogrammi giusti, ralenti e fermi senza fotogrammi inventati,
la banda dei sensori."""

import os
from pathlib import Path

import av
import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from tva_app.controllo import Analisi
from tva_app.esportazione import Esportatore, OpzioniVideo, dimensioni_uscita, scritta_velocita
from tva_core import Montaggio, Pezzo, TipoDisegno
from tva_io import importa_segnale, leggi_anteprima, proponi_mappa


@pytest.fixture(scope="module")
def applicazione():
    return QApplication.instance() or QApplication([])


def test_dimensioni_pari_e_proporzioni():
    assert dimensioni_uscita(1920, 1080, None) == (1920, 1080)
    assert dimensioni_uscita(1920, 1080, 720) == (1280, 720)
    assert dimensioni_uscita(321, 181, None) == (320, 180)  # H.264 vuole numeri pari
    assert scritta_velocita(Pezzo(0, 1, velocita=0.25)) == "¼×"
    assert scritta_velocita(Pezzo(1, 1, fermo_s=1.0)) == "fermo"
    assert scritta_velocita(Pezzo(0, 1)) is None


def _leggi(percorso):
    with av.open(str(percorso)) as contenitore:
        stream = contenitore.streams.video[0]
        fotogrammi = [f.to_ndarray(format="rgb24") for f in contenitore.decode(stream)]
        return fotogrammi, (stream.width, stream.height, stream.codec_context.name)


def test_montaggio_esportato(applicazione, video_di_prova, cache, tmp_path):
    analisi = Analisi.da_video(video_di_prova, **cache)  # 30 fotogrammi a 30 al secondo, 320×180
    analisi.aggiungi_disegno(TipoDisegno.RETTANGOLO, [(20, 20), (120, 100)])  # solo nel fotogramma 0
    secondi = analisi.secondi_camera(analisi.id_video)
    assert secondi[10] == pytest.approx(1 / 3)
    # I fotogrammi 0-9 a metà velocità, un fermo di 0,5 s sul 20, poi 20-29 al tempo vero.
    lento, fermo = Pezzo(0.0, 1 / 3, velocita=0.5), Pezzo(2 / 3, 2 / 3, fermo_s=0.5)
    montaggio = Montaggio((lento, fermo, Pezzo(2 / 3, 1.0)))
    esportatore = Esportatore(analisi, montaggio, OpzioniVideo(fps=30), None)
    assert len(esportatore) == 20 + 15 + 10 and esportatore.dimensioni == (320, 180)
    camera = esportatore.camere[analisi.id_video]
    frame = [camera.frame_al(t) for _i, t in esportatore.uscite]
    assert frame[:4] == [0, 0, 1, 1] and set(frame[20:35]) == {20} and frame[35:] == list(range(20, 30))

    percorso = tmp_path / "montaggio.mp4"
    avanzamenti = []
    assert esportatore.scrivi(percorso, lambda fatti, totale: avanzamenti.append((fatti, totale)) or True)
    esportatore.chiudi()
    assert avanzamenti[-1] == (45, 45) and not (tmp_path / "montaggio.mp4.parziale").exists()
    fotogrammi, formato = _leggi(percorso)
    assert formato == (320, 180, "h264") and len(fotogrammi) == 45

    def arancione(fotogramma):  # il lato in alto del rettangolo, dopo la compressione
        r, _g, b = fotogramma[20, 60].astype(int)
        return r - b > 100

    assert arancione(fotogrammi[0]) and arancione(fotogrammi[1]) and not arancione(fotogrammi[4])
    # Nel ralenti la velocità è scritta in alto a destra; nell'ultimo pezzo, al tempo vero, no.
    angolo = (slice(4, 20), slice(270, 316))
    assert fotogrammi[0][angolo].std() > fotogrammi[-1][angolo].std() + 5


def test_un_video_aperto_in_un_altro_programma_si_dice_subito(
    applicazione, video_di_prova, cache, tmp_path, monkeypatch
):
    """Su Windows il video che il coach sta guardando nel lettore non si può riscrivere."""
    analisi = Analisi.da_video(video_di_prova, **cache)
    esportatore = Esportatore(analisi, analisi.montaggio, OpzioniVideo(), None)
    percorso = tmp_path / "aperto.mp4"
    percorso.write_bytes(b"il video di prima")

    def occupato(_da, _a):
        raise PermissionError(13, "in uso")

    monkeypatch.setattr("tva_app.esportazione.os.rename", occupato)
    codificati = []
    with pytest.raises(OSError, match="aperto in un altro programma"):
        esportatore.scrivi(percorso, lambda fatti, _totale: codificati.append(fatti) or True)
    esportatore.chiudi()
    assert codificati == []  # detto prima di cominciare, non dopo minuti di lavoro
    assert percorso.read_bytes() == b"il video di prima"
    assert not (tmp_path / "aperto.mp4.parziale").exists()


def test_se_il_video_viene_aperto_mentre_si_esporta_quello_nuovo_resta_accanto(
    applicazione, video_di_prova, cache, tmp_path, monkeypatch
):
    analisi = Analisi.da_video(video_di_prova, **cache)
    esportatore = Esportatore(analisi, analisi.montaggio, OpzioniVideo(), None)
    percorso = tmp_path / "aperto.mp4"
    percorso.write_bytes(b"il video di prima")
    (tmp_path / "aperto (2).mp4").write_bytes(b"un altro ancora")
    vero = Path.replace

    def occupato(da, a):
        if Path(a) == percorso:
            raise PermissionError(13, "in uso")
        return vero(da, a)

    monkeypatch.setattr(Path, "replace", occupato)
    assert esportatore.scrivi(percorso)
    esportatore.chiudi()
    assert esportatore.scritto == tmp_path / "aperto (3).mp4"
    assert percorso.read_bytes() == b"il video di prima"
    assert (tmp_path / "aperto (2).mp4").read_bytes() == b"un altro ancora"
    assert len(_leggi(esportatore.scritto)[0]) == len(esportatore)
    assert not (tmp_path / "aperto.mp4.parziale").exists()


def test_esportazione_interrotta(applicazione, video_di_prova, cache, tmp_path):
    analisi = Analisi.da_video(video_di_prova, **cache)
    esportatore = Esportatore(analisi, analisi.montaggio, OpzioniVideo(), None)
    percorso = tmp_path / "interrotto.mp4"
    assert not esportatore.scrivi(percorso, lambda fatti, _totale: fatti < 5)
    esportatore.chiudi()
    assert not percorso.exists() and not (tmp_path / "interrotto.mp4.parziale").exists()


def _imu(percorso):
    """IMU inventato a 200 Hz, con un picco ogni 0,2 s, sul suo orologio (da 1000 s)."""
    righe = ["t (s),ax (g),ay (g),az (g)"]
    for i in range(240):
        t = i / 200
        righe.append(f"{1000 + t:.4f},0,0,{1 + (6.0 if i % 40 == 0 else 0.0):.3f}")
    percorso.write_text("\n".join(righe) + "\n")
    return percorso


@pytest.mark.parametrize(
    ("sensori", "dimensioni"), [("sotto", (320, 240)), ("sopra", (320, 180)), ("accanto", (320, 180))]
)
def test_banda_dei_sensori(applicazione, video_di_prova, cache, tmp_path, sensori, dimensioni):
    analisi = Analisi.da_video(video_di_prova, **cache)
    file = _imu(tmp_path / "imu.csv")
    analisi.aggiungi_segnale(importa_segnale(file, proponi_mappa(leggi_anteprima(file)), "imu").sorgente)
    assert analisi.canali_visibili()  # i canali dell'import si vedono già nei grafici
    esportatore = Esportatore(analisi, analisi.montaggio, OpzioniVideo(sensori=sensori), None)
    assert esportatore.dimensioni == dimensioni and esportatore.banda is not None
    senza = Esportatore(analisi, analisi.montaggio, OpzioniVideo(sensori="nessuno"), None)
    con, liscia = esportatore.immagine(15), senza.immagine(15)
    esportatore.chiudi()
    senza.chiudi()
    if sensori == "sotto":
        banda = con.copy(0, 180, 320, 60)
        colori = {banda.pixelColor(x, y).name() for x in range(0, 320, 4) for y in range(0, 60, 3)}
        assert len(colori) > 5  # curve, testina e scritte sul fondo
    else:
        assert con != liscia


# --------------------------------------------------------------------------- il video ingrandito


def _arancioni(immagine, attorno=None, raggio=40):
    """I pixel del colore dei punti messi a mano, nell'immagine o attorno a un punto."""
    from PySide6.QtGui import QColor

    from tva_app.colori import COLORE_TUO

    trovati = []
    x0, y0 = (0, 0) if attorno is None else (max(0, attorno[0] - raggio), max(0, attorno[1] - raggio))
    x1 = immagine.width() if attorno is None else min(immagine.width(), attorno[0] + raggio)
    y1 = immagine.height() if attorno is None else min(immagine.height(), attorno[1] + raggio)
    for y in range(y0, y1):
        for x in range(x0, x1):
            c = QColor(immagine.pixel(x, y))
            if (
                abs(c.red() - COLORE_TUO.red()) < 30
                and abs(c.green() - COLORE_TUO.green()) < 40
                and c.blue() < 60
            ):
                trovati.append((x, y))
    return trovati


def test_il_video_ingrandito_esce_come_a_schermo(applicazione, video_di_prova, cache):
    from tva_app.esportazione import ZoomDellaVista, descrivi_zoom

    analisi = Analisi.da_video(video_di_prova, **cache)  # 320×180
    video = analisi.id_video
    montaggio = Montaggio((Pezzo(0.0, 0.2),))
    fisso = Esportatore(
        analisi, montaggio, OpzioniVideo(), None, zoom={video: ZoomDellaVista(2.0, (159.5, 89.5))}
    )
    assert fisso.ritaglio(video, 0).getRect() == (80.0, 45.0, 160.0, 90.0)  # le proporzioni del video
    assert fisso.dimensioni == (320, 180)  # il pezzo ingrandito riempie il video
    fisso.chiudi()
    al_bordo = Esportatore(
        analisi, montaggio, OpzioniVideo(), None, zoom={video: ZoomDellaVista(2.0, (5.0, 5.0))}
    )
    assert al_bordo.ritaglio(video, 0).getRect() == (0.0, 0.0, 160.0, 90.0)  # sempre dentro l'immagine
    al_bordo.chiudi()
    intero = Esportatore(
        analisi, montaggio, OpzioniVideo(intero=True), None, zoom={video: ZoomDellaVista(2.0)}
    )
    assert intero.ritaglio(video, 0) is None  # «tutto il fotogramma»
    intero.chiudi()
    assert descrivi_zoom(ZoomDellaVista(2.3, None, True)) == "come a schermo: zoom 2,3×, segue l'atleta"
    assert descrivi_zoom(None) == ""


def test_seguendo_l_atleta_il_punto_sta_al_centro_e_della_sua_misura(applicazione, video_di_prova, cache):
    from tva_app.esportazione import ZoomDellaVista

    analisi = Analisi.da_video(video_di_prova, **cache)
    video = analisi.id_video
    analisi.punto_corrente = "caviglia dx"
    for frame in range(0, 30, 2):  # un passo sì e uno no: dove manca, l'inquadratura resta dov'era
        analisi.indice = frame
        analisi.tocca(60.0 + 6.0 * frame, 100.0)
    analisi.indice = 0
    montaggio = Montaggio((Pezzo(0.0, 0.9),))
    seguito = Esportatore(
        analisi, montaggio, OpzioniVideo(), None, zoom={video: ZoomDellaVista(2.0, None, True)}
    )
    primo, centri = seguito._percorso(video)
    assert primo == 0 and len(centri) == 30
    passi = np.diff(centri[5:25, 0])
    assert np.all(passi > 0) and np.all(passi < 12)  # avanza con l'atleta, senza scatti
    k = next(i for i, (_, t) in enumerate(seguito.uscite) if seguito.camere[video].frame_al(t) == 12)
    ingrandita = seguito.immagine(k)
    dove = _arancioni(ingrandita)
    assert dove, "il punto non si vede"
    # Accanto al punto c'è il suo nome, dello stesso colore e largo secondo il carattere del sistema: si
    # guarda solo il cerchio, che è la parte più a sinistra.
    sinistra = min(x for x, _ in dove)
    cx, cy = np.mean([p for p in dove if p[0] <= sinistra + 12], axis=0)
    assert abs(cy - 90) < 25 and abs(cx - 160) < 40  # l'atleta resta vicino al centro del video
    seguito.chiudi()

    # La stessa misura che a schermo: il punto non diventa due volte più grande con lo zoom.
    analisi.indice = 12
    intero = Esportatore(analisi, Montaggio((Pezzo(0.4, 0.41),)), OpzioniVideo(), None)
    pieno = _arancioni(intero.immagine(0))
    intero.chiudi()
    assert 0.5 < len(dove) / len(pieno) < 2.0


def test_il_dialogo_dice_l_inquadratura_e_lascia_esportare_tutto(applicazione):
    from tva_app.esportazione import DialogoEsportaVideo

    senza = DialogoEsportaVideo("1 pezzo · 1,0 s", False)
    assert senza.opzioni().intero  # niente zoom: tutto il fotogramma, come sempre
    con = DialogoEsportaVideo("1 pezzo · 1,0 s", False, zoom="come a schermo: zoom 2,0×")
    assert not con.opzioni().intero and con.intero.text() == "tutto il fotogramma"
    con.intero.setChecked(True)
    assert con.opzioni().intero
