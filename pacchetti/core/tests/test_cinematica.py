"""Velocità e accelerazione dal movimento: il taglio vero del filtro, la scelta dai residui, le derivate."""

import numpy as np
import pytest

from tva_core.cinematica import (
    FATTORE_DOPPIO_PASSAGGIO,
    frequenza_dei_campioni,
    liscia,
    moto,
    taglio_corretto,
    taglio_dai_residui,
)
from tva_core.filtri import passa_basso_a_fase_zero

FPS = 240


def _tempi(n, fps=FPS):
    return (np.arange(n) * 1e9 / fps).round().astype(np.int64)


def _ampiezza(segnale):
    """L'ampiezza di una sinusoide, lontano dai bordi."""
    centro = segnale[len(segnale) // 4 : -len(segnale) // 4]
    return float((centro.max() - centro.min()) / 2)


def test_il_fattore_del_doppio_passaggio():
    assert pytest.approx(0.802, abs=5e-4) == FATTORE_DOPPIO_PASSAGGIO
    assert frequenza_dei_campioni(_tempi(100)) == pytest.approx(240, rel=1e-4)
    assert frequenza_dei_campioni(np.array([5])) is None


def test_il_taglio_dichiarato_e_quello_vero():
    tempi = _tempi(2400)
    t = tempi / 1e9
    onda = np.sin(2 * np.pi * 12 * t)[:, None]  # una sinusoide proprio alla frequenza di taglio
    # Il filtro così com'è, passato due volte, a 12 Hz ne lascia metà: taglia più in basso.
    assert _ampiezza(passa_basso_a_fase_zero(tempi, onda, 12.0)[:, 0]) == pytest.approx(0.5, abs=0.01)
    # Con il taglio corretto ne lascia 1/√2, come deve fare un filtro a quella frequenza.
    assert _ampiezza(liscia(tempi, onda, 12.0)[:, 0]) == pytest.approx(1 / np.sqrt(2), abs=0.01)
    assert taglio_corretto(12.0, FPS) == pytest.approx(12.0 / FATTORE_DOPPIO_PASSAGGIO, rel=0.02)
    # Un movimento lento passa intero, e resta dov'è (fase zero).
    lenta = np.sin(2 * np.pi * 1.5 * t)[:, None]
    assert np.allclose(liscia(tempi, lenta, 12.0)[200:-200], lenta[200:-200], atol=2e-3)
    # Vicino alla metà della frequenza dei campioni non si filtra.
    assert np.array_equal(liscia(tempi, onda, 100.0), onda)


def _corsa(n=1200, rumore=0.004, seme=5):
    """Un punto che avanza a 8 m/s e oscilla come una caviglia (passo di 0,46 s), con il tremolio."""
    tempi = _tempi(n)
    t = tempi / 1e9
    fase = 2 * np.pi * t / 0.46
    vera = np.column_stack(
        [8 * t + 0.35 * np.sin(fase), 0.25 + 0.15 * np.cos(fase) + 0.03 * np.sin(2 * fase)]
    )
    velocita = np.column_stack(
        [
            8 + 0.35 * (2 * np.pi / 0.46) * np.cos(fase),
            (2 * np.pi / 0.46) * (-0.15 * np.sin(fase) + 0.06 * np.cos(2 * fase)),
        ]
    )
    accelerazione = (2 * np.pi / 0.46) ** 2 * np.column_stack(
        [-0.35 * np.sin(fase), -0.15 * np.cos(fase) - 0.12 * np.sin(2 * fase)]
    )
    sporca = vera + np.random.default_rng(seme).normal(0, rumore, vera.shape)
    return tempi, vera, sporca, velocita, accelerazione


def test_il_taglio_scelto_dai_residui_toglie_il_rumore_e_lascia_il_movimento():
    tempi, vera, sporca, velocita, accelerazione = _corsa()
    taglio = taglio_dai_residui(tempi, sporca)
    assert taglio is not None and 5 <= taglio <= 25  # il movimento sta sotto i 5 Hz
    risultato = moto(tempi, sporca)
    assert risultato.taglio_hz == taglio
    dentro = slice(60, -60)  # lontano dai bordi
    errore_posizione = np.sqrt(np.mean((risultato.posizione[dentro] - vera[dentro]) ** 2))
    assert errore_posizione < 0.5 * 0.004  # meglio dei dati grezzi (4 mm)
    errore_velocita = np.sqrt(np.mean((risultato.velocita[dentro] - velocita[dentro]) ** 2))
    assert errore_velocita < 0.15  # m/s, su velocità di 3-13 m/s
    errore_accelerazione = np.sqrt(np.mean((risultato.accelerazione[dentro] - accelerazione[dentro]) ** 2))
    grezza = moto(tempi, sporca, taglio_hz=1000.0).accelerazione  # senza lisciare
    errore_grezzo = np.sqrt(np.nanmean((grezza[dentro] - accelerazione[dentro]) ** 2))
    assert errore_grezzo > 300  # decine di g: inservibile
    assert errore_accelerazione < 12 and errore_accelerazione < errore_grezzo / 30


def test_senza_rumore_il_movimento_resta_com_e_e_con_pochi_dati_il_taglio_non_si_stima():
    tempi, vera, sporca, velocita, _ = _corsa()
    # Senza rumore resta solo l'errore del conto: il taglio, se esce, è alto e non tocca il movimento.
    taglio = taglio_dai_residui(tempi, vera)
    assert taglio is None or taglio >= 20
    pulito = moto(tempi, vera)
    assert np.allclose(pulito.posizione[30:-30], vera[30:-30], atol=1e-4)
    assert np.allclose(pulito.velocita[30:-30], velocita[30:-30], atol=0.02)
    assert taglio_dai_residui(tempi[:40], sporca[:40]) is None  # quaranta fotogrammi non bastano
    assert moto(tempi[:40], sporca[:40]).taglio_hz is None  # e allora i dati non si lisciano
    assert taglio_dai_residui(_tempi(600, fps=12), sporca[:600]) is None  # a 12 fps non c'è una coda


def test_derivate_esatte_e_buchi_che_restano_buchi():
    tempi = _tempi(40)
    t = tempi / 1e9
    parabola = np.column_stack([3 * t, 2 - 4.9 * t**2])  # un volo
    risultato = moto(tempi, parabola, taglio_hz=1000.0)
    assert np.allclose(
        risultato.velocita[1:-1], np.column_stack([np.full(38, 3.0), -9.8 * t[1:-1]]), atol=1e-6
    )
    assert np.allclose(risultato.accelerazione[1:-1], [0.0, -9.8], atol=1e-5)
    assert np.isnan(risultato.accelerazione[[0, -1]]).all()  # ai bordi l'accelerazione non c'è

    # Dieci fotogrammi mancanti: i due tratti si derivano ognuno per conto suo.
    tieni = np.r_[0:15, 25:40]
    spezzato = moto(tempi[tieni], parabola[tieni], taglio_hz=1000.0)
    assert np.isnan(spezzato.accelerazione[[14, 15]]).all()
    assert np.allclose(spezzato.velocita[14], [3.0, -9.8 * t[14]], atol=0.05)  # non «salta» il buco
    assert np.allclose(spezzato.accelerazione[16:-1], [0.0, -9.8], atol=1e-5)
    # Un punto solo, o nessuno: niente derivate, nessun errore.
    solo = moto(tempi[:1], parabola[:1])
    assert np.isnan(solo.velocita).all() and solo.taglio_hz is None
    assert len(moto(tempi[:0], parabola[:0]).velocita) == 0
