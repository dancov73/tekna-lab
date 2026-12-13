"""Tracce di segnale: validazione, salvataggio senza i valori, ricaricamento, agganci."""

import json
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from tva_core import (
    Canale,
    CoppiaTempi,
    ErroreTopologia,
    ImprontaFile,
    OrigineTimestamp,
    Provenienza,
    Sessione,
    Sorgente,
    TracciaSegnale,
    TracciaVideo,
    sessione_da_dict,
    sessione_in_dict,
    sorgente_da_dict,
    stima_aggancio,
)

CANALI = (Canale("ax", "accelerazione", "m/s²", "x"), Canale("wz", "velocità angolare", "rad/s", "z"))
TEMPI = np.arange(0, 2_000_000_000, 5_000_000, dtype=np.int64) + 10**12  # 200 Hz per 2 s
VALORI = np.column_stack([np.sin(TEMPI / 1e8), np.cos(TEMPI / 1e8)])


def _imu():
    segnale = TracciaSegnale("segnale", TEMPI, VALORI, CANALI, OrigineTimestamp.DISPOSITIVO, 200.0)
    importazione = {"importatore": "csv", "mappa": {"colonna_tempo": "Time"}}
    return Sorgente("imu", Path("/c/imu.csv"), "segnale", ImprontaFile("abc", 1, 1), "colonna Time",
                    (segnale,), importazione=importazione)  # fmt: skip


def test_traccia_segnale():
    segnale = _imu().tracce[0]
    assert len(segnale) == 400 and segnale.frequenza_misurata_hz == pytest.approx(200)
    assert segnale.canale("wz") == 1 and CANALI[0].etichetta == "ax (m/s²)"
    with pytest.raises(ValueError, match="indietro"):
        TracciaSegnale("s", TEMPI[::-1], VALORI, CANALI, OrigineTimestamp.RICEZIONE)
    with pytest.raises(ValueError, match="canali"):
        TracciaSegnale("s", TEMPI, VALORI[:, :1], CANALI, OrigineTimestamp.RICEZIONE)


def test_sessione_con_segnale_agganciato():
    video = TracciaVideo("video", np.arange(10) * 375, Fraction(1, 90000), np.ones(10, bool), 64, 48, 0,
                         OrigineTimestamp.DISPOSITIVO)  # fmt: skip
    s = Sessione("s")
    s.aggiungi_sorgente(Sorgente("cam", Path("/c/v.mp4"), "video", ImprontaFile("v", 1, 1), "pts", (video,)))
    s.imposta_riferimento("cam")
    s.aggiungi_sorgente(_imu())
    coppia = CoppiaTempi(10**12 + 500_000_000, 20_833_333, 1.3e6, Provenienza.MISURATO_MANUALE, "lampo LED")
    s.aggancia("imu", stima_aggancio([coppia], "cam"))

    dati = json.loads(json.dumps(sessione_in_dict(s)))
    voce = next(v for v in dati["sorgenti"] if v["id"] == "imu")
    assert (
        "valori" not in json.dumps(voce) and voce["tracce"][0]["campioni"] == 400
    )  # i valori stanno nel file
    assert voce["importazione"]["mappa"]["colonna_tempo"] == "Time"

    def carica(sorgente, traccia):
        if traccia["tipo"] == "segnale":
            assert sorgente.importazione["importatore"] == "csv"
            return TEMPI, VALORI
        return np.arange(10) * 375, np.ones(10, bool)

    riaperta = sessione_da_dict(dati, {v["id"]: sorgente_da_dict(v, carica) for v in dati["sorgenti"]})
    segnale = riaperta.sorgenti["imu"].tracce[0]
    assert segnale.canali == CANALI and np.array_equal(segnale.valori, VALORI)
    assert riaperta.in_master("imu", 10**12 + 500_000_000)[0] == 20_833_333

    with pytest.raises(ErroreTopologia, match="riferimento"):
        riaperta.rimuovi_sorgente("cam")
    riaperta.rimuovi_sorgente("imu")
    assert "imu" not in riaperta.sorgenti and "imu" not in riaperta.agganci


def test_dal_master_al_locale():
    video = TracciaVideo("video", np.arange(10) * 375, Fraction(1, 90000), np.ones(10, bool), 64, 48, 0,
                         OrigineTimestamp.DISPOSITIVO)  # fmt: skip
    s = Sessione("s")
    s.aggiungi_sorgente(Sorgente("cam", Path("/c/v.mp4"), "video", ImprontaFile("v", 1, 1), "pts", (video,)))
    s.imposta_riferimento("cam")
    s.aggiungi_sorgente(_imu())
    catena = Sorgente("imu2", Path("/c/b.csv"), "segnale", ImprontaFile("b", 1, 1), "t", (_imu().tracce[0],))
    s.aggiungi_sorgente(catena)
    lontane = [CoppiaTempi(t, t + 7_000_000 + t // 25_000, 1e6, Provenienza.MISURATO_MANUALE, "lampo")
               for t in (10**12, 10**12 + 600 * 10**9)]  # fmt: skip
    s.aggancia("imu", stima_aggancio(lontane, "cam"))  # con deriva stimata
    s.aggancia("imu2", stima_aggancio([CoppiaTempi(5, 9, 1e6, Provenienza.DICHIARATO, "o")], "imu"))
    locali = np.array([10**12, 10**12 + 123_456_789, 10**12 + 400 * 10**9])
    for sorgente in ("imu", "imu2"):
        master, _ = s.in_master(sorgente, locali)
        assert np.all(np.abs(s.da_master(sorgente, master) - locali) <= 1)
