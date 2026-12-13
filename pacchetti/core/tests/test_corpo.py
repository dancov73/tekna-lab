import numpy as np
import pytest

from tva_core.corpo import (
    DA_HALPE26,
    Dubbio,
    riquadro_dei_punti,
    scegli_persona,
    trova_dubbi,
)
from tva_core.derivate import VOCABOLARIO_MANUALE


def _corsa(n=300, taglia=500.0):
    """Punti finti di una corsa vista di lato: il corpo avanza, gambe e braccia oscillano in
    opposizione. Ritorna gli indici dei fotogrammi, le tracce e la taglia."""
    t = np.arange(n) / 240
    fase = 2 * np.pi * t / 0.46
    avanza = 200 + 900 * t
    tracce = {}
    for lato, segno in (("dx", 1.0), ("sx", -1.0)):
        oscilla = segno * np.sin(fase)
        tracce[f"anca {lato}"] = np.column_stack([avanza + 2 * segno, np.full(n, 300.0)])
        tracce[f"ginocchio {lato}"] = np.column_stack([avanza + 70 * oscilla, 400 - 25 * np.abs(oscilla)])
        tracce[f"caviglia {lato}"] = np.column_stack(
            [avanza + 130 * oscilla, 500 - 60 * np.clip(-oscilla, 0, 1)]
        )
        tracce[f"polso {lato}"] = np.column_stack([avanza - 60 * oscilla, 280 + 20 * oscilla])
    return np.arange(n), tracce, np.full(n, taglia)


def test_corrispondenze_con_il_vocabolario():
    assert set(DA_HALPE26.values()) <= set(VOCABOLARIO_MANUALE.punti)
    assert len(set(DA_HALPE26.values())) == len(DA_HALPE26) == 21
    for punto in ("orecchio dx", "spalla sx", "anca dx", "ginocchio sx", "caviglia dx", "metatarso sx"):
        assert punto in DA_HALPE26.values()  # tutti quelli del modello di Dempster


def test_corsa_regolare_senza_dubbi():
    indici, tracce, taglia = _corsa()
    assert trova_dubbi(indici, tracce, taglia) == []
    assert trova_dubbi(indici, tracce, taglia, periodo_s=1 / 240) == []  # guardando anche più in là
    lenta = (indici[::8], {nome: posizioni[::8] for nome, posizioni in tracce.items()}, taglia[::8])
    assert trova_dubbi(np.arange(len(lenta[0])), lenta[1], lenta[2], periodo_s=1 / 30) == []
    assert trova_dubbi(indici[:2], {k: v[:2] for k, v in tracce.items()}, taglia[:2]) == []


def test_gambe_scambiate_per_un_tratto():
    indici, tracce, taglia = _corsa()
    for coppia in ("ginocchio", "caviglia"):  # dal 100 al 139 la rete scambia la gamba destra con la sinistra
        dx, sx = tracce[f"{coppia} dx"].copy(), tracce[f"{coppia} sx"].copy()
        tracce[f"{coppia} dx"][100:140], tracce[f"{coppia} sx"][100:140] = sx[100:140], dx[100:140]
    (dubbio,) = trova_dubbi(indici, tracce, taglia)
    assert dubbio.motivo == "scambio" and set(dubbio.punti) == {"ginocchio", "caviglia"}
    assert (dubbio.primo, dubbio.ultimo) == (100, 139)
    assert dubbio.ampiezza_px > 0.04 * 500
    assert Dubbio.da_dict(dubbio.in_dict()) == Dubbio(
        100, 139, dubbio.punti, "scambio", round(dubbio.ampiezza_px, 1)
    )


def test_scambio_che_non_torna_dura_fino_in_fondo():
    indici, tracce, taglia = _corsa()
    dx, sx = tracce["caviglia dx"].copy(), tracce["caviglia sx"].copy()
    tracce["caviglia dx"][210:], tracce["caviglia sx"][210:] = sx[210:], dx[210:]
    (dubbio,) = trova_dubbi(indici, tracce, taglia)
    assert (dubbio.motivo, dubbio.primo, dubbio.ultimo, dubbio.punti) == ("scambio", 210, 299, ("caviglia",))


def test_un_punto_che_salta_e_torna():
    indici, tracce, taglia = _corsa()
    tracce["polso dx"][50:53] += (90.0, -70.0)  # tre fotogrammi su un altro oggetto
    (dubbio,) = trova_dubbi(indici, tracce, taglia)
    assert (dubbio.motivo, dubbio.punti) == ("salto", ("polso dx",))
    assert (dubbio.primo, dubbio.ultimo) == (50, 52) and dubbio.ampiezza_px == pytest.approx(114, abs=8)


def test_i_buchi_non_sono_dubbi():
    indici, tracce, taglia = _corsa()
    tieni = np.ones(len(indici), dtype=bool)
    tieni[120:150] = False  # trenta fotogrammi non riconosciuti
    tracce = {nome: posizioni[tieni] for nome, posizioni in tracce.items()}
    tracce["polso sx"][40:44] = np.nan  # e un punto non trovato per quattro fotogrammi
    assert trova_dubbi(indici[tieni], tracce, taglia[tieni]) == []


def test_riquadro_e_scelta_della_persona():
    xy = np.array([[100.0, 50.0], [140.0, 60.0], [120.0, 300.0], [90.0, 310.0], [500.0, 500.0]])
    fiducia = np.array([0.9, 0.8, 0.7, 0.9, 0.1])  # l'ultimo è fuori: non conta
    riquadro = riquadro_dei_punti(xy, fiducia)
    assert riquadro == pytest.approx([90 - 5, 50 - 26, 140 + 5, 310 + 26])
    assert riquadro_dei_punti(xy, np.full(5, 0.2)) is None  # atleta perso
    assert riquadro_dei_punti(xy, np.array([0.9, 0.9, 0.9, 0.1, 0.1])) is None  # troppo pochi punti

    persone = np.array([[0, 0, 200, 400, 0.9], [300, 0, 380, 200, 0.95]], dtype=float)
    assert scegli_persona(persone).tolist() == [0, 0, 200, 400]  # la più grande
    semi = np.array([[320.0, 50.0], [350.0, 150.0]])
    assert scegli_persona(persone, semi).tolist() == [300, 0, 380, 200]  # quella con i punti del coach
    assert scegli_persona(persone, np.array([[900.0, 900.0]])).tolist() == [0, 0, 200, 400]
    assert scegli_persona(np.empty((0, 5))) is None


def test_scambio_che_comincia_dove_le_gambe_si_incrociano():
    indici, tracce, taglia = _corsa()
    # Le gambe si incrociano ogni mezzo passo (0,23 s, 55,2 fotogrammi): la rete scambia i lati
    # proprio lì, dove i punti coincidono, e li rimette a posto all'incrocio dopo.
    for coppia in ("ginocchio", "caviglia"):
        dx, sx = tracce[f"{coppia} dx"].copy(), tracce[f"{coppia} sx"].copy()
        tracce[f"{coppia} dx"][111:166], tracce[f"{coppia} sx"][111:166] = sx[111:166], dx[111:166]
    assert trova_dubbi(indici, tracce, taglia) == []  # da un fotogramma all'altro non si vede
    (dubbio,) = trova_dubbi(indici, tracce, taglia, periodo_s=1 / 240)
    assert dubbio.motivo == "scambio" and set(dubbio.punti) == {"ginocchio", "caviglia"}
    # Niente salta: lo si capisce qualche fotogramma dopo, e lo scambio si mette dove i punti erano
    # più vicini, cioè all'incrocio (fra il 110 e il 111, fra il 165 e il 166).
    assert 110 <= dubbio.primo <= 111 and 165 <= dubbio.ultimo <= 166


def test_fra_i_due_gruppi_si_segnala_il_piu_corto():
    indici, tracce, taglia = _corsa()
    # Scambiate dall'inizio al 59: il moto dice solo che al 60 i lati cambiano. Si segnala il pezzo corto.
    dx, sx = tracce["caviglia dx"].copy(), tracce["caviglia sx"].copy()
    tracce["caviglia dx"][:60], tracce["caviglia sx"][:60] = sx[:60], dx[:60]
    (dubbio,) = trova_dubbi(indici, tracce, taglia)
    assert (dubbio.motivo, dubbio.primo, dubbio.ultimo) == ("scambio", 0, 59)


def test_dopo_un_buco_si_ricomincia_da_capo():
    indici, tracce, taglia = _corsa()
    dx, sx = tracce["caviglia dx"].copy(), tracce["caviglia sx"].copy()
    tracce["caviglia dx"][100:140], tracce["caviglia sx"][100:140] = sx[100:140], dx[100:140]
    tieni = np.ones(len(indici), dtype=bool)
    tieni[120:150] = False  # l'atleta perso a metà dello scambio
    tracce = {nome: posizioni[tieni] for nome, posizioni in tracce.items()}
    (dubbio,) = trova_dubbi(indici[tieni], tracce, taglia[tieni])
    assert (dubbio.motivo, dubbio.primo, dubbio.ultimo) == ("scambio", 100, 119)


def _con_il_tremolio(tracce, taglia=500.0, quota=0.006, seme=3):
    """Le stesse tracce con il tremolio di una rete: lo 0,6% dell'altezza dell'atleta, a caso."""
    caso = np.random.default_rng(seme)
    return {nome: p + caso.normal(0, quota * taglia, p.shape) for nome, p in tracce.items()}


def test_il_tremolio_della_rete_non_fa_dubbi():
    indici, tracce, taglia = _corsa(n=1200)
    assert trova_dubbi(indici, _con_il_tremolio(tracce), taglia, periodo_s=1 / 240) == []


def test_lo_scambio_si_trova_anche_in_mezzo_al_tremolio():
    indici, tracce, taglia = _corsa(n=1200)
    for coppia in ("ginocchio", "caviglia"):  # da un incrocio delle gambe a quello dopo
        dx, sx = tracce[f"{coppia} dx"].copy(), tracce[f"{coppia} sx"].copy()
        tracce[f"{coppia} dx"][111:166], tracce[f"{coppia} sx"][111:166] = sx[111:166], dx[111:166]
    (dubbio,) = trova_dubbi(indici, _con_il_tremolio(tracce), taglia, periodo_s=1 / 240)
    assert dubbio.motivo == "scambio" and set(dubbio.punti) == {"ginocchio", "caviglia"}
    assert abs(dubbio.primo - 110) <= 3 and abs(dubbio.ultimo - 165) <= 3


# --------------------------------------------------------------------------- sensori sul corpo


def test_il_sensore_segue_il_suo_segmento():
    from tva_core.corpo import Ancora

    ancora = Ancora("caviglia dx", "metatarso dx", lungo=0.4, fuori=0.25)
    # Il piede in orizzontale, lungo 100: il sensore a 40 dalla caviglia e 25 sopra (y in basso).
    assert ancora.posizione([0.0, 0.0], [100.0, 0.0]).tolist() == [40.0, -25.0]
    # Il piede girato di un quarto di giro e lungo la metà: il sensore gira e si avvicina con lui.
    assert ancora.posizione([0.0, 0.0], [0.0, 50.0]).tolist() == [12.5, 20.0]
    tanti = ancora.posizione(np.zeros((3, 2)), np.array([[100.0, 0.0], [0.0, 50.0], [-10.0, 0.0]]))
    assert tanti.shape == (3, 2) and tanti[2].tolist() == [-4.0, 2.5]
    assert Ancora.da_dict(ancora.in_dict()) == ancora
    assert ancora.descrizione() == "fra caviglia e metatarso dx"
    assert Ancora("anca sx", "anca dx").descrizione() == "fra le due anche"
    assert Ancora("spalla dx", "anca dx").descrizione() == "fra spalla e anca dx"


def test_un_clic_lega_il_sensore_al_segmento_piu_vicino():
    from tva_core.corpo import ancora_piu_vicina

    punti = {
        "spalla dx": (100.0, 100.0), "anca dx": (100.0, 300.0), "ginocchio dx": (130.0, 400.0),
        "caviglia dx": (110.0, 500.0), "metatarso dx": (160.0, 510.0),
        "anca sx": (102.0, 301.0), "spalla sx": (101.0, 99.0),  # il lato lontano, quasi sovrapposto
    }  # fmt: skip
    piede = ancora_piu_vicina((140.0, 495.0), punti)
    assert (piede.a, piede.b) == ("caviglia dx", "metatarso dx")
    assert 0.4 < piede.lungo < 0.7 and piede.fuori > 0  # sul dorso del piede, sopra la linea
    assert np.allclose(piede.posizione(punti["caviglia dx"], punti["metatarso dx"]), (140.0, 495.0))
    # Vicino alle anche: le due anche sovrapposte non dicono da che parte sono girate, vale il tronco.
    sacro = ancora_piu_vicina((92.0, 295.0), punti)
    assert {sacro.a, sacro.b} == {"spalla dx", "anca dx"} or {sacro.a, sacro.b} == {"spalla sx", "anca sx"}
    assert np.allclose(sacro.posizione(punti[sacro.a], punti[sacro.b]), (92.0, 295.0))
    # Sotto il piede vale ancora il piede, non un segmento più lungo che passa lontano.
    assert ancora_piu_vicina((170.0, 530.0), punti).b == "metatarso dx"
    assert ancora_piu_vicina((0.0, 0.0), {"anca dx": (1.0, 1.0)}) is None  # un punto solo: nessun segmento


def test_dove_sta_di_solito_un_sensore():
    from tva_core.corpo import Ancora, ancora_predefinita

    assert ancora_predefinita("piede dx") == Ancora("caviglia dx", "metatarso dx")
    assert ancora_predefinita("imu-piede sx") == Ancora("caviglia sx", "metatarso sx")
    assert ancora_predefinita("piedeSX imu-piedesx") == Ancora(
        "caviglia sx", "metatarso sx"
    )  # come Tekna-Cam Lab
    assert ancora_predefinita("piede destro") == Ancora("caviglia dx", "metatarso dx")
    assert ancora_predefinita("sacro") == Ancora("anca sx", "anca dx")
    assert ancora_predefinita("dorso") == Ancora("spalla sx", "spalla dx")
    assert ancora_predefinita("polso") is None and ancora_predefinita("piede") is None


def test_quando_chiedere_chi_e_l_atleta():
    from tva_core.corpo import da_chiedere

    allenatrice, atleta = [20.0, 10.0, 80.0, 175.0, 0.9], [300.0, 100.0, 520.0, 190.0, 0.5]
    spettatore = [600.0, 20.0, 620.0, 60.0, 0.95]
    assert not da_chiedere(np.empty((0, 5))) and not da_chiedere(np.array([allenatrice]))
    # Un atleta raccolto sui blocchi è più basso dell'allenatrice in piedi, ma è una figura che conta.
    assert da_chiedere(np.array([allenatrice, atleta]))
    # Chi passa lontano sullo sfondo no: non si chiede, vale la figura più grande.
    assert not da_chiedere(np.array([allenatrice, spettatore]))
    assert da_chiedere(np.array([spettatore, allenatrice, atleta]))
    # Un punto già segnato dal coach dentro una delle figure dice chi è: non si chiede.
    assert not da_chiedere(np.array([allenatrice, atleta]), np.array([[400.0, 150.0]]))
    assert da_chiedere(np.array([allenatrice, atleta]), np.array([[700.0, 5.0]]))  # un tap altrove


def test_l_atleta_perso_si_ritrova_solo_vicino_a_dov_era():
    from tva_core.corpo import RIPROVA_FRAME, persona_vicina, riquadro_previsto

    # Dieci pixel a fotogramma verso destra: lo si aspetta dove sarebbe arrivato.
    ultimi = [(n, np.array([100.0 + 10 * n, 50.0, 160.0 + 10 * n, 170.0])) for n in range(4, 8)]
    assert np.allclose(riquadro_previsto(ultimi, 8), [180.0, 50.0, 240.0, 170.0])
    assert np.allclose(riquadro_previsto(ultimi, 12), [220.0, 50.0, 280.0, 170.0])
    # All'indietro vale lo stesso, con i frame che calano.
    indietro = [(n, np.array([100.0 + 10 * n, 50.0, 160.0 + 10 * n, 170.0])) for n in (9, 8, 7)]
    assert np.allclose(riquadro_previsto(indietro, 5), [150.0, 50.0, 210.0, 170.0])
    # Oltre un certo tempo il moto non si prolunga più; con un riquadro solo si resta lì.
    lontano = riquadro_previsto(ultimi, 7 + 10 * RIPROVA_FRAME)
    assert np.allclose(lontano, riquadro_previsto(ultimi, 7 + RIPROVA_FRAME))
    assert np.allclose(riquadro_previsto(ultimi[-1:], 40), ultimi[-1][1])

    previsto = np.array([200.0, 50.0, 260.0, 170.0])  # taglia 120
    qui, accanto = [205.0, 60.0, 270.0, 175.0, 0.6], [330.0, 40.0, 400.0, 180.0, 0.9]
    allenatrice = [20.0, 10.0, 80.0, 175.0, 0.95]
    assert persona_vicina(np.array([allenatrice, qui]), previsto).tolist() == qui[:4]
    assert persona_vicina(np.array([allenatrice]), previsto) is None  # lontana: meglio nessuno
    assert persona_vicina(np.array([allenatrice, accanto]), previsto) is None  # a più di una taglia
    assert persona_vicina(np.empty((0, 5)), previsto) is None
