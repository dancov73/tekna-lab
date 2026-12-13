"""Anagrafica degli atleti: misure datate, scelta per data, file su disco."""

import json
from datetime import date

import pytest

from tva_core import Atleta, MisuraAtleta, Provenienza, atleta_da_dict, atleta_in_dict, con_misura
from tva_io import carica_atleta, elenca_atleti, elimina_atleta, nuovo_id, salva_atleta


def _atleta():
    atleta = Atleta(nuovo_id(), "Rossi Anna", date(2009, 3, 14), "F")
    atleta.aggiungi(MisuraAtleta("massa", 58.0, "kg", date(2026, 3, 1), metodo="bilancia"))
    atleta.aggiungi(MisuraAtleta("massa", 59.5, "kg", date(2026, 9, 20), metodo="bilancia"))
    atleta.aggiungi(
        MisuraAtleta("statura", 1.68, "m", date(2026, 3, 1), Provenienza.DICHIARATO, "stadiometro")
    )
    atleta.aggiungi(MisuraAtleta("salto da fermo", 2.31, "m", date(2026, 5, 2), nota="test libero"))
    return atleta


def test_misura_valida_alla_data():
    atleta = _atleta()
    assert atleta.valida("massa").valore == 59.5
    assert atleta.valida("massa", date(2026, 6, 1)).valore == 58.0
    assert atleta.valida("massa", date(2025, 1, 1)) is None
    assert atleta.valida("statura", date(2026, 9, 30)).descrizione() == "1.68 m del 01/03/2026 (stadiometro)"
    assert [m.valore for m in atleta.storico("massa")] == [58.0, 59.5]
    with pytest.raises(ValueError, match="kg"):
        atleta.aggiungi(MisuraAtleta("massa", 59000, "g", date(2026, 9, 21)))
    copia = con_misura(atleta, MisuraAtleta("massa", 60.0, "kg", date(2026, 9, 28)))
    assert copia.valida("massa").valore == 60.0 and atleta.valida("massa").valore == 59.5


def test_file_su_disco(tmp_path):
    atleta = _atleta()
    percorso = salva_atleta(atleta, tmp_path)
    assert (
        percorso.name == f"{atleta.id}.json" and "Rossi" not in percorso.name
    )  # il nome non finisce nel file system
    assert carica_atleta(atleta.id, tmp_path) == atleta
    secondo = Atleta(nuovo_id(), "Bianchi Luca")
    salva_atleta(secondo, tmp_path)
    (tmp_path / "rotto.json").write_text("{", encoding="utf-8")
    assert [a.nome for a in elenca_atleti(tmp_path)] == ["Bianchi Luca", "Rossi Anna"]
    elimina_atleta(secondo.id, tmp_path)
    assert [a.nome for a in elenca_atleti(tmp_path)] == ["Rossi Anna"]
    assert elenca_atleti(tmp_path / "manca") == []
    with pytest.raises(ValueError, match="identificativo"):
        carica_atleta("../fuori", tmp_path)


def test_campi_futuri_conservati():
    dati = json.loads(json.dumps(atleta_in_dict(_atleta())))
    riletto = atleta_da_dict({**dati, "versione": "0.9", "futuro": [1, 2]})
    assert atleta_in_dict(riletto)["futuro"] == [1, 2]
    with pytest.raises(ValueError, match="versione"):
        atleta_da_dict({**dati, "versione": "1.0"})
    with pytest.raises(ValueError, match="non è un file"):
        atleta_da_dict({**dati, "formato": "altro"})
