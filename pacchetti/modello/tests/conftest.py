"""Un omino a segmenti che corre, visto di fianco: i suoi punti hanno i nomi dello schema Halpe26."""

from __future__ import annotations

import numpy as np
import pytest

from tva_modello import Richiesta

FPS = 240
COSCIA, GAMBA, PIEDE, TRONCO, BRACCIO, AVAMBRACCIO = 0.43, 0.40, 0.19, 0.50, 0.29, 0.25
FREQUENZA = 2 * np.pi * 2.25  # 4,5 appoggi al secondo


def _da(origine: np.ndarray, lunghezza: float, angolo: float) -> np.ndarray:
    """Dal punto di partenza, lungo `lunghezza` nella direzione `angolo`: 0 è in giù, positivo in avanti."""
    return origine + lunghezza * np.array([np.sin(angolo), -np.cos(angolo)])


def ginocchio_vero(t: np.ndarray, fase: float = 0.0) -> np.ndarray:
    """Di quanto è piegato il ginocchio dell'omino (radianti)."""
    return 1.05 + 0.90 * np.sin(FREQUENZA * t + fase - 1.2)


def anca_vera(t: np.ndarray, fase: float = 0.0) -> np.ndarray:
    """Di quanto la coscia dell'omino è avanti rispetto alla verticale (radianti)."""
    return 0.35 + 0.80 * np.sin(FREQUENZA * t + fase)


def omino(t: float) -> dict[str, np.ndarray]:
    bacino = np.array([9.0 * t, 0.95 + 0.03 * np.cos(2 * FREQUENZA * t)])
    in_su = np.array([np.sin(0.12), np.cos(0.12)])
    spalle = bacino + TRONCO * in_su
    punti = {
        "LHip": bacino,
        "RHip": bacino,
        "LShoulder": spalle,
        "RShoulder": spalle,
        "Head": spalle + 0.27 * in_su,
    }
    for lato, fase in (("R", 0.0), ("L", np.pi)):
        anca, piegato = float(anca_vera(t, fase)), float(ginocchio_vero(t, fase))
        ginocchio = _da(bacino, COSCIA, anca)
        caviglia = _da(ginocchio, GAMBA, anca - piegato)
        piede = anca - piegato + np.pi / 2 + 0.1
        punti[f"{lato}Knee"], punti[f"{lato}Ankle"] = ginocchio, caviglia
        punti[f"{lato}Heel"] = _da(caviglia, 0.05, piede + np.pi)
        punti[f"{lato}BigToe"] = _da(caviglia, PIEDE - 0.05, piede)
        punti[f"{lato}SmallToe"] = _da(caviglia, PIEDE - 0.08, piede)
        braccio = 0.1 - 0.7 * np.sin(FREQUENZA * t + fase)
        gomito = _da(spalle, BRACCIO, braccio)
        punti[f"{lato}Elbow"], punti[f"{lato}Wrist"] = gomito, _da(gomito, AVAMBRACCIO, braccio + 1.5)
    return punti


def _pronti() -> dict[str, np.ndarray]:
    """La posa dei «pronti» sui blocchi: bacino in alto e indietro, tronco oltre l'orizzontale, gambe
    raccolte, braccia tese verso terra con il gomito appena piegato in avanti."""
    bacino = np.array([-0.45, 0.72])
    spalle = _da(bacino, TRONCO, np.radians(180 - 102))
    punti = {
        "LHip": bacino,
        "RHip": bacino + np.array([0.03, 0.0]),
        "LShoulder": spalle,
        "RShoulder": spalle + np.array([0.0, -0.06]),
    }
    punti["Head"] = _da(spalle, 0.27, np.radians(180 - 108))
    for lato, coscia, gamba in (("R", 32, -63), ("L", 12, -70)):
        ginocchio = _da(punti[f"{lato}Hip"], COSCIA, np.radians(coscia))
        caviglia = _da(ginocchio, GAMBA, np.radians(gamba))
        punti[f"{lato}Knee"], punti[f"{lato}Ankle"] = ginocchio, caviglia
        punti[f"{lato}Heel"] = _da(caviglia, 0.05, np.radians(-150))
        punti[f"{lato}BigToe"] = _da(caviglia, PIEDE - 0.05, np.radians(60))
        punti[f"{lato}SmallToe"] = _da(caviglia, PIEDE - 0.08, np.radians(60))
        gomito = _da(punti[f"{lato}Shoulder"], BRACCIO, np.radians(-11))
        punti[f"{lato}Elbow"], punti[f"{lato}Wrist"] = gomito, _da(gomito, AVAMBRACCIO, np.radians(-3))
    return punti


def partenza_finta(
    fps: int = 120, fermi_s: float = 0.2, via_s: float = 0.25, secondi: float = 0.7
) -> Richiesta:
    """Dai «pronti» alla corsa dell'omino. In corsa braccio e avambraccio si vedono più corti (all'85%),
    come quando le braccia escono un po' dal piano della ripresa: il modello, scalato sulla media, nei
    «pronti» non arriva ai polsi. È la situazione in cui il modello si girava l'omero e restava con le
    braccia dritte (prova vera del 21/11/2026)."""
    tempi = np.arange(int(fps * secondi)) / fps
    fermo, righe = _pronti(), []
    for t in tempi:
        corsa = omino(float(t))
        for lato in "RL":
            spalla, gomito, polso = (corsa[f"{lato}{n}"] for n in ("Shoulder", "Elbow", "Wrist"))
            corsa[f"{lato}Elbow"] = spalla + 0.85 * (gomito - spalla)
            corsa[f"{lato}Wrist"] = corsa[f"{lato}Elbow"] + 0.85 * (polso - gomito)
        quota = float(np.clip((t - fermi_s) / via_s, 0, 1))
        quota = quota * quota * (3 - 2 * quota)  # parte e arriva senza scatti
        spostamento = fermo["LHip"] - corsa["LHip"] + [0.3 * quota, 0.0]
        righe.append(
            {nome: (1 - quota) * fermo[nome] + quota * (corsa[nome] + spostamento) for nome in fermo}
        )
    nomi = tuple(righe[0])
    return Richiesta(tempi, nomi, np.array([[riga[nome] for nome in nomi] for riga in righe]), 68.0)


def corsa_finta(secondi: float = 0.5, rumore_m: float = 0.0, seme: int = 3) -> Richiesta:
    tempi = np.arange(int(FPS * secondi)) / FPS
    fotogrammi = [omino(float(t)) for t in tempi]
    nomi = tuple(fotogrammi[0])
    punti = np.array([[f[nome] for nome in nomi] for f in fotogrammi])
    if rumore_m:
        punti = punti + np.random.default_rng(seme).normal(0, rumore_m, punti.shape)
    return Richiesta(tempi, nomi, punti, 68.0)


@pytest.fixture
def corsa() -> Richiesta:
    return corsa_finta()
