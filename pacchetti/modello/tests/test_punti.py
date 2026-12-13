import numpy as np
import pytest

from tva_modello import ESSENZIALI, MARKER, ErroreScambio, Richiesta, prepara
from tva_modello.punti import liscia


def _con(corsa: Richiesta, punti: np.ndarray) -> Richiesta:
    return Richiesta(corsa.tempi_s, corsa.marker, punti, corsa.massa_kg)


def test_punti_completi_restano_tutti_e_collo_e_bacino_si_ricavano(corsa):
    pronti = prepara(corsa)
    assert pronti.note == () and len(pronti.fotogrammi) == len(corsa.tempi_s)
    assert set(pronti.marker) == {*corsa.marker, "Neck", "Hip"}
    assert pronti.marker == tuple(nome for nome in MARKER if nome in pronti.marker)  # nell'ordine del modello
    spalle = corsa.punti_m[:, corsa.marker.index("LShoulder")]
    # Il collo è a metà fra le spalle; la lisciatura sposta di poco un punto che si muove liscio.
    assert pronti.punti_m[:, pronti.marker.index("Neck")] == pytest.approx(spalle, abs=0.004)
    assert np.isfinite(pronti.punti_m).all()


def test_i_buchi_brevi_si_riempiono_e_quelli_lunghi_accorciano_il_tratto(corsa):
    punti = corsa.punti_m.copy()
    ginocchio = corsa.marker.index("RKnee")
    punti[30:40, ginocchio] = np.nan  # 10 fotogrammi a 240 al secondo: 0,04 s
    pronti = prepara(_con(corsa, punti))
    assert (
        len(pronti.fotogrammi) == len(corsa.tempi_s) and "10 punti ricostruiti nei buchi brevi" in pronti.note
    )
    vero = corsa.punti_m[35, ginocchio]
    assert pronti.punti_m[35, pronti.marker.index("RKnee")] == pytest.approx(vero, abs=0.02)  # in linea retta

    punti[60:100, ginocchio] = np.nan  # 0,17 s: troppo per inventarlo
    pronti = prepara(_con(corsa, punti))
    assert (pronti.fotogrammi[0], pronti.fotogrammi[-1]) == (0, 59)  # il tratto più lungo senza buchi
    assert any(nota.startswith("tenuti i fotogrammi da 1 a 60 di 120") for nota in pronti.note)


def test_un_marker_che_si_vede_poco_resta_fuori_se_non_e_essenziale(corsa):
    punti = corsa.punti_m.copy()
    punti[:80, corsa.marker.index("LWrist")] = np.nan  # c'è in un terzo dei fotogrammi
    pronti = prepara(_con(corsa, punti))
    assert "LWrist" not in pronti.marker and len(pronti.fotogrammi) == len(corsa.tempi_s)
    assert "LWrist lasciato fuori: c'è in meno di metà dei fotogrammi" in pronti.note

    punti = corsa.punti_m.copy()
    punti[50:75, corsa.marker.index("RSmallToe")] = np.nan  # c'è quasi sempre, ma con un buco lungo
    pronti = prepara(_con(corsa, punti))
    assert "RSmallToe" not in pronti.marker
    assert "RSmallToe lasciato fuori: nel tratto tenuto ha dei buchi" in pronti.note


def test_senza_i_punti_essenziali_non_si_parte(corsa):
    assert set(ESSENZIALI) <= set(corsa.marker)
    senza = [i for i, nome in enumerate(corsa.marker) if nome != "LKnee"]
    with pytest.raises(ErroreScambio, match="mancano marker che servono: LKnee"):
        prepara(
            Richiesta(corsa.tempi_s, tuple(corsa.marker[i] for i in senza), corsa.punti_m[:, senza], 68.0)
        )
    punti = corsa.punti_m.copy()
    punti[:90, corsa.marker.index("RAnkle")] = np.nan
    with pytest.raises(ErroreScambio, match="RAnkle c'è in meno di metà"):
        prepara(_con(corsa, punti))
    punti = corsa.punti_m.copy()
    punti[4::8, corsa.marker.index("RHip")] = np.nan  # un buco ogni otto fotogrammi: si riempiono tutti
    assert len(prepara(_con(corsa, punti)).fotogrammi) == len(corsa.tempi_s)
    punti[5:115, corsa.marker.index("RHip")] = np.nan
    with pytest.raises(ErroreScambio):
        prepara(_con(corsa, punti))


def test_la_lisciatura_toglie_il_tremolio_e_non_sposta_la_curva():
    t = np.arange(240) / 240
    curva = np.sin(2 * np.pi * 2.25 * t)[:, None]
    rumore = np.random.default_rng(1).normal(0, 0.05, curva.shape)
    lisciata = liscia(curva + rumore, 9)
    assert np.std(lisciata - curva) < 0.5 * np.std(rumore)
    assert int(np.argmax(liscia(curva, 9)[:100])) == int(np.argmax(curva[:100]))  # il picco resta dov'è
    # Chi avanza a velocità costante non viene tirato indietro ai bordi.
    retta = (9.0 * t)[:, None]
    assert liscia(retta, 9) == pytest.approx(retta, abs=1e-9)
    assert np.array_equal(liscia(curva, 1), curva)  # a pochi fotogrammi al secondo non si liscia
