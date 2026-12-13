"""La scena vista dall'alto: la pista (con le misure delle regole di World Athletics) e il tratto della corsa
che una camera inventata vede. Nessun dato vero."""

import numpy as np
import pytest

from tva_core import (
    Calibrazione,
    Piano,
    RicettaCalibrazione,
    Riferimento,
    RiferimentoTraccia,
    stima_omografia,
)
from tva_core.pianta import (
    ANELLO_INDOOR_M,
    LARGHEZZA_REGOLAMENTARE_M,
    FormaPista,
    Pista,
    Segno,
    segni_da_lista,
    tratto_visto,
)

VIDEO = RiferimentoTraccia("cam", "video")
LARGHEZZA, ALTEZZA, FOCALE = 1920, 1080, 1450.0
CENTRO = np.array([5.0, 1.15, 6.5])
PALINE = [(x, y) for x in (3.0, 7.0) for y in (0.0, 1.0, 2.0)]


def _rotazione(pan_gradi):
    p = np.radians(pan_gradi)
    di_fianco = np.array([[1.0, 0, 0], [0, -1, 0], [0, 0, -1]])
    pan = np.array([[np.cos(p), 0, np.sin(p)], [0, 1, 0], [-np.sin(p), 0, np.cos(p)]])
    return pan @ di_fianco


def _pixel(punti3d, pan_gradi):
    rotazione = _rotazione(pan_gradi)
    nella = (np.asarray(punti3d, dtype=float) - CENTRO) @ rotazione.T
    return nella[:, :2] / nella[:, 2:3] * FOCALE + [LARGHEZZA / 2, ALTEZZA / 2]


def _calibrazione(pan_gradi=0.0):
    riferimenti = tuple(Riferimento(f"r{n}", r) for n, r in enumerate(PALINE))
    ricetta = RicettaCalibrazione(VIDEO, Piano.MOTO, riferimenti)
    omografia = stima_omografia(_pixel([(x, y, 0.0) for x, y in PALINE], pan_gradi), np.array(PALINE))
    return Calibrazione(ricetta, omografia, {}, {}, True, 0.01)


# --------------------------------------------------------------------------- la pista


def test_la_pista_di_partenza_ha_le_corsie_della_regola_e_la_prossima_a_destra():
    pista = Pista()
    assert pista.larghezza_della_corsia_m == LARGHEZZA_REGOLAMENTARE_M == 1.22
    assert pista.quante_corsie == 8 and pista.corsia_atleta == 4 and pista.in_dict() == {}
    bordi = pista.bordi()
    assert len(bordi) == 9
    assert bordi[3] == pytest.approx(-0.61) and bordi[4] == pytest.approx(0.61)  # la 4, intorno all'asse
    assert pista.centro_della_corsia(5) == pytest.approx(1.22)  # da sinistra a destra nel verso di corsa
    assert pista.centro_della_corsia(1) == pytest.approx(-3 * 1.22)


def test_la_larghezza_si_scrive_solo_dove_la_regola_non_la_fissa():
    assert Pista(larghezza_m=1.30).larghezza_della_corsia_m == 1.22  # all'aperto vale la regola
    assert Pista(FormaPista.INDOOR_RETTILINEO, larghezza_m=1.0).larghezza_della_corsia_m == 1.22
    assert Pista(FormaPista.SU_MISURA, larghezza_m=1.25).larghezza_della_corsia_m == 1.25
    anello = Pista(FormaPista.INDOOR_ANELLO)
    assert anello.quante_corsie == 6
    assert anello.larghezza_della_corsia_m == pytest.approx(sum(ANELLO_INDOOR_M) / 2)
    assert any("scrivi quanto sono larghe" in a for a in anello.avvisi())
    assert Pista(FormaPista.INDOOR_ANELLO, larghezza_m=1.05).avvisi() == []
    assert "fra 0,90 e 1,10 m, non 1,22 m" in Pista(FormaPista.INDOOR_ANELLO, larghezza_m=1.22).avvisi()[0]


def test_senza_corsie_restano_l_asse_e_la_larghezza_del_campo():
    assert Pista(senza_corsie=True).bordi() == pytest.approx([-1.5, 1.5])
    assert Pista(senza_corsie=True, larghezza_campo_m=5.0).bordi() == pytest.approx([-2.5, 2.5])
    assert Pista(senza_corsie=True, corsia_atleta=9, corsie=3).avvisi() == []


def test_quello_che_non_torna_lo_dice():
    assert Pista(corsie=3, corsia_atleta=5).avvisi() == ["la corsia 5 non c'è: la pista ne ha 3"]
    rovescio = Pista(campo_da_m=5.0, campo_a_m=2.0)
    assert rovescio.avvisi() == ["il campo di analisi deve finire dopo dove comincia"]


def test_nella_sessione_resta_solo_quello_che_il_coach_ha_detto():
    pista = Pista(FormaPista.INDOOR_ANELLO, corsie=5, larghezza_m=1.0, corsia_atleta=2, campo_da_m=-1.0)
    voci = pista.in_dict()
    assert voci == {
        "forma": "indoor_anello", "corsie": 5, "larghezza_m": 1.0, "corsia_atleta": 2, "campo_da_m": -1.0
    }  # fmt: skip
    assert Pista.da_dict(voci) == pista
    assert Pista.da_dict(None) == Pista()
    strana = Pista.da_dict({"forma": "luna", "corsie": "otto", "corsia_atleta": True, "senza_corsie": "sì"})
    assert strana == Pista()


# --------------------------------------------------------------------------- quello che la camera vede


def test_una_camera_dritta_vede_quanto_dicono_la_distanza_e_la_focale():
    da, a = tratto_visto(_calibrazione(), LARGHEZZA, ALTEZZA)
    mezzo = (LARGHEZZA / 2 - 1) / FOCALE * CENTRO[2]  # dal centro dell'immagine all'ultimo pixel
    assert da == pytest.approx(CENTRO[0] - LARGHEZZA / 2 / FOCALE * CENTRO[2], abs=0.02)
    assert a == pytest.approx(CENTRO[0] + mezzo, abs=0.02)


def test_una_camera_girata_vede_fino_ai_bordi_dell_immagine():
    calibrazione = _calibrazione(pan_gradi=12.0)
    da, a = tratto_visto(calibrazione, LARGHEZZA, ALTEZZA)
    bordi = calibrazione.in_pixel(np.array([[da, 0.0], [a, 0.0]]))[:, 0]
    assert sorted(bordi) == pytest.approx([0.0, LARGHEZZA - 1], abs=FOCALE * 0.02 / CENTRO[2] + 1)
    dritta = tratto_visto(_calibrazione(), LARGHEZZA, ALTEZZA)
    assert (a - da) > (dritta[1] - dritta[0])  # di sbieco si vede un tratto più lungo


def test_il_tratto_visto_si_cerca_intorno_ai_riferimenti_anche_lontano_dallo_zero():
    """Con i metri contati dalla partenza una camera in fondo ai 100 m ha i riferimenti a 93 e 97 m."""
    lontano = 90.0
    paline = [(x + lontano, y) for x, y in PALINE]
    riferimenti = tuple(Riferimento(f"r{n}", r) for n, r in enumerate(paline))
    pixel = _pixel([(x, y, 0.0) for x, y in PALINE], 0.0)  # la stessa immagine, contata da più lontano
    calibrazione = Calibrazione(
        RicettaCalibrazione(VIDEO, Piano.MOTO, riferimenti), stima_omografia(pixel, np.array(paline)), {}, {},
        True, 0.01,
    )  # fmt: skip
    da, a = tratto_visto(calibrazione, LARGHEZZA, ALTEZZA)
    vicino = tratto_visto(_calibrazione(), LARGHEZZA, ALTEZZA)
    assert (da, a) == pytest.approx((vicino[0] + lontano, vicino[1] + lontano), abs=0.02)


def test_un_segno_si_salva_e_uno_rotto_si_salta():
    segno = Segno("cono", 4.5, -0.61, "partenza")
    assert Segno.da_dict(segno.in_dict()) == segno
    assert Segno.da_dict({"x_m": "tre"}) is None and Segno.da_dict({"nome": "senza x"}) is None
    assert Segno.da_dict({"x_m": 2, "da": "luna"}) == Segno("segno", 2.0, 0.0, "linea")
    assert segni_da_lista([segno.in_dict(), {"x_m": True}, "rotto"]) == [segno]
    assert segni_da_lista(None) == []
