"""Come farla: l'ottica, la camera da piazzare e quello che vedrà, sulla stessa camera inventata delle prove
della pianta (`test_pianta.py`). Nessun dato vero."""

import math

import numpy as np
import pytest

from tva_core.come_farla import (
    CameraDaFare,
    CosaDaVedere,
    Ottica,
    RipresaDaFare,
    cosa_cambia,
    dove_sta_la_camera,
    girata_dalla_ripresa,
    ottica_dalla_ripresa,
    quello_che_vedrai,
)
from tva_core.pianta import FormaPista, Pista, Segno, tratto_visto

from .test_pianta import ALTEZZA, CENTRO, FOCALE, LARGHEZZA, _calibrazione

OTTICA = Ottica(LARGHEZZA, FOCALE, LARGHEZZA / 2, "camera inventata")


def test_dritta_vede_lo_stesso_tratto_della_calibrazione():
    camera = CameraDaFare(float(CENTRO[0]), float(CENTRO[2]), float(CENTRO[1]), 0.0, OTTICA)
    da, a = camera.tratto()
    visto = tratto_visto(_calibrazione(), LARGHEZZA, ALTEZZA)
    assert (da, a) == pytest.approx(visto, abs=0.02)  # lei cerca al centimetro, fino all'ultimo pixel
    assert camera.mm_per_pixel() == pytest.approx(CENTRO[2] / FOCALE * 1000)


def test_dalla_ripresa_si_ritrovano_l_ottica_e_la_girata():
    for pan in (0.0, 12.0, -8.0):
        visto = tratto_visto(_calibrazione(pan_gradi=pan), LARGHEZZA, ALTEZZA)
        ottica, girata = ottica_dalla_ripresa(float(CENTRO[0]), float(CENTRO[2]), visto, LARGHEZZA)
        assert ottica.fx == pytest.approx(FOCALE, rel=0.01) and abs(girata) == pytest.approx(
            abs(pan), abs=0.3
        )
        rifatta = CameraDaFare(float(CENTRO[0]), float(CENTRO[2]), 1.15, girata, ottica)
        assert rifatta.tratto() == pytest.approx(visto, abs=0.02)
    assert ottica_dalla_ripresa(3.0, 0.0, (0.0, 6.0), LARGHEZZA) is None


def test_con_un_profilo_dal_centro_spostato_la_girata_torna_quella_vera():
    storta = Ottica(1920, 1000.0, 1000.0, "centro spostato")
    for lato, girata in ((1.0, 0.0), (1.0, 7.0), (-1.0, -5.0)):
        vera = CameraDaFare(0.0, lato * 8.0, 1.0, girata, storta)
        assert girata_dalla_ripresa(storta, 0.0, lato * 8.0, vera.tratto()) == pytest.approx(girata, abs=1e-9)


def test_i_mm_per_pixel_si_contano_come_quelli_della_calibrazione():
    for pan in (0.0, 12.0, 25.0):
        calibrazione = _calibrazione(pan_gradi=pan)
        visto = tratto_visto(calibrazione, LARGHEZZA, ALTEZZA)
        ottica, girata = ottica_dalla_ripresa(float(CENTRO[0]), float(CENTRO[2]), visto, LARGHEZZA)
        camera = CameraDaFare(float(CENTRO[0]), float(CENTRO[2]), float(CENTRO[1]), girata, ottica)
        mezzo = (visto[0] + visto[1]) / 2
        pixel = calibrazione.in_pixel(np.array([[mezzo, 1.0]]))[0]
        assert camera.mm_per_pixel() == pytest.approx(calibrazione.mm_per_pixel(tuple(pixel)), rel=0.02)


def test_la_girata_sposta_il_tratto_in_avanti_e_lo_allunga():
    dritta = CameraDaFare(3.0, 6.0, 1.15, 0.0, OTTICA).tratto()
    girata = CameraDaFare(3.0, 6.0, 1.15, 15.0, OTTICA).tratto()
    assert girata[0] > dritta[0] and girata[1] > dritta[1]
    assert girata[1] - girata[0] > dritta[1] - dritta[0]
    assert CameraDaFare(3.0, 6.0, 1.15, 70.0, OTTICA).tratto() is None  # un bordo guarda lungo la pista


def test_dalle_due_parti_della_pista_il_bordo_in_avanti_e_un_altro():
    storta = Ottica(1000, 800.0, 400.0, "centro spostato")  # a sinistra 400 pixel, a destra 600
    destra = CameraDaFare(0.0, 5.0, 1.0, 0.0, storta).tratto()
    sinistra = CameraDaFare(0.0, -5.0, 1.0, 0.0, storta).tratto()
    assert destra == pytest.approx((-5.0 * 400 / 800, 5.0 * 600 / 800))  # da destra, la destra guarda avanti
    assert sinistra == pytest.approx((-5.0 * 600 / 800, 5.0 * 400 / 800))


def test_senza_ottica_o_sull_asse_non_si_sa():
    assert (
        CameraDaFare(3.0, 6.0, 1.15).tratto() is None and CameraDaFare(3.0, 6.0, 1.15).mm_per_pixel() is None
    )
    assert CameraDaFare(3.0, 0.0, 1.15, 0.0, OTTICA).tratto() is None


def test_la_copia_si_salva_e_una_rotta_si_capisce_quel_che_si_puo():
    copia = RipresaDaFare(
        CameraDaFare(3.6, 7.0, 1.15, 2.0, OTTICA), ((0.0, 0.0), (4.0, 4.5)), (Segno("cono", 2.0, 0.61),),
        Pista(FormaPista.SU_MISURA, larghezza_m=1.25),
    )  # fmt: skip
    assert RipresaDaFare.da_dict(copia.in_dict()) == copia
    assert RipresaDaFare.da_dict({"paline": [1.0]}) is None
    assert RipresaDaFare.da_dict("rotta") is None
    strana = RipresaDaFare.da_dict({
        "camera": {"x_m": 1, "z_m": 5, "alta_m": 1, "ottica": {"fx": 0}},
        "paline": [{"da": 2, "x": 2.5}, {"da": "tre", "x": 1}, 4, None],
    })  # fmt: skip
    assert strana == RipresaDaFare(CameraDaFare(1.0, 5.0, 1.0), ((2.0, 2.5),))
    assert "pista" not in RipresaDaFare(CameraDaFare(1.0, 5.0, 1.0)).in_dict()


def test_quello_che_vedrai_dice_che_cosa_entra_e_che_cosa_resta_fuori():
    cose = [
        CosaDaVedere("blocco", "Blocco davanti", -0.55), CosaDaVedere("blocco", "Blocco dietro", -0.85),
        CosaDaVedere("linea", "Linea", 0.0), CosaDaVedere("palina", "Palina", 0.0),
        CosaDaVedere("palina", "Palina", 4.0), CosaDaVedere("fotocellula", "Fotocellula a 10", 10.0),
        CosaDaVedere("contrassegno", "cono", 2.0), CosaDaVedere("contrassegno", "nastro", 9.0),
    ]  # fmt: skip
    testi = [(c.va_bene, c.testo) for c in quello_che_vedrai((-1.0, 8.2), cose, 4.8, ((-0.9, 6.9), 4.1))]
    assert testi == [
        (True, "i blocchi, con 15 cm di margine"),
        (True, "la linea di partenza"),
        (True, "le paline a 0,0 e 4,0 m"),
        (False, "la fotocellula a 10,0 m resta fuori"),
        (False, "il segno «nastro» resta fuori"),
        (True, "sull'asse si vede da −1,0 a 8,2 m (com'è stata: da −0,9 a 6,9 m)"),
        (True, "1 pixel sull'asse = 4,8 mm (com'è stata: 4,1 mm)"),
    ]
    assert (
        quello_che_vedrai((0.0, 5.0), cose[:2], None)[0].testo == "i blocchi restano fuori: si vede da 0,0 m"
    )
    assert quello_che_vedrai(None, cose, None) == []
    paline = [
        CosaDaVedere("palina", "A", 0.0),
        CosaDaVedere("palina", "B", 4.0),
        CosaDaVedere("palina", "C", 9.0),
    ]
    per_nome = [c.testo for c in quello_che_vedrai((-1.0, 8.2), paline, None, paline_per_nome=True)]
    assert per_nome[0] == "la palina C resta fuori"
    dentro = [c.testo for c in quello_che_vedrai((-1.0, 9.5), paline, None, paline_per_nome=True)]
    assert dentro[0] == "le paline A, B e C"


def test_dove_sta_la_camera_rispetto_alla_pista():
    pista = Pista()  # otto corsie da 1,22 m, l'atleta in quarta
    assert dove_sta_la_camera(CameraDaFare(0, 7.0, 1), pista).testo == "1,5 m fuori dalla corsia 8"
    assert dove_sta_la_camera(CameraDaFare(0, -5.0, 1), pista).testo == "0,7 m fuori dalla corsia 1"
    dentro = dove_sta_la_camera(CameraDaFare(0, 4.0, 1), pista)
    assert not dentro.va_bene and dentro.testo == "in pista, nella corsia 7"
    assert (
        dove_sta_la_camera(CameraDaFare(0, 2.5, 1), Pista(senza_corsie=True)).testo == "1,0 m fuori dal campo"
    )


def test_cosa_cambia_dice_le_differenze_in_parole():
    prima = RipresaDaFare(CameraDaFare(3.0, 6.0, 1.15, 0.0, OTTICA), ((0.0, 0.0), (4.0, 4.0)),
                          (Segno("cono", 2.0), Segno("nastro", 5.0)))  # fmt: skip
    assert cosa_cambia(prima, prima) == []
    dopo = RipresaDaFare(CameraDaFare(3.6, 7.0, 1.15, 0.0, OTTICA), ((0.0, 0.0), (4.0, 6.0)),
                         (Segno("cono", 2.5, 0.61), Segno("nuovo", 1.0)), Pista(corsia_atleta=5))  # fmt: skip
    assert cosa_cambia(prima, dopo) == [
        "Camera: avanti 3,0 → 3,6 m, dall'asse 6,0 → 7,0 m",
        "Paline: 0,0 · 4,0 → 0,0 · 6,0 m",
        "Segno «cono»: avanti 2,00 → 2,50 m, di traverso 0,00 → 0,61 m",
        "Segno «nuovo» in più",
        "Segno «nastro» tolto",
        "La pista è un'altra",
    ]
    assert math.isclose(CameraDaFare(0, 6.0, 1, 0, OTTICA).mm_per_pixel(), 6.0 / FOCALE * 1000)
