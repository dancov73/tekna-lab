"""Misure sul piano calibrato: dai pixel ai metri, contro una scena sintetica di cui si sa tutto."""

import json
import math
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from tva_core import (
    DEMPSTER_WINTER,
    VERSIONE,
    VOCABOLARIO_MANUALE,
    ErroreCalibrazione,
    ImprontaFile,
    Operazione,
    OrigineTimestamp,
    Piano,
    Provenienza,
    Ricetta,
    RicettaCalibrazione,
    RicettaCentroDiMassa,
    Riferimento,
    RiferimentoTraccia,
    Sessione,
    Sorgente,
    TracciaPunti,
    TracciaVideo,
    Vocabolario,
    applica_omografia,
    centro_di_massa,
    sessione_da_dict,
    sessione_in_dict,
    sorgente_da_dict,
)

VIDEO = RiferimentoTraccia("cam", "video")
PTS = np.array([0, 3000])
# Dal piano di moto (metri, y in su) all'immagine (pixel, y in giù), con prospettiva marcata.
VERA = np.array([[260.0, 30.0, 200.0], [-10.0, -140.0, 650.0], [0.08, 0.05, 1.0]])
TELAIO = [(0, 0), (3, 0), (3, 2), (0, 2), (1.5, 0), (1.5, 2), (0.7, 1.1)]
CORPO = {  # posizioni reali in metri sul piano di moto, verso di corsa +x
    "spalla dx": (1.20, 1.45), "gomito dx": (1.42, 1.18), "polso dx": (1.62, 1.30),
    "gomito sx": (0.98, 1.20), "polso sx": (0.85, 1.00), "orecchio dx": (1.30, 1.68),
    "anca dx": (1.05, 0.95), "ginocchio dx": (1.45, 0.72), "caviglia dx": (1.35, 0.30),
    "ginocchio sx": (0.90, 0.55), "caviglia sx": (0.55, 0.35),
    "metatarso dx": (1.47, 0.22), "metatarso sx": (0.50, 0.25),
}  # fmt: skip


def _pixel(reale):
    return applica_omografia(VERA, [reale])[0]


@pytest.fixture
def sessione():
    video = TracciaVideo("video", PTS, Fraction(1, 90000), np.array([True, False]), 1280, 720, 0,
                         OrigineTimestamp.DISPOSITIVO)  # fmt: skip
    s = Sessione("s")
    s.aggiungi_sorgente(Sorgente("cam", Path("/c.mp4"), "video", ImprontaFile("x", 1, 1), "pts", (video,)))
    s.vocabolari[VOCABOLARIO_MANUALE.id] = VOCABOLARIO_MANUALE
    nomi = tuple(f"telaio {n}" for n in range(len(TELAIO)))
    s.vocabolari["punti-liberi"] = Vocabolario("punti-liberi", "", "", nomi, {}, nomi)
    riferimenti = []
    for nome, reale in zip(nomi, TELAIO, strict=True):
        s.imposta_derivata(
            TracciaPunti.vuota(nome, VIDEO, "punti-liberi", nome, fisso=True).con_campione(
                0, *_pixel(reale), Provenienza.MISURATO_MANUALE
            )
        )
        riferimenti.append(Riferimento(nome, reale, controllo=nome == "telaio 6"))
    for punto, reale in CORPO.items():
        s.imposta_derivata(
            TracciaPunti.vuota(punto, VIDEO, VOCABOLARIO_MANUALE.id, punto).con_campione(
                3000, *_pixel(reale), Provenienza.MISURATO_MANUALE
            )
        )
    s.imposta_calibrazione(RicettaCalibrazione(VIDEO, Piano.MOTO, tuple(riferimenti)))
    return s


def _misura(s, nome, operazione, punti, **parametri):
    s.imposta_misura(nome, Ricetta(operazione, tuple(punti), parametri))
    return s.calcola_misura(nome)


def test_calibrazione_della_scena(sessione):
    calibrazione = sessione.calibrazione(VIDEO, Piano.MOTO)
    assert calibrazione.quantificata and calibrazione.errore_m == pytest.approx(0, abs=1e-9)
    assert set(calibrazione.errori_controllo_m) == {"telaio 6"}


def test_distanze_e_angoli_tornano_quelli_reali(sessione):
    tibia = _misura(sessione, "tibia", Operazione.DISTANZA, ["ginocchio dx", "caviglia dx"])
    assert tibia.unita == "m" and tibia.piano == "piano di moto"
    assert tibia.valori[0] == pytest.approx(math.dist(CORPO["ginocchio dx"], CORPO["caviglia dx"]))
    assert tibia.provenienze == (Provenienza.DICHIARATO,)  # le coordinate reali le ha misurate il coach

    ginocchio = _misura(sessione, "g", Operazione.ANGOLO, ["anca dx", "ginocchio dx", "caviglia dx"])
    a, b, c = (np.array(CORPO[p]) for p in ("anca dx", "ginocchio dx", "caviglia dx"))
    vero = math.degrees(math.acos((a - b) @ (c - b) / (np.linalg.norm(a - b) * np.linalg.norm(c - b))))
    assert ginocchio.valori[0] == pytest.approx(vero, abs=1e-6)
    immagine = _misura(
        sessione, "gi", Operazione.ANGOLO, ["anca dx", "ginocchio dx", "caviglia dx"], piano="immagine"
    )
    assert abs(immagine.valori[0] - vero) > 1  # nel piano dell'immagine la prospettiva lo falsa


def test_inclinazioni_rispetto_alla_verticale_del_piano(sessione):
    tibia = _misura(sessione, "t", Operazione.INCLINAZIONE, ["caviglia dx", "ginocchio dx"], riferimento="su")
    (xa, ya), (xg, yg) = CORPO["caviglia dx"], CORPO["ginocchio dx"]
    assert tibia.valori[0] == pytest.approx(math.degrees(math.atan2(xg - xa, yg - ya)), abs=1e-6)
    altezza = _misura(sessione, "h", Operazione.DISTANZA_IN_ALTO, ["metatarso dx", "anca dx"])
    assert altezza.valori[0] == pytest.approx(CORPO["anca dx"][1] - CORPO["metatarso dx"][1], abs=1e-9)


def test_centro_di_massa_calcolato_in_metri(sessione):
    tracce = {p: p for p in DEMPSTER_WINTER.punti}
    sessione.imposta_punto_calcolato("cm", RicettaCentroDiMassa(DEMPSTER_WINTER.id, VIDEO, tracce))
    davanti = _misura(sessione, "piede", Operazione.DISTANZA_IN_AVANTI, ["cm", "metatarso dx"])
    reali = {
        p: TracciaPunti.vuota(p, VIDEO, "v", p).con_campione(3000, x, y, Provenienza.MISURATO_MANUALE)
        for p, (x, y) in CORPO.items()
    }
    atteso = centro_di_massa("cm", RicettaCentroDiMassa(DEMPSTER_WINTER.id, VIDEO, tracce), reali).xy[0]
    assert davanti.valori[0] == pytest.approx(CORPO["metatarso dx"][0] - atteso[0], abs=1e-9)


def test_terreno_solo_su_richiesta_e_senza_altezze(sessione):
    with pytest.raises(ErroreCalibrazione, match="terreno"):
        _misura(sessione, "passo", Operazione.DISTANZA, ["caviglia dx", "caviglia sx"], piano="terreno")
    sessione.imposta_calibrazione(
        RicettaCalibrazione(VIDEO, Piano.TERRENO, sessione.calibrazioni[(VIDEO, Piano.MOTO)].riferimenti)
    )
    passo = _misura(sessione, "passo", Operazione.DISTANZA, ["caviglia dx", "caviglia sx"], piano="terreno")
    assert passo.piano == "terreno" and passo.unita == "m"
    with pytest.raises(ErroreCalibrazione, match="altezze"):
        _misura(sessione, "alto", Operazione.DISTANZA_IN_ALTO, ["caviglia dx", "anca dx"], piano="terreno")


def test_calibrazione_nel_file(sessione):
    dati = json.loads(json.dumps(sessione_in_dict(sessione)))
    assert dati["versione"] == "{}.{}".format(*VERSIONE)
    sorgente = sorgente_da_dict(dati["sorgenti"][0], lambda *_: (PTS, np.array([True, False])))
    riaperta = sessione_da_dict(dati, {"cam": sorgente})
    assert riaperta.calibrazioni == sessione.calibrazioni
    assert riaperta.calibrazione(VIDEO, Piano.MOTO).omografia == pytest.approx(
        sessione.calibrazione(VIDEO, Piano.MOTO).omografia
    )
