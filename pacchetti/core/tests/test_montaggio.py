"""Montaggio sul tempo della sessione e composizione delle camere nel fotogramma."""

import json

import numpy as np
import pytest

from tva_core import (
    CameraNelTempo,
    Disposizione,
    Montaggio,
    Pezzo,
    Ruolo,
    Sessione,
    Vista,
    inquadratura,
    istanti_in_uscita,
)
from tva_core.composizione import camera_in_fila, riquadri
from tva_core.persistenza import sessione_da_dict, sessione_in_dict


def test_durate_ralenti_e_fermo():
    montaggio = Montaggio((Pezzo(0.0, 0.5), Pezzo(0.5, 0.75, velocita=0.25), Pezzo(0.75, 0.75, fermo_s=2.0)))
    assert montaggio.durate == pytest.approx([0.5, 1.0, 2.0])
    assert montaggio.inizi == pytest.approx([0.0, 0.5, 1.5])
    assert montaggio.tempo_sessione_al(1.0) == (1, pytest.approx(0.625))
    assert montaggio.tempo_sessione_al(3.0) == (2, 0.75)
    assert montaggio.tempo_montaggio(0.6) == pytest.approx(0.5 + 0.1 / 0.25)
    assert montaggio.tempo_montaggio(0.9) is None  # dopo l'ultimo pezzo: tolto


def test_tutto_piu_lento_e_la_stessa_velocita_a_tutti():
    montaggio = Montaggio((Pezzo(0.0, 0.5), Pezzo(0.5, 0.75, velocita=0.25), Pezzo(0.75, 0.75, fermo_s=2.0)))
    meta = montaggio.rallentato(0.5)
    assert [p.velocita for p in meta.pezzi] == [0.5, 0.125, 1.0]
    assert meta.durate == pytest.approx([1.0, 2.0, 2.0])  # il fermo immagine dura quanto prima
    assert montaggio.rallentato(1.0) == montaggio
    stessa = montaggio.tutti_a(0.2)
    assert stessa.durate == pytest.approx([2.5, 1.25, 2.0])


def test_pezzi_non_validi():
    with pytest.raises(ValueError, match="positiva"):
        Pezzo(0, 1, velocita=0)
    with pytest.raises(ValueError, match="un istante"):
        Pezzo(0, 1, fermo_s=2.0)
    with pytest.raises(ValueError, match="non valido"):
        Pezzo(1.0, 1.0)
    with pytest.raises(ValueError, match="senza sovrapporsi"):
        Montaggio((Pezzo(0, 1), Pezzo(0.5, 2)))
    with pytest.raises(ValueError, match="almeno un pezzo"):
        Montaggio(())


def test_taglia_ferma_togli_e_tolti():
    intero = Montaggio.intero(0.0, 4.0)
    tagliato = intero.taglia(0, 1.0).taglia(1, 3.0)
    assert [(p.inizio_s, p.fine_s) for p in tagliato.pezzi] == [(0, 1), (1, 3), (3, 4)]
    assert tagliato.taglia(0, 0.0) == tagliato  # sull'estremo non si taglia
    fermato = tagliato.fermo(1, 2.0, 1.5)
    assert [(p.inizio_s, p.fine_s, p.fermo) for p in fermato.pezzi][1:4] == [
        (1, 2, False),
        (2, 2, True),
        (2, 3, False),
    ]
    senza = fermato.togli(0).togli(3)  # via il primo secondo e l'ultimo
    assert senza.tolti(0.0, 4.0) == [(0.0, 1.0), (3.0, 4.0)]
    assert senza.limiti(0, 0.0, 4.0) == (0.0, 2.0)
    lento = senza.cambia(0, velocita=0.5, vista=Vista(Disposizione.UNA, ("b",)))
    assert lento.pezzi[0].velocita == 0.5 and lento.pezzi[0].vista.camere == ("b",)
    assert lento.con_cambio("b", 1.4).cambi_a_mano == {"b": 1.4}
    assert lento.con_cambio("b", 1.4).con_cambio("b", None).cambi == ()


def test_istanti_in_uscita():
    montaggio = Montaggio((Pezzo(0.0, 0.1, velocita=0.125), Pezzo(0.5, 0.5, fermo_s=0.1), Pezzo(0.5, 0.6)))
    uscita = istanti_in_uscita(montaggio, 30)
    assert len(uscita) == round(montaggio.durata_s * 30) == 24 + 3 + 3
    assert [t for i, t in uscita if i == 1] == [0.5, 0.5, 0.5]
    assert [round(t, 4) for i, t in uscita if i == 0][:3] == [0.0, round(1 / 30 / 8, 4), round(2 / 30 / 8, 4)]


def test_montaggio_nel_file_di_sessione():
    sessione = Sessione("s")
    sessione.montaggio = (
        Montaggio.intero(0, 4).taglia(0, 1).fermo(1, 2).cambia(0, velocita=0.25).con_cambio("cam2", 2.4)
    )
    dati = json.loads(json.dumps(sessione_in_dict(sessione)))
    assert sessione_da_dict(dati, {}).montaggio == sessione.montaggio
    # Un montaggio del formato 0.12, a fotogrammi: si mette da parte per la conversione.
    dati["montaggio"] = {"pezzi": [{"video": "cam1", "inizio": 0, "fine": 29}]}
    riletta = sessione_da_dict(dati, {})
    assert riletta.montaggio is None and riletta.presentazione["montaggio_da_convertire"] == dati["montaggio"]


def _camera(nome, da, a, ruolo=Ruolo.IN_FILA, ordine=0.0, fps=100):
    return CameraNelTempo(nome, np.arange(da, a, 1 / fps), ruolo, ordine)


def test_camere_in_fila_e_cambio():
    prima, seconda = _camera("a", 0.0, 3.0, ordine=5), _camera("b", 2.0, 5.0, ordine=15)
    camere = [seconda, prima]  # l'ordine lungo la pista conta, non quello dell'elenco
    assert camera_in_fila(1.0, camere, {}) == "a"
    assert camera_in_fila(2.5, camere, {}) == "b"  # senza cambio: dal suo primo fotogramma
    assert camera_in_fila(2.5, camere, {"b": 2.8}) == "a"
    assert camera_in_fila(2.9, camere, {"b": 2.8}) == "b"
    assert camera_in_fila(3.5, camere, {"b": 9.0}) == "b"  # «a» non riprende più: la più vicina
    assert inquadratura(1.0, camere, {}).camere == ("a",)
    assert inquadratura(1.0, camere, {}).disposizione is Disposizione.UNA


def test_angoli_insieme_e_viste_scelte():
    camere = [
        _camera("lato", 0.0, 4.0, ordine=0),
        _camera("fronte", 0.0, 4.0, Ruolo.ANGOLO),
        _camera("alto", 1.0, 4.0, Ruolo.ANGOLO),
    ]
    assert inquadratura(0.5, camere, {}) == inquadratura(0.5, camere, {})
    assert inquadratura(0.5, camere, {}).camere == ("lato", "fronte")
    assert inquadratura(0.5, camere, {}).disposizione is Disposizione.AFFIANCATE
    tre = inquadratura(2.0, camere, {})
    assert tre.camere == ("lato", "fronte", "alto") and tre.disposizione is Disposizione.GRIGLIA
    una = inquadratura(2.0, camere, {}, Vista(Disposizione.UNA, ("fronte",)))
    assert una.camere == ("fronte",)
    riquadro = inquadratura(2.0, camere, {}, Vista(Disposizione.RIQUADRO, ("alto",)))
    assert riquadro.camere[0] == "alto" and set(riquadro.camere[1:]) == {"lato", "fronte"}


def test_riquadri_nell_area_del_video():
    assert riquadri(Disposizione.UNA, 1, 1920, 1080) == [(0, 0, 1920, 1080)]
    assert riquadri(Disposizione.AFFIANCATE, 2, 1920, 1080)[1] == (960, 0, 960, 1080)
    griglia = riquadri(Disposizione.GRIGLIA, 3, 1920, 1080)
    assert griglia[2] == (0, 540, 960, 540) and len(griglia) == 3
    grande, piccola = riquadri(Disposizione.RIQUADRO, 2, 1920, 1080)
    assert grande == (0, 0, 1920, 1080) and piccola[2] == 640 and piccola[0] + 640 < 1920


def test_tieni_solo_rimetti_e_l_ultimo_pezzo_di_video():
    montaggio = Montaggio(
        (Pezzo(0.0, 2.0), Pezzo(2.0, 2.0, 1.0, 1.5), Pezzo(2.0, 5.0, 0.25), Pezzo(6.0, 8.0))
    )
    # Tolto il pezzo di mezzo e poi rimesso: torna al suo posto, dopo il fermo, al tempo vero.
    senza = montaggio.togli(2)
    assert senza.tolti(0.0, 8.0) == [(2.0, 6.0)]
    rimesso = senza.rimetti(2.0, 6.0)
    assert [(p.inizio_s, p.fine_s, p.fermo) for p in rimesso.pezzi] == [
        (0.0, 2.0, False), (2.0, 2.0, True), (2.0, 6.0, False), (6.0, 8.0, False),
    ]  # fmt: skip
    assert rimesso.pezzi[2].velocita == 1.0 and not rimesso.tolti(0.0, 8.0)
    assert Montaggio((Pezzo(3.0, 5.0),)).rimetti(0.0, 3.0).pezzi[0] == Pezzo(0.0, 3.0)  # in testa
    assert montaggio.rimetti(5.0, 5.0) == montaggio  # un tratto vuoto non è un pezzo
    # «Tieni solo questo»: resta lui, con la sua velocità; un fermo immagine da solo no.
    assert montaggio.solo(2).pezzi == (Pezzo(2.0, 5.0, 0.25),)
    assert montaggio.solo(1) == montaggio
    # L'ultimo pezzo di video non si toglie, nemmeno se restano dei fermi immagine.
    con_fermo = Montaggio((Pezzo(0.0, 2.0), Pezzo(2.0, 2.0, 1.0, 1.5)))
    assert con_fermo.togli(0) == con_fermo
    assert con_fermo.togli(1).pezzi == (Pezzo(0.0, 2.0),)
