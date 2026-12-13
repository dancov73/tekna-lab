"""Gli oggetti della scena: dove stanno in una camera, quanto distano dalla linea, come si disegnano."""

import numpy as np
import pytest

from tva_core import (
    ALTEZZE_DI_GARA,
    FORME,
    GARE_A_OSTACOLI,
    LINEA,
    Calibrazione,
    OggettoMesso,
    Piano,
    RicettaCalibrazione,
    RiferimentoTraccia,
    contorno,
    contorno_sul_video,
    gara_a_ostacoli,
    oggetti_della_scena,
    oggetti_nel_video,
    quale_ripetuto,
    solido,
    tipo_di_analisi,
    uno_dei_ripetuti,
)
from tva_core.oggetti import (
    ALTEZZA,
    ALTEZZA_DELLA_LINEA_M,
    BASE_DELL_OSTACOLO_M,
    INCLINAZIONE,
    LARGHEZZA_DELL_OSTACOLO_M,
    LARGHEZZA_DELLA_LINEA_M,
    LARGHEZZA_DELLA_PEDANA_M,
    LUNGHEZZA_DELLA_LINEA_M,
    LUNGHEZZA_DELLA_PEDANA_M,
    altezza_dell_ostacolo,
    dimensione_dalla_maniglia,
    maniglia,
)

VIDEO = RiferimentoTraccia("cam", "video")
BLOCCHI = tipo_di_analisi("blocchi").oggetti
# 200 pixel per metro, y in su: il pixel (400, 600) è l'origine del piano della corsa.
OMOGRAFIA = np.array([[1 / 200, 0.0, -2.0], [0.0, -1 / 200, 3.0], [0.0, 0.0, 1.0]])
CALIBRAZIONE = Calibrazione(RicettaCalibrazione(VIDEO, Piano.MOTO, ()), OMOGRAFIA, {}, {}, False, None)


def _pixel(x_m: float, y_m: float) -> tuple[float, float]:
    return 400 + 200 * x_m, 600 - 200 * y_m


def _per_chiave(messi, calibrazione=CALIBRAZIONE, camera="cam"):
    return {o.chiave: o for o in oggetti_nel_video(BLOCCHI, messi, camera, calibrazione)}


def test_la_partenza_dai_blocchi_chiede_la_linea_e_i_due_blocchi():
    assert [o.chiave for o in BLOCCHI] == [LINEA, "blocco_davanti", "blocco_dietro"]
    assert [o.forma for o in BLOCCHI] == ["linea", "blocco", "blocco"]
    assert all(o.forma in FORME and o.dove for o in BLOCCHI)
    assert [o.prima_della_linea for o in BLOCCHI] == [False, True, True]
    assert tipo_di_analisi("corsa").oggetti == ()  # per ora solo i blocchi hanno oggetti


def test_senza_niente_di_detto_nessun_oggetto_e_messo():
    oggetti = _per_chiave({})
    assert not any(o.messo for o in oggetti.values())
    assert all(o.posto is None and o.x_m is None and o.dalla_linea_m is None for o in oggetti.values())


def test_dai_clic_la_distanza_si_misura_sul_video_con_la_calibrazione():
    messi = {
        LINEA: OggettoMesso({"cam": _pixel(1.0, 0.0)}),
        "blocco_davanti": OggettoMesso({"cam": _pixel(0.48, 0.0)}),
        "blocco_dietro": OggettoMesso({"cam": _pixel(0.20, 0.0)}),
    }
    oggetti = _per_chiave(messi)
    assert oggetti[LINEA].x_m == 0.0 and oggetti[LINEA].nel_piano == pytest.approx((1.0, 0.0))
    davanti, dietro = oggetti["blocco_davanti"], oggetti["blocco_dietro"]
    assert davanti.x_m == pytest.approx(-0.52) and davanti.dalla_linea_m == pytest.approx(0.52)
    assert dietro.dalla_linea_m == pytest.approx(0.80)
    assert not davanti.scritta and not davanti.dal_numero  # misurata sul video, dal clic
    assert davanti.posto == pytest.approx(_pixel(0.48, 0.0))


def test_un_numero_scritto_vale_piu_del_clic():
    messi = {
        LINEA: OggettoMesso({"cam": _pixel(1.0, 0.05)}),
        "blocco_davanti": OggettoMesso({"cam": _pixel(0.40, 0.0)}, x_m=-0.52),
    }
    davanti = _per_chiave(messi)["blocco_davanti"]
    assert davanti.scritta and davanti.dal_numero and davanti.dalla_linea_m == pytest.approx(0.52)
    # Sta dove dice il numero, all'altezza della linea: non dove si è fatto clic.
    assert davanti.nel_piano == pytest.approx((0.48, 0.05))
    assert davanti.posto == pytest.approx(_pixel(0.48, 0.05))
    # Quello che dice il clic resta da parte, per confrontarlo con il numero.
    assert davanti.dal_clic_m == pytest.approx(-0.60)


def test_senza_calibrazione_vale_il_clic_e_i_metri_solo_se_scritti():
    messi = {
        LINEA: OggettoMesso({"cam": (700.0, 600.0)}),
        "blocco_davanti": OggettoMesso({"cam": (590.0, 600.0)}),
        "blocco_dietro": OggettoMesso({"cam": (540.0, 600.0)}, x_m=-0.80),
    }
    oggetti = _per_chiave(messi, calibrazione=None)
    assert oggetti["blocco_davanti"].posto == (590.0, 600.0) and oggetti["blocco_davanti"].x_m is None
    assert oggetti["blocco_davanti"].messo and oggetti["blocco_davanti"].nel_piano is None
    dietro = oggetti["blocco_dietro"]
    assert dietro.posto == (540.0, 600.0) and not dietro.dal_numero  # disegnato dov'è il clic
    assert dietro.scritta and dietro.dalla_linea_m == pytest.approx(0.80)


def test_un_numero_senza_la_linea_si_sa_ma_non_si_disegna():
    dietro = _per_chiave({"blocco_dietro": OggettoMesso(x_m=-0.80)})["blocco_dietro"]
    assert dietro.messo and dietro.posto is None and dietro.dalla_linea_m == pytest.approx(0.80)


def test_i_clic_sono_di_una_camera():
    messi = {LINEA: OggettoMesso({"cam": _pixel(1.0, 0.0)}), "blocco_davanti": OggettoMesso(x_m=-0.5)}
    altra = _per_chiave(messi, camera="altra")
    assert altra[LINEA].posto is None and not altra[LINEA].messo
    assert altra["blocco_davanti"].posto is None and altra["blocco_davanti"].x_m == -0.5


def test_la_distanza_di_un_oggetto_sulla_linea_non_e_mai_meno_zero():
    messi = {LINEA: OggettoMesso({"cam": _pixel(1.0, 0.0)}), "blocco_davanti": OggettoMesso(x_m=0.0)}
    assert f"{_per_chiave(messi)['blocco_davanti'].dalla_linea_m:.2f}" == "0.00"


def test_il_blocco_si_disegna_con_la_sua_inclinazione_e_la_linea_in_verticale():
    linea = contorno("linea", {})
    assert linea.tolist() == [[0.0, 0.0], [0.0, ALTEZZA_DELLA_LINEA_M]]
    blocco = contorno("blocco", {INCLINAZIONE: 60.0})
    assert blocco[0].tolist() == blocco[-1].tolist() == [0.0, 0.0]  # chiuso, dal punto in cui tocca terra
    cima = blocco[1]
    assert cima[0] < 0 < cima[1]  # la pedana sale all'indietro
    assert np.hypot(*cima) == pytest.approx(LUNGHEZZA_DELLA_PEDANA_M)
    assert np.degrees(np.arctan2(cima[1], -cima[0])) == pytest.approx(60.0)
    # Non detta, si disegna con il valore per disegnare: non è una misura.
    predefinita = FORME["blocco"].dimensione(INCLINAZIONE).per_disegnare
    cima = contorno("blocco", {})[1]
    assert np.degrees(np.arctan2(cima[1], -cima[0])) == pytest.approx(predefinita)


def test_il_contorno_va_sul_video_con_la_calibrazione():
    messi = {
        LINEA: OggettoMesso({"cam": _pixel(1.0, 0.0)}),
        "blocco_davanti": OggettoMesso({"cam": _pixel(0.48, 0.0)}, dimensioni={INCLINAZIONE: 90.0}),
    }
    oggetti = _per_chiave(messi)
    linea = contorno_sul_video(oggetti[LINEA], CALIBRAZIONE)
    assert linea[0] == pytest.approx(_pixel(1.0, 0.0))
    assert linea[-1] == pytest.approx(_pixel(1.0, ALTEZZA_DELLA_LINEA_M))
    blocco = contorno_sul_video(oggetti["blocco_davanti"], CALIBRAZIONE)
    assert blocco[0] == pytest.approx(_pixel(0.48, 0.0)) and blocco[-1] == pytest.approx(blocco[0])
    # A 90 gradi la pedana è dritta: la sua cima sta sopra il punto in cui tocca terra.
    assert blocco[:, 1].min() == pytest.approx(_pixel(0.48, LUNGHEZZA_DELLA_PEDANA_M)[1])
    assert contorno_sul_video(oggetti[LINEA], None) is None
    assert contorno_sul_video(oggetti["blocco_dietro"], CALIBRAZIONE) is None  # non è messo


def test_quello_che_si_e_detto_di_un_oggetto_va_e_torna_dal_file():
    messo = OggettoMesso({"cam": (590.5, 600.0)}, x_m=-0.52, dimensioni={INCLINAZIONE: 50.0})
    dati = messo.in_dict()
    assert dati == {"posti": {"cam": [590.5, 600.0]}, "x_m": -0.52, "dimensioni": {INCLINAZIONE: 50.0}}
    assert OggettoMesso.da_dict(dati) == messo
    assert OggettoMesso().vuoto and OggettoMesso().in_dict() == {}
    assert OggettoMesso.da_dict({}) == OggettoMesso()
    assert not OggettoMesso(x_m=0.0).vuoto


def test_nello_spazio_il_blocco_e_un_cuneo_e_la_linea_una_striscia_a_terra():
    blocco = solido("blocco", {INCLINAZIONE: 60.0})
    assert blocco.triangoli.shape == (8, 3, 3) and blocco.spigoli.shape == (9, 2, 3)
    punti = blocco.triangoli.reshape(-1, 3)
    # Il fianco è il contorno sul piano della corsa; di lato è largo quanto la pedana.
    assert punti[:, 0].min() == pytest.approx(-LUNGHEZZA_DELLA_PEDANA_M * np.cos(np.radians(60)))
    assert punti[:, 0].max() == 0.0 and punti[:, 1].min() == 0.0
    assert punti[:, 1].max() == pytest.approx(LUNGHEZZA_DELLA_PEDANA_M * np.sin(np.radians(60)))
    assert (
        punti[:, 2].min() == -LARGHEZZA_DELLA_PEDANA_M / 2
        and punti[:, 2].max() == LARGHEZZA_DELLA_PEDANA_M / 2
    )
    # È chiuso: ogni spigolo del cuneo sta fra due facce.
    lati = {}
    for triangolo in blocco.triangoli:
        for a, b in ((0, 1), (1, 2), (2, 0)):
            capi = frozenset((tuple(triangolo[a]), tuple(triangolo[b])))
            lati[capi] = lati.get(capi, 0) + 1
    assert set(lati.values()) == {2}

    linea = solido("linea", {})
    assert linea.triangoli.shape == (2, 3, 3) and linea.spigoli.shape == (4, 2, 3)
    punti = linea.triangoli.reshape(-1, 3)
    assert set(punti[:, 1]) == {0.0}  # a terra
    assert (punti[:, 0].min(), punti[:, 0].max()) == (0.0, LARGHEZZA_DELLA_LINEA_M)  # dal bordo, in avanti
    assert punti[:, 2].max() - punti[:, 2].min() == pytest.approx(LUNGHEZZA_DELLA_LINEA_M)


# --------------------------------------------------------------------------- gli ostacoli


def test_la_tabella_delle_gare_e_quella_delle_norme():
    assert len(GARE_A_OSTACOLI) == 42 and len({g.chiave for g in GARE_A_OSTACOLI}) == 42
    assert ALTEZZE_DI_GARA == (0.50, 0.60, 0.76, 0.84, 0.91, 1.00, 1.06)
    allievi = gara_a_ostacoli("fidal2026:allievi:110")
    assert allievi.nome == "Allievi · 110 hs" and allievi.ostacoli == 10 and allievi.altezza_m == 0.91
    assert (allievi.al_primo_m, allievi.fra_m, allievi.all_arrivo_m) == (13.72, 9.14, 14.02)
    assert allievi.dalla_partenza_m(1) == 13.72 and allievi.dalla_partenza_m(3) == 32.00
    assert allievi.dalla_partenza_m(11) is None and allievi.dalla_partenza_m(0) is None
    assert gara_a_ostacoli(None) is None and gara_a_ostacoli("fidal2031:allievi:110") is None
    # In ogni gara la partenza, gli ostacoli e l'arrivo fanno la distanza della gara.
    for gara in GARE_A_OSTACOLI:
        in_tutto = gara.al_primo_m + (gara.ostacoli - 1) * gara.fra_m + gara.all_arrivo_m
        assert in_tutto == pytest.approx(gara.metri, abs=0.011), gara.nome


def test_gli_ostacoli_sono_quanti_se_ne_mettono():
    ostacoli = tipo_di_analisi("ostacoli")
    assert ostacoli.oggetti == () and ostacoli.ripetuto.forma == "ostacolo"
    assert oggetti_della_scena(ostacoli, {}) == () and oggetti_della_scena(None, {}) == ()
    messi = {"ostacolo_2": OggettoMesso({"cam": (10.0, 20.0)}), "ostacolo_1": OggettoMesso(numero=3)}
    della_scena = oggetti_della_scena(ostacoli, {**messi, "blocco_davanti": OggettoMesso(x_m=-0.5)})
    assert [o.chiave for o in della_scena] == ["ostacolo_1", "ostacolo_2"]  # in ordine, e solo i suoi
    assert [o.nome for o in della_scena] == ["ostacolo 1", "ostacolo 2"]
    assert uno_dei_ripetuti(ostacoli.ripetuto, 7).dove == ostacoli.ripetuto.dove
    assert quale_ripetuto(ostacoli.ripetuto, "ostacolo_12") == 12
    assert quale_ripetuto(ostacoli.ripetuto, "ostacolo_x") is None
    assert (
        quale_ripetuto(ostacoli.ripetuto, "blocco_1") is None and quale_ripetuto(None, "ostacolo_1") is None
    )
    # I blocchi non hanno oggetti che si ripetono: i loro tre restano tre.
    assert len(oggetti_della_scena(tipo_di_analisi("blocchi"), {"ostacolo_1": OggettoMesso(numero=1)})) == 3


def test_l_altezza_dell_ostacolo_viene_dalla_gara_finche_non_la_si_scrive():
    ostacoli = tipo_di_analisi("ostacoli")
    messi = {
        "ostacolo_1": OggettoMesso({"cam": _pixel(2.0, 0.0)}, numero=3),
        "ostacolo_2": OggettoMesso({"cam": _pixel(4.0, 0.0)}, dimensioni={ALTEZZA: 0.80}),
    }
    della_scena = oggetti_della_scena(ostacoli, messi)
    senza = {o.chiave: o for o in oggetti_nel_video(della_scena, messi, "cam", CALIBRAZIONE)}
    assert senza["ostacolo_1"].dimensioni == {} and senza["ostacolo_1"].numero == 3
    assert altezza_dell_ostacolo(senza["ostacolo_1"].dimensioni) == 0.84  # per disegnarlo, non una misura
    assert senza["ostacolo_1"].x_m is None  # non c'è una linea da cui contare

    di_gara = {"ostacolo": {ALTEZZA: 0.91}}
    con = {o.chiave: o for o in oggetti_nel_video(della_scena, messi, "cam", CALIBRAZIONE, di_gara)}
    assert con["ostacolo_1"].dimensioni == {ALTEZZA: 0.91} and con["ostacolo_1"].della_gara == {ALTEZZA}
    assert con["ostacolo_2"].dimensioni == {ALTEZZA: 0.80} and con["ostacolo_2"].della_gara == frozenset()
    assert OggettoMesso.da_dict(messi["ostacolo_1"].in_dict()) == messi["ostacolo_1"]


def test_l_ostacolo_di_fianco_e_nello_spazio():
    di_fianco = contorno("ostacolo", {ALTEZZA: 0.91})
    # Il piede va all'indietro, verso chi arriva; il montante sale fino alla cima.
    assert di_fianco.tolist() == [[-BASE_DELL_OSTACOLO_M, 0.0], [0.0, 0.0], [0.0, 0.91]]
    nello_spazio = solido("ostacolo", {ALTEZZA: 0.91})
    punti = nello_spazio.triangoli.reshape(-1, 3)
    assert nello_spazio.triangoli.shape == (5 * 12, 3, 3)  # due piedi, due montanti e la sbarra
    assert (punti[:, 0].min(), punti[:, 0].max()) == (-BASE_DELL_OSTACOLO_M, 0.0)
    assert (punti[:, 1].min(), punti[:, 1].max()) == (0.0, 0.91)
    assert punti[:, 2].max() - punti[:, 2].min() == pytest.approx(LARGHEZZA_DELL_OSTACOLO_M)
    # I bordi: per ogni lato il piede, il montante e il capo della sbarra; poi la sbarra, sopra e sotto.
    assert nello_spazio.spigoli.shape == (8, 2, 3)
    in_cima = nello_spazio.spigoli[(nello_spazio.spigoli[:, :, 1] == 0.91).all(axis=1)]
    assert len(in_cima) == 1 and abs(in_cima[0, 0, 2] - in_cima[0, 1, 2]) == pytest.approx(1.20)


def test_un_ostacolo_sta_dove_dice_la_gara_se_la_calibrazione_conta_dalla_partenza():
    ostacoli = tipo_di_analisi("ostacoli")
    # Il terzo ostacolo degli Allievi sta a 32 m; lo zero della calibrazione è a 30 m dalla partenza.
    messi = {"ostacolo_1": OggettoMesso({"cam": _pixel(1.9, 0.0)}, x_m=32.0, numero=3)}
    della_scena = oggetti_della_scena(ostacoli, messi)
    (senza,) = oggetti_nel_video(della_scena, messi, "cam", CALIBRAZIONE)
    assert not senza.dal_numero and senza.posto == pytest.approx(_pixel(1.9, 0.0))  # senza origine: il clic
    (con,) = oggetti_nel_video(della_scena, messi, "cam", CALIBRAZIONE, origine=(-30.0, 0.0))
    assert con.dal_numero and con.nel_piano == pytest.approx((2.0, 0.0))
    assert con.posto == pytest.approx(_pixel(2.0, 0.0)) and con.x_m == 32.0
    assert con.dal_clic_m == pytest.approx(31.9)  # quello che dice il clic, da mettere accanto
    # Senza calibrazione l'origine non serve a niente: resta il clic.
    (cieco,) = oggetti_nel_video(della_scena, messi, "cam", None, origine=(-30.0, 0.0))
    assert not cieco.dal_numero and cieco.posto == pytest.approx(_pixel(1.9, 0.0))


def test_una_dimensione_misurata_sul_video_vale_meno_di_quella_detta_e_piu_di_quella_della_gara():
    ostacoli = tipo_di_analisi("ostacoli")
    messi = {
        "ostacolo_1": OggettoMesso({"cam": _pixel(2.0, 0.0)}, dal_video={ALTEZZA: 0.77}),
        "ostacolo_2": OggettoMesso(
            {"cam": _pixel(4.0, 0.0)}, dimensioni={ALTEZZA: 0.80}, dal_video={ALTEZZA: 0.77}
        ),
        "ostacolo_3": OggettoMesso({"cam": _pixel(6.0, 0.0)}, dal_video={"colore": 3.0}),
    }
    della_scena = oggetti_della_scena(ostacoli, messi)
    di_gara = {"ostacolo": {ALTEZZA: 0.91}}
    risolti = {o.chiave: o for o in oggetti_nel_video(della_scena, messi, "cam", CALIBRAZIONE, di_gara)}
    primo, secondo, terzo = (risolti[f"ostacolo_{n}"] for n in (1, 2, 3))
    assert primo.dimensioni == {ALTEZZA: 0.77} and primo.dal_video == {ALTEZZA}
    assert primo.della_gara == frozenset()  # quello che si misura su questo ostacolo vale più della gara
    assert secondo.dimensioni == {ALTEZZA: 0.80} and secondo.dal_video == frozenset()  # detta: vale lei
    assert terzo.dimensioni == {ALTEZZA: 0.91} and terzo.della_gara == {ALTEZZA}  # non è una sua dimensione

    # Va e torna dal file; e un oggetto di cui c'è solo una misura non è vuoto.
    dati = messi["ostacolo_2"].in_dict()
    assert dati["dal_video"] == {ALTEZZA: 0.77} and OggettoMesso.da_dict(dati) == messi["ostacolo_2"]
    assert not OggettoMesso(dal_video={ALTEZZA: 0.77}).vuoto


def test_la_maniglia_sta_in_cima_all_ostacolo_e_in_cima_alla_pedana_del_blocco():
    assert maniglia("ostacolo", {ALTEZZA: 0.91}) == (ALTEZZA, (0.0, 0.91))
    assert maniglia("ostacolo", {}) == (ALTEZZA, (0.0, 0.84))  # non detta: dove si disegna
    chiave, (avanti, in_alto) = maniglia("blocco", {INCLINAZIONE: 60.0})
    assert chiave == INCLINAZIONE
    assert (avanti, in_alto) == pytest.approx(
        (-LUNGHEZZA_DELLA_PEDANA_M * 0.5, LUNGHEZZA_DELLA_PEDANA_M * np.sin(np.radians(60)))
    )
    assert maniglia("linea", {}) is None and maniglia("asse", {}) is None


def test_dalla_maniglia_viene_la_dimensione_nei_suoi_limiti_e_con_il_suo_passo():
    assert dimensione_dalla_maniglia("ostacolo", 0.03, 0.764) == (ALTEZZA, 0.76)  # al centimetro
    assert dimensione_dalla_maniglia("ostacolo", 0.0, 2.0) == (ALTEZZA, 1.30)
    assert dimensione_dalla_maniglia("ostacolo", 0.0, -0.5) == (ALTEZZA, 0.20)
    # Il blocco: l'angolo da terra della pedana, che sale all'indietro; al grado.
    assert dimensione_dalla_maniglia("blocco", -0.1, 0.1) == (INCLINAZIONE, 45.0)
    assert dimensione_dalla_maniglia("blocco", -0.1, 0.12) == (INCLINAZIONE, 50.0)
    assert dimensione_dalla_maniglia("blocco", 0.1, 0.1) == (INCLINAZIONE, 90.0)  # oltre la verticale
    assert dimensione_dalla_maniglia("blocco", -0.2, 0.0) == (INCLINAZIONE, 10.0)
    # Dove sta la maniglia di una dimensione, da lì torna quella dimensione.
    for gradi in (10.0, 37.0, 65.0, 90.0):
        assert dimensione_dalla_maniglia("blocco", *maniglia("blocco", {INCLINAZIONE: gradi})[1]) == (
            INCLINAZIONE,
            gradi,
        )
    assert dimensione_dalla_maniglia("linea", 0.0, 1.0) is None
