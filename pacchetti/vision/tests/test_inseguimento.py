"""Inseguimento su immagini sintetiche di cui si conosce la posizione vera, con precisione subpixel."""

import numpy as np
import pytest

from tva_vision.inseguimento import Inseguitore, ParametriInseguimento

LARGHEZZA, ALTEZZA = 320, 200


def _marker(x, y, sfondo=None, raggio=4.0):
    """Un marker chiaro sfumato su sfondo scuro con un po' di trama, centrato in (x, y) subpixel."""
    yy, xx = np.mgrid[0:ALTEZZA, 0:LARGHEZZA].astype(np.float64)
    immagine = sfondo.copy() if sfondo is not None else np.full((ALTEZZA, LARGHEZZA), 40.0)
    immagine += 180 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * raggio**2))
    return np.clip(immagine, 0, 255).astype(np.uint8)


def test_segue_con_precisione_subpixel():
    percorso = [(60 + 1.7 * i, 80 + 0.35 * i) for i in range(60)]  # moto lento, come a 465 fps
    inseguitore = Inseguitore(_marker(*percorso[0]), percorso[0])
    for vero in percorso[1:]:
        passo = inseguitore.avanza(_marker(*vero))
        assert not passo.perso
        assert np.hypot(passo.xy[0] - vero[0], passo.xy[1] - vero[1]) < 0.05


def test_si_ferma_se_il_marker_sparisce():
    inseguitore = Inseguitore(_marker(100, 100), (100, 100))
    assert not inseguitore.avanza(_marker(101, 100)).perso
    coperto = np.full((ALTEZZA, LARGHEZZA), 40, dtype=np.uint8)
    passo = inseguitore.avanza(coperto)
    assert passo.perso and passo.xy is None and passo.motivo


def test_si_ferma_se_il_punto_salta():
    inseguitore = Inseguitore(_marker(100, 100), (100, 100))
    passo = inseguitore.avanza(_marker(160, 140))  # un altro oggetto, lontano
    assert passo.perso


def test_punti_da_non_seguire():
    uniforme = np.full((ALTEZZA, LARGHEZZA), 90, dtype=np.uint8)
    with pytest.raises(ValueError, match="contrasto"):
        Inseguitore(uniforme, (100, 100))
    with pytest.raises(ValueError, match="bordo"):
        Inseguitore(_marker(3, 3), (3, 3))
    with pytest.raises(ValueError, match="grigi"):
        Inseguitore(np.zeros((10, 10, 3), np.uint8), (5, 5))


def test_descrizione_per_la_provenienza():
    descrizione = ParametriInseguimento().descrizione
    assert "Lucas-Kanade" in descrizione and "0.5 px" in descrizione
