"""Importatore generico di segnali su file sintetici di formati diversi.

I file imitano esportazioni tipiche (IMU con intestazioni "ax(g)", CSV italiani con punto e
virgola e virgola decimale), ma non sono file reali di un produttore: i profili dei dispositivi si
costruiscono sui file veri (§9 della sessione 01).
"""

import math

import numpy as np
import pytest

from tva_core import OrigineTimestamp, Sessione
from tva_io import (
    ErroreSorgente,
    FormatoTempo,
    MappaCSV,
    adatta_profilo,
    apri_sessione,
    elenca_profili,
    importa_segnale,
    leggi_anteprima,
    proponi_mappa,
    salva_profilo,
    salva_sessione,
)

G0 = 9.80665


def _imu(percorso, righe=200, codifica="utf-8"):
    """Tabulazioni, tempo del PC e tempo del chip in data e ora, unità tra parentesi."""
    intestazione = "Time\tChipTime\tax(g)\tay(g)\taz(g)\twx(deg/s)\twy(deg/s)\twz(deg/s)\tAngleX(deg)\tT(°C)"
    testo = [intestazione]
    for i in range(righe):
        ms_chip = 5 * i  # 200 Hz sul chip
        ms_pc = 15 * (i // 3) + 12  # il PC riceve a gruppi di tre campioni, in ritardo
        testo.append(
            f"2026-09-30 10:00:{ms_pc // 1000:02d}.{ms_pc % 1000:03d}\t"
            f"2026-09-30 09:59:58.{ms_chip:03d}\t".replace("58.1000", "59.000")
            + f"{0.01 * i:.3f}\t0.000\t1.000\t{i:.1f}\t0\t-90\t{i / 10:.2f}\t31.5"
        )
    percorso.write_text("\n".join(testo) + "\n", encoding=codifica)
    return percorso


def test_imu_proposta_e_conversioni(tmp_path):
    file = _imu(tmp_path / "imu.txt", righe=150)
    anteprima = leggi_anteprima(file)
    assert (anteprima.separatore, anteprima.decimale, anteprima.riga_intestazione) == ("\t", ".", 0)
    mappa = proponi_mappa(anteprima)
    # Tra due tempi si preferisce quello del chip, marcato quando misura.
    assert mappa.colonna_tempo == "ChipTime" and mappa.origine_timestamp is OrigineTimestamp.DISPOSITIVO
    assert mappa.formato_tempo is FormatoTempo.DATA_ORA
    canali = {c.colonna: c for c in mappa.canali}
    assert "Time" not in canali and canali["ax(g)"].nome == "ax" and canali["ax(g)"].asse == "x"
    assert canali["wz(deg/s)"].unita_file == "°/s" and canali["AngleX(deg)"].unita_file == "°"
    assert canali["T(°C)"].unita_file == "°C"

    risultato = importa_segnale(file, mappa, "imu")
    segnale = risultato.sorgente.tracce[0]
    assert len(segnale) == 150 and segnale.frequenza_misurata_hz == pytest.approx(200)
    assert segnale.valori[10, segnale.canale("ax")] == pytest.approx(0.1 * G0)
    assert segnale.valori[0, segnale.canale("wz")] == pytest.approx(-math.pi / 2)
    assert segnale.canali[segnale.canale("ax")].unita == "m/s²"
    assert risultato.sorgente.tipo == "segnale" and risultato.sorgente.importazione["importatore"] == "csv"
    assert not risultato.avvisi


def test_tempo_di_ricezione_a_gruppi(tmp_path):
    file = _imu(tmp_path / "imu.txt", righe=150)
    mappa = proponi_mappa(leggi_anteprima(file))
    col_pc = MappaCSV(
        **{**mappa.__dict__, "colonna_tempo": "Time", "origine_timestamp": OrigineTimestamp.RICEZIONE}
    )
    risultato = importa_segnale(file, col_pc)
    segnale = risultato.sorgente.tracce[0]
    assert segnale.origine_timestamp is OrigineTimestamp.RICEZIONE
    assert any("100 campioni con lo stesso tempo" in a and "arrivano a gruppi" in a for a in risultato.avvisi)
    # A gruppi di tre ogni 15 ms: la frequenza vera è 200 Hz, non quella dei gruppi.
    assert segnale.frequenza_misurata_hz == pytest.approx(200, rel=0.02)


def test_csv_italiano_con_preambolo(tmp_path):
    righe = [
        "Società sportiva: cella di carico blocchi",
        "Data;30/09/2026",
        "",
        "tempo (ms);forza sx (kgf);forza dx (kgf)",
    ]
    for i in range(100):
        forza_sx = "" if i == 55 else f"{10 + i * 0.5:.1f}".replace(".", ",")  # una cella vuota
        righe.append(f"{2 * i};{forza_sx};20,0")
    righe.insert(40, "errore di trasmissione;;")
    file = tmp_path / "blocchi.csv"
    file.write_text("\n".join(righe), encoding="latin-1")
    anteprima = leggi_anteprima(file)
    assert (anteprima.separatore, anteprima.decimale, anteprima.riga_intestazione) == (";", ",", 3)
    assert anteprima.codifica == "latin-1" and anteprima.preambolo[0].startswith("Società")
    mappa = proponi_mappa(anteprima)
    assert mappa.formato_tempo is FormatoTempo.MILLISECONDI and mappa.colonna_tempo == "tempo (ms)"
    assert [c.unita_file for c in mappa.canali] == ["kgf", "kgf"]
    risultato = importa_segnale(file, mappa, "blocchi")
    segnale = risultato.sorgente.tracce[0]
    assert segnale.canali[0].grandezza == "forza" and segnale.canali[0].unita == "N"
    assert segnale.valori[2, 0] == pytest.approx(11 * G0)
    testo = " ".join(risultato.avvisi)
    assert "1 righe non riconosciute" in testo and "forza sx: 1 valori mancanti" in testo
    assert np.isnan(segnale.valori).sum() == 1  # il mancante resta mancante


def test_senza_colonna_del_tempo_e_mezzanotte(tmp_path):
    file = tmp_path / "encoder.csv"
    file.write_text("posizione (mm)\n" + "\n".join(str(i) for i in range(50)), encoding="utf-8")
    mappa = proponi_mappa(leggi_anteprima(file))
    assert mappa.colonna_tempo is None and mappa.origine_timestamp is OrigineTimestamp.RICOSTRUITO
    with pytest.raises(ValueError, match="frequenza nominale"):
        importa_segnale(file, mappa)
    segnale = importa_segnale(file, MappaCSV(**{**mappa.__dict__, "frequenza_hz": 1000.0})).sorgente.tracce[0]
    assert segnale.tempi_ns[1] == 1_000_000 and segnale.valori[10, 0] == pytest.approx(0.010)
    assert segnale.canali[0].grandezza == "posizione"

    notte = tmp_path / "notte.csv"
    notte.write_text("ora,a (g)\n23:59:59.990,0\n23:59:59.995,0\n00:00:00.000,0\n00:00:00.005,0\n")
    segnale = importa_segnale(notte, proponi_mappa(leggi_anteprima(notte))).sorgente.tracce[0]
    assert np.all(np.diff(segnale.tempi_ns) == 5_000_000)


def test_file_da_controllare(tmp_path):
    indietro = tmp_path / "indietro.csv"
    indietro.write_text("t (s),a (g)\n0.00,1\n0.01,1\n0.005,1\n")
    with pytest.raises(ValueError, match="torna indietro"):
        importa_segnale(indietro, proponi_mappa(leggi_anteprima(indietro)))
    buchi = tmp_path / "buchi.csv"
    buchi.write_text("t (s),a (g)\n" + "\n".join(f"{t:.3f},0" for t in [*np.arange(0, 1, 0.01), 1.5, 1.51]))
    avvisi = importa_segnale(buchi, proponi_mappa(leggi_anteprima(buchi))).avvisi
    assert any("buchi" in a and "510 ms" in a for a in avvisi)
    utf16 = _imu(tmp_path / "utf16.txt", righe=20, codifica="utf-16")
    assert len(importa_segnale(utf16, proponi_mappa(leggi_anteprima(utf16))).sorgente.tracce[0]) == 20


def test_profili(tmp_path):
    file = _imu(tmp_path / "imu.txt", righe=30)
    mappa = proponi_mappa(leggi_anteprima(file))
    salva_profilo("WitMotion WT901 (da verificare)", mappa, tmp_path / "profili")
    profili = elenca_profili(tmp_path / "profili")
    assert list(profili) == ["WitMotion WT901 (da verificare)"]
    assert profili["WitMotion WT901 (da verificare)"] == mappa
    altro = _imu(tmp_path / "altro.txt", righe=30)
    assert adatta_profilo(profili["WitMotion WT901 (da verificare)"], leggi_anteprima(altro)) == mappa
    assert MappaCSV.da_dict(mappa.in_dict()) == mappa


def test_sessione_con_segnale_si_riapre(tmp_path):
    from pathlib import Path

    from tva_io import importa_video
    from tva_io.sintetici import genera_video

    video = genera_video(tmp_path / "v.mov", [i * 375 for i in range(20)])
    sessione = Sessione("s")
    sorgente_video = importa_video(video, cartella_cache=tmp_path / "cache").sorgente
    sessione.aggiungi_sorgente(sorgente_video)
    sessione.imposta_riferimento(sorgente_video.id)
    file = _imu(tmp_path / "imu.txt", righe=40)
    sessione.aggiungi_sorgente(importa_segnale(file, proponi_mappa(leggi_anteprima(file)), "imu").sorgente)
    salva_sessione(sessione, tmp_path / "s.tva.json")

    riaperta = apri_sessione(tmp_path / "s.tva.json", cartella_cache=tmp_path / "cache").sessione
    assert np.array_equal(
        riaperta.sorgenti["imu"].tracce[0].valori, sessione.sorgenti["imu"].tracce[0].valori
    )

    spostato = file.rename(tmp_path / "spostato.txt")
    with pytest.raises(ErroreSorgente, match="va ricollegato"):
        apri_sessione(tmp_path / "s.tva.json", cartella_cache=tmp_path / "cache")
    ricollegata = apri_sessione(
        tmp_path / "s.tva.json", ricollega={"imu": spostato}, cartella_cache=tmp_path / "cache"
    )
    assert Path(ricollegata.sessione.sorgenti["imu"].percorso) == spostato.resolve()
