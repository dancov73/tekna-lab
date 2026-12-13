import numpy as np
import pytest

from tva_app.visibilita import Durata, Visibilita, campione_visibile

CAMPIONI = np.array([5, 10])
# Frequenza variabile: 2 ms per frame fino al 10, poi 4 ms.
TEMPI = [2.0 * i if i <= 10 else 20.0 + 4.0 * (i - 10) for i in range(40)]


def _vedi(regola, indice, eventi=()):
    return campione_visibile(regola, CAMPIONI, indice, TEMPI.__getitem__, eventi)


def test_solo_nel_suo_frame_e_predefinita():
    assert _vedi(Visibilita(), 5) == (5, False)
    assert _vedi(Visibilita(), 6) is None
    assert _vedi(Visibilita(), 4) is None


def test_sempre_mostra_l_ultimo_campione():
    regola = Visibilita(Durata.SEMPRE)
    assert _vedi(regola, 7) == (5, True)
    assert _vedi(regola, 10) == (10, False)
    assert _vedi(regola, 39) == (10, True)
    assert _vedi(regola, 3) is None  # prima del primo campione non c'è nulla da tenere


def test_per_n_frame():
    regola = Visibilita(Durata.FRAME, 2)
    assert [_vedi(regola, i) for i in (6, 7, 8)] == [(5, True), (5, True), None]


def test_per_secondi_dai_pts():
    regola = Visibilita(Durata.SECONDI, 0.009)  # 9 ms
    assert _vedi(regola, 9) == (5, True)  # 8 ms dopo
    assert _vedi(regola, 12) == (10, True)  # 8 ms dopo, con frame da 4 ms
    assert _vedi(regola, 13) is None  # 12 ms


def test_fino_all_evento():
    regola = Visibilita(Durata.FINO_A_EVENTO, evento="contatto dx")
    eventi = [(3, "contatto dx"), (8, "stacco sx"), (13, "contatto dx")]
    assert _vedi(regola, 8, eventi) == (5, True)  # un altro evento non conta
    assert _vedi(regola, 12, eventi) == (10, True)
    assert _vedi(regola, 13, eventi) is None  # sparisce nel frame dell'evento
    assert _vedi(regola, 20, eventi) is None


def test_mai():
    assert _vedi(Visibilita(Durata.MAI), 5) is None


@pytest.mark.parametrize(
    "regola",
    [Visibilita(), Visibilita(Durata.FRAME, 3), Visibilita(Durata.FINO_A_EVENTO, evento="stacco dx")],
)
def test_andata_e_ritorno_in_dict(regola):
    assert Visibilita.da_dict(regola.in_dict()) == regola
