from fractions import Fraction

import numpy as np
import pytest

from tva_core import OrigineTimestamp, Provenienza, TracciaVideo, tick_in_ns

TB = Fraction(1, 90000)


def test_tick_in_ns_arrotonda_al_ns_piu_vicino():
    assert tick_in_ns(194, TB) == 2_155_556  # 2 155 555,5… ns
    assert tick_in_ns(0, TB) == 0
    assert tick_in_ns(-194, TB) == -2_155_556


def test_tick_in_ns_esatto_e_senza_trabocchi_su_file_lunghi():
    dieci_ore = 90000 * 3600 * 10
    assert tick_in_ns(dieci_ore, TB) == 36_000 * 10**9
    rng = np.random.default_rng(1)
    tick = rng.integers(-(10**12), 10**12, 1000)
    attesi = [round(Fraction(int(t)) * TB * 10**9) for t in tick]
    assert tick_in_ns(tick, TB).tolist() == attesi


def _traccia(pts):
    pts = np.asarray(pts, dtype=np.int64)
    return TracciaVideo("video", pts, TB, np.ones(len(pts), bool), 64, 48, 0, OrigineTimestamp.DISPOSITIVO)


def test_traccia_video_rifiuta_pts_non_crescenti():
    with pytest.raises(ValueError):
        _traccia([0, 3000, 3000])


def test_rallentatore_riscalato_diventa_tempo_ricostruito():
    traccia = _traccia([0, 3000, 6000])  # file a 30 fps
    reale = traccia.riscalata(Fraction(30), Fraction(240))
    assert reale.tempi_ns.tolist() == [0, 4_166_667, 8_333_333]
    assert reale.origine_timestamp is OrigineTimestamp.RICOSTRUITO
    assert reale.fattore_scala.provenienza is Provenienza.DICHIARATO
    assert traccia.tempi_ns.tolist() == [0, 33_333_333, 66_666_667]  # l'originale non cambia


def test_i_tempi_dei_frame_si_calcolano_una_volta_e_non_si_cambiano():
    traccia = _traccia([0, 3000, 6000])
    tempi = traccia.tempi_ns
    assert traccia.tempi_ns is tempi  # lo chiedono ogni disegno e ogni spostamento
    with pytest.raises(ValueError):
        tempi[0] = 1  # chi li riceve non può rovinarli a tutti gli altri
    assert (tempi - tempi[0]).tolist() == [0, 33_333_333, 66_666_667]  # ma può farci i conti
    assert traccia.riscalata(Fraction(30), Fraction(240)).tempi_ns is not tempi
