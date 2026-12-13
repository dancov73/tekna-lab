"""Registrazioni .wplay dell'app WitMotion, su file sintetici con la struttura verificata su un
WT901BLE67 (il file reale resta nei campioni, fuori dal repository)."""

import math

import numpy as np
import pytest

from tva_core import OrigineTimestamp, Sessione
from tva_io import (
    IMPORTATORE_WITMOTION,
    apri_sessione,
    importa_segnale,
    importa_wplay,
    leggi_anteprima,
    proponi_mappa,
    salva_sessione,
)
from tva_io.sintetici import genera_video, genera_wplay
from tva_io.witmotion import leggi_wplay

G0 = 9.80665
INIZIO_MS = 1_785_568_504_711  # 1 agosto 2026, 07:15:04.711 UTC


def _registrazione(percorso, n=400, frequenza=200, **opzioni):
    """Sensore fermo, z in alto, che ruota attorno a z a −90 °/s; ricevuto a gruppi di quattro."""
    periodo = 1000 / frequenza
    tempi = [INIZIO_MS + int(4 * periodo * (i // 4 + 1)) + i % 4 for i in range(n)]
    interi = np.zeros((n, 9), dtype=np.int16)
    interi[:, 2] = 2048  # 1 g
    interi[:, 0] = np.arange(n) % 7 - 3  # un po' di rumore su x
    interi[:, 5] = -1475  # −90,02 °/s
    interi[:, 8] = -16991  # −93,33°
    registri = [
        (tempi[k], 0x3A, (-6420, -210, -6489, 17, 659, -16999, 2955, 0)) for k in range(0, n, 100)
    ] + [(tempi[k], 0x51, (22489, 771, 689, -23808, 0, 0, 0, 0)) for k in range(50, n, 100)]
    return genera_wplay(percorso, tempi, interi, registri=registri, **opzioni), tempi, interi


def test_valori_tempi_e_dispositivo(tmp_path):
    file, tempi, _ = _registrazione(tmp_path / "WT901BLE67(AA_BB_CC_DD_EE_01).wplay")
    risultato = importa_wplay(file, "imu")
    sorgente = risultato.sorgente
    segnale = sorgente.tracce[0]
    assert len(segnale) == 400 and np.array_equal(segnale.tempi_ns, np.array(tempi) * 1_000_000)
    assert segnale.origine_timestamp is OrigineTimestamp.RICEZIONE
    assert segnale.valori[0, segnale.canale("acc z")] == pytest.approx(G0)
    assert segnale.valori[0, segnale.canale("acc x")] == pytest.approx(-3 / 2048 * G0)
    assert segnale.valori[0, segnale.canale("giro z")] == pytest.approx(math.radians(-1475 / 32768 * 2000))
    assert math.degrees(segnale.valori[0, segnale.canale("angolo z")]) == pytest.approx(-93.33, abs=0.01)
    assert segnale.canali[segnale.canale("giro z")].unita == "rad/s"
    assert sorgente.dispositivo.valore == "WitMotion WT901BLE67 (AA:BB:CC:DD:EE:01)"
    assert sorgente.metadati["firmware"].valore == "10080.1.22"
    assert sorgente.metadati["temperatura_c"].valore == pytest.approx(29.55)
    assert sorgente.importazione == {"importatore": IMPORTATORE_WITMOTION}
    testo = " ".join(risultato.avvisi)
    assert "a gruppi" in testo and "magnetometro (4)" in testo and "quaternione (4)" in testo
    assert "non basta" not in testo  # 200 Hz


def test_frequenza_bassa_e_registrazione_interrotta(tmp_path):
    file, _, _ = _registrazione(tmp_path / "sensore.wplay", n=40, frequenza=10, chiusura_finale=False)
    registrazione = leggi_wplay(file)
    assert registrazione.chiusura_mancante and registrazione.byte_scartati == 0
    risultato = importa_wplay(file)
    assert len(risultato.sorgente.tracce[0]) == 40 and risultato.sorgente.dispositivo.valore == "WitMotion"
    testo = " ".join(risultato.avvisi)
    assert "frequenza 10 Hz: non basta per contatti e stacchi" in testo and "non ha la chiusura" in testo

    troncato, _, _ = _registrazione(tmp_path / "troncato.wplay", n=40, coda=b"$\x01\x02")
    risultato = importa_wplay(troncato)
    assert len(risultato.sorgente.tracce[0]) == 40
    assert any("3 byte finali non leggibili" in a for a in risultato.avvisi)


def test_pacchetti_con_un_altra_uscita(tmp_path):
    """Con l'uscita su spostamento e velocità i primi sei campi sono mm e mm/s, non g e °/s."""
    n = 200
    interi = np.zeros((n, 9), dtype=np.int16)
    interi[:, 0] = np.linspace(-16000, 4000, n).astype(np.int16)  # mm
    interi[:, 1] = 11000
    interi[:, 3] = -900  # mm/s
    tempi = [INIZIO_MS + 100 * i for i in range(n)]
    file = genera_wplay(tmp_path / "spostamento.wplay", tempi, interi)
    with pytest.raises(ValueError, match=r"non contengono accelerazioni.*rimettila su accelerazione"):
        importa_wplay(file)


def test_piu_pacchetti_in_un_record(tmp_path):
    """Una risposta di registro e un pacchetto di dati arrivati insieme: si leggono tutti e due."""
    import struct

    file, _, _ = _registrazione(tmp_path / "sensore.wplay", n=40)
    dati = bytearray(file.read_bytes())
    registro = bytes([0x55, 0x71, 0x40, 0x00]) + struct.pack("<8h", 2719, 0, 0, 0, 0, 0, 0, 0)
    dato = b"\x55\x61" + struct.pack("<9h", 0, 0, 2048, 0, 0, 0, 0, 0, 0)
    dati += b"$" + struct.pack("<QBI", INIZIO_MS + 10_000, 1, 40) + registro + dato + b"$\r\n"
    file.write_bytes(bytes(dati))
    sorgente = importa_wplay(file).sorgente
    assert len(sorgente.tracce[0]) == 41 and sorgente.metadati["temperatura_c"].valore == pytest.approx(27.19)


def test_file_che_non_e_una_registrazione(tmp_path):
    finto = tmp_path / "finto.wplay"
    finto.write_bytes(b"time,AccX\n1,2\n")
    with pytest.raises(ValueError, match="non è una registrazione"):
        importa_wplay(finto)


def test_sessione_si_riapre_dal_wplay(tmp_path):
    video = genera_video(tmp_path / "v.mov", [i * 375 for i in range(20)])
    from tva_io import importa_video

    sessione = Sessione("s")
    sorgente_video = importa_video(video, cartella_cache=tmp_path / "cache").sorgente
    sessione.aggiungi_sorgente(sorgente_video)
    sessione.imposta_riferimento(sorgente_video.id)
    file, _, _ = _registrazione(tmp_path / "imu.wplay")
    sessione.aggiungi_sorgente(importa_wplay(file, "imu").sorgente)
    salva_sessione(sessione, tmp_path / "s.tva.json")
    riaperta = apri_sessione(tmp_path / "s.tva.json", cartella_cache=tmp_path / "cache").sessione
    assert np.array_equal(
        riaperta.sorgenti["imu"].tracce[0].valori, sessione.sorgenti["imu"].tracce[0].valori
    )


def test_txt_dell_app_con_avviso(tmp_path):
    """L'intestazione vera del .txt, con i valori inventati: si importa, ma si consiglia il .wplay."""
    intestazione = (
        "time\tDeviceName\tAccX(g)\tAccY(g)\tAccZ(g)\tAsX(°/s)\tAsY(°/s)\tAsZ(°/s)\tAngleX(°)\tAngleY(°)\t"
        "AngleZ(°)\tHX(uT)\tHY(uT)\tHZ(uT)\tTrajectoryX(mm)\tSpeedY(mm/s)\tSpeedY(mm/s)\tQ0()\t"
        "Temperature(°C)\tVersion()\tBattery level(%)"
    )
    righe = [intestazione] + [
        f"2026-08-01T09:15:04.{100 + 10 * i:03d}\tWT901BLE67(00:00)\t0.001\t0.000\t1.000\t0.000\t0.000\t"
        f"-90.000\t0.10\t3.61\t-93.33\t-42.800\t-1.400\t-43.260\tnull\tnull\tnull\t0.68451\t29.5\t10080.1.22\t75"
        for i in range(50)
    ]
    file = tmp_path / "20260801091504.txt"
    file.write_text("\n".join(righe) + "\n", encoding="utf-8")
    mappa = proponi_mappa(leggi_anteprima(file))
    canali = {c.colonna: c for c in mappa.canali}
    assert mappa.colonna_tempo == "time" and mappa.origine_timestamp is OrigineTimestamp.RICEZIONE
    assert canali["AccX(g)"].asse == "x" and canali["HX(uT)"].asse == "x" and canali["AsZ(°/s)"].asse == "z"
    assert canali["Battery level(%)"].asse is None and canali["Battery level(%)"].unita_file == "%"
    assert "DeviceName" not in canali and "Version()" not in canali and "TrajectoryX(mm)" not in canali
    avvisi = importa_segnale(file, mappa).avvisi
    assert any("Importa il .wplay" in a for a in avvisi)
