"""Cronometri: partenza e arrivo da fotogrammi ed eventi, su una timeline a 240 fps."""

import numpy as np
import pytest

from tva_app.cronometri import (
    Arrivo,
    Cronometro,
    Dopo,
    Formato,
    Partenza,
    Prima,
    Stato,
    formatta,
    leggi,
    riga_a_schermo,
)

PTS = np.arange(100) * 375  # 240 fps con time base 1/90000


def _t(indice):
    return float(PTS[indice]) / 90000


def _leggi(cronometro, indice, eventi=()):
    """Come nell'analisi: tempi dei frame, eventi con il tempo del loro frame."""
    istante = {int(p): _t(i) for i, p in enumerate(PTS)}
    partenza, fine = istante.get(cronometro.pts_partenza), istante.get(cronometro.pts_arrivo)
    eventi_nel_tempo = [(_t(i), e) for i, e in eventi]
    return leggi(
        cronometro,
        _t(indice),
        eventi_nel_tempo,
        periodo_s=1 / 240,
        t_partenza_frame=partenza,
        t_arrivo_frame=fine,
    )


def test_da_un_fotogramma():
    cronometro = Cronometro("volo", pts_partenza=int(PTS[10]))
    assert _leggi(cronometro, 9) is None  # prima: nascosto
    assert _leggi(cronometro, 10).testo == "0.000 s"
    lettura = _leggi(cronometro, 34)
    assert lettura.secondi == pytest.approx(0.1) and lettura.frame == 24 and lettura.stato is Stato.IN_CORSA


def test_prima_della_partenza():
    base = Cronometro("c", pts_partenza=int(PTS[10]))
    zero = _leggi(Cronometro("c", pts_partenza=int(PTS[10]), prima=Prima.ZERO), 4)
    assert zero.testo == "0.000 s" and zero.stato is Stato.PRIMA
    negativo = _leggi(Cronometro("c", pts_partenza=int(PTS[10]), prima=Prima.NEGATIVO), 4)
    assert negativo.secondi == pytest.approx(-0.025) and negativo.frame == -6
    assert _leggi(base, 4) is None


def test_arrivo_a_un_fotogramma():
    cronometro = Cronometro("c", pts_partenza=int(PTS[10]), arrivo=Arrivo.FRAME, pts_arrivo=int(PTS[58]))
    assert _leggi(cronometro, 57).stato is Stato.IN_CORSA
    for indice in (58, 90):
        lettura = _leggi(cronometro, indice)
        assert lettura.stato is Stato.FERMO and lettura.secondi == pytest.approx(0.2)
    assert _leggi(Cronometro("c", pts_partenza=int(PTS[10]), arrivo=Arrivo.FRAME, pts_arrivo=int(PTS[58]),
                             dopo=Dopo.NASCOSTO), 60) is None  # fmt: skip
    # Un arrivo prima della partenza non ferma nulla.
    indietro = Cronometro("c", pts_partenza=int(PTS[10]), arrivo=Arrivo.FRAME, pts_arrivo=int(PTS[5]))
    assert _leggi(indietro, 60).stato is Stato.IN_CORSA


def test_tempi_di_contatto_da_ogni_appoggio():
    eventi = [(10, "contatto dx"), (34, "stacco dx"), (60, "contatto dx"), (81, "stacco dx")]
    contatto = Cronometro(
        "contatto", Partenza.OGNI_EVENTO, evento_partenza="contatto dx",
        arrivo=Arrivo.EVENTO, evento_arrivo="stacco dx",
    )  # fmt: skip
    assert _leggi(contatto, 5, eventi) is None
    assert _leggi(contatto, 20, eventi).stato is Stato.IN_CORSA
    fermo = _leggi(contatto, 45, eventi)  # in volo: resta il tempo dell'appoggio precedente
    assert fermo.stato is Stato.FERMO and fermo.secondi == pytest.approx(0.1)
    assert _leggi(contatto, 60, eventi).testo == "0.000 s"  # nuovo appoggio: riparte
    assert _leggi(contatto, 99, eventi).secondi == pytest.approx(21 / 240)


def test_dal_primo_evento_e_eventi_mancanti():
    eventi = [(20, "sparo"), (70, "sparo")]
    dallo_sparo = Cronometro("gara", Partenza.EVENTO, evento_partenza="sparo")
    assert _leggi(dallo_sparo, 80, eventi).frame == 60  # solo la prima occorrenza
    assert _leggi(dallo_sparo, 80, []) is None
    assert _leggi(Cronometro("c", pts_partenza=123), 50) is None  # nessun frame con quel PTS


def test_centesimi_per_eccesso():
    assert formatta(1.2301, Formato.CENTESIMI) == "1.24 s"
    assert formatta(1.230000001, Formato.CENTESIMI) == "1.23 s"
    assert formatta(10.0, Formato.CENTESIMI) == "10.00 s"
    assert formatta(0.0416667, Formato.MILLESIMI) == "0.042 s"


def test_riga_a_schermo_e_salvataggio():
    cronometro = Cronometro("volo", pts_partenza=int(PTS[10]), mostra_frame=True, formato=Formato.CENTESIMI)
    assert riga_a_schermo(cronometro, _leggi(cronometro, 34)) == "▶ volo  0.10 s  (+24 fr)"
    assert Cronometro.da_dict(cronometro.in_dict()) == cronometro
    assert Cronometro.da_dict({**cronometro.in_dict(), "futuro": 1}) == cronometro
