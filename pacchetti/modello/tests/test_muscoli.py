"""I muscoli del modello con il loro nome: ogni sigla ha una voce sola, i fasci fanno la media."""

import re
from pathlib import Path

import numpy as np
import pytest

from tva_modello import GRUPPI, MUSCOLI, PRIMI, Risposta, allungamento
from tva_modello.completo import cartella_completo
from tva_modello.installa import cartella_modello
from tva_modello.motore import MODELLO, MODELLO_COMPLETO
from tva_modello.muscoli import fasci_nel_modello


def _risposta(muscoli: tuple[str, ...], lunghezze: np.ndarray, in_piedi: np.ndarray) -> Risposta:
    n = len(lunghezze)
    return Risposta(
        np.arange(n),
        np.arange(n) / 100,
        {},
        (),
        np.zeros((n, 0)),
        np.zeros(0, dtype=bool),
        muscoli,
        lunghezze,
        in_piedi,
        np.zeros(n),
    )


def test_ogni_muscolo_ha_un_nome_e_sta_in_un_gruppo_solo():
    tutti = [muscolo for gruppo in GRUPPI for muscolo in gruppo.muscoli]
    assert len(tutti) == len(MUSCOLI) == len({m.nome for m in tutti})  # né chiavi né nomi doppi
    assert set(PRIMI) <= set(MUSCOLI) and MUSCOLI["bflh"].nome == "bicipite femorale, capo lungo"


def test_l_allungamento_e_in_percento_della_lunghezza_in_piedi_e_i_fasci_fanno_la_media():
    muscoli = ("bflh_r", "bflh_l", "glmax1_r", "glmax2_r", "glmax3_r", "psoas_r", "Ps_L1_VB_r", "Ps_L2_TP_r")
    in_piedi = np.array([0.40, 0.40, 0.20, 0.20, 0.25, 0.24, 0.10, 0.10])
    lunghezze = np.tile(in_piedi, (3, 1))
    lunghezze[1] *= [1.10, 0.95, 1.02, 1.04, 1.06, 1.00, 1.20, 1.40]
    risposta = _risposta(muscoli, lunghezze, in_piedi)
    assert allungamento(risposta, "bflh", "dx") == pytest.approx([0.0, 10.0, 0.0])
    assert allungamento(risposta, "bflh", "sx") == pytest.approx([0.0, -5.0, 0.0])
    assert allungamento(risposta, "glmax", "dx") == pytest.approx([0.0, 4.0, 0.0])  # la media dei tre fasci
    # Il grande psoas della gamba e i suoi fasci lombari sono due voci: non si mescolano.
    assert allungamento(risposta, "psoas", "dx") == pytest.approx([0.0, 0.0, 0.0])
    assert allungamento(risposta, "Ps", "dx") == pytest.approx([0.0, 30.0, 0.0])
    assert allungamento(risposta, "glmax", "sx") is None  # in questa risposta da quel lato non c'è


def test_quando_e_durata_del_calcolo_viaggiano_con_la_risposta(tmp_path):
    base = _risposta(("bflh_r",), np.full((2, 1), 0.44), np.array([0.40]))
    risposta = Risposta(**{**base.__dict__, "quando": "2026-11-17T14:20:05", "durata_s": 286.4})
    risposta.scrivi(tmp_path / "risposta.npz")
    letta = Risposta.leggi(tmp_path / "risposta.npz")
    assert letta.quando == "2026-11-17T14:20:05" and letta.durata_s == pytest.approx(286.4)
    base.scrivi(tmp_path / "senza.npz")  # una risposta di prima, senza: si legge lo stesso
    assert Risposta.leggi(tmp_path / "senza.npz").quando == ""


BRACCIA = {"Spalla", "Braccio", "Avambraccio e mano"}
"""I gruppi che ci sono solo nel modello completo, con le braccia di MoBL-ARMS."""


def nomi_nel_modello(file: Path) -> tuple[str, ...]:
    testo = file.read_text(encoding="utf-8", errors="replace")
    return tuple(re.findall(r'<\w*Muscle\w* name="([^"]+)"', testo))


def controlla_le_voci(nomi: tuple[str, ...], gruppi: set[str]) -> None:
    """Ogni muscolo del modello è in una voce sola, e le voci dei gruppi che il modello ha sono piene."""
    for lato in ("dx", "sx"):
        presi = [posto for m in MUSCOLI.values() for posto in fasci_nel_modello(m, lato, nomi)]
        assert len(presi) == len(set(presi)) == len(nomi) // 2  # tutti, e ognuno una volta sola
        for gruppo in GRUPPI:
            for muscolo in gruppo.muscoli:
                assert bool(fasci_nel_modello(muscolo, lato, nomi)) == (gruppo.nome in gruppi), muscolo.chiave


@pytest.mark.skipif(not (cartella_modello() / MODELLO).is_file(), reason="i file di Pose2Sim non ci sono")
def test_ogni_muscolo_del_modello_di_pose2sim_ha_la_sua_voce_e_le_braccia_no():
    nomi = nomi_nel_modello(cartella_modello() / MODELLO)
    assert len(nomi) > 300
    controlla_le_voci(nomi, {gruppo.nome for gruppo in GRUPPI} - BRACCIA)


@pytest.mark.skipif(
    not (cartella_completo() / MODELLO_COMPLETO).is_file(), reason="il modello completo non è costruito"
)
def test_ogni_muscolo_del_modello_completo_ha_la_sua_voce():
    nomi = nomi_nel_modello(cartella_completo() / MODELLO_COMPLETO)
    assert len(nomi) > 400
    controlla_le_voci(nomi, {gruppo.nome for gruppo in GRUPPI})
