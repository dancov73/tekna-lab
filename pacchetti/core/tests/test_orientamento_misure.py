"""Convenzioni degli angoli concordate nella sessione 02 (§8)."""

import json
import math
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from tva_core import (
    VERSIONE,
    VOCABOLARIO_MANUALE,
    ErroreOrientamento,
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
    calcola,
    sessione_da_dict,
    sessione_in_dict,
    sorgente_da_dict,
    vettore_da_schermo,
)

P = Provenienza
VIDEO = RiferimentoTraccia("cam", "video")
DESTRA = Orientamento.dichiarato(Verso.DESTRA)
SINISTRA = Orientamento.dichiarato(Verso.SINISTRA)


def _polare(gradi_da_su: float, lunghezza: float = 100.0) -> tuple[float, float]:
    """Un punto a schermo: `gradi_da_su` in senso orario dalla verticale in su (y in basso)."""
    r = math.radians(gradi_da_su)
    return lunghezza * math.sin(r), -lunghezza * math.cos(r)


def _misura(operazione, punti_schermo, *, quarti=0, orientamento=DESTRA, riferimento=None, provenienza=None):
    """Punti dati come si vedono a schermo, riportati nel frame codificato di un video ruotato."""
    tracce = []
    for n, (u, v) in enumerate(punti_schermo):
        x, y = vettore_da_schermo(u, v, quarti)
        tracce.append(
            TracciaPunti.vuota(f"p{n}", VIDEO, "voc", "p").con_campione(
                0, x, y, provenienza or P.MISURATO_MANUALE, "tap"
            )
        )
    parametri = {"riferimento": riferimento} if riferimento else {}
    ricetta = Ricetta(operazione, tuple(t.nome for t in tracce), parametri)
    return calcola("m", ricetta, tracce, orientamento, rotazione_gradi=90 * quarti)


def test_assi_nel_frame_codificato():
    avanti, su = DESTRA.assi(0)
    assert avanti.tolist() == pytest.approx([1, 0]) and su.tolist() == pytest.approx([0, -1])
    assert SINISTRA.assi(0)[0].tolist() == pytest.approx([-1, 0])
    avanti, _ = DESTRA.assi(90)  # video ruotato: "destra" a schermo è +y nel frame codificato
    assert avanti.tolist() == pytest.approx([0, 1])


@pytest.mark.parametrize("quarti", [0, 1, 2, 3])
def test_inclinazioni_con_segno_in_ogni_rotazione(quarti):
    anca = (0.0, 0.0)
    busto = _misura(Operazione.INCLINAZIONE, [anca, _polare(10)], quarti=quarti, riferimento="su")
    assert busto.valori[0] == pytest.approx(10)  # busto in avanti: positivo
    coscia = _misura(Operazione.INCLINAZIONE, [anca, _polare(180 - 30)], quarti=quarti, riferimento="giu")
    assert coscia.valori[0] == pytest.approx(30)  # ginocchio davanti all'anca: positivo
    tibia = _misura(Operazione.INCLINAZIONE, [(0, 0), _polare(20)], quarti=quarti, riferimento="su")
    assert tibia.valori[0] == pytest.approx(20)  # ginocchio davanti alla caviglia: positivo


def test_il_verso_di_corsa_inverte_il_segno():
    indietro = _misura(
        Operazione.INCLINAZIONE, [(0, 0), _polare(10)], orientamento=SINISTRA, riferimento="su"
    )
    assert indietro.valori[0] == pytest.approx(-10)


@pytest.mark.parametrize("quarti", [0, 1, 2, 3])
def test_flessione_anca_con_segno(quarti):
    spalla, anca = _polare(0), (0.0, 0.0)
    avanti = _misura(Operazione.ANGOLO_CON_SEGNO, [spalla, anca, anca, _polare(90)], quarti=quarti)
    assert avanti.valori[0] == pytest.approx(90)  # coscia orizzontale in avanti: flessione
    # Coscia 20° dietro la linea del busto: l'angolo interno darebbe 160°, qui -20°.
    dietro = _misura(Operazione.ANGOLO_CON_SEGNO, [spalla, anca, anca, _polare(180 + 20)], quarti=quarti)
    assert dietro.valori[0] == pytest.approx(-20)


def test_separazione_delle_cosce_senza_orientamento():
    anca = (0.0, 0.0)
    separazione = _misura(
        Operazione.ANGOLO_TRA_SEGMENTI, [anca, _polare(180 - 30), anca, _polare(180 + 20)], orientamento=None
    )
    assert separazione.valori[0] == pytest.approx(50)


def test_provenienza_la_verticale_dichiarata_conta_il_verso_no():
    inclinazione = _misura(Operazione.INCLINAZIONE, [(0, 0), _polare(10)], riferimento="su")
    assert inclinazione.provenienze == (P.DICHIARATO,)  # verticale dello schermo, dichiarata
    flessione = _misura(Operazione.ANGOLO_CON_SEGNO, [_polare(0), (0, 0), (0, 0), _polare(90)])
    assert flessione.provenienze == (P.MISURATO_MANUALE,)  # il verso è solo una convenzione di segno


def test_senza_orientamento_niente_segno():
    with pytest.raises(ErroreOrientamento):
        _misura(Operazione.INCLINAZIONE, [(0, 0), _polare(10)], orientamento=None, riferimento="su")
    with pytest.raises(ValueError):
        Ricetta(Operazione.INCLINAZIONE, ("a", "b"))


def test_vocabolario_v1():
    assert "metatarso dx" in VOCABOLARIO_MANUALE.punti and "orecchio sx" in VOCABOLARIO_MANUALE.punti
    assert VOCABOLARIO_MANUALE.guida["punta dx"] == "punta della scarpa"
    assert set(VOCABOLARIO_MANUALE.guida) == set(VOCABOLARIO_MANUALE.punti)


def test_orientamento_nella_sessione_e_nel_file():
    video = TracciaVideo(
        "video", np.array([0, 3000]), Fraction(1, 90000), np.array([True, False]), 64, 48, 90,
        OrigineTimestamp.DISPOSITIVO,
    )  # fmt: skip
    s = Sessione("s")
    s.aggiungi_sorgente(Sorgente("cam", Path("/c.mp4"), "video", ImprontaFile("x", 1, 1), "pts", (video,)))
    s.vocabolari[VOCABOLARIO_MANUALE.id] = VOCABOLARIO_MANUALE
    for nome, (u, v) in {"anca dx": (0.0, 0.0), "spalla dx": _polare(10)}.items():
        x, y = vettore_da_schermo(u, v, 1)
        s.imposta_derivata(
            TracciaPunti.vuota(nome, VIDEO, VOCABOLARIO_MANUALE.id, nome).con_campione(
                0, x, y, P.MISURATO_MANUALE
            )
        )
    s.imposta_misura(
        "busto", Ricetta(Operazione.INCLINAZIONE, ("anca dx", "spalla dx"), {"riferimento": "su"})
    )
    with pytest.raises(ErroreOrientamento):
        s.calcola_misura("busto")
    s.imposta_orientamento(VIDEO, DESTRA)
    assert s.calcola_misura("busto").valori[0] == pytest.approx(10)  # rotazione del video considerata

    dati = json.loads(json.dumps(sessione_in_dict(s)))
    assert dati["versione"] == "{}.{}".format(*VERSIONE)
    sorgente = sorgente_da_dict(
        dati["sorgenti"][0], lambda *_: (np.array([0, 3000]), np.array([True, False]))
    )
    riaperta = sessione_da_dict(dati, {"cam": sorgente})
    assert riaperta.orientamenti[VIDEO] == DESTRA
    assert riaperta.calcola_misura("busto").valori[0] == pytest.approx(10)
    assert riaperta.vocabolari[VOCABOLARIO_MANUALE.id].guida == VOCABOLARIO_MANUALE.guida
