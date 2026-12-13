"""Il modello completo: Pose2Sim con le braccia di MoBL-ARMS. La forma del tronco perde scapole e
clavicole; il resto si prova solo dove ci sono OpenSim, i file di Pose2Sim e il file delle braccia (nella
cartella dati, o indicato con `TVA_FILE_DELLE_BRACCIA`): lì si costruisce in una cartella di prova."""

import json
import os
from pathlib import Path

import numpy as np
import pytest

from tva_modello import GRUPPI
from tva_modello.braccia import braccia_estratte, cartella_braccia
from tva_modello.completo import (
    INFORMAZIONI,
    cartella_completo,
    costruisci,
    modello_completo_pronto,
    tronco_senza_cinto,
)
from tva_modello.dove import python_del_motore
from tva_modello.installa import cartella_modello, modello_installato
from tva_modello.motore import MODELLO_COMPLETO

from .conftest import corsa_finta


def _scatola(centro, lato: float, triangoli_per_faccia: int) -> np.ndarray:
    """Un pezzo chiuso: una griglia di triangoli su un quadrato, tutti collegati."""
    n = int(np.sqrt(triangoli_per_faccia / 2)) + 1
    xs = np.linspace(-lato / 2, lato / 2, n + 1)
    tri = []
    for i in range(n):
        for j in range(n):
            a, b = [xs[i], xs[j], 0], [xs[i + 1], xs[j], 0]
            c, d = [xs[i + 1], xs[j + 1], 0], [xs[i], xs[j + 1], 0]
            tri += [[a, b, c], [a, c, d]]
    return np.array(tri) + np.asarray(centro)


def test_dalla_forma_del_tronco_si_tolgono_scapole_e_clavicole():
    costole = _scatola([0.0, 0.25, 0.0], 0.2, 1500)  # in mezzo: restano
    piccolo = _scatola([0.0, 0.30, 0.10], 0.02, 100)  # di lato ma piccolo (una costola): resta
    cinto = [_scatola([-0.01, 0.37, z], 0.08, 1600) for z in (0.13, -0.13)]
    cinto += [_scatola([0.01, 0.39, z], 0.06, 600) for z in (0.067, -0.067)]
    tutto = np.concatenate([costole, piccolo, *cinto])
    rimasti, tolti = tronco_senza_cinto(tutto)
    assert tolti == 4 and len(rimasti) == len(costole) + len(piccolo)


def _file_delle_braccia() -> Path | None:
    indicato = os.environ.get("TVA_FILE_DELLE_BRACCIA")
    return Path(indicato) if indicato and Path(indicato).is_file() else None


@pytest.mark.skipif(
    python_del_motore() is None
    or not modello_installato()
    or (not braccia_estratte() and _file_delle_braccia() is None),
    reason="servono OpenSim, i file di Pose2Sim e il file delle braccia",
)
def test_il_modello_completo_si_costruisce_e_ha_tutti_i_muscoli(tmp_path):
    cartella = tmp_path / "opensim"
    cartella.mkdir()
    (cartella / "modello").symlink_to(cartella_modello())  # quelli veri, solo da leggere
    if braccia_estratte():
        (cartella / "braccia").symlink_to(cartella_braccia())
    else:
        from tva_modello.braccia import estrai_braccia

        estrai_braccia(_file_delle_braccia(), cartella)
    assert costruisci(cartella) == cartella_completo(cartella) and modello_completo_pronto(cartella)
    informazioni = json.loads((cartella_completo(cartella) / INFORMAZIONI).read_text(encoding="utf-8"))
    assert informazioni["muscoli"] == 412 and informazioni["ossa_delle_braccia"] > 40
    assert informazioni["spostamento_del_torace_m"][2] == 0.0
    testo = (cartella_completo(cartella) / MODELLO_COMPLETO).read_text(encoding="utf-8")
    assert 'name="DELT1_r"' in testo and 'name="LAT1_r"' not in testo and 'name="LD_T10_r"' in testo
    assert "hat_ribs_tekna.vtp" in testo and "hat_ribs_scap.vtp" not in testo
    ossa = cartella_completo(cartella) / "Geometry"
    assert (ossa / "humerus.stl").is_file() and (ossa / "hat_ribs_tekna.stl").is_file()
    assert {gruppo.nome for gruppo in GRUPPI} >= {"Spalla", "Braccio", "Avambraccio e mano"}


@pytest.mark.skipif(
    python_del_motore() is None or not modello_installato() or _file_delle_braccia() is None,
    reason="servono OpenSim, i file di Pose2Sim e il file delle braccia indicato con TVA_FILE_DELLE_BRACCIA",
)
def test_con_il_modello_completo_il_motore_da_anche_i_muscoli_delle_braccia(tmp_path):
    import subprocess

    from tva_modello import Risposta
    from tva_modello.braccia import estrai_braccia
    from tva_modello.dove import Motore

    cartella = tmp_path / "opensim"
    cartella.mkdir()
    (cartella / "modello").symlink_to(cartella_modello())
    estrai_braccia(_file_delle_braccia(), cartella)
    costruisci(cartella)
    motore = Motore(python_del_motore(), cartella_completo(cartella))
    assert motore.con_le_braccia
    corsa = corsa_finta(secondi=0.5)
    corsa.scrivi(tmp_path / "richiesta.npz")
    esito = subprocess.run(
        motore.comando(tmp_path / "richiesta.npz", tmp_path / "risposta.npz"),
        env=motore.ambiente(),
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert esito.returncode == 0, esito.stdout[-2000:] + esito.stderr[-2000:]
    risposta = Risposta.leggi(tmp_path / "risposta.npz")
    assert len(risposta.muscoli) == 412 and risposta.motore.endswith("TeknaLab_completo")
    assert {"DELT1_r", "BIClong_l", "LD_T10_r", "bflh_r"} <= set(risposta.muscoli)
    # Il deltoide anteriore si accorcia con il braccio avanti e si allunga indietro; il bicipite non ha
    # più il salto di tre fotogrammi (lo dicono le note).
    davanti = risposta.allungamento("DELT1_r")  # in percento della lunghezza in piedi
    assert davanti.min() < 90 and davanti.max() > 105
    assert np.abs(np.diff(risposta.allungamento("BIClong_r"))).max() < 2
    assert any("ripulite" in nota for nota in risposta.note)
    gomito = np.degrees(risposta.coordinata("elbow_flexion_r"))
    assert 60 < gomito.mean() < 100  # l'omino corre con il gomito piegato
