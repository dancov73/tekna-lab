import locale
import os
from fractions import Fraction

import numpy as np
import pytest

from tva_core import OrigineTimestamp, Provenienza, TracciaAudio, TracciaVideo
from tva_io import CodiceAvviso, StatoSorgente, importa_video, leggi_tabella_pts, verifica_sorgente
from tva_io import video as modulo_video

A_30_FPS = [i * 3000 for i in range(30)]


def test_video_a_frequenza_fissa(crea_video, cache):
    percorso = crea_video("fisso.mov", A_30_FPS)
    risultato = importa_video(percorso, cartella_cache=cache)
    sorgente = risultato.sorgente
    (traccia,) = sorgente.tracce
    assert isinstance(traccia, TracciaVideo)
    assert traccia.pts.tolist() == A_30_FPS
    assert traccia.time_base == Fraction(1, 90000)
    assert traccia.origine_timestamp is OrigineTimestamp.DISPOSITIVO
    assert (traccia.larghezza, traccia.altezza) == (64, 48)
    assert risultato.controllo.fps_effettivi == pytest.approx(30.0)
    assert not risultato.controllo.frequenza_variabile
    assert sorgente.id == sorgente.impronta.sha256[:16]
    assert {a.codice for a in risultato.avvisi} == {
        CodiceAvviso.DISPOSITIVO_MANCANTE,
        CodiceAvviso.AUDIO_ASSENTE,
    }


def test_frequenza_variabile(crea_video, cache):
    pts = np.cumsum([0] + [3000, 3300] * 15).tolist()
    risultato = importa_video(crea_video("vfr.mov", pts), cartella_cache=cache)
    assert risultato.controllo.frequenza_variabile
    assert risultato.ha(CodiceAvviso.FREQUENZA_VARIABILE)
    assert not risultato.ha(CodiceAvviso.FRAME_PERSI)


def test_frame_persi(crea_video, cache):
    pts = [i * 3000 for i in range(10)] + [i * 3000 for i in range(12, 30)]
    risultato = importa_video(crea_video("buco.mov", pts), cartella_cache=cache)
    assert risultato.controllo.indici_dopo_buco == (10,)
    assert risultato.ha(CodiceAvviso.FRAME_PERSI)
    assert risultato.controllo.fps_effettivi == pytest.approx(30.0)  # il buco non entra nella media


def test_rallentatore_con_tempi_stirati(crea_video, cache):
    metadati = {"com.android.capture.fps": "240.000000"}
    risultato = importa_video(crea_video("slow.mov", A_30_FPS, metadati=metadati), cartella_cache=cache)
    assert risultato.ha(CodiceAvviso.TEMPI_STIRATI_SOSPETTI)
    assert risultato.controllo.fps_cattura.valore == 240.0
    assert risultato.controllo.fps_cattura.provenienza is Provenienza.MISURATO_AUTOMATICO
    reale = risultato.sorgente.tracce[0].riscalata(Fraction(30), Fraction(240))
    assert reale.tempi_ns[-1] == pytest.approx(29 / 240 * 1e9, abs=1)


def test_piccola_discrepanza_come_il_telefono_a_480_fps(crea_video, cache):
    pts = [i * 194 for i in range(100)]  # circa 464 fps, contro 480 dichiarati
    metadati = {"com.android.capture.fps": "480.000000"}
    risultato = importa_video(crea_video("480.mov", pts, metadati=metadati), cartella_cache=cache)
    assert risultato.ha(CodiceAvviso.FREQUENZA_DISCREPANTE)
    assert not risultato.ha(CodiceAvviso.TEMPI_STIRATI_SOSPETTI)


def test_dispositivo_e_niente_gps(crea_video, cache):
    metadati = {
        "com.android.manufacturer": "Marca",
        "com.android.model": "Modello",
        "location": "+45.0000+009.0000/",
    }
    risultato = importa_video(crea_video("meta.mov", A_30_FPS, metadati=metadati), cartella_cache=cache)
    sorgente = risultato.sorgente
    assert sorgente.dispositivo.valore == "Marca Modello"
    assert sorgente.dispositivo.provenienza is Provenienza.MISURATO_AUTOMATICO
    assert not risultato.ha(CodiceAvviso.DISPOSITIVO_MANCANTE)
    assert all("45.0000" not in str(v.valore) for v in sorgente.metadati.values())


def test_dispositivo_dichiarato(crea_video, cache):
    risultato = importa_video(
        crea_video("d.mov", A_30_FPS), cartella_cache=cache, dispositivo_dichiarato="Telefono del coach"
    )
    assert risultato.sorgente.dispositivo.provenienza is Provenienza.DICHIARATO
    assert not risultato.ha(CodiceAvviso.DISPOSITIVO_MANCANTE)


def test_audio_descritto_non_copiato(crea_video, cache):
    risultato = importa_video(crea_video("audio.mov", A_30_FPS, audio=True), cartella_cache=cache)
    _video, audio = risultato.sorgente.tracce
    assert isinstance(audio, TracciaAudio)
    assert (audio.frequenza_hz, audio.canali) == (48000, 1)
    assert not risultato.ha(CodiceAvviso.AUDIO_ASSENTE)


def test_rotazione_solo_dichiarata(crea_video, cache):
    percorso = crea_video("ruotato.mov", A_30_FPS, rotazione=90)
    (traccia,) = importa_video(percorso, cartella_cache=cache).sorgente.tracce
    assert abs(traccia.rotazione_gradi) == 90
    assert (traccia.larghezza, traccia.altezza) == (64, 48)  # coordinate nel frame codificato


def test_tabella_pts_dalla_cache(crea_video, cache, monkeypatch):
    percorso = crea_video("cache.mov", A_30_FPS)
    sha = importa_video(percorso, cartella_cache=cache).sorgente.impronta.sha256
    assert (cache / f"{sha}.npz").is_file()

    def vietato(*_argomenti, **_opzioni):
        raise AssertionError("il file non doveva essere riaperto")

    monkeypatch.setattr(modulo_video.av, "open", vietato)
    tabella = leggi_tabella_pts(percorso, sha, cache)
    assert tabella.pts.tolist() == A_30_FPS


def test_verifica_alla_riapertura(crea_video, cache):
    percorso = crea_video("verifica.mov", A_30_FPS)
    sorgente = importa_video(percorso, cartella_cache=cache).sorgente
    assert verifica_sorgente(sorgente) is StatoSorgente.INTEGRA

    stato = percorso.stat()
    os.utime(percorso, ns=(stato.st_atime_ns, stato.st_mtime_ns + 10**9))
    assert verifica_sorgente(sorgente) is StatoSorgente.MODIFICATA
    assert verifica_sorgente(sorgente, completa=True) is StatoSorgente.INTEGRA

    with percorso.open("r+b") as f:
        f.seek(-1, os.SEEK_END)
        f.write(b"\x00" if f.read(1) != b"\x00" else b"\x01")
    assert verifica_sorgente(sorgente, completa=True) is StatoSorgente.DIVERSA

    percorso.unlink()
    assert verifica_sorgente(sorgente) is StatoSorgente.MANCANTE


def test_campione_reale_a_465_fps(campione_reale, cache):
    """I valori misurati nella sessione 01 (§11) e nello spike."""
    risultato = importa_video(campione_reale, cartella_cache=cache)
    (traccia,) = risultato.sorgente.tracce
    controllo = risultato.controllo
    assert len(traccia) == 1264
    assert controllo.fps_effettivi == pytest.approx(465.1, abs=0.1)
    assert controllo.fps_cattura.valore == 480.0
    assert controllo.indici_dopo_buco == ()
    assert np.flatnonzero(traccia.chiave).tolist() == [0, 480, 960]
    assert {a.codice for a in risultato.avvisi} == {
        CodiceAvviso.FREQUENZA_DISCREPANTE,
        CodiceAvviso.FREQUENZA_VARIABILE,
        CodiceAvviso.DISPOSITIVO_MANCANTE,
        CodiceAvviso.AUDIO_ASSENTE,
    }


def test_localizzazione_italiana_non_perde_i_metadati(crea_video, cache):
    """Qt imposta la localizzazione del sistema: FFmpeg scrive allora "480,000000"."""
    precedente = locale.setlocale(locale.LC_NUMERIC)
    try:
        locale.setlocale(locale.LC_NUMERIC, "it_IT.UTF-8")
    except locale.Error:
        pytest.skip("localizzazione italiana non installata")
    try:
        metadati = {"com.android.capture.fps": "480.000000"}
        percorso = crea_video("it.mov", [i * 194 for i in range(20)], metadati=metadati)
        risultato = importa_video(percorso, cartella_cache=cache)
    finally:
        locale.setlocale(locale.LC_NUMERIC, precedente)
    assert risultato.controllo.fps_cattura.valore == 480.0
