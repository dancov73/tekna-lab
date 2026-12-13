"""Piede a due pezzi, piedi inventati: il tallone si alza ruotando sulla cerniera, le dita stanno giù."""

import math

import numpy as np
import pytest

from tva_core.piede import (
    Esempio,
    angolo_delle_dita,
    dal_piede,
    impara_la_forma,
    nel_piede,
    proponi,
    segno_del_piede,
)

TALLONE, CAVIGLIA, PUNTA = (-18.6, -3.6), (-12.6, -10.5), (7.6, 0.0)
"""Il piede in centimetri, con la cerniera (il metatarso) in 0, 0: x avanti, y in basso."""


def piede(cerniera, gradi: float, scala: float = 3.0, verso: int = 1) -> dict[str, tuple[float, float]]:
    """I quattro punti nell'immagine: tallone alzato di `gradi`; `verso` -1 corre a sinistra."""
    a = math.radians(gradi)

    def ruota(p):
        x, y = p
        return x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)

    def a_px(p):
        return cerniera[0] + verso * scala * p[0], cerniera[1] + scala * p[1]

    return {
        "tallone": a_px(ruota(TALLONE)),
        "caviglia": a_px(ruota(CAVIGLIA)),
        "metatarso": tuple(map(float, cerniera)),
        "punta": a_px(PUNTA),
    }


def appoggio(cerniera, scala=3.0, verso=1, gradi=(0, 6, 12, 18, 24, 30)):
    pose = [piede(cerniera, g, scala, verso) for g in gradi]
    return pose, Esempio(
        pose[0]["metatarso"], pose[0]["punta"], [p["tallone"] for p in pose], [p["caviglia"] for p in pose]
    )


def test_il_riferimento_del_piede_va_e_torna_per_chi_corre_dai_due_lati():
    segni = {}
    for verso in (1, -1):
        p = piede((200.0, 150.0), 12, verso=verso)
        segni[verso] = segno_del_piede(p["tallone"], p["caviglia"], p["metatarso"])
        uv = nel_piede(p["tallone"], p["caviglia"], p["metatarso"], segni[verso])
        assert dal_piede(p["tallone"], p["caviglia"], uv, segni[verso]) == pytest.approx(p["metatarso"])
    assert segni[1] == -segni[-1] != 0  # specchiando il piede il verso si gira
    # Lo stesso piede, a destra o a sinistra: il metatarso sta nello stesso posto del riferimento.
    destra, sinistra = piede((200.0, 150.0), 12, verso=1), piede((200.0, 150.0), 12, verso=-1)
    assert nel_piede(destra["tallone"], destra["caviglia"], destra["metatarso"], segni[1]) == pytest.approx(
        nel_piede(sinistra["tallone"], sinistra["caviglia"], sinistra["metatarso"], segni[-1])
    )
    assert nel_piede((5, 5), (5, 6), (9, 9), 1) is None  # tallone e caviglia quasi coincidono


def test_con_il_tallone_molto_alto_il_riferimento_non_si_gira():
    """Ruotando sulla cerniera il metatarso resta dalla stessa parte della retta tallone-caviglia, anche
    quando la perpendicolare comincia a guardare indietro (oltre i 50° circa per questo piede)."""
    basso = piede((200.0, 150.0), 0)
    segno = segno_del_piede(basso["tallone"], basso["caviglia"], basso["metatarso"])
    for gradi in (20, 35, 50, 55, 60, 70):
        p = piede((200.0, 150.0), gradi)
        assert segno_del_piede(p["tallone"], p["caviglia"], p["metatarso"]) == segno
        assert nel_piede(p["tallone"], p["caviglia"], p["metatarso"], segno) == pytest.approx(
            nel_piede(basso["tallone"], basso["caviglia"], basso["metatarso"], segno)
        )
    _, primo = appoggio((100.0, 150.0), gradi=(20, 35, 50, 55, 60))
    _, secondo = appoggio((300.0, 150.0), gradi=(30, 45, 60))
    forma = impara_la_forma([primo, secondo])
    pose, _ = appoggio((520.0, 150.0), gradi=(40, 50, 60, 65))
    metatarso, _ = proponi(forma, [p["tallone"] for p in pose], [p["caviglia"] for p in pose])
    assert metatarso == pytest.approx(pose[0]["metatarso"], abs=0.6)


def test_dalla_forma_imparata_la_proposta_per_un_appoggio_nuovo():
    _, primo = appoggio((100.0, 150.0))
    _, secondo = appoggio((300.0, 152.0), scala=3.1)
    assert impara_la_forma([primo]) is None  # da un appoggio solo non si propone niente
    forma = impara_la_forma([primo, secondo])
    assert forma is not None and forma.appoggi == 2
    assert forma.a_terra == pytest.approx((1.0, 0.0), abs=0.01)  # le dita stanno lungo il terreno
    # Un terzo appoggio più lontano dalla camera (più piccolo), con il tallone che si alza di più.
    pose, _ = appoggio((520.0, 149.0), scala=2.6, gradi=(4, 14, 24, 34, 44))
    metatarso, punta = proponi(forma, [p["tallone"] for p in pose], [p["caviglia"] for p in pose])
    assert metatarso == pytest.approx(pose[0]["metatarso"], abs=0.6)
    assert punta == pytest.approx(pose[0]["punta"], abs=0.8)


def test_chi_corre_a_sinistra():
    _, primo = appoggio((500.0, 150.0), verso=-1)
    _, secondo = appoggio((300.0, 150.0), verso=-1)
    forma = impara_la_forma([primo, secondo])
    assert forma.a_terra == pytest.approx((-1.0, 0.0), abs=0.01)
    pose, _ = appoggio((120.0, 150.0), verso=-1, gradi=(10, 20, 30))
    metatarso, punta = proponi(forma, [p["tallone"] for p in pose], [p["caviglia"] for p in pose])
    assert metatarso == pytest.approx(pose[0]["metatarso"], abs=0.6)
    assert punta == pytest.approx(pose[0]["punta"], abs=0.8)


def test_la_rete_che_sbaglia_un_tallone_non_sposta_la_proposta():
    _, primo = appoggio((100.0, 150.0))
    _, secondo = appoggio((300.0, 150.0))
    forma = impara_la_forma([primo, secondo])
    pose, _ = appoggio((520.0, 150.0), gradi=(0, 8, 16, 24, 32))
    # Il metatarso dato dal coach: la punta parte da lì, lunga quanto le dita.
    _, punta = proponi(forma, [p["tallone"] for p in pose], [p["caviglia"] for p in pose], (530.0, 150.0))
    assert punta == pytest.approx((530.0 + 7.6 * 3.0, 150.0), abs=0.3)
    talloni = [p["tallone"] for p in pose]
    talloni[2] = (
        talloni[2][0] + 25,
        talloni[2][1] - 18,
    )  # un fotogramma sbagliato: la mediana lo lascia fuori
    metatarso, _ = proponi(forma, talloni, [p["caviglia"] for p in pose])
    assert metatarso == pytest.approx(pose[0]["metatarso"], abs=0.8)
    assert proponi(forma, [], []) is None
    assert np.isfinite(forma.dita) and forma.dita > 0


def test_l_angolo_delle_dita_cresce_alzando_il_tallone_da_tutti_e_due_i_lati():
    for verso in (1, -1):
        piatto = piede((200.0, 150.0), 0, verso=verso)
        alzato = piede((200.0, 150.0), 30, verso=verso)
        prima = angolo_delle_dita(piatto["tallone"], piatto["caviglia"], piatto["metatarso"], piatto["punta"])
        dopo = angolo_delle_dita(alzato["tallone"], alzato["caviglia"], alzato["metatarso"], alzato["punta"])
        # Le dita restano a terra: rispetto al piede si piegano in su di quanto si alza il tallone.
        assert dopo - prima == pytest.approx(30.0, abs=0.01) and prima == pytest.approx(
            math.degrees(math.atan(3.6 / 18.6)), abs=0.01
        )
