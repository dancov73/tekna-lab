"""Orologio di un IMU ricostruito da angoli e tempi di arrivo, su un sensore sintetico che si comporta
come i WT901BLE67 delle prove reali: periodo vero 5,05 ms, angoli integrati a bordo con il passo
nominale (5 ms), notifiche da 8 campioni con ritardi variabili, qualche notifica persa."""

import numpy as np
import pytest

from tva_core.orologio_imu import ricostruisci_orologio

PERIODO_VERO = 5.05e6
NOMINALE = 5e6


def _sensore(n_gruppi=200, persi=(50, 120), seme=3, in_coda=()):
    """`in_coda`: gruppi arrivati 120 ms più tardi degli altri (la coda del Bluetooth piena)."""
    rng = np.random.default_rng(seme)
    n = 8 * n_gruppi
    t_vero = 1_000_000_000_000 + np.arange(n) * PERIODO_VERO
    secondi = np.arange(n) * PERIODO_VERO / 1e9
    giro = np.zeros((n, 3))
    giro[:, 0] = 120 * np.cos(2 * np.pi * 0.7 * secondi) + 150  # °/s, sempre in rotazione (30-270)
    angoli = np.zeros((n, 3))
    angoli[:, 0] = np.cumsum(giro[:, 0]) * NOMINALE / 1e9  # il filtro a bordo usa il passo nominale
    angoli[:, 0] = (angoli[:, 0] + 180) % 360 - 180
    ritardi = rng.uniform(5e6, 60e6, n_gruppi)
    ritardi[list(in_coda)] += 120e6
    arrivi = np.repeat(t_vero[7::8] + ritardi, 8).astype(np.int64)
    tieni = np.ones(n, dtype=bool)
    for g in persi:
        tieni[8 * g : 8 * g + 8] = False
    return arrivi[tieni], angoli[tieni], giro[tieni], t_vero[tieni]


def test_tempi_ricostruiti():
    arrivi, angoli, giro, t_vero = _sensore()
    orologio = ricostruisci_orologio(arrivi, angoli, giro, NOMINALE)
    assert orologio.periodo_misurato and orologio.periodo_ns == pytest.approx(PERIODO_VERO, rel=0.003)
    assert orologio.tratti == 3 and orologio.campioni_persi == pytest.approx(16, abs=2)
    errore = (orologio.tempi_ns - t_vero) / 1e6
    errore -= np.median(errore)  # resta un ritardo minimo costante: lo toglie la sincronizzazione
    assert np.percentile(np.abs(errore), 95) < 6  # con gli arrivi grezzi l'errore arriva a 55 ms
    assert np.all(np.diff(orologio.tempi_ns) > 0)


def test_sensore_fermo_tiene_i_tempi_di_arrivo():
    arrivi, angoli, giro, _ = _sensore(n_gruppi=20, persi=())
    orologio = ricostruisci_orologio(arrivi, np.zeros_like(angoli), np.zeros_like(giro), NOMINALE)
    assert not orologio.periodo_misurato and orologio.periodo_ns == NOMINALE
    assert orologio.tratti == 20  # nessun confine misurabile: ogni gruppo sul suo arrivo


def test_mai_dopo_l_arrivo():
    """Molti tratti corti (un gruppo perso ogni 3) e un tratto arrivato tutto con la coda piena (120 ms in
    più): è lui a essere collocato tardi, e si tira indietro. Nessun campione dopo il suo arrivo, e i tratti
    dopo restano dove sarebbero senza la coda (prima della correzione del 13 ottobre 2026 venivano spinti
    avanti, e lo spostamento si propagava)."""
    persi = tuple(range(2, 300, 3))
    senza = _sensore(n_gruppi=300, persi=persi)
    con = _sensore(n_gruppi=300, persi=persi, in_coda=(150, 151))
    orologi = [
        ricostruisci_orologio(arrivi, angoli, giro, NOMINALE, periodo_di_riserva_ns=PERIODO_VERO)
        for arrivi, angoli, giro, _ in (senza, con)
    ]
    for (arrivi, *_), orologio in zip((senza, con), orologi, strict=True):
        assert np.all(arrivi >= orologio.tempi_ns) and np.all(np.diff(orologio.tempi_ns) > 0)
    t_vero = con[3]
    gruppo = ((t_vero - t_vero[0]) / PERIODO_VERO // 8).astype(int)
    fuori = ~np.isin(gruppo, (150, 151))
    assert np.array_equal(orologi[0].tempi_ns[fuori], orologi[1].tempi_ns[fuori])
    # Il tratto in coda finisce un periodo prima del tratto dopo: in ritardo di meno dei 120 ms della coda.
    errore = (orologi[1].tempi_ns[~fuori] - t_vero[~fuori]) / 1e6
    assert errore.max() < 120
