import math
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from tva_core import (
    CoppiaTempi,
    ErroreTopologia,
    ImprontaFile,
    OrigineTimestamp,
    Provenienza,
    Sessione,
    Sorgente,
    TracciaVideo,
    stima_aggancio,
)


def _sorgente(nome):
    traccia = TracciaVideo(
        "video",
        np.array([0, 3000]),
        Fraction(1, 90000),
        np.array([True, False]),
        64,
        48,
        0,
        OrigineTimestamp.DISPOSITIVO,
    )
    return Sorgente(
        nome, Path(f"/nessuno/{nome}.mp4"), "video", ImprontaFile(nome, 0, 0), "prova", (traccia,)
    )


def _aggancio(riferimento, offset_ns, incertezza_ns):
    coppia = CoppiaTempi(0, offset_ns, incertezza_ns, Provenienza.DICHIARATO, "offset")
    return stima_aggancio([coppia], riferimento)


@pytest.fixture
def sessione():
    s = Sessione("prova")
    for nome in ("fotocellule", "camera", "telefono"):
        s.aggiungi_sorgente(_sorgente(nome))
    s.imposta_riferimento("fotocellule")
    return s


def test_catena_somma_offset_e_varianze(sessione):
    sessione.aggancia("camera", _aggancio("fotocellule", 100_000_000, 3e6))
    sessione.aggancia("telefono", _aggancio("camera", 5_000_000, 4e6))
    t, incertezza = sessione.in_master("telefono", 0)
    assert int(t) == 105_000_000
    assert float(incertezza) == pytest.approx(math.hypot(3e6, 4e6))
    t_rif, incertezza_rif = sessione.in_master("fotocellule", 42)
    assert int(t_rif) == 42 and float(incertezza_rif) == 0


def test_serve_un_riferimento_prima_degli_agganci():
    s = Sessione("vuota")
    s.aggiungi_sorgente(_sorgente("a"))
    s.aggiungi_sorgente(_sorgente("b"))
    with pytest.raises(ErroreTopologia):
        s.aggancia("b", _aggancio("a", 0, 1e6))


def test_si_aggancia_solo_a_sorgenti_gia_agganciate(sessione):
    with pytest.raises(ErroreTopologia):
        sessione.aggancia("telefono", _aggancio("camera", 0, 1e6))


def test_niente_cicli(sessione):
    sessione.aggancia("camera", _aggancio("fotocellule", 0, 1e6))
    sessione.aggancia("telefono", _aggancio("camera", 0, 1e6))
    with pytest.raises(ErroreTopologia):
        sessione.aggancia("camera", _aggancio("telefono", 0, 1e6))


def test_il_riferimento_non_si_aggancia_e_non_cambia_dopo(sessione):
    sessione.aggancia("camera", _aggancio("fotocellule", 0, 1e6))
    with pytest.raises(ErroreTopologia):
        sessione.aggancia("fotocellule", _aggancio("camera", 0, 1e6))
    with pytest.raises(ErroreTopologia):
        sessione.imposta_riferimento("camera")


def test_sorgente_non_agganciata(sessione):
    with pytest.raises(ErroreTopologia):
        sessione.in_master("camera", 0)
    with pytest.raises(KeyError):
        sessione.in_master("sconosciuta", 0)
