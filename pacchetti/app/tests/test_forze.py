"""Forze nell'analisi: atleta dall'anagrafica, centro di massa in metri, eventi, freccia, CSV."""

from datetime import date

import pytest

from tva_app.controllo import Analisi
from tva_core import MisuraAtleta, Piano
from tva_io import salva_atleta


@pytest.fixture
def analisi(corsa):
    return corsa.analisi


def test_forze_dall_analisi(analisi, corsa, tmp_path):
    with pytest.raises(ValueError, match="massa"):
        analisi.forze()
    atleta = corsa.atleta(analisi)
    analisi.scegli_atleta(atleta)
    assert analisi.sessione.atleta == "a1b2c3" and analisi.atleta.nome == "Atleta di prova"
    assert analisi.dato_atleta("massa").valore == corsa.massa  # la più recente: il video non ha data
    analisi.imposta_equipaggiamento(corsa.scarpe)
    corsa.corpo_nei_voli(analisi)

    forze = analisi.forze()
    assert [a.lato for a in forze.appoggi] == ["dx", "sx"]
    for appoggio in forze.appoggi:
        assert appoggio.forza_verticale_n == pytest.approx(corsa.fz, abs=1.5)
        assert appoggio.forza_avanti_n == pytest.approx(corsa.fx, abs=1.5)
        assert appoggio.massa_kg == corsa.massa + corsa.scarpe
    assert forze.g_misurata == pytest.approx(9.81, abs=0.05)
    assert any("aria è trascurata" in a for a in forze.avvisi)  # manca la statura
    assert analisi.forze() is forze  # nessuna modifica: stesso risultato in memoria

    # La freccia parte dal piede dell'appoggio, anche se il piede è toccato in un altro frame.
    assert analisi.forza_nel_frame(30) is None  # nessun punto del piede
    analisi.vai(40)
    analisi.punto_corrente = "metatarso dx"
    analisi.tocca(150.0, 140.0)
    appoggio, piede = analisi.forza_nel_frame(30)
    assert appoggio.contatto == (analisi.id_video, 26) and piede == (150.0, 140.0)
    assert analisi.forza_nel_frame(60) is None  # in volo

    assert analisi.esporta_forze_csv(tmp_path / "forze.csv") == 2
    # Formato italiano, e con il segno iniziale che serve a Excel su Windows per le lettere accentate.
    assert (tmp_path / "forze.csv").read_bytes().startswith(b"\xef\xbb\xbf")
    righe = (tmp_path / "forze.csv").read_text(encoding="utf-8-sig").splitlines()
    assert righe[0].startswith("appoggio;lato;camera") and righe[1].startswith("1;dx;camera 1 · corsa;27;49")
    assert "," in righe[1].split(";")[5] and "." not in "".join(righe[1].split(";")[3:19])  # virgola decimale

    riaperta = Analisi.da_file_sessione(
        analisi.salva(tmp_path / "forze.tva.json"), cartella_cache=tmp_path / "cache"
    )
    riaperta.cartella_atleti = analisi.cartella_atleti
    assert riaperta.dato_atleta("massa") == analisi.dato_atleta("massa")
    assert riaperta.equipaggiamento_kg == corsa.scarpe and riaperta.atleta.nome == "Atleta di prova"


def test_dati_copiati_e_anagrafica_che_cambia(analisi, corsa):
    atleta = corsa.atleta(analisi)
    analisi.scegli_atleta(atleta)
    assert analisi.dati_atleta_superati() == []
    atleta.aggiungi(MisuraAtleta("massa", 61.2, "kg", date(2026, 9, 25)))
    salva_atleta(atleta, analisi.cartella_atleti)
    analisi.atleta_cambiato()
    assert analisi.dati_atleta_superati() == ["massa"]
    assert analisi.dato_atleta("massa").valore == corsa.massa  # la sessione tiene la sua copia
    analisi.copia_dati_atleta()
    assert analisi.dato_atleta("massa").valore == 61.2 and analisi.dati_atleta_superati() == []


def test_requisiti_delle_forze(analisi, corsa):
    analisi.scegli_atleta(corsa.atleta(analisi))
    analisi.rimuovi_calibrazione(Piano.MOTO)
    with pytest.raises(ValueError, match="calibrazione del piano di moto"):
        analisi.forze()
