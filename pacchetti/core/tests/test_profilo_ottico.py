"""Profilo ottico nella sessione: misure nel piano dell'immagine, calibrazione, salvataggio, libreria."""

import json
import math
from datetime import date
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from tva_core import (
    ImprontaFile,
    Operazione,
    OrigineTimestamp,
    ProfiloDispositivo,
    ProfiloOttico,
    Provenienza,
    Ricetta,
    RiferimentoTraccia,
    Sessione,
    Sorgente,
    TracciaPunti,
    TracciaVideo,
    Valore,
    Vocabolario,
    dispositivo_da_dict,
    dispositivo_in_dict,
    sessione_da_dict,
    sessione_in_dict,
    sorgente_da_dict,
)

VIDEO = RiferimentoTraccia("cam", "video")
PROFILO = ProfiloOttico(
    900.0, 900.0, 640.0, 360.0, (-0.3, 0.1, 0.0, 0.0, 0.0),
    Valore(0.2, Provenienza.MISURATO_AUTOMATICO, "scacchiera"), 1280, 720, "telefono, principale",
)  # fmt: skip


def _sessione():
    pts, chiave = np.array([0, 3000]), np.array([True, False])
    video = TracciaVideo("video", pts, Fraction(1, 90000), chiave, 1280, 720, 0, OrigineTimestamp.DISPOSITIVO)
    s = Sessione("s")
    s.aggiungi_sorgente(Sorgente("cam", Path("/c.mp4"), "video", ImprontaFile("x", 1, 1), "pts", (video,)))
    s.vocabolari["v"] = Vocabolario("v", "", "", ("a", "b", "c"), {})
    return s


def _tocca(s, punti_ideali):
    """I punti come li vede la camera: dove l'obiettivo li sposta."""
    for nome, ideale in punti_ideali.items():
        distorto = PROFILO.distorci(np.array([ideale]))[0]
        s.imposta_derivata(
            TracciaPunti.vuota(nome, VIDEO, "v", nome).con_campione(
                0, *distorto, Provenienza.MISURATO_MANUALE
            )
        )


def test_angolo_nel_piano_dell_immagine_senza_distorsione():
    s = _sessione()
    # Un angolo retto vicino al bordo, dove la distorsione è forte.
    _tocca(s, {"a": (1100.0, 150.0), "b": (1100.0, 400.0), "c": (1250.0, 400.0)})
    s.imposta_misura("angolo", Ricetta(Operazione.ANGOLO, ("a", "b", "c")))
    senza = s.calcola_misura("angolo").valori[0]
    s.imposta_profilo_ottico("cam", PROFILO)
    con = s.calcola_misura("angolo").valori[0]
    assert abs(senza - 90) > 0.4 and con == pytest.approx(90, abs=1e-6)  # mezzo grado dall'obiettivo


def test_risoluzione_diversa_e_salvataggio():
    s = _sessione()
    altra = ProfiloOttico(**{**PROFILO.__dict__, "larghezza": 1920, "altezza": 1080})
    with pytest.raises(ValueError, match="1920×1080"):
        s.imposta_profilo_ottico("cam", altra)
    s.imposta_profilo_ottico("cam", PROFILO)
    dati = json.loads(json.dumps(sessione_in_dict(s)))
    assert dati["profili_ottici"][0]["sorgente"] == "cam"
    sorgenti = {v["id"]: sorgente_da_dict(v, lambda *_: (np.array([0, 3000]), np.array([True, False])))
                for v in dati["sorgenti"]}  # fmt: skip
    riaperta = sessione_da_dict(dati, sorgenti)
    assert riaperta.profili_ottici["cam"] == PROFILO
    riaperta.imposta_profilo_ottico("cam", None)
    assert riaperta.profili_ottici == {}


def test_profilo_del_dispositivo():
    profilo = ProfiloDispositivo(
        "a1b2", "Xiaomi Poco F3", 1280, 720, 480.0, "principale", None, PROFILO, date(2026, 9, 30),
        "scacchiera 10 × 7, quadrati da 25 mm", 24, 0.83,
    )  # fmt: skip
    assert profilo.nome == "Xiaomi Poco F3 — principale, 1280×720, 480 fps"
    dati = json.loads(json.dumps(dispositivo_in_dict(profilo)))
    assert dispositivo_da_dict({**dati, "led": {"fps_misurati": 465.1}}).campi_sconosciuti == {
        "led": {"fps_misurati": 465.1}
    }
    assert dispositivo_da_dict(dati) == profilo
    assert math.isclose(dispositivo_da_dict(dati).profilo_ottico.fx, 900.0)
    with pytest.raises(ValueError, match="non è un profilo"):
        dispositivo_da_dict({**dati, "formato": "altro"})
