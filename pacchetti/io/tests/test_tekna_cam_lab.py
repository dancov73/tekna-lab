"""Registrazioni di Tekna-Cam Lab: video e IMU sullo stesso orologio, su prove sintetiche con la
struttura verificata sui file veri (che restano fuori dal repository)."""

import re

import numpy as np
import pytest

from tva_core import OrigineTimestamp, Sessione
from tva_io import (
    apri_sessione,
    e_registrazione_lab,
    importa_flusso_lab,
    importa_video,
    leggi_registrazione_lab,
    registrazione_accanto,
    salva_sessione,
)
from tva_io.sintetici import genera_registrazione_lab
from tva_io.tekna_cam_lab import tempi_dei_campioni

G0 = 9.80665
T0 = 5_000_000_000_000


def test_lettura_e_zero_del_video(tmp_path):
    js = genera_registrazione_lab(tmp_path, prefisso_nel_json="AltroNome")
    assert e_registrazione_lab(js) and registrazione_accanto(js.with_suffix(".mp4")) == js
    assert not e_registrazione_lab(tmp_path / "x.tva.json")
    registrazione = leggi_registrazione_lab(js)
    assert registrazione.t0_video_ns == T0  # la prima richiesta, non il "primo frame" del .json
    assert registrazione.sigma_video_ns == pytest.approx(0.1e6)
    assert any("prima richiesta della camera" in a for a in registrazione.avvisi)
    # I file rinominati si trovano lo stesso, dalla prova e dalla posizione.
    assert [f.posizione for f in registrazione.flussi] == ["piedeSX", "sacro", "dorso"]
    assert all(f.file.is_file() and f.file.parent == tmp_path for f in registrazione.flussi)


def test_flussi_tempi_e_valori(tmp_path):
    registrazione = leggi_registrazione_lab(genera_registrazione_lab(tmp_path, impatto_s=0.8))
    piede, sacro, dorso = registrazione.flussi
    risultato = importa_flusso_lab(registrazione, piede, "piede")
    segnale = risultato.sorgente.tracce[0]
    assert segnale.origine_timestamp is OrigineTimestamp.RICEZIONE
    assert np.all(np.diff(segnale.tempi_ns) > 0)  # dentro i gruppi i campioni si distribuiscono
    assert segnale.frequenza_misurata_hz == pytest.approx(200, rel=0.01)
    assert segnale.valori[0, segnale.canale("acc z")] == pytest.approx(G0)
    # L'impatto compare con il ritardo di ricezione del suo gruppo (12-35 ms), non di più.
    impatto = segnale.tempi_ns[np.argmax(segnale.valori[:, segnale.canale("acc z")])]
    assert 0 <= (impatto - (T0 + 0.8e9)) / 1e6 <= 40
    assert risultato.sorgente.importazione["importatore"] == "tekna-cam-lab"
    assert "Piede SX" in risultato.sorgente.dispositivo.valore

    # Un gruppo su cinque perso: circa il 20% (i ritardi variabili spostano di poco gli estremi).
    (perdita,) = [a for a in importa_flusso_lab(registrazione, sacro, "sacro").avvisi if "perso" in a]
    assert 17 <= int(re.search(r"circa il (\d+)%", perdita)[1]) <= 23
    with pytest.raises(ValueError, match="non trasmetteva durante la prova"):
        importa_flusso_lab(registrazione, dorso, "dorso")


def test_gruppi_arrivati_insieme():
    """Due gruppi nello stesso evento di connessione: il primo è più vecchio, non si sovrappone."""
    arrivi = np.array([100] * 4 + [101] * 4 + [200] * 4, dtype=np.int64) * 1_000_000
    tempi = tempi_dei_campioni(arrivi, 5_000_000) / 1e6
    assert tempi.tolist() == [66, 71, 76, 81, 86, 91, 96, 101, 185, 190, 195, 200]


def test_sessione_si_riapre(tmp_path):
    js = genera_registrazione_lab(tmp_path)
    registrazione = leggi_registrazione_lab(js)
    sessione = Sessione("s")
    video = importa_video(registrazione.video, cartella_cache=tmp_path / "cache").sorgente
    sessione.aggiungi_sorgente(video)
    sessione.imposta_riferimento(video.id)
    sessione.aggiungi_sorgente(importa_flusso_lab(registrazione, registrazione.flussi[0], "piede").sorgente)
    salva_sessione(sessione, tmp_path / "s.tva.json")
    riaperta = apri_sessione(tmp_path / "s.tva.json", cartella_cache=tmp_path / "cache").sessione
    assert np.array_equal(
        riaperta.sorgenti["piede"].tracce[0].tempi_ns, sessione.sorgenti["piede"].tracce[0].tempi_ns
    )


def test_versione_del_13_ottobre(tmp_path):
    """Il via dall'app, il layout delle fotocellule, la calibrazione del ritardo; sacro a 50 Hz."""
    from tva_io.tekna_cam_lab import fattore_orologio_della_registrazione, periodo_di_riserva

    js = genera_registrazione_lab(
        tmp_path,
        hz={"sacro": 50},
        coda_ms={"piedeSX": 150},
        calibrazione=True,
        via_s=0.5,
        porte_m=[3, 5, 10, 20],
    )
    registrazione = leggi_registrazione_lab(js)
    piede, sacro, dorso = registrazione.flussi
    assert (piede.nominale_hz, sacro.nominale_hz) == (200, 50)
    assert piede.ritardo_calibrato.mediana_ms > 150 and piede.ritardo_calibrato.colpi == 5
    assert piede.ritardo_calibrato.ricostruito_ms is None  # calibrazione del 13 ottobre: solo sugli arrivi
    assert dorso.ritardo_calibrato is None
    assert registrazione.via.t0_ns == T0 + 500_000_000 and registrazione.configurazione == "D"
    assert [f for f, _ in registrazione.via.fasi] == ["posti", "pronti", "via"]
    assert registrazione.porte.distanze_m == (3, 5, 10, 20) and not registrazione.porte.collegate

    # Il periodo di riserva in proporzione al nominale: con l'orologio dei sensori più lento dell'1%,
    # 5,05 ms ai piedi e 20,2 al sacro (non la mediana dei due). Qui i tratti sono troppo corti per
    # misurarlo: niente fattore.
    assert fattore_orologio_della_registrazione(registrazione) is None
    assert periodo_di_riserva(piede, 1.01) == pytest.approx(5.05e6)
    assert periodo_di_riserva(sacro, 1.01) == pytest.approx(20.2e6)
    assert periodo_di_riserva(sacro, None) is None
    risultato = importa_flusso_lab(registrazione, sacro, "imu-sacro")
    assert np.median(np.diff(risultato.sorgente.tracce[0].tempi_ns)) == pytest.approx(20e6, rel=0.001)
    arrivo = risultato.sorgente.metadati["arrivo_meno_ricostruito_ms"].valore
    # In un gruppo di 8 a 20 ms il primo campione arriva 140 ms dopo il suo tempo: a metà gruppo, 60-80 ms.
    assert 50 < arrivo < 90


def test_tratti_corretti_e_riletti(tmp_path):
    """Le correzioni dei tratti (dall'allineamento sul bacino) spostano i tempi e restano nell'importazione:
    si riapplicano rileggendo il file; i tempi restano crescenti."""
    from tva_io.tekna_cam_lab import correggi_tratti, rileggi_flusso_lab, tratti_del_flusso

    registrazione = leggi_registrazione_lab(genera_registrazione_lab(tmp_path))
    sorgente = importa_flusso_lab(registrazione, registrazione.flussi[0], "imu-piedesx").sorgente
    inizi = tratti_del_flusso(sorgente)
    assert len(inizi) > 3
    corretta = correggi_tratti(sorgente, [(int(i), -30_000_000) for i in inizi])
    prima, dopo = sorgente.tracce[0].tempi_ns, corretta.tracce[0].tempi_ns
    assert np.array_equal(dopo, prima - 30_000_000) and np.all(np.diff(dopo) >= 0)
    assert len(corretta.importazione["correzioni_tratti"]) == len(inizi)
    tempi, _ = rileggi_flusso_lab(corretta)
    assert np.array_equal(tempi, dopo)


def test_prova_di_tekna_dok(tmp_path):
    """Il fork Tekna Dok scrive lo stesso file della prova: si riconosce e si legge come quello del Lab;
    una prova senza video lo dice chiaramente."""
    import json

    from tva_io.sintetici import genera_registrazione_lab
    from tva_io.tekna_cam_lab import e_registrazione_lab

    js = genera_registrazione_lab(tmp_path, app="Tekna Dok", calibrazione=True)
    assert e_registrazione_lab(js)
    registrazione = leggi_registrazione_lab(js)
    assert registrazione.app == "Tekna Dok" and len(registrazione.flussi) == 3

    dati = json.loads(js.read_text(encoding="utf-8"))
    dati.update(app="Tekna Dok", format="k3iron.tekna.prova", video_file=None)
    senza_video = tmp_path / "Prova_Velocita30m_20261015_100000.json"
    senza_video.write_text(json.dumps(dati), encoding="utf-8")
    assert e_registrazione_lab(senza_video)
    with pytest.raises(ValueError, match="senza video"):
        leggi_registrazione_lab(senza_video)
