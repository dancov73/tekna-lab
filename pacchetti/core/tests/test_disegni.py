"""Disegni sul video: modello, salvataggio e valori dei disegni di misura."""

import json

import numpy as np
import pytest

from tva_core import Disegno, Sessione, Stile, TipoDisegno, Tratto, valore_del_disegno
from tva_core.disegni import formatta
from tva_core.persistenza import sessione_da_dict, sessione_in_dict


def test_vertici_per_tipo():
    Disegno("d1", TipoDisegno.ANGOLO, "v", ((0, 0), (1, 0), (1, 1)))
    with pytest.raises(ValueError, match="servono 3"):
        Disegno("d1", TipoDisegno.ANGOLO, "v", ((0, 0), (1, 0)))
    with pytest.raises(ValueError, match="almeno 2"):
        Disegno("d1", TipoDisegno.POLILINEA, "v", ((0, 0),))
    with pytest.raises(ValueError, match="un'ancora per vertice"):
        Disegno("d1", TipoDisegno.LINEA, "v", ((0, 0), (1, 1)), ancore=("anca dx",))
    with pytest.raises(ValueError, match="dopo l'ultimo"):
        Disegno("d1", TipoDisegno.LINEA, "v", ((0, 0), (1, 1)), da=10, a=5)


def test_visibile_nell_intervallo():
    sempre = Disegno("d1", TipoDisegno.LINEA, "v", ((0, 0), (1, 1)), frame=7)
    assert sempre.visibile_in(0) and sempre.visibile_in(10**6)
    solo = sempre.con(da=7, a=7)
    assert solo.visibile_in(7) and not solo.visibile_in(6) and not solo.visibile_in(8)
    da_qui = sempre.con(da=7)
    assert not da_qui.visibile_in(6) and da_qui.visibile_in(500)


def test_andata_e_ritorno_nel_file_di_sessione():
    sessione = Sessione("s")
    angolo = Disegno(
        "d1",
        TipoDisegno.ANGOLO,
        "camera-1",
        ((10.0, 20.0), (30.5, 40.0), (50.0, 20.0)),
        ancore=("anca dx", "ginocchio dx", None),
        frame=12,
        da=10,
        a=20,
        stile=Stile("#088ADC", 6.0, Tratto.TRATTEGGIATO, 0),
    )
    etichetta = Disegno("d2", TipoDisegno.ETICHETTA, "camera-1", ((5.0, 5.0),), testo="spinta")
    sessione.disegni = {d.id: d for d in (angolo, etichetta)}
    dati = json.loads(json.dumps(sessione_in_dict(sessione)))
    riletta = sessione_da_dict(dati, {})
    assert riletta.disegni == sessione.disegni
    assert "ancore" not in dati["disegni"][1]  # un disegno libero non scrive ancore vuote


def test_sessione_senza_disegni():
    dati = sessione_in_dict(Sessione("s"))
    del dati["disegni"]  # un file di prima dei disegni
    assert sessione_da_dict(dati, {}).disegni == {}


def test_valori_nel_piano_dell_immagine():
    angolo = valore_del_disegno(TipoDisegno.ANGOLO, [(0, 0), (10, 0), (10, -10)])
    assert angolo.valore == pytest.approx(90.0) and angolo.unita == "gradi" and not angolo.calibrato
    # Nell'immagine y cresce in basso: un segmento che sale a destra di 45° è inclinato di 45°.
    inclinazione = valore_del_disegno(TipoDisegno.INCLINAZIONE, [(0, 0), (10, -10)])
    assert inclinazione.valore == pytest.approx(45.0)
    assert valore_del_disegno(TipoDisegno.INCLINAZIONE, [(0, 10), (0, 0)]).valore == pytest.approx(0.0)
    distanza = valore_del_disegno(TipoDisegno.DISTANZA, [(0, 0), (3, 4)])
    assert distanza.valore == pytest.approx(5.0) and distanza.unita == "px"
    assert valore_del_disegno(TipoDisegno.FRECCIA, [(0, 0), (3, 4)]) is None


def test_valori_nel_piano_calibrato():
    # Piano finto: 100 px per metro, y in alto (come Calibrazione.in_metri).
    def in_metri(xy):
        xy = np.asarray(xy, dtype=float)
        return np.column_stack([xy[:, 0] / 100, -xy[:, 1] / 100])

    distanza = valore_del_disegno(TipoDisegno.DISTANZA, [(0, 0), (150, 0)], in_metri)
    assert distanza.valore == pytest.approx(1.5) and distanza.unita == "m" and distanza.calibrato
    inclinazione = valore_del_disegno(TipoDisegno.INCLINAZIONE, [(0, 0), (10, -10)], in_metri)
    assert inclinazione.valore == pytest.approx(45.0)
    assert formatta(distanza) == "150.0 cm"
    assert formatta(valore_del_disegno(TipoDisegno.ANGOLO, [(0, 0), (10, 0), (10, -10)]), 0) == "90°"
