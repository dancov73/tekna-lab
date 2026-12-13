"""Calibrazione di scena e profilo ottico, su una camera sintetica di cui si conosce tutto."""

import numpy as np
import pytest

from tva_core import (
    Calibrazione,
    ErroreCalibrazione,
    Piano,
    ProfiloOttico,
    Provenienza,
    RicettaCalibrazione,
    Riferimento,
    RiferimentoTraccia,
    TracciaPunti,
    Valore,
    applica_omografia,
    stima_calibrazione,
    stima_omografia,
)

VIDEO = RiferimentoTraccia("cam", "video")
# Omografia "vera": dal piano reale (metri) all'immagine (pixel), con prospettiva.
VERA = np.array([[210.0, 18.0, 300.0], [-6.0, -190.0, 620.0], [0.012, 0.03, 1.0]])


def _a_immagine(reali):
    return applica_omografia(VERA, reali)


def _riferimenti(reali, controlli=()):
    tracce, riferimenti = {}, []
    for n, (x, y) in enumerate(reali):
        nome = f"rif {n}"
        u, v = _a_immagine([[x, y]])[0]
        tracce[nome] = TracciaPunti.vuota(nome, VIDEO, "punti-liberi", nome, fisso=True).con_campione(
            0, u, v, Provenienza.MISURATO_MANUALE
        )
        riferimenti.append(Riferimento(nome, (x, y), controllo=n in controlli))
    return tracce, tuple(riferimenti)


GRIGLIA = [(0, 0), (4, 0), (4, 2), (0, 2), (2, 0), (2, 2), (1, 1), (3, 1)]


def test_omografia_esatta():
    reali = np.array(GRIGLIA[:4], dtype=float)
    stimata = stima_omografia(_a_immagine(reali), reali)
    prova = np.array([[1.3, 0.7], [3.9, 1.8]])
    assert applica_omografia(stimata, _a_immagine(prova)) == pytest.approx(prova, abs=1e-9)


def test_punti_allineati_rifiutati():
    reali = np.array([(0, 0), (1, 0), (2, 0), (3, 0)], dtype=float)
    with pytest.raises(ErroreCalibrazione, match="allineat"):
        stima_omografia(_a_immagine(reali), reali)


def test_regola_dei_punti_minimi():
    tracce, riferimenti = _riferimenti(GRIGLIA[:4])
    quattro = stima_calibrazione(RicettaCalibrazione(VIDEO, Piano.MOTO, riferimenti), tracce)
    assert not quattro.quantificata and quattro.errore_m is None and quattro.note

    tracce, riferimenti = _riferimenti(GRIGLIA[:5], controlli=(4,))
    con_controllo = stima_calibrazione(RicettaCalibrazione(VIDEO, Piano.MOTO, riferimenti), tracce)
    assert con_controllo.quantificata and con_controllo.errore_m == pytest.approx(0, abs=1e-9)

    tracce, riferimenti = _riferimenti(GRIGLIA[:6])
    sei = stima_calibrazione(RicettaCalibrazione(VIDEO, Piano.MOTO, riferimenti), tracce)
    assert sei.quantificata and sei.provenienza is Provenienza.DICHIARATO


def test_errore_con_tap_imprecisi():
    tracce, riferimenti = _riferimenti(GRIGLIA, controlli=(6, 7))
    rng = np.random.default_rng(4)
    for nome, traccia in list(tracce.items()):  # 1,5 px di errore di tap
        x, y = traccia.xy[0] + rng.normal(0, 1.5, 2)
        tracce[nome] = traccia.con_campione(0, x, y, Provenienza.MISURATO_MANUALE)
    calibrazione = stima_calibrazione(RicettaCalibrazione(VIDEO, Piano.MOTO, riferimenti), tracce)
    assert set(calibrazione.errori_controllo_m) == {"rif 6", "rif 7"}
    assert 0 < calibrazione.errore_m < 0.05  # pochi centimetri
    assert 1.0 < calibrazione.mm_per_pixel((500, 400)) < 20


def test_riferimenti_da_toccare_e_fissi():
    tracce, riferimenti = _riferimenti(GRIGLIA[:6])
    del tracce["rif 5"]
    with pytest.raises(ErroreCalibrazione, match="rif 5"):
        stima_calibrazione(RicettaCalibrazione(VIDEO, Piano.MOTO, riferimenti), tracce)


def test_profilo_ottico_andata_e_ritorno():
    profilo = ProfiloOttico(
        900.0, 905.0, 640.0, 360.0, (-0.28, 0.09, 0.001, -0.0005, -0.01),
        Valore(0.3, Provenienza.MISURATO_AUTOMATICO, "scacchiera"),
    )  # fmt: skip
    ideali = np.array([[100.0, 80.0], [640.0, 360.0], [1200.0, 650.0], [900.0, 200.0]])
    assert profilo.correggi(profilo.distorci(ideali)) == pytest.approx(ideali, abs=1e-6)


def test_la_calibrazione_corregge_la_distorsione():
    profilo = ProfiloOttico(
        900.0, 900.0, 640.0, 360.0, (-0.25, 0.07, 0.0, 0.0, 0.0),
        Valore(0.3, Provenienza.MISURATO_AUTOMATICO, "scacchiera"),
    )  # fmt: skip
    tracce, riferimenti = _riferimenti(GRIGLIA[:6])
    distorte = {
        nome: TracciaPunti.vuota(nome, VIDEO, "punti-liberi", nome, fisso=True).con_campione(
            0, *profilo.distorci(t.xy)[0], Provenienza.MISURATO_MANUALE
        )
        for nome, t in tracce.items()
    }
    ricetta = RicettaCalibrazione(VIDEO, Piano.MOTO, riferimenti)
    senza = stima_calibrazione(ricetta, distorte)
    con = stima_calibrazione(ricetta, distorte, profilo)
    assert con.errore_m < 1e-6 < senza.errore_m  # l'obiettivo distorce: il profilo lo corregge
    assert isinstance(con, Calibrazione)
