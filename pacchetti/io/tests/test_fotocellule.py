"""Esportazione delle fotocellule: una riga per prova, i tratti come terne T, L, V."""

from datetime import datetime

import numpy as np
import pytest

from tva_io import IMPORTATORE_FOTOCELLULE, importa_fotocellule, leggi_fotocellule, prova_piu_vicina
from tva_io.fotocellule import rileggi_fotocellule
from tva_io.sintetici import genera_fotocellule

TRATTI = [(1.369, 3), (0.366, 2), (0.736, 5), (1.336, 10)]


def _file(tmp_path):
    return genera_fotocellule(
        tmp_path / "prove.xlsx",
        [
            ("2026-10-09 18:20", "Atleta Uno", [(1.431, 3), (0.324, 2), (0.788, 5), (1.351, 10)]),
            ("2026-10-09 18:21", "Atleta Uno", TRATTI),
            ("2026-10-09 18:26", "Atleta Due", [(1.44, 3), (0.414, 2), (0.78, 5), (1.427, 10)]),
        ],
    )


def test_prove_e_porte(tmp_path):
    prove = leggi_fotocellule(_file(tmp_path))
    assert [p.riga for p in prove] == [2, 3, 4]
    seconda = prove[1]
    assert seconda.quando == datetime(2026, 10, 9, 18, 21) and seconda.nome == "Atleta Uno"
    assert seconda.tempo_totale_s == pytest.approx(3.807) and seconda.distanza_m == 20
    porte = seconda.porte()
    assert [d for d, *_ in porte] == [3, 5, 10, 20]
    assert [t for _, t, _, _ in porte] == pytest.approx([1.369, 1.735, 2.471, 3.807])
    assert porte[1][3] == pytest.approx(5.46) and not seconda.avvisi()
    # La ripresa è finita alle 18:22:02: la prova più vicina è quella delle 18:21.
    assert prova_piu_vicina(prove, datetime(2026, 10, 9, 18, 22, 2)) is seconda
    assert prova_piu_vicina(prove, None) is None


def test_importa_e_rileggi(tmp_path):
    file = _file(tmp_path)
    risultato = importa_fotocellule(file, 3)
    sorgente = risultato.sorgente
    assert sorgente.tipo == "segnale" and sorgente.importazione == {
        "importatore": IMPORTATORE_FOTOCELLULE,
        "riga": 3,
    }
    traccia = sorgente.tracce[0]
    assert traccia.tempi_ns.tolist() == [0, 1_369_000_000, 1_735_000_000, 2_471_000_000, 3_807_000_000]
    assert traccia.valori[:, 0].tolist() == [0, 3, 5, 10, 20] and np.isnan(traccia.valori[0, 1])
    assert "Atleta" not in repr(sorgente.metadati)  # il nome non entra nella sessione
    tempi, valori = rileggi_fotocellule(sorgente)
    assert np.array_equal(tempi, traccia.tempi_ns) and np.allclose(valori, traccia.valori, equal_nan=True)
    with pytest.raises(ValueError, match="nessuna prova alla riga 9"):
        importa_fotocellule(file, 9)


def test_file_non_riconosciuti(tmp_path):
    finto = tmp_path / "finto.xlsx"
    finto.write_text("non è un archivio")
    with pytest.raises(ValueError, match="non è un'esportazione Excel"):
        leggi_fotocellule(finto)
    altro = genera_fotocellule(tmp_path / "vuoto.xlsx", [])
    with pytest.raises(ValueError, match="nessuna prova"):
        leggi_fotocellule(altro)
