"""I salti brevi nelle lunghezze dei muscoli: un percorso che per pochi fotogrammi sbaglia ad avvolgersi su
un osso. Si tolgono quelli, non i movimenti veri."""

import numpy as np
import pytest

from tva_modello.motore import togli_salti


def test_un_salto_di_tre_fotogrammi_si_toglie_e_un_movimento_vero_no():
    tempi = np.arange(60) / 240
    liscio = 0.30 * (1 + 0.10 * np.sin(2 * np.pi * 4 * tempi))  # va e viene del 10%, quattro volte al secondo
    picco = 0.30 * (1 + 0.08 * np.exp(-(((tempi - 0.1) / 0.004) ** 2)))  # un picco vero, stretto ma graduale
    salto = liscio.copy()
    salto[30:33] += 0.06  # il bicipite della prova: +20% per tre fotogrammi, e poi torna
    uno = liscio.copy()
    uno[45] -= 0.03  # un fotogramma solo, in giù
    lunghezze = np.stack([liscio, picco, salto, uno], axis=1)
    puliti, toccati = togli_salti(lunghezze, np.full(4, 0.30))
    assert toccati == [(30, 2), (31, 2), (32, 2), (45, 3)]
    assert puliti[:, 0] == pytest.approx(liscio) and puliti[:, 1] == pytest.approx(picco)
    assert puliti[:, 2] == pytest.approx(liscio, abs=0.002) and puliti[:, 3] == pytest.approx(
        liscio, abs=0.002
    )


def test_un_salto_che_non_torna_resta():
    lunghezze = np.r_[np.full(10, 0.30), np.full(10, 0.36)][:, None]  # cambia e resta: non è un errore
    puliti, toccati = togli_salti(lunghezze, np.array([0.30]))
    assert toccati == [] and puliti == pytest.approx(lunghezze)
    assert togli_salti(np.zeros((2, 0)), np.zeros(0))[1] == []
