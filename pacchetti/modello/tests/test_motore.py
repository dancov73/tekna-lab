"""Il motore vero, con OpenSim: gira solo dove il motore è installato (vedi `tva_modello.dove`).

L'omino a segmenti non è fatto come il modello: i suoi angoli e quelli del modello hanno uno zero diverso.
Qui si controlla che il motore giri dall'inizio alla fine e che lunghezze e andamenti tornino; la
precisione vera è nella prova `spike/opensim_passo_di_fianco.py`.
"""

import subprocess

import numpy as np
import pytest

from tva_modello import Risposta, Scena
from tva_modello.dove import Motore, trova_motore
from tva_modello.motore import MODELLO

from .conftest import COSCIA, GAMBA, anca_vera, corsa_finta, ginocchio_vero, partenza_finta

MOTORE = trova_motore()
pytestmark = pytest.mark.skipif(
    MOTORE is None, reason="qui non c'è OpenSim, o mancano i file del suo modello"
)


def _motore_base(motore: Motore | None) -> Motore | None:
    """Il motore con il modello di Pose2Sim, senza le braccia di MoBL-ARMS: anche dove c'è il modello
    completo, le prove che contano i suoi corpi o guardano i suoi gomiti usano questo. Il modello completo
    sta accanto a quello di Pose2Sim, nella cartella «modello» (`tva_modello.dove`)."""
    if motore is None or not motore.con_le_braccia:
        return motore
    base = motore.modello.parent / "modello"
    return Motore(motore.python, base) if (base / MODELLO).is_file() else None


MOTORE_BASE = _motore_base(MOTORE)
solo_il_modello_base = pytest.mark.skipif(
    MOTORE_BASE is None, reason="il modello di Pose2Sim non è installato"
)


def _lancia(richiesta, risposta, cartella, scena=None, motore=None):
    motore = motore or MOTORE
    comando = motore.comando(richiesta, risposta, scena)
    return subprocess.run(
        comando, env=motore.ambiente(), cwd=cartella, capture_output=True, text=True, timeout=600
    )


def test_il_motore_adatta_il_modello_e_gli_fa_seguire_la_corsa(tmp_path):
    corsa = corsa_finta(secondi=0.5, rumore_m=0.005)
    corsa.scrivi(tmp_path / "richiesta.npz")
    esito = _lancia(tmp_path / "richiesta.npz", tmp_path / "risposta.npz", tmp_path)
    assert esito.returncode == 0, esito.stdout[-2000:] + esito.stderr[-2000:]
    avanzamenti = [riga for riga in esito.stdout.splitlines() if riga.startswith("AVANZAMENTO ")]
    assert avanzamenti[0].split()[1] == "0.000" and avanzamenti[-1] == "AVANZAMENTO 1.000 fatto"

    risposta = Risposta.leggi(tmp_path / "risposta.npz")
    assert len(risposta.fotogrammi) == len(corsa.tempi_s) and risposta.motore.startswith("OpenSim ")
    assert risposta.impronta == corsa.impronta()  # dice da quali punti è nata
    assert len(risposta.muscoli) > 300 and {"bflh_r", "semiten_r", "recfem_r"} <= set(risposta.muscoli)
    # Coscia e gamba: la lunghezza dell'omino diviso quella del modello generico (0,383 e 0,408 m).
    assert risposta.fattori["thigh"] == pytest.approx(COSCIA / 0.383, rel=0.03)
    assert risposta.fattori["shank"] == pytest.approx(GAMBA / 0.408, rel=0.03)
    # Di fianco la larghezza del bacino non si vede: resta quella del modello.
    assert risposta.fattori["pelvis"] == pytest.approx(1.0, abs=0.01)
    # Gli angoli seguono l'omino, a meno dello zero diverso.
    for nome, veri in (
        ("knee_angle_r", ginocchio_vero(corsa.tempi_s)),
        ("hip_flexion_r", anca_vera(corsa.tempi_s)),
    ):
        scarto = np.degrees(risposta.coordinata(nome) - veri)
        assert np.std(scarto) < 4.0, nome
    # I muscoli dietro la coscia si allungano e si accorciano attorno alla lunghezza in piedi.
    dietro = risposta.allungamento("bflh_r")
    assert dietro.max() > 104 and dietro.min() < 96
    assert risposta.errore_m.max() < 0.05


@solo_il_modello_base
def test_il_motore_scrive_anche_la_scena_per_il_3d(tmp_path):
    corsa = corsa_finta(secondi=0.2, rumore_m=0.003)
    corsa.scrivi(tmp_path / "richiesta.npz")
    esito = _lancia(
        tmp_path / "richiesta.npz", tmp_path / "risposta.npz", tmp_path, tmp_path / "scena.npz", MOTORE_BASE
    )
    assert esito.returncode == 0, esito.stdout[-2000:] + esito.stderr[-2000:]
    risposta, scena = Risposta.leggi(tmp_path / "risposta.npz"), Scena.leggi(tmp_path / "scena.npz")
    assert scena.impronta == risposta.impronta and list(scena.fotogrammi) == list(risposta.fotogrammi)
    assert scena.muscoli == risposta.muscoli and len(scena.corpi) == 30 and scena.corpi[0] == "pelvis"

    # Il bacino avanza con l'omino (9 metri al secondo) e sta all'altezza delle anche.
    bacino = scena.posizioni[:, 0]
    assert bacino[-1, 0] - bacino[0, 0] == pytest.approx(
        9.0 * (corsa.tempi_s[-1] - corsa.tempi_s[0]), abs=0.05
    )
    assert 0.8 < bacino[:, 1].mean() < 1.1 and abs(bacino[:, 2]).max() < 0.05
    # Le rotazioni sono rotazioni: colonne lunghe uno e perpendicolari.
    prodotti = np.einsum("kbij,kbil->kbjl", scena.rotazioni, scena.rotazioni)
    assert prodotti == pytest.approx(np.broadcast_to(np.eye(3), prodotti.shape), abs=1e-4)
    # La destra dell'atleta è dalla parte delle z che crescono.
    destra, sinistra = scena.corpi.index("femur_r"), scena.corpi.index("femur_l")
    assert scena.posizioni[0, destra, 2] > 0.05 > -0.05 > scena.posizioni[0, sinistra, 2]

    # Le forme: ogni osso ha il suo file fra quelli del modello, e il femore è scalato come la coscia.
    assert len(scena.forme) > 90
    assert all((MOTORE_BASE.modello / "Geometry" / forma.file).is_file() for forma in scena.forme)
    femore = next(forma for forma in scena.forme if forma.file == "femur_r.vtp")
    assert femore.corpo == destra and femore.scala == pytest.approx((risposta.fattori["thigh"],) * 3)

    # I percorsi: ogni muscolo ha almeno due punti, e il bicipite femorale va dal bacino a sotto il ginocchio.
    assert np.all(np.diff(scena.inizi) >= 2) and scena.percorsi.shape[1] == scena.inizi[-1]
    dietro = scena.percorso(scena.muscoli.index("bflh_r"), 0)
    lungo = float(np.sum(np.linalg.norm(np.diff(dietro, axis=0), axis=1)))
    vera = float(risposta.lunghezze_m[0, risposta.muscoli.index("bflh_r")])
    assert lungo == pytest.approx(vera, abs=0.005)  # la spezzata è lunga quanto il muscolo


@solo_il_modello_base
def test_dai_pronti_il_modello_non_si_gira_l_omero_e_il_gomito_segue_il_suo_punto(tmp_path):
    """Nei «pronti» il braccio è teso e la rotazione dell'omero non si vede: senza una guida il modello se
    lo girava fra 100 e 150°, e poi in corsa il gomito restava dritto e lontano dal suo punto."""
    partenza = partenza_finta()
    partenza.scrivi(tmp_path / "richiesta.npz")
    esito = _lancia(
        tmp_path / "richiesta.npz", tmp_path / "risposta.npz", tmp_path, tmp_path / "scena.npz", MOTORE_BASE
    )
    assert esito.returncode == 0, esito.stdout[-2000:] + esito.stderr[-2000:]
    risposta, scena = Risposta.leggi(tmp_path / "risposta.npz"), Scena.leggi(tmp_path / "scena.npz")
    in_corsa = partenza.tempi_s >= 0.45
    for lato, gomito in (("r", "RElbow"), ("l", "LElbow")):
        rotazione = np.degrees(risposta.coordinata(f"arm_rot_{lato}"))
        assert np.abs(rotazione).max() < 20, lato
        piegato = np.degrees(risposta.coordinata(f"elbow_flex_{lato}"))[in_corsa]
        assert piegato.min() > 20, lato  # in corsa il gomito è piegato: mai fermo dritto
        # Il centro del gomito del modello (dove comincia l'ulna) sta vicino al punto del gomito: il
        # marker del modello è un paio di centimetri più in là dell'articolazione.
        ulna = scena.posizioni[:, scena.corpi.index(f"ulna_{lato}"), :2]
        punto = partenza.punti_m[:, partenza.marker.index(gomito)]
        assert np.linalg.norm(ulna - punto, axis=1)[in_corsa].max() < 0.04, lato


def test_se_i_punti_non_bastano_il_motore_lo_dice_ed_esce(tmp_path):
    corsa = corsa_finta(secondi=0.1)
    punti = corsa.punti_m.copy()
    punti[:, corsa.marker.index("RKnee")] = np.nan
    type(corsa)(corsa.tempi_s, corsa.marker, punti, corsa.massa_kg).scrivi(tmp_path / "richiesta.npz")
    esito = _lancia(tmp_path / "richiesta.npz", tmp_path / "risposta.npz", tmp_path)
    assert esito.returncode == 2 and "ERRORE RKnee c'è in meno di metà dei fotogrammi" in esito.stdout
    assert not (tmp_path / "risposta.npz").exists()


def test_l_angolo_della_spalla_e_quello_del_braccio_nel_piano_della_corsa(tmp_path):
    """Il motore aggiunge la spalla, calcolata dalle ossa: nel modello di Pose2Sim è quasi la flessione del
    braccio (che di fianco è tutto quello che si vede), e così sarà uguale anche con le braccia di MoBL."""
    corsa = corsa_finta(secondi=0.3)
    corsa.scrivi(tmp_path / "richiesta.npz")
    esito = _lancia(tmp_path / "richiesta.npz", tmp_path / "risposta.npz", tmp_path)
    assert esito.returncode == 0, esito.stdout[-2000:] + esito.stderr[-2000:]
    risposta = Risposta.leggi(tmp_path / "risposta.npz")
    for lato in ("r", "l"):
        spalla = np.degrees(risposta.coordinata(f"spalla_avanti_{lato}"))
        if f"arm_flex_{lato}" in risposta.coordinate:
            assert np.abs(spalla - np.degrees(risposta.coordinata(f"arm_flex_{lato}"))).max() < 5
        assert spalla.max() - spalla.min() > 40  # l'omino va avanti e indietro con le braccia
