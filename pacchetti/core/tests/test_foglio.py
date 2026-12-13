"""Il foglio per il campo: le misure dalle righe che in pista ci sono, su piste e camere inventate."""

import math

import pytest

from tva_core.come_farla import CameraDaFare, Ottica
from tva_core.foglio import (
    PalinaDelFoglio,
    ai_lati,
    al_centro,
    controlli_della_camera,
    di_traverso,
    diagonale,
    girata_a_parole,
    lettera,
    lungo_la_corsa,
    nome_della_riga,
    paline_con_le_lettere,
)
from tva_core.pianta import FormaPista, Pista


def test_lungo_la_corsa_dalla_linea_e_dagli_altri_zeri():
    assert lungo_la_corsa(4.0) == "4,00 m dopo la linea"
    assert lungo_la_corsa(-1.2) == "1,20 m prima della linea"
    assert lungo_la_corsa(0.004) == "sulla linea"
    assert lungo_la_corsa(3.0, "zero") == "3,00 m dopo lo zero"
    assert lungo_la_corsa(-3.0, "zero") == "3,00 m prima dello zero"
    assert lungo_la_corsa(0.0, "zero") == "sullo zero"
    assert lungo_la_corsa(0.0, "partenza") == "alla partenza"
    assert lungo_la_corsa(-0.5, "partenza") == "0,50 m prima della partenza"


def test_i_nomi_delle_righe():
    assert nome_della_riga(0, 8) == "riga interna della corsia 1"
    assert nome_della_riga(3, 8) == "riga fra corsia 3 e 4"
    assert nome_della_riga(8, 8) == "riga esterna della corsia 8"
    assert nome_della_riga(1, 1) == "riga esterna della corsia 1"


def test_di_traverso_dal_bordo_della_riga_piu_vicina():
    pista = Pista()  # all'aperto, 8 corsie da 1,22 m, atleta in corsia 4: righe a -4,27 … 5,49 m
    # sull'asse: a metà fra le righe, 1,22 / 2 meno mezza riga da 5 cm
    assert di_traverso(0.0, pista) == "a metà della corsia 4: 0,59 m dalla riga fra corsia 3 e 4"
    assert di_traverso(1.0, pista) == "nella corsia 5, 0,37 m dalla riga fra corsia 4 e 5"
    assert di_traverso(1.6, pista) == "nella corsia 5, 0,21 m dalla riga fra corsia 5 e 6"
    assert di_traverso(0.61, pista) == "sulla riga fra corsia 4 e 5"
    assert di_traverso(0.63, pista) == "sulla riga fra corsia 4 e 5"  # la riga è larga 5 cm
    assert di_traverso(7.0, pista) == "1,49 m fuori dalla riga esterna della corsia 8"
    assert di_traverso(-5.0, pista) == "0,71 m fuori dalla riga interna della corsia 1"


def test_di_traverso_su_altre_piste():
    una = Pista(corsie=1, corsia_atleta=1)
    assert di_traverso(0.0, una) == "a metà della corsia 1: 0,59 m dalla riga interna della corsia 1"
    anello = Pista(forma=FormaPista.INDOOR_ANELLO, corsie=6, larghezza_m=1.0, corsia_atleta=2)
    assert di_traverso(5.0, anello) == "0,48 m fuori dalla riga esterna della corsia 6"
    campo = Pista(senza_corsie=True)
    assert di_traverso(0.5, campo) == "0,50 m a destra dell'asse di corsa"
    assert di_traverso(-0.5, campo) == "0,50 m a sinistra dell'asse di corsa"
    assert di_traverso(0.0, campo) == "sull'asse di corsa"


def test_la_diagonale_e_il_centro_dello_schermo():
    camera = CameraDaFare(3.5, 7.0, 1.15)
    assert round(diagonale(camera, 0.0), 2) == 7.83
    assert round(diagonale(camera, 4.0), 2) == 7.02
    assert al_centro(camera) == 3.5
    girata = CameraDaFare(3.5, -7.0, 1.15, 10.0)  # anche dall'altra parte, in più è in avanti
    assert round(al_centro(girata), 2) == 4.73
    assert al_centro(CameraDaFare(3.5, 0.0, 1.15)) is None


def test_le_lettere_delle_paline_dalla_linea_in_avanti():
    assert [lettera(n) for n in (0, 1, 25, 26)] == ["A", "B", "Z", "P27"]
    paline = [PalinaDelFoglio(4.0, (0.0, 1.0)), PalinaDelFoglio(0.0)]
    assert [(nome, p.x) for nome, p in paline_con_le_lettere(paline)] == [("A", 0.0), ("B", 4.0)]


def test_i_controlli_della_camera():
    camera = CameraDaFare(3.5, 7.0, 1.15)
    paline = [PalinaDelFoglio(4.0), PalinaDelFoglio(0.0)]
    assert controlli_della_camera(camera, paline) == [
        "Con la rotella, da terra sotto l'obiettivo: alla palina A 7,83 m, alla palina B 7,02 m",
        "Al centro dello schermo: l'asse di corsa 3,50 m dopo la linea",
    ]
    senza = controlli_della_camera(camera, [])
    assert senza[0].endswith("alla linea, sull'asse di corsa, 7,83 m")
    assert controlli_della_camera(camera, [], "zero") == [
        "Al centro dello schermo: l'asse di corsa 3,50 m dopo lo zero"
    ]


def test_la_girata_a_parole():
    assert girata_a_parole(0.0).startswith("dritta")
    assert girata_a_parole(12.0) == "girata di 12,0° in avanti, verso dove corre l'atleta"
    assert girata_a_parole(-5.5) == "girata di 5,5° indietro, verso da dove arriva l'atleta"


def test_il_centro_dello_schermo_con_il_centro_dell_ottica_fuori_dal_mezzo():
    # cx 100 pixel a sinistra del mezzo: il centro dello schermo guarda un po' a destra dell'asse ottico
    ottica = Ottica(1920, 1500.0, 860.0, "inventata")
    destra = CameraDaFare(3.5, 7.0, 1.15, 0.0, ottica)  # da destra dell'atleta la destra guarda avanti
    sinistra = CameraDaFare(3.5, -7.0, 1.15, 0.0, ottica)
    spostamento = 7.0 * math.tan(math.atan(100 / 1500))
    assert al_centro(destra) == pytest.approx(3.5 + spostamento)
    assert al_centro(sinistra) == pytest.approx(3.5 - spostamento)
    assert al_centro(CameraDaFare(3.5, 7.0, 1.15, 85.0, ottica)) is None


def test_i_pali_delle_fotocellule_ai_lati_della_corsia():
    assert ai_lati(0.0, Pista()) == "un palo per parte, appena fuori dalle righe della corsia 4"
    assert ai_lati(1.3, Pista()) == "un palo per parte, appena fuori dalle righe della corsia 5"
    assert ai_lati(0.0, Pista(senza_corsie=True)) == "un palo per parte, ai lati dell'asse di corsa"
