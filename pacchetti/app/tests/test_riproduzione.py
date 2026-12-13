"""Riproduzione continua: frame dal tempo, velocità, fine, ciclo, tratto."""

import numpy as np
import pytest

from tva_app.riproduzione import Riproduzione

TEMPI = np.arange(480) / 240  # 2 s a 240 fps


def test_frame_dal_tempo_trascorso():
    r = Riproduzione(TEMPI, velocita=0.125)
    r.avvia(10, adesso=100.0)
    assert r.frame(100.0) == (10, False)
    # In 0,5 s d'orologio a ⅛× passano 62,5 ms di video: 15 frame a 240 fps.
    assert r.frame(100.5) == (25, False)
    assert r.frame_al_secondo() == pytest.approx(30)


def test_frequenza_variabile():
    tempi = np.cumsum(np.r_[0, np.tile([1 / 200, 1 / 300], 50)])  # intervalli alterni
    r = Riproduzione(tempi, velocita=1.0)
    r.avvia(0, 0.0)
    indice, _ = r.frame(0.25)
    assert tempi[indice] <= 0.25 < tempi[indice + 1]


def test_fine_e_ripartenza():
    r = Riproduzione(TEMPI, velocita=1.0)
    r.avvia(400, 0.0)
    assert r.frame(10.0) == (479, True) and not r.attiva
    r.avvia(479, 0.0)  # dalla fine si riparte dall'inizio
    assert r.frame(0.0) == (0, False)


def test_ciclo_su_un_tratto():
    r = Riproduzione(TEMPI, velocita=1.0, ciclo=True)
    r.segna_tratto(240, 120)  # segnati al contrario: si ordinano
    assert (r.inizio, r.fine) == (120, 240)
    r.avvia(10, 0.0)  # fuori dal tratto: si parte dal suo inizio
    assert r.frame(0.0) == (120, False)
    # Il tratto dura 0,5 s: dopo 0,6 s si è ricominciato da 0,1 s dopo l'inizio.
    assert r.frame(0.6) == (144, False) and r.attiva


def test_cambio_di_velocita_senza_salti():
    r = Riproduzione(TEMPI, velocita=0.25)
    r.avvia(0, 0.0)
    assert r.frame(1.0) == (60, False)
    r.cambia_velocita(1.0, 60, 1.0)
    assert r.frame(1.0) == (60, False) and r.frame(1.1) == (84, False)
    r.ferma()
    with pytest.raises(RuntimeError):
        r.frame(2.0)
