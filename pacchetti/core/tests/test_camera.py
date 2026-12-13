"""La camera nello spazio, dalla calibrazione del piano della corsa e dal profilo ottico: contro una
camera inventata di cui si sa tutto."""

import numpy as np
import pytest

from tva_core import (
    Calibrazione,
    Piano,
    ProfiloOttico,
    Provenienza,
    RicettaCalibrazione,
    Riferimento,
    RiferimentoTraccia,
    Valore,
    camera_nello_spazio,
    incertezza_della_camera,
    stima_omografia,
)

VIDEO = RiferimentoTraccia("cam", "video")
PALINE = [(0.0, 0.0), (0.0, 1.0), (0.0, 2.0), (5.0, 0.0), (5.0, 1.0), (5.0, 2.0)]
"""Due paline a 5 metri, con i segni a 0, 1 e 2 metri: sul piano della corsa."""
FUORI = np.array([[x, y, z] for x in (0.0, 2.5, 5.0) for y in (0.0, 0.84) for z in (-0.61, 0.61)])
"""Punti fuori dal piano: gli estremi di un ostacolo largo 1,22 m, a terra e in cima."""


def _profilo(distorsione=(0.0, 0.0, 0.0, 0.0, 0.0)) -> ProfiloOttico:
    errore = Valore(0.3, Provenienza.MISURATO_AUTOMATICO, "scacchiera")
    return ProfiloOttico(2400.0, 2400.0, 960.0, 540.0, distorsione, errore, 1920, 1080)


def _vera(pan_gradi=8.0, tilt_gradi=-3.0, distanza=10.0, altezza=1.2):
    """Una camera di fianco che guarda il punto (2,5 · 0,9) del piano: rotazione e traslazione."""
    p, t = np.radians(pan_gradi), np.radians(tilt_gradi)
    di_fianco = np.array([[1.0, 0, 0], [0, -1, 0], [0, 0, -1]])
    pan = np.array([[np.cos(p), 0, np.sin(p)], [0, 1, 0], [-np.sin(p), 0, np.cos(p)]])
    tilt = np.array([[1, 0, 0], [0, np.cos(t), -np.sin(t)], [0, np.sin(t), np.cos(t)]])
    rotazione = tilt @ pan @ di_fianco
    verso = rotazione.T @ np.array([0, 0, 1.0])
    centro = np.array([2.5, 0.9, 0.0]) - verso * distanza / abs(verso[2])
    centro[1] = altezza
    return rotazione, -rotazione @ centro, centro


def _ideali(profilo, rotazione, traslazione, punti):
    nella_camera = np.asarray(punti, dtype=float) @ rotazione.T + traslazione
    return nella_camera[:, :2] / nella_camera[:, 2:3] * [profilo.fx, profilo.fy] + [profilo.cx, profilo.cy]


def _calibrazione(profilo, rotazione, traslazione, riferimenti=PALINE, rumore_px=0.0, seme=0):
    """La calibrazione del piano come la farebbe il programma: dai pixel toccati, corretti dal profilo."""
    piano = np.array(riferimenti)
    toccati = profilo.distorci(
        _ideali(profilo, rotazione, traslazione, np.column_stack([piano, 0 * piano[:, 0]]))
    )
    toccati = toccati + np.random.default_rng(seme).normal(0, rumore_px, toccati.shape)
    omografia = stima_omografia(profilo.correggi(toccati), piano)
    ricetta = RicettaCalibrazione(
        VIDEO, Piano.MOTO, tuple(Riferimento(f"p{n}", reale) for n, reale in enumerate(riferimenti))
    )
    return Calibrazione(ricetta, omografia, {}, {}, True, 0.01, profilo)


@pytest.mark.parametrize("distorsione", [(0.0, 0.0, 0.0, 0.0, 0.0), (-0.08, 0.02, 0.001, -0.001, 0.0)])
def test_senza_errori_nei_clic_torna_la_camera_vera(distorsione):
    profilo = _profilo(distorsione)
    rotazione, traslazione, centro = _vera()
    camera = camera_nello_spazio(_calibrazione(profilo, rotazione, traslazione))
    assert camera.rotazione == pytest.approx(rotazione, abs=1e-6)
    assert camera.traslazione == pytest.approx(traslazione, abs=1e-5)
    assert camera.centro == pytest.approx(centro, abs=1e-5) and camera.centro[2] > 9  # dalla parte delle z
    assert camera.scarto_px == pytest.approx(0.0, abs=1e-4)
    # Un punto fuori dal piano cade dove lo vede la camera vera, distorsione compresa.
    veri = profilo.distorci(_ideali(profilo, rotazione, traslazione, FUORI))
    assert camera.in_pixel(FUORI) == pytest.approx(veri, abs=1e-3)
    # E un punto del piano dove lo mette la calibrazione.
    calibrazione = _calibrazione(profilo, rotazione, traslazione)
    sul_piano = camera.in_pixel([[1.3, 0.7, 0.0]])
    assert sul_piano == pytest.approx(calibrazione.in_pixel([[1.3, 0.7]]), abs=1e-3)


def test_con_i_clic_imprecisi_un_punto_fuori_dal_piano_resta_vicino():
    profilo = _profilo()
    rotazione, traslazione, _centro = _vera()
    veri = _ideali(profilo, rotazione, traslazione, FUORI)
    scarti = []
    for seme in range(40):
        camera = camera_nello_spazio(_calibrazione(profilo, rotazione, traslazione, rumore_px=1.0, seme=seme))
        scarti.append(np.hypot(*(camera.in_pixel(FUORI) - veri).T))
    # A 10 metri, 240 pixel per metro: in media un paio di pixel, meno di un centimetro.
    assert 0.5 < np.sqrt(np.mean(np.square(scarti))) < 3.5
    assert camera.scarto_px < 2.0  # i riferimenti non sono rigidi fino al pixel, e si vede

    # Con quattro riferimenti vicini la posa c'è, ma è peggiore: lo dice la prova su dati inventati.
    quattro = [(0.0, 0.0), (0.0, 1.0), (3.0, 0.0), (3.0, 1.0)]
    pochi = []
    for seme in range(40):
        calibrazione = _calibrazione(profilo, rotazione, traslazione, quattro, rumore_px=1.0, seme=seme)
        pochi.append(np.hypot(*(camera_nello_spazio(calibrazione).in_pixel(FUORI) - veri).T))
    assert np.sqrt(np.mean(np.square(pochi))) > np.sqrt(np.mean(np.square(scarti)))


def test_senza_profilo_ottico_la_camera_non_c_e():
    profilo = _profilo()
    rotazione, traslazione, _centro = _vera()
    calibrazione = _calibrazione(profilo, rotazione, traslazione)
    senza = Calibrazione(calibrazione.ricetta, calibrazione.omografia, {}, {}, True, 0.01, None)
    assert camera_nello_spazio(senza) is None and camera_nello_spazio(None) is None


def test_un_punto_dietro_la_camera_non_si_vede():
    profilo = _profilo()
    rotazione, traslazione, centro = _vera()
    camera = camera_nello_spazio(_calibrazione(profilo, rotazione, traslazione))
    dietro = np.add(centro, [0.0, 0.0, 5.0])  # ancora più lontano dal piano della camera stessa
    pixel = camera.in_pixel([dietro, [2.5, 0.9, 0.0]])
    assert np.isnan(pixel[0]).all()
    assert 0 < pixel[1][0] < 1920 and 0 < pixel[1][1] < 1080  # quello che guarda, invece, sta nell'immagine


def test_l_incertezza_dice_quanto_sbaglia_un_punto_al_bordo_della_corsia():
    profilo = _profilo()
    rotazione, traslazione, _centro = _vera(pan_gradi=0.0, tilt_gradi=-2.0)
    calibrazione = _calibrazione(profilo, rotazione, traslazione)
    # Con i clic precisi a un pixel, a 10 metri: intorno a un centimetro, come nella prova su dati inventati.
    con_un_pixel = incertezza_della_camera(calibrazione, clic_px=1.0)
    assert 0.004 < con_un_pixel.al_bordo_m < 0.016 and not con_un_pixel.supposto
    assert incertezza_della_camera(calibrazione, clic_px=1.0) == con_un_pixel  # stesso seme, stesso numero
    # Con i clic il doppio più imprecisi sbaglia circa il doppio.
    con_due = incertezza_della_camera(calibrazione, clic_px=2.0)
    assert con_due.al_bordo_m == pytest.approx(2 * con_un_pixel.al_bordo_m, rel=0.25)
    # Di suo prende l'errore della calibrazione: un centimetro, a 240 pixel per metro, sono 2,4 pixel.
    dalla_calibrazione = incertezza_della_camera(calibrazione)
    assert dalla_calibrazione.clic_px == pytest.approx(2.4, rel=0.05) and not dalla_calibrazione.supposto
    # Se la calibrazione non sa dire quanto sbaglia, si suppone un pixel, e lo si dice.
    muta = Calibrazione(calibrazione.ricetta, calibrazione.omografia, {}, {}, False, None, profilo)
    supposta = incertezza_della_camera(muta)
    assert supposta.supposto and supposta.clic_px == 1.0
    assert supposta.al_bordo_m == pytest.approx(con_un_pixel.al_bordo_m)
    senza = Calibrazione(calibrazione.ricetta, calibrazione.omografia, {}, {}, True, 0.01, None)
    assert incertezza_della_camera(senza) is None and incertezza_della_camera(None) is None
