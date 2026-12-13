"""La rete dei punti del corpo. Senza i modelli (71 MB, fuori dal repository) si controlla solo che
l'ordine dei punti sia quello che il resto del programma si aspetta; con i modelli installati nella
cartella dati dell'utente, anche che la rete si carichi e risponda."""

import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from tva_core.corpo import DA_HALPE26
from tva_vision import PUNTI_HALPE26, StimatorePosa
from tva_vision.posa import thread_per_la_rete

MODELLI = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "tva" / "modelli"
"""Dove il programma installa i modelli su Linux (`tva_io.modelli.cartella_modelli`)."""


def _modello(inizio: str) -> Path:
    trovati = sorted(MODELLI.glob(f"{inizio}*/end2end.onnx")) if MODELLI.is_dir() else []
    if not trovati:
        pytest.skip(f"modello {inizio} non installato in {MODELLI}")
    return trovati[0]


def test_i_punti_della_rete_nell_ordine_atteso():
    assert len(PUNTI_HALPE26) == 26 and len(set(PUNTI_HALPE26)) == 26
    # Dove la rete e il vocabolario usano lo stesso nome, il posto dev'essere lo stesso.
    for posto, punto in DA_HALPE26.items():
        if punto in PUNTI_HALPE26:
            assert PUNTI_HALPE26[posto] == punto
    # E dove il nome cambia, la corrispondenza è quella dichiarata.
    diversi = {
        PUNTI_HALPE26[posto]: punto for posto, punto in DA_HALPE26.items() if PUNTI_HALPE26[posto] != punto
    }
    assert diversi == {
        "testa": "vertice", "alluce sx": "punta sx", "alluce dx": "punta dx",
        "mignolo sx": "metatarso sx", "mignolo dx": "metatarso dx",
    }  # fmt: skip
    assert thread_per_la_rete() >= 1


def test_la_rete_vera_si_carica_e_risponde():
    stimatore = StimatorePosa(_modello("rtmpose-m"), _modello("yolox_tiny"))
    assert stimatore.nome == "rtmpose-m" and stimatore.trova_persone
    grigio = np.full((360, 640, 3), 110, dtype=np.uint8)
    assert stimatore.persone(grigio).shape == (0, 5)  # in un'immagine vuota non c'è nessuno
    xy, fiducia = stimatore.punti(grigio, [200, 20, 440, 340])
    assert xy.shape == (26, 2) and fiducia.shape == (26,)
    assert np.all((fiducia >= 0) & (fiducia <= 1)) and float(fiducia.mean()) < 0.3  # e la rete lo sa


@pytest.mark.skipif(
    not sys.platform.startswith("linux"), reason="altrove l'identificativo sta in altri posti"
)
def test_la_rete_non_manda_dati_d_uso_a_nessuno(tmp_path):
    """Senza l'interruttore di `posa.py`, onnxruntime si scrive nella casa dell'utente un identificativo del
    computer e manda a Microsoft dei dati d'uso."""
    ambiente = {"HOME": str(tmp_path), "PATH": os.environ["PATH"]}
    carica = "import tva_vision, onnxruntime; onnxruntime.SessionOptions()"
    subprocess.run([sys.executable, "-c", carica], env=ambiente, check=True, timeout=120)
    assert not [file for file in tmp_path.rglob("*") if "onnxruntime" in file.name]
