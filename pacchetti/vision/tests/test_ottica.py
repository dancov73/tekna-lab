"""Profilo ottico da viste sintetiche di una fotocamera di cui si conoscono focale e distorsione."""

import cv2
import numpy as np
import pytest

from tva_vision.ottica import (
    Bersaglio,
    TipoBersaglio,
    copertura,
    immagine_bersaglio,
    rileva_bersaglio,
    scegli_viste,
    stima_profilo,
)
from tva_vision.sintetici import fotografa_bersaglio, pose_di_prova

LARGHEZZA, ALTEZZA = 640, 360
K = np.array([[500.0, 0, 327.0], [0, 500.0, 176.0], [0, 0, 1]])
DISTORSIONE = np.array([-0.24, 0.07, 0.0008, -0.0005, 0.0])
SCACCHIERA = Bersaglio(TipoBersaglio.SCACCHIERA, 10, 7, 25.0)
CHARUCO = Bersaglio(TipoBersaglio.CHARUCO, 9, 6, 30.0, 22.0)
DPI = 100


def _fotografa(bersaglio, rvec, centro_mm, rng=None):
    rumore, seme = (2.0, int(rng.integers(1_000_000))) if rng is not None else (0.0, None)
    return fotografa_bersaglio(
        bersaglio, K, DISTORSIONE, rvec, centro_mm, LARGHEZZA, ALTEZZA, dpi=DPI, rumore=rumore, seme=seme
    )


def _pose(n=16, distanza=520.0):
    return pose_di_prova(n, LARGHEZZA, ALTEZZA, K, distanza)


@pytest.fixture(scope="module")
def viste_scacchiera():
    rng = np.random.default_rng(0)
    viste = []
    for i, (rvec, centro) in enumerate(_pose()):
        vista = rileva_bersaglio(_fotografa(SCACCHIERA, rvec, centro, rng), SCACCHIERA, i)
        if vista is not None:
            viste.append(vista)
    return viste


def test_scacchiera_ritrova_la_fotocamera(viste_scacchiera):
    assert len(viste_scacchiera) >= 12
    assert viste_scacchiera[0].immagine.shape == (54, 2)  # 9 × 6 angoli interni
    risultato = stima_profilo(viste_scacchiera, LARGHEZZA, ALTEZZA)
    assert risultato.fx == pytest.approx(500, rel=0.002) and risultato.fy == pytest.approx(500, rel=0.002)
    assert risultato.cx == pytest.approx(327, abs=2) and risultato.cy == pytest.approx(176, abs=2)
    k1, k2, _, _, k3 = risultato.distorsione
    assert k1 == pytest.approx(-0.24, abs=0.01) and k2 == pytest.approx(0.07, abs=0.03) and k3 == 0
    assert risultato.errore_rms_px < 0.3 and risultato.sigma["fx"] < 2
    # Il profilo stimato raddrizza i punti come quello vero.
    angoli = np.array([[5.0, 5.0], [630.0, 350.0], [320.0, 10.0]]).reshape(-1, 1, 2)
    veri = cv2.undistortPoints(angoli, K, DISTORSIONE, P=K).reshape(-1, 2)
    stimati_k = np.array([[risultato.fx, 0, risultato.cx], [0, risultato.fy, risultato.cy], [0, 0, 1]])
    stimati = cv2.undistortPoints(angoli, stimati_k, np.array(risultato.distorsione), P=K).reshape(-1, 2)
    assert np.max(np.hypot(*(veri - stimati).T)) < 1.5


def test_copertura_e_scelta_delle_viste(viste_scacchiera):
    tutte = copertura(viste_scacchiera, LARGHEZZA, ALTEZZA)
    assert tutte > 0.8
    # Viste ripetute (bersaglio fermo davanti alla camera) non aggiungono nulla.
    doppie = viste_scacchiera + [viste_scacchiera[0]] * 5
    assert len(scegli_viste(doppie, LARGHEZZA, ALTEZZA)) == len(viste_scacchiera)
    poche = scegli_viste(viste_scacchiera, LARGHEZZA, ALTEZZA, massimo=6)
    assert len(poche) == 6 and copertura(poche, LARGHEZZA, ALTEZZA) > 0.5
    solo_centro = [v for v in viste_scacchiera if abs(v.immagine[:, 0].mean() - LARGHEZZA / 2) < 150][:4]
    risultato = stima_profilo(solo_centro, LARGHEZZA, ALTEZZA)
    assert any("coperto" in a for a in risultato.avvisi) and any("viste" in a for a in risultato.avvisi)


def test_vista_mossa_scartata(viste_scacchiera):
    mossa = viste_scacchiera[3]
    rovinata = type(mossa)(
        99, mossa.oggetto, mossa.immagine + np.random.default_rng(1).normal(0, 3, mossa.immagine.shape)
    )
    risultato = stima_profilo([*viste_scacchiera, rovinata], LARGHEZZA, ALTEZZA)
    assert risultato.scartate == [99] and 99 not in risultato.viste


def test_charuco_anche_parziale():
    viste = []
    for i, (rvec, centro) in enumerate(_pose(12, distanza=560.0)):
        vista = rileva_bersaglio(_fotografa(CHARUCO, rvec, centro), CHARUCO, i)
        if vista is not None:
            viste.append(vista)
    assert len(viste) >= 9
    assert min(len(v.oggetto) for v in viste) < 40  # alcune viste sono parziali (bersaglio fuori dal bordo)
    risultato = stima_profilo(viste, LARGHEZZA, ALTEZZA)
    assert risultato.fx == pytest.approx(500, rel=0.003)
    assert risultato.distorsione[0] == pytest.approx(-0.24, abs=0.02)


def test_bersaglio_da_stampare():
    foglio = immagine_bersaglio(SCACCHIERA, dpi=300)
    lato = round(25 / 25.4 * 300)
    margine = round(10 / 25.4 * 300)
    assert foglio.shape == (7 * lato + 2 * margine, 10 * lato + 2 * margine)
    assert foglio[margine + 5, margine + 5] == 0 and foglio[margine + 5, margine + lato + 5] == 255
    assert "ChArUco 9 × 6" in CHARUCO.descrizione
    with pytest.raises(ValueError, match="3 viste"):
        stima_profilo([], LARGHEZZA, ALTEZZA)
