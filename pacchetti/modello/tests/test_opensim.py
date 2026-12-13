"""OpenSim da solo, senza i file del modello (che ognuno scarica da sé): si carica e calcola? Serve
soprattutto su Windows, dove le prove con il motore intero non girano."""

import subprocess

import pytest

from tva_modello.dove import Motore, python_del_motore

PENDOLO = """
import opensim
modello = opensim.Model()
corpo = opensim.Body("asta", 1.0, opensim.Vec3(0, -0.5, 0), opensim.Inertia(0.1, 0.1, 0.1))
modello.addBody(corpo)
modello.addJoint(opensim.PinJoint("perno", modello.getGround(), corpo))
stato = modello.initSystem()
modello.realizePosition(stato)
print("altezza", round(modello.calcMassCenterPosition(stato).get(1), 6))
"""


@pytest.mark.skipif(python_del_motore() is None, reason="OpenSim non è installato")
def test_opensim_si_carica_e_calcola(tmp_path):
    motore = Motore(python_del_motore(), tmp_path)
    esito = subprocess.run(
        [str(motore.python), "-c", PENDOLO],
        env=motore.ambiente() | {"PYTHONIOENCODING": "utf-8"},
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
    )
    assert esito.returncode == 0, esito.stderr[-2000:]
    assert "altezza -0.5" in esito.stdout


@pytest.mark.skipif(python_del_motore() is None, reason="OpenSim non è installato")
def test_il_motore_si_avvia_anche_senza_i_file(tmp_path):
    """Il programma a parte parte e dice che cosa manca, invece di cadere caricandosi."""
    motore = Motore(python_del_motore(), tmp_path / "vuota")
    esito = subprocess.run(
        motore.comando(tmp_path / "non-c-e.npz", tmp_path / "risposta.npz"),
        env=motore.ambiente() | {"PYTHONIOENCODING": "utf-8"},
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
    )
    assert esito.returncode != 0 and "mancano" in esito.stdout, esito.stderr[-2000:]
