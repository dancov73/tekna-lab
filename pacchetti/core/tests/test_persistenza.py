import json
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from tva_core import (
    ANALISI_LIBERA,
    CoppiaTempi,
    ErroreFormato,
    ImprontaFile,
    OrigineTimestamp,
    Provenienza,
    Sessione,
    Sorgente,
    TracciaAudio,
    TracciaVideo,
    Valore,
    piu_debole,
    sessione_da_dict,
    sessione_in_dict,
    sorgente_da_dict,
    stima_aggancio,
)

TB = Fraction(1, 90000)
P = Provenienza


def test_ordine_delle_provenienze():
    assert piu_debole([P.MISURATO_AUTOMATICO, P.MISURATO_MANUALE]) is P.MISURATO_MANUALE
    assert piu_debole([P.DICHIARATO, P.MISURATO_MANUALE]) is P.DICHIARATO
    assert piu_debole([P.DEDOTTO, P.DICHIARATO, P.MISURATO_AUTOMATICO]) is P.DEDOTTO
    with pytest.raises(ValueError):
        piu_debole([])


def _sorgente(nome, pts, *, audio=False, **opzioni):
    video = TracciaVideo(
        "video", np.asarray(pts, dtype=np.int64), TB, np.arange(len(pts)) % 10 == 0,
        1280, 720, 90, OrigineTimestamp.DISPOSITIVO,
    )  # fmt: skip
    tracce = (video,)
    if audio:
        tracce += (TracciaAudio("audio", 1, 48000, 2, -21_333, OrigineTimestamp.DISPOSITIVO),)
    return Sorgente(nome, Path(f"/campioni/{nome}.mp4"), "video", ImprontaFile(nome * 4, 123, 456),
                    "PTS del contenitore, time base 1/90000 s", tracce, **opzioni)  # fmt: skip


@pytest.fixture
def sessione():
    pts = {"a": [i * 3000 for i in range(20)], "b": [i * 194 for i in range(50)], "c": [0, 3000]}
    s = Sessione("s1", atleta="atleta-7", prova="100 m", campi_sconosciuti={"futuro": {"x": 1}})
    s.aggiungi_sorgente(_sorgente("a", pts["a"], audio=True))
    s.aggiungi_sorgente(
        _sorgente("b", pts["b"], dispositivo=Valore("Telefono", P.DICHIARATO),
                  metadati={"fps_cattura": Valore(480.0, P.MISURATO_AUTOMATICO, "com.android.capture.fps")},
                  campi_sconosciuti={"nota_futura": "conservami"})
    )  # fmt: skip
    c = _sorgente("c", pts["c"])  # rallentatore con tempi stirati, riscalato dal coach
    s.aggiungi_sorgente(replace(c, tracce=(c.tracce[0].riscalata(Fraction(30), Fraction(240)),)))
    s.imposta_riferimento("a")
    lontane = [CoppiaTempi(t, t + 5_000_000 + t // 20_000, 1.2e6, P.MISURATO_MANUALE, "tap")
               for t in (0, 600 * 10**9)]  # fmt: skip
    s.aggancia("b", stima_aggancio(lontane, "a"))
    s.aggancia("c", stima_aggancio([CoppiaTempi(0, 7, 1e6, P.DICHIARATO, "offset")], "b", 25.0))
    s.t0_ns = Valore(1_000_000, P.MISURATO_AUTOMATICO, "lampo LED")
    s.impostazioni["marker"] = [{"nome": "rossi", "tipo": "adesivo colorato", "tinta": [170, 10]}]
    return s, pts


def _riapri(dati, pts):
    def carica(sorgente, traccia):
        arr = np.asarray(pts[sorgente.id], dtype=np.int64)
        return arr, np.arange(len(arr)) % 10 == 0

    sorgenti = {v["id"]: sorgente_da_dict(v, carica) for v in dati["sorgenti"]}
    return sessione_da_dict(dati, sorgenti)


def test_andata_e_ritorno_in_json(sessione):
    originale, pts = sessione
    dati = json.loads(json.dumps(sessione_in_dict(originale)))
    riaperta = _riapri(dati, pts)

    assert (riaperta.atleta, riaperta.prova, riaperta.riferimento) == ("atleta-7", "100 m", "a")
    assert riaperta.t0_ns == originale.t0_ns
    for id_ in "abc":
        t = np.array([0, 10**9, 900 * 10**9])
        assert np.array_equal(riaperta.in_master(id_, t)[0], originale.in_master(id_, t)[0])
        assert np.allclose(riaperta.in_master(id_, t)[1], originale.in_master(id_, t)[1])
    assert riaperta.agganci["b"].deriva_stimata
    assert riaperta.agganci["c"].deriva_attesa_ppm == 25.0

    b = riaperta.sorgenti["b"]
    assert b.dispositivo == Valore("Telefono", P.DICHIARATO)
    assert b.metadati["fps_cattura"].valore == 480.0
    video_c = riaperta.sorgenti["c"].tracce[0]
    assert video_c.fattore_scala.valore == Fraction(1, 8)
    assert video_c.origine_timestamp is OrigineTimestamp.RICOSTRUITO
    audio = riaperta.sorgenti["a"].tracce[1]
    assert (audio.frequenza_hz, audio.canali, audio.inizio_ns) == (48000, 2, -21_333)
    assert riaperta.sorgenti["a"].tracce[0].rotazione_gradi == 90
    assert riaperta.impostazioni == originale.impostazioni

    # I campi sconosciuti sopravvivono a un giro completo.
    di_nuovo = sessione_in_dict(riaperta)
    assert di_nuovo["futuro"] == {"x": 1}
    assert next(s for s in di_nuovo["sorgenti"] if s["id"] == "b")["nota_futura"] == "conservami"


def test_il_tipo_di_analisi_si_salva_e_un_file_che_non_lo_dice_e_un_analisi_libera(sessione):
    originale, pts = sessione
    assert originale.tipo_analisi == ANALISI_LIBERA
    originale.tipo_analisi = "blocchi"
    dati = json.loads(json.dumps(sessione_in_dict(originale)))
    assert (dati["versione"], dati["tipo_analisi"]) == ("0.15", "blocchi")
    assert _riapri(dati, pts).tipo_analisi == "blocchi"
    del dati["tipo_analisi"]  # un file di prima della 0.15
    assert _riapri({**dati, "versione": "0.14"}, pts).tipo_analisi == ANALISI_LIBERA
    # Un tipo che questo programma non conosce resta scritto com'è.
    futura = _riapri({**dati, "tipo_analisi": "biathlon"}, pts)
    assert sessione_in_dict(futura)["tipo_analisi"] == "biathlon"


def test_agganci_salvati_in_ordine_di_catena(sessione):
    originale, _ = sessione
    assert [a["sorgente"] for a in sessione_in_dict(originale)["agganci"]] == ["b", "c"]


def test_versioni(sessione):
    originale, pts = sessione
    dati = sessione_in_dict(originale)
    _riapri({**dati, "versione": "0.99", "campo_nuovo": True}, pts)  # minore più recente: si legge
    with pytest.raises(ErroreFormato):
        _riapri({**dati, "versione": "1.0"}, pts)
    with pytest.raises(ErroreFormato):
        _riapri({**dati, "formato": "altro"}, pts)


def test_numero_di_frame_diverso_da_quello_salvato(sessione):
    originale, pts = sessione
    dati = sessione_in_dict(originale)
    with pytest.raises(ErroreFormato):
        _riapri(dati, {**pts, "a": pts["a"][:-1]})
