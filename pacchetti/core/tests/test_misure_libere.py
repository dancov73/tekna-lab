"""Misure libere: nuovi tipi e punti fissi della scena (sessione 02, §11)."""

import json
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from tva_core import (
    ImprontaFile,
    Operazione,
    Orientamento,
    OrigineTimestamp,
    Provenienza,
    Ricetta,
    RiferimentoTraccia,
    Sessione,
    Sorgente,
    TracciaPunti,
    TracciaVideo,
    Verso,
    Vocabolario,
    calcola,
    sessione_da_dict,
    sessione_in_dict,
    sorgente_da_dict,
)

P = Provenienza
VIDEO = RiferimentoTraccia("cam", "video")
DESTRA = Orientamento.dichiarato(Verso.DESTRA)
PTS = np.array([0, 194, 388, 582])


def _punto(nome, campioni, fisso=False):
    traccia = TracciaPunti.vuota(nome, VIDEO, "voc", nome, fisso=fisso)
    for pts, x, y in campioni:
        traccia = traccia.con_campione(pts, x, y, P.MISURATO_MANUALE, "tap")
    return traccia


def _misura(operazione, tracce, parametri=None, orientamento=None):
    ricetta = Ricetta(operazione, tuple(t.nome for t in tracce), parametri or {})
    return calcola("m", ricetta, tracce, orientamento, frame_madre=PTS)


def test_distanza_punto_retta():
    p = _punto("p", [(0, 3.0, 4.0)])
    a, b = _punto("a", [(0, 0.0, 0.0)]), _punto("b", [(0, 10.0, 0.0)])
    assert _misura(Operazione.DISTANZA_PUNTO_RETTA, [p, a, b]).valori[0] == pytest.approx(4.0)
    coincidenti = _punto("b", [(0, 0.0, 0.0)])
    assert len(_misura(Operazione.DISTANZA_PUNTO_RETTA, [p, a, coincidenti]).pts) == 0  # nessuna retta


def test_distanze_orizzontale_e_verticale():
    piede, anca = _punto("piede", [(0, 110.0, 200.0)]), _punto("anca", [(0, 100.0, 120.0)])
    avanti = _misura(Operazione.DISTANZA_IN_AVANTI, [anca, piede], orientamento=DESTRA)
    alto = _misura(Operazione.DISTANZA_IN_ALTO, [piede, anca], orientamento=DESTRA)
    assert avanti.valori[0] == pytest.approx(10.0)
    assert alto.valori[0] == pytest.approx(80.0)  # l'anca è 80 px sopra il piede (y in basso)


def test_angolo_con_l_orizzontale():
    a, b = _punto("a", [(0, 0.0, 0.0)]), _punto("b", [(0, 10.0, -10.0)])
    sopra = _misura(Operazione.INCLINAZIONE, [a, b], {"riferimento": "avanti"}, DESTRA)
    assert sopra.valori[0] == pytest.approx(45.0)  # sale in avanti di 45°


def test_punto_fisso_vale_in_tutti_i_frame():
    linea = _punto("linea", [(194, 50.0, 300.0)], fisso=True)
    caviglia = _punto("caviglia", [(0, 60.0, 280.0), (388, 90.0, 280.0), (582, 130.0, 280.0)])
    misura = _misura(Operazione.DISTANZA_IN_AVANTI, [linea, caviglia], orientamento=DESTRA)
    assert misura.pts.tolist() == [0, 388, 582]  # dove c'è la caviglia
    assert misura.valori.tolist() == pytest.approx([10.0, 40.0, 80.0])
    # Fuori dal frame del tap, la posizione del punto fisso dipende dalla camera ferma: dichiarata.
    assert set(misura.provenienze) == {P.DICHIARATO}

    due_fissi = _misura(Operazione.DISTANZA, [linea, _punto("blocco", [(0, 50.0, 330.0)], fisso=True)])
    assert due_fissi.pts.tolist() == PTS.tolist() and set(due_fissi.valori) == {30.0}


def test_un_punto_fisso_si_sposta_non_si_moltiplica():
    linea = _punto("linea", [(0, 1.0, 1.0)], fisso=True).con_campione(388, 5.0, 5.0, P.MISURATO_MANUALE)
    assert linea.pts.tolist() == [388] and linea.xy.tolist() == [[5.0, 5.0]]
    with pytest.raises(ValueError):
        TracciaPunti(
            "x", VIDEO, "voc", "x", np.array([0, 1]), np.zeros((2, 2)), (P.DEDOTTO,) * 2, (None,) * 2, True
        )


def test_punti_liberi_nella_sessione_e_nel_file():
    video = TracciaVideo("video", PTS, Fraction(1, 90000), np.array([True, False, False, False]),
                         640, 360, 0, OrigineTimestamp.DISPOSITIVO)  # fmt: skip
    s = Sessione("s")
    s.aggiungi_sorgente(Sorgente("cam", Path("/c.mp4"), "video", ImprontaFile("x", 1, 1), "pts", (video,)))
    liberi = Vocabolario("punti-liberi", "punti del coach", "definiti nella sessione", ("linea", "piede"),
                         {"linea": "linea di partenza"}, ("linea",))  # fmt: skip
    s.vocabolari[liberi.id] = liberi
    with pytest.raises(ValueError, match="fisso o mobile"):
        s.imposta_derivata(TracciaPunti.vuota("linea", VIDEO, liberi.id, "linea"))  # dovrebbe essere fisso
    s.imposta_derivata(
        TracciaPunti.vuota("linea", VIDEO, liberi.id, "linea", fisso=True).con_campione(
            0, 50, 300, P.MISURATO_MANUALE
        )
    )
    s.imposta_derivata(
        TracciaPunti.vuota("piede", VIDEO, liberi.id, "piede").con_campione(388, 90, 280, P.MISURATO_MANUALE)
    )
    s.imposta_orientamento(VIDEO, DESTRA)
    s.imposta_misura("dalla linea", Ricetta(Operazione.DISTANZA_IN_AVANTI, ("linea", "piede")))
    assert s.calcola_misura("dalla linea").valori.tolist() == [40.0]

    dati = json.loads(json.dumps(sessione_in_dict(s)))
    sorgente = sorgente_da_dict(dati["sorgenti"][0], lambda *_: (PTS, video.chiave))
    riaperta = sessione_da_dict(dati, {"cam": sorgente})
    assert riaperta.derivate["linea"].fisso and riaperta.vocabolari[liberi.id].fissi == ("linea",)
    assert riaperta.calcola_misura("dalla linea").valori.tolist() == [40.0]
