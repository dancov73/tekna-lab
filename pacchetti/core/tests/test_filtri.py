"""Passa-basso a fase zero per guardare i segnali: toglie le oscillazioni, non sposta i picchi, non
attraversa i buchi."""

import numpy as np
import pytest

from tva_core import passa_basso_a_fase_zero

PERIODO_NS = 5_000_000  # 200 Hz


def test_toglie_le_oscillazioni_senza_ritardo():
    t = np.arange(2000) * PERIODO_NS
    s = t / 1e9
    lento = np.exp(-(((s - 5) / 0.3) ** 2))  # un dosso largo a 5 s
    oscillazione = 0.3 * np.sin(2 * np.pi * 60 * s)
    filtrato = passa_basso_a_fase_zero(t, np.column_stack([lento + oscillazione, lento]), 20)
    assert np.std(filtrato[100:-100, 0] - lento[100:-100]) < 0.01  # i 60 Hz se ne vanno
    assert np.argmax(filtrato[:, 1]) == np.argmax(lento)  # il picco resta dov'è: fase zero
    assert filtrato[0, 1] == pytest.approx(lento[0], abs=1e-6)  # niente gradini agli estremi


def test_i_buchi_restano_buchi():
    t = np.arange(400) * PERIODO_NS
    t[200:] += 300_000_000  # 300 ms persi
    valori = np.where(np.arange(400) < 200, 0.0, 10.0)[:, None] + 0.0
    valori[50, 0] = np.nan
    filtrato = passa_basso_a_fase_zero(t, valori, 20)
    assert np.isnan(filtrato[50, 0])
    assert filtrato[199, 0] == pytest.approx(0.0, abs=1e-9) and filtrato[200, 0] == pytest.approx(
        10.0, abs=1e-9
    )


def test_taglio_troppo_alto_lascia_com_e():
    t = np.arange(100) * 20_000_000  # 50 Hz
    valori = np.random.default_rng(1).normal(size=(100, 2))
    assert np.array_equal(passa_basso_a_fase_zero(t, valori, 30), valori)
