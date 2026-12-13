import numpy as np
import pytest

from tva_app.geometria import (
    Adattamento,
    Inquadratura,
    a_schermo,
    da_schermo,
    dimensioni_a_schermo,
    quarti_di_giro,
    ruota_immagine,
)

L, A = 6, 4


@pytest.mark.parametrize("quarti", [0, 1, 2, 3])
def test_i_punti_seguono_i_pixel_ruotati(quarti):
    immagine = np.arange(L * A).reshape(A, L)
    ruotata = ruota_immagine(immagine, quarti)
    assert ruotata.shape[::-1] == dimensioni_a_schermo(L, A, quarti)
    for y in range(A):
        for x in range(L):
            u, v = a_schermo(x, y, L, A, quarti)
            assert ruotata[int(v), int(u)] == immagine[y, x]
            assert da_schermo(u, v, L, A, quarti) == (x, y)


def test_rotazione_antioraria_come_ffmpeg():
    # 90° antiorari: l'angolo in alto a destra finisce in alto a sinistra.
    assert a_schermo(L - 1, 0, L, A, 1) == (0, 0)
    assert quarti_di_giro(90) == 1 and quarti_di_giro(-90) == 3 and quarti_di_giro(45) == 0


def test_adattamento_al_widget():
    adattamento = Adattamento.calcola(1280, 720, 800, 600)
    assert adattamento.scala == pytest.approx(0.625)
    assert adattamento.scostamento_x == 0 and adattamento.scostamento_y == pytest.approx(75)
    # Il centro del primo pixel e ritorno.
    wx, wy = adattamento.a_widget(0, 0)
    assert (wx, wy) == pytest.approx((0.3125, 75.3125))
    assert adattamento.da_widget(wx, wy) == pytest.approx((0, 0))
    assert adattamento.da_widget(*adattamento.a_widget(640.3, 100.7)) == pytest.approx((640.3, 100.7))


def test_zoom_tiene_fermo_il_punto_sotto_il_cursore():
    inquadratura = Inquadratura()
    immagine, widget = (1280, 720), (800, 600)
    prima = inquadratura.adattamento(*immagine, *widget)
    sotto = prima.da_widget(300, 200)
    inquadratura.zooma(4.0, 300, 200, immagine, widget)
    dopo = inquadratura.adattamento(*immagine, *widget)
    assert dopo.scala == pytest.approx(prima.scala * 4)
    assert dopo.a_widget(*sotto) == pytest.approx((300, 200))


def test_spostamento_e_ritorno_all_intero():
    inquadratura = Inquadratura()
    immagine, widget = (1280, 720), (800, 600)
    inquadratura.sposta(50, 0, immagine, widget)  # a zoom 1 non si sposta
    assert inquadratura.centro is None
    inquadratura.zooma(2.0, 400, 300, immagine, widget)
    u, _ = inquadratura.centro
    inquadratura.sposta(100, 0, immagine, widget)
    assert inquadratura.centro[0] == pytest.approx(
        u - 100 / inquadratura.adattamento(*immagine, *widget).scala
    )
    inquadratura.zooma(0.1, 400, 300, immagine, widget)  # sotto 1 si torna all'immagine intera
    assert inquadratura.zoom == 1.0 and inquadratura.centro is None
    assert inquadratura.adattamento(*immagine, *widget) == Adattamento.calcola(*immagine, *widget)
