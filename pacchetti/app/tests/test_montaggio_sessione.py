"""Il montaggio sul tempo della sessione con più camere: ruoli, cambio automatico, composizione."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from tva_app.esportazione import Esportatore, OpzioniVideo
from tva_core import Disposizione, Montaggio, Pezzo, Ruolo


@pytest.fixture
def sincronizzate(due_camere):
    analisi, id_a, id_b = due_camere
    analisi.sincronizza_da_zona_comune(id_b, id_a)
    return analisi, id_a, id_b


def test_camere_in_fila_e_cambio_automatico(sincronizzate):
    analisi, id_a, id_b = sincronizzate
    # Calibrate su tratti diversi della pista: in fila, A prima di B.
    assert analisi.ruolo_proposto(id_a) is Ruolo.IN_FILA and analisi.ruolo_proposto(id_b) is Ruolo.IN_FILA
    camere = {c.id: c for c in analisi.camere_nel_tempo()}
    assert camere[id_a].ordine < camere[id_b].ordine
    # L'atleta corre a 9,5 m/s da 5 m: A vede fino a 11 m, B da 9 m. Il cambio cade dove sta più al
    # centro di B, verso 10 m (0,5-0,6 s), non a metà della zona comune dei due video (0,77 s).
    cambio = analisi.cambi_automatici()[id_b]
    assert 0.45 < cambio < 0.65
    assert analisi.inquadratura_al(cambio - 0.05).camere == (id_a,)
    assert analisi.inquadratura_al(cambio + 0.05).camere == (id_b,)
    # Spostato a mano.
    analisi.imposta_montaggio(analisi.montaggio.con_cambio(id_b, 0.9))
    assert analisi.inquadratura_al(0.8).camere == (id_a,) and analisi.cambi_di_camera()[id_b] == 0.9
    # La stessa scena da un altro angolo: insieme, affiancate.
    analisi.imposta_ruolo(id_b, Ruolo.ANGOLO)
    insieme = analisi.inquadratura_al(0.8)
    assert insieme.camere == (id_a, id_b) and insieme.disposizione is Disposizione.AFFIANCATE
    analisi.imposta_ruolo(id_b, None)
    assert analisi.ruolo_camera(id_b) is Ruolo.IN_FILA


def test_montaggio_di_partenza_e_conversione(sincronizzate):
    analisi, id_a, _id_b = sincronizzate
    inizio, fine = analisi.estremi_sessione()
    assert inizio < 0.01 and fine == pytest.approx(0.3 + 249 / 200, abs=0.02)  # B parte 0,3 s dopo
    assert analisi.montaggio == Montaggio.intero(inizio, fine)
    # Un montaggio del formato 0.12, a fotogrammi della camera A, passa sul tempo della sessione.
    analisi.sessione.presentazione["montaggio_da_convertire"] = {
        "pezzi": [
            {"video": id_a, "inizio": 24, "fine": 47, "velocita": 0.25},
            {"video": id_a, "inizio": 60, "fine": 60, "fermo_s": 1.0},
        ]
    }
    secondi = analisi.secondi_camera(id_a)
    convertito = analisi.montaggio
    assert convertito.pezzi[0].inizio_s == pytest.approx(secondi[24]) and convertito.pezzi[0].velocita == 0.25
    assert convertito.pezzi[1].fermo and convertito.pezzi[1].inizio_s == pytest.approx(secondi[60])
    assert "montaggio_da_convertire" not in analisi.sessione.presentazione


def test_video_con_due_camere(sincronizzate, tmp_path):
    _ = QApplication.instance() or QApplication([])
    analisi, id_a, id_b = sincronizzate
    cambio = analisi.cambi_automatici()[id_b]
    montaggio = Montaggio((Pezzo(cambio - 0.1, cambio + 0.1),))
    esportatore = Esportatore(analisi, montaggio, OpzioniVideo(fps=30, sensori="nessuno"), None)
    camere = [q.camere for q in esportatore.inquadrature]
    assert camere[0] == (id_a,) and camere[-1] == (id_b,) and len(camere) == 6
    assert esportatore.scrivi(tmp_path / "in fila.mp4")
    esportatore.chiudi()
    # Altro angolo: le due camere affiancate nello stesso fotogramma, a metà larghezza.
    analisi.imposta_ruolo(id_b, Ruolo.ANGOLO)
    affiancate = Esportatore(analisi, montaggio, OpzioniVideo(fps=30, sensori="nessuno"), None)
    assert affiancate.inquadrature[0].disposizione is Disposizione.AFFIANCATE
    immagine = affiancate.immagine(0)
    affiancate.chiudi()
    sinistra, destra = immagine.copy(0, 40, 160, 100), immagine.copy(160, 40, 160, 100)
    assert not sinistra.allGray() and not destra.allGray()
    assert immagine.pixelColor(80, 10).name() == "#000000"  # le bande nere sopra le due viste
