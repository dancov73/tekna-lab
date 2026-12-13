import math

import numpy as np
import pytest

from tva_core import CoppiaTempi, Provenienza, stima_aggancio

TAP_NS = 1.2e6  # errore di tap a 240 fps: periodo di frame / √12 (§4)


def _coppia(t_locale, t_riferimento, incertezza=TAP_NS):
    return CoppiaTempi(int(t_locale), int(t_riferimento), incertezza, Provenienza.MISURATO_MANUALE, "tap")


def _coppie_con_deriva(distanza_s, deriva_ppm=50.0, offset_ns=123_456_789):
    t = np.array([0, distanza_s * 1e9], dtype=np.int64) + 10**12
    return [_coppia(x, x + offset_ns + x * deriva_ppm * 1e-6) for x in t]


def test_una_coppia_da_solo_offset():
    aggancio = stima_aggancio([_coppia(5_000, 105_000)], "rif")
    assert aggancio.offset_ns == 100_000
    assert not aggancio.deriva_stimata and aggancio.deriva_ppm == 0
    assert aggancio.incertezza_offset_ns == pytest.approx(TAP_NS)
    assert aggancio.applica(5_000) == 105_000


def test_deriva_non_stimata_se_i_punti_sono_vicini():
    aggancio = stima_aggancio(_coppie_con_deriva(distanza_s=1), "rif")
    assert not aggancio.deriva_stimata
    assert aggancio.incertezza_deriva_ppm is None


def test_soglia_della_deriva_come_nel_paragrafo_4():
    # Con due tap a distanza T l'incertezza della deriva vale √2 · 1,2 ms / T:
    # circa 28 ppm a 60 s, cioè al limite dei 30 ppm attesi.
    assert math.sqrt(2) * TAP_NS / 60e9 * 1e6 == pytest.approx(28.3, abs=0.1)
    assert not stima_aggancio(_coppie_con_deriva(distanza_s=50), "rif").deriva_stimata
    assert stima_aggancio(_coppie_con_deriva(distanza_s=70), "rif").deriva_stimata


def test_deriva_stimata_su_punti_lontani_riproduce_le_coppie():
    coppie = _coppie_con_deriva(distanza_s=600)
    aggancio = stima_aggancio(coppie, "rif")
    assert aggancio.deriva_stimata
    assert aggancio.deriva_ppm == pytest.approx(50.0, abs=1e-3)
    for c in coppie:
        assert abs(int(aggancio.applica(c.t_locale_ns)) - c.t_riferimento_ns) <= 1


def test_minimi_quadrati_pesati_con_rumore():
    rng = np.random.default_rng(7)
    offset = 2_500_000_000
    t = np.linspace(0, 5e9, 40).astype(np.int64)
    coppie = [_coppia(x, x + offset + rng.normal(0, TAP_NS)) for x in t]
    coppie.append(_coppia(t[0], t[0] + offset + 50e6, incertezza=1e9))  # coppia pessima, peso quasi nullo
    aggancio = stima_aggancio(coppie, "rif")
    assert abs(aggancio.offset_ns - offset) < 4 * aggancio.incertezza_offset_ns


def test_incertezza_cresce_lontano_dal_baricentro():
    aggancio = stima_aggancio(_coppie_con_deriva(distanza_s=600), "rif")
    centro = aggancio.incertezza_ns(aggancio.t_centro_ns)
    lontano = aggancio.incertezza_ns(aggancio.t_centro_ns + 3600 * 10**9)
    assert centro == pytest.approx(aggancio.incertezza_offset_ns)
    assert lontano > centro


def test_coppie_non_valide():
    with pytest.raises(ValueError):
        stima_aggancio([], "rif")
    with pytest.raises(ValueError):
        stima_aggancio([_coppia(0, 0, incertezza=0)], "rif")


def test_provenienze_e_metodi_registrati():
    coppie = [_coppia(0, 10), CoppiaTempi(10**9, 10**9 + 10, 1e5, Provenienza.MISURATO_AUTOMATICO, "led")]
    aggancio = stima_aggancio(coppie, "rif")
    assert aggancio.provenienze == {Provenienza.MISURATO_MANUALE, Provenienza.MISURATO_AUTOMATICO}
    assert aggancio.metodi == {"tap", "led"}
