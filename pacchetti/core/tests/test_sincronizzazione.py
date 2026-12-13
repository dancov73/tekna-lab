"""Sincronizzazione di due camere dalla zona comune, su traiettorie sintetiche di una corsa."""

import numpy as np
import pytest

from tva_core.sincronizzazione import stima_ritardo

RITARDO_VERO_NS = 1_234_500_000
"""La camera B ha iniziato a registrare 1,2345 s dopo la A: tempo di A = tempo di B + ritardo."""


def _corpo(t):
    """Anca con oscillazione verticale e caviglia che accelera e frena, a 9,5 m/s."""
    anca = np.column_stack([8 + 9.5 * t, 1.0 + 0.04 * np.sin(2 * np.pi * t / 0.23)])
    caviglia = np.column_stack([
        8 + 9.5 * t + 0.9 * np.sin(2 * np.pi * t / 0.46),
        0.1 + 0.25 * np.clip(np.sin(2 * np.pi * t / 0.46), 0, None),
    ])  # fmt: skip
    return {"anca dx": anca, "caviglia dx": caviglia}


def _camere(rumore=0.003, uniforme=False, seme=0):
    rng = np.random.default_rng(seme)
    ta = np.arange(0, 0.5, 1 / 240)  # camera A a 240 fps: da 8 a 12,7 m
    tb = np.arange(0.12, 0.7, 1 / 200) - RITARDO_VERO_NS / 1e9  # camera B a 200 fps, sul suo orologio
    a, b = {}, {}
    for nome, posizioni in _corpo(ta).items():
        vista = posizioni[:, 0] <= 11.0  # A vede fino a 11 m
        a[nome] = (
            (ta[vista] * 1e9).astype(np.int64),
            posizioni[vista] + rng.normal(0, rumore, posizioni[vista].shape),
        )
    parallasse = {"anca dx": np.array([0.05, -0.01]), "caviglia dx": np.array([-0.03, 0.0])}
    for nome, posizioni in _corpo(tb + RITARDO_VERO_NS / 1e9).items():
        vista = posizioni[:, 0] >= 9.0  # B vede da 9 m
        spostate = posizioni[vista] + parallasse[nome] + rng.normal(0, rumore, posizioni[vista].shape)
        b[nome] = ((tb[vista] * 1e9).astype(np.int64), spostate)
    if uniforme:
        a = {
            "anca dx": (
                a["anca dx"][0],
                np.column_stack([a["anca dx"][1][:, 0], np.ones(len(a["anca dx"][0]))]),
            )
        }
        b = {
            "anca dx": (
                b["anca dx"][0],
                np.column_stack([b["anca dx"][1][:, 0], np.ones(len(b["anca dx"][0]))]),
            )
        }
    return a, b


def test_ritardo_dalla_zona_comune():
    a, b = _camere()
    stima = stima_ritardo(a, b)
    assert abs(stima.ritardo_ns - RITARDO_VERO_NS) < 3 * stima.sigma_ns
    assert stima.sigma_ns < 0.5e6  # meno di mezzo millisecondo, con frame da 4,2 e 5 ms
    assert stima.punti == ["anca dx", "caviglia dx"] and stima.campioni > 50
    assert stima.scarti_m["anca dx"] == pytest.approx((0.05, -0.01), abs=0.005)  # la parallasse misurata
    assert any("anca dx" in a and "5 cm" in a for a in stima.avvisi)
    # La coppia di tempi sta in mezzo alla zona comune (tra 9 e 11 m).
    t_b = stima.t_centro_b_ns / 1e9 + RITARDO_VERO_NS / 1e9
    assert 9 < 8 + 9.5 * t_b < 11


def test_incertezza_realistica():
    scarti = []
    for seme in range(12):
        stima = stima_ritardo(*_camere(seme=seme))
        scarti.append((stima.ritardo_ns - RITARDO_VERO_NS) / stima.sigma_ns)
    assert 0.4 < np.std(scarti) < 1.8


def test_moto_uniforme_non_basta():
    stima = stima_ritardo(*_camere(uniforme=True))
    assert stima.sigma_ns > 2e6 and any("troppo uniformemente" in a for a in stima.avvisi)


def test_senza_punti_comuni():
    a, b = _camere()
    with pytest.raises(ValueError, match="nessun punto"):
        stima_ritardo({"anca dx": a["anca dx"]}, {"caviglia dx": b["caviglia dx"]})
    lontani = {n: (t, p + np.array([30.0, 0])) for n, (t, p) in b.items()}
    with pytest.raises(ValueError, match="stessa zona"):
        stima_ritardo(a, lontani)
