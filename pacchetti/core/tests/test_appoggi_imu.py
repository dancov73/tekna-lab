"""Contatti e stacchi da un IMU sul piede, su segnali sintetici con la forma vista sulle prove reali."""

import numpy as np
import pytest

from tva_core import (
    ParametriAppoggiImu,
    asse_sagittale,
    contatti_dal_bacino,
    correzioni_dei_tratti,
    impatti_del_piede,
    rileva_appoggi,
    stima_ritardo_imu,
)

G = 9.80665
PERIODO = 0.005
ZERO_NS = 7_000_000_000


def _piede(n_passi=8, passo=0.47, contatto=0.15, segno=-1.0, togli=()):
    """Impatti di 15 g a ogni passo doppio, un picco di rotazione sull'asse x 0,15 s dopo; piccoli
    picchi da 9 g a metà volo (non appoggi); `togli`: intervalli di tempo senza campioni (buchi)."""
    t = np.arange(0, n_passi * passo + 0.5, PERIODO)
    acc = np.zeros((len(t), 3))
    acc[:, 2] = 4 * G
    giro = np.zeros((len(t), 3))
    giro[:, 1] = np.radians(80) * np.sin(2 * np.pi * t / passo)  # un altro asse, più piccolo
    contatti = 0.2 + passo * np.arange(n_passi)
    for c in contatti:
        acc[:, 2] += 11 * G * np.exp(-(((t - c) / 0.008) ** 2))
        acc[:, 0] += 5 * G * np.exp(-(((t - c - passo / 2) / 0.006) ** 2))  # 9 g a metà volo
        giro[:, 0] += segno * np.radians(950) * np.exp(-(((t - c - contatto) / 0.025) ** 2))
    tieni = np.ones(len(t), dtype=bool)
    for da, a in togli:
        tieni &= ~((t >= da) & (t < a))
    tempi_ns = np.rint(t[tieni] * 1e9).astype(np.int64) + ZERO_NS
    return tempi_ns, acc[tieni], giro[tieni], contatti


def _secondi(tempi_ns):
    return (np.array(tempi_ns, dtype=np.int64) - ZERO_NS) / 1e9


def test_contatti_e_stacchi():
    tempi, acc, giro, contatti = _piede()
    assert asse_sagittale(giro) == 0
    appoggi = rileva_appoggi(tempi, acc, giro)
    assert len(appoggi) == len(contatti)  # i picchi a metà volo non sono appoggi
    assert np.max(np.abs(_secondi([a.contatto_ns for a in appoggi]) - contatti)) <= PERIODO
    assert np.max(np.abs(_secondi([a.stacco_ns for a in appoggi]) - (contatti + 0.15))) <= PERIODO
    assert all(a.picco_g == pytest.approx(15, abs=0.5) and a.rotazione_dps < -900 for a in appoggi)
    assert not any(a.incerto for a in appoggi)


def test_montato_a_specchio_e_anticipi():
    tempi, acc, giro, contatti = _piede(segno=1.0)
    parametri = ParametriAppoggiImu(anticipo_contatto_s=0.004, anticipo_stacco_s=0.010)
    appoggi = rileva_appoggi(tempi, acc, giro, parametri)
    assert all(a.rotazione_dps > 900 for a in appoggi)  # il verso si deduce dai dati
    assert np.max(np.abs(_secondi([a.stacco_ns for a in appoggi]) - (contatti + 0.14))) <= PERIODO
    assert np.max(np.abs(_secondi([a.contatto_ns for a in appoggi]) - (contatti - 0.004))) <= PERIODO


def test_buchi_nel_segnale():
    centro = 0.2 + 0.47 * 2
    tempi, acc, giro, contatti = _piede(togli=[(centro - 0.03, centro + 0.04)])
    appoggi = rileva_appoggi(tempi, acc, giro)
    # Il terzo impatto è nel buco: o non si trova, o si trova incerto; gli altri restano.
    vicini = [a for a in appoggi if abs(_secondi([a.contatto_ns])[0] - contatti[2]) < 0.1]
    assert all("buco" in a.incerto for a in vicini)
    assert len([a for a in appoggi if not a.incerto]) >= len(contatti) - 1
    assert all(a.stacco_ns is None for a in rileva_appoggi(tempi, acc, None))


def _con_frustata(n_passi=6, passo=0.47, frustata=0.17):
    """Il modulo di |a| (g) come sulle prove reali: impatto di 15 g e, all'uscita dall'appoggio, la
    "frustata" del piede che si stacca, più forte (16 g); un dosso da 10 g nel volo prima dell'impatto."""
    t = np.arange(0, n_passi * passo + 0.5, PERIODO)
    modulo = np.ones(len(t))
    contatti = 0.3 + passo * np.arange(n_passi)
    for c in contatti:
        modulo += 14 * np.exp(-(((t - c) / 0.006) ** 2))
        modulo += 15 * np.exp(-(((t - c - frustata) / 0.006) ** 2))
        modulo += 9 * np.exp(-(((t - c + 0.06) / 0.015) ** 2))
    return t, modulo, contatti


def test_ritardo_sugli_eventi_segnati():
    """Il sensore segue il video di 190 ms: un appoggio segnato (contatto e stacco) basta a misurarlo,
    un contatto da solo no (il picco più forte vicino è la frustata dello stacco)."""
    t, modulo, contatti = _con_frustata()
    contatto_video, stacco_video = contatti[2] - 0.19, contatti[2] + 0.17 - 0.19

    assert stima_ritardo_imu(t, modulo, [], []) is None
    solo_contatto = stima_ritardo_imu(t, modulo, [contatto_video], [])
    assert not solo_contatto.affidabile

    ritardo = stima_ritardo_imu(t, modulo, [contatto_video], [stacco_video])
    assert ritardo.affidabile and (ritardo.contatti, ritardo.stacchi, ritardo.segnati) == (1, 1, 2)
    assert ritardo.ritardo_s == pytest.approx(0.19, abs=0.003)
    assert ritardo.scarti_ms == pytest.approx((190,), abs=3)

    # Senza stacchi neanche tre contatti bastano: con passi regolari la frustata del passo prima cade
    # sempre alla stessa distanza, e vince.
    tre = stima_ritardo_imu(t, modulo, contatti[1:4] - 0.19, [])
    assert not tre.affidabile and tre.ritardo_s == pytest.approx(-0.11, abs=0.003)
    # Un sensore un po' in anticipo (l'incertezza dello zero del video).
    anticipo = stima_ritardo_imu(t, modulo, [contatti[3] + 0.03], [contatti[3] + 0.17 + 0.03])
    assert anticipo.affidabile and anticipo.ritardo_s == pytest.approx(-0.03, abs=0.003)


def _corsa_sintetica(dt=0.005):
    """Contatti alternati ogni 0,25 s: il bacino a 2,5 g negli appoggi (0,15 s) e a 0,4 g nei voli, a 2 g
    prima del primo contatto (la partenza); un piede con impatto, appoggio, frustata dello stacco e volo."""
    t = np.arange(0, 3, dt)
    contatti = [0.5 + 0.25 * k for k in range(9)]
    bacino = np.where(t < contatti[0], 2.0, 0.4)
    for c in contatti:
        bacino[(t >= c) & (t < c + 0.15)] = 2.5
    piede = np.ones(len(t))
    propri = contatti[::2]
    for n, c in enumerate(propri):
        dopo = propri[n + 1] if n + 1 < len(propri) else c + 0.5
        piede[(t >= c) & (t < c + 0.15)] = 1.5
        piede[(t >= c + 0.15) & (t < c + 0.165)] = 12.0
        piede[(t >= c + 0.165) & (t < dopo - 0.01)] = 6.0
        piede[np.argmin(np.abs(t - c))] = 12.0
    return t, contatti, bacino, piede, propri


def test_contatti_del_bacino_e_impatti_del_piede():
    t, contatti, bacino, piede, propri = _corsa_sintetica()
    trovati = contatti_dal_bacino(t, bacino, 0.005)
    assert trovati == pytest.approx(contatti[1:], abs=0.005)  # il primo, dalla partenza, non ha volo prima
    a_50 = contatti_dal_bacino(t[::4], bacino[::4], 0.02)
    assert a_50 == pytest.approx(contatti[1:], abs=0.02)
    impatti = impatti_del_piede(t, piede)
    assert t[impatti] == pytest.approx(propri, abs=0.003)  # le frustate dello stacco no


def test_tratti_spostati_sui_contatti_del_bacino():
    """Tratti da 0,2 s; il terzo collocato 80 ms tardi (la coda del Bluetooth): la correzione lo riporta,
    e i tratti senza impatti prendono lo spostamento del vicino."""
    t, _, bacino, piede, propri = _corsa_sintetica()
    inizi = np.arange(0, len(t), 40)
    sbagliati = t.copy()
    sbagliati[inizi[5] : inizi[6]] += 0.080
    impatti = impatti_del_piede(sbagliati, piede)
    correzioni, usati = correzioni_dei_tratti(
        sbagliati, inizi, impatti, contatti_dal_bacino(t, bacino, 0.005)
    )
    assert usati == len(propri) - 1  # il primo impatto è prima del primo contatto trovato nel bacino
    spostamenti = dict(correzioni)
    assert spostamenti[inizi[5]] == pytest.approx(-0.080 + spostamenti[inizi[7]], abs=0.003)
    assert (
        len(correzioni) == len(inizi) and spostamenti[inizi[8]] == spostamenti[inizi[7]]
    )  # 8: senza impatti
