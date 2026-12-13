"""«Come l'ultima volta»: che cosa si ricorda di una scena, come si riprende, e per chi."""

from tva_core import tipo_di_analisi
from tva_core.oggetti import ALTEZZA, INCLINAZIONE
from tva_core.ultima_scena import ScenaRicordata, SceneRicordate, numeri_della_scena, riprendi_la_scena

BLOCCHI, OSTACOLI = tipo_di_analisi("blocchi"), tipo_di_analisi("ostacoli")
ALLIEVI = "fidal2026:allievi:110"

DEI_BLOCCHI = {
    "oggetti": {
        "linea": {"posti": {"video": [200.0, 150.0]}},
        "blocco_davanti": {
            "posti": {"video": [170.0, 151.0]},
            "x_m": -0.54,
            "dimensioni": {INCLINAZIONE: 50.0},
        },
        "blocco_dietro": {"dimensioni": {INCLINAZIONE: 65.0}},
    }
}


def test_di_una_scena_si_ricordano_i_numeri_e_mai_i_clic():
    assert numeri_della_scena(DEI_BLOCCHI) == {
        "oggetti": {
            "blocco_davanti": {"x_m": -0.54, "dimensioni": {INCLINAZIONE: 50.0}},
            "blocco_dietro": {"dimensioni": {INCLINAZIONE: 65.0}},
        }
    }
    # Solo clic: niente da ricordare. La gara e lo zero sono numeri detti.
    assert numeri_della_scena({"oggetti": {"linea": {"posti": {"video": [200.0, 150.0]}}}}) == {}
    # Una dimensione misurata sul video è di quel video, come i clic: non si ricorda.
    misurato = {"oggetti": {"ostacolo_1": {"dal_video": {ALTEZZA: 0.77}, "numero": 3}}}
    assert numeri_della_scena(misurato) == {"oggetti": {"ostacolo_1": {"numero": 3}}}
    assert riprendi_la_scena(misurato, {"oggetti": {"ostacolo_1": {"numero": 3}}}, OSTACOLI) == misurato
    assert numeri_della_scena({}) == {}
    assert numeri_della_scena({"gara": ALLIEVI, "zero_dalla_partenza_m": 0}) == {
        "gara": ALLIEVI,
        "zero_dalla_partenza_m": 0.0,
    }


def test_i_numeri_ripresi_valgono_al_posto_di_quelli_di_adesso_e_i_clic_restano():
    numeri = numeri_della_scena(DEI_BLOCCHI)
    assert riprendi_la_scena({}, numeri, BLOCCHI) == numeri  # su una scena vuota: i numeri e basta
    adesso = {
        "oggetti": {
            "linea": {"posti": {"altro": [10.0, 20.0]}},
            "blocco_davanti": {"posti": {"altro": [30.0, 40.0]}, "x_m": -0.60},
            "blocco_dietro": {"x_m": -0.90, "dimensioni": {INCLINAZIONE: 70.0}},
        }
    }
    assert riprendi_la_scena(adesso, numeri, BLOCCHI) == {
        "oggetti": {
            "linea": {"posti": {"altro": [10.0, 20.0]}},
            "blocco_davanti": {
                "posti": {"altro": [30.0, 40.0]},
                "x_m": -0.54,
                "dimensioni": {INCLINAZIONE: 50.0},
            },
            # Quella volta del blocco dietro si era detta solo l'inclinazione: la distanza resta.
            "blocco_dietro": {"x_m": -0.90, "dimensioni": {INCLINAZIONE: 65.0}},
        }
    }
    assert riprendi_la_scena(adesso, {}, BLOCCHI) == adesso  # niente da riprendere: resta com'è


def test_si_riprende_solo_quello_che_il_tipo_conosce():
    strani = {
        "oggetti": {
            "blocco_davanti": {"x_m": -0.5, "dimensioni": {INCLINAZIONE: 200.0, "colore": 3.0}},
            "ostacolo_1": {"dimensioni": {ALTEZZA: 0.84}},  # la partenza dai blocchi non ha ostacoli
            "trampolino": {"x_m": 2.0},
        },
        "gara": ALLIEVI,
        "zero_dalla_partenza_m": 12.0,
    }
    assert riprendi_la_scena({}, strani, BLOCCHI) == {"oggetti": {"blocco_davanti": {"x_m": -0.5}}}
    assert riprendi_la_scena({}, {"gara": "fidal1950:nessuno:110"}, OSTACOLI) == {}


def test_gli_ostacoli_si_riprendono_in_ordine_e_solo_se_non_ce_ne_sono():
    numeri = {
        "oggetti": {
            "ostacolo_7": {"numero": 4},
            "ostacolo_2": {"numero": 3, "dimensioni": {ALTEZZA: 0.84}},
        },
        "gara": ALLIEVI,
        "zero_dalla_partenza_m": 29.1,
    }
    ripresa = riprendi_la_scena({}, numeri, OSTACOLI)
    assert ripresa == {
        "oggetti": {
            "ostacolo_1": {"numero": 3, "dimensioni": {ALTEZZA: 0.84}},
            "ostacolo_2": {"numero": 4},
        },
        "gara": ALLIEVI,
        "zero_dalla_partenza_m": 29.1,
    }
    assert riprendi_la_scena(ripresa, numeri, OSTACOLI) == ripresa  # un'altra volta non cambia niente
    # Se il coach ne ha già messi, sono i suoi: vengono solo la gara e lo zero.
    messi = {"oggetti": {"ostacolo_1": {"posti": {"video": [100.0, 150.0]}}}, "gara": "fidal2026:cadetti:100"}
    assert riprendi_la_scena(messi, numeri, OSTACOLI) == {
        "oggetti": {"ostacolo_1": {"posti": {"video": [100.0, 150.0]}}},
        "gara": ALLIEVI,
        "zero_dalla_partenza_m": 29.1,
    }


def _ricordata(tipo, atleta, quando, gradi=50.0):
    numeri = {"oggetti": {"blocco_davanti": {"dimensioni": {INCLINAZIONE: gradi}}}}
    return ScenaRicordata(tipo, atleta, quando, numeri)


def test_si_ricorda_una_scena_per_tipo_e_per_atleta():
    di_anna = _ricordata("blocchi", "anna", "2026-11-10T10:00:00")
    di_bea = _ricordata("blocchi", "bea", "2026-11-12T10:00:00", gradi=55.0)
    di_nessuno = _ricordata("blocchi", None, "2026-11-11T10:00:00", gradi=60.0)
    scene = SceneRicordate().con(di_anna).con(di_bea).con(di_nessuno)
    assert scene.scene == (di_anna, di_bea, di_nessuno)

    # Vale quella dello stesso atleta; se non c'è, la più recente di quel tipo.
    assert scene.ultima("blocchi", "anna") == di_anna and scene.ultima("blocchi", "bea") == di_bea
    assert scene.ultima("blocchi", "carla") == di_bea and scene.ultima("blocchi", None) == di_bea
    assert scene.ultima("ostacoli", "anna") is None and SceneRicordate().ultima("blocchi", None) is None

    # Una scena nuova prende il posto di quella dello stesso tipo e dello stesso atleta…
    di_anna_dopo = _ricordata("blocchi", "anna", "2026-11-17T10:00:00", gradi=45.0)
    dopo = scene.con(di_anna_dopo)
    assert dopo.scene == (di_bea, di_nessuno, di_anna_dopo) and dopo.ultima("blocchi", None) == di_anna_dopo
    # …ma con gli stessi numeri resta quella di prima, con la sua data.
    assert scene.con(_ricordata("blocchi", "anna", "2026-11-17T10:00:00")) is scene


def test_le_scene_ricordate_si_scrivono_e_si_rileggono():
    scene = (
        SceneRicordate()
        .con(_ricordata("blocchi", "anna", "2026-11-10T10:00:00"))
        .con(ScenaRicordata("ostacoli", None, "2026-11-12T09:30:00", {"gara": ALLIEVI}))
    )
    scritte = scene.in_dict()
    assert scritte["formato"] == "tva.scene.ricordate" and SceneRicordate.da_dict(scritte) == scene
    assert SceneRicordate.da_dict({}) == SceneRicordate()
    # Un clic finito per sbaglio nel file non si riprende.
    sporca = {"scene": [{"tipo": "blocchi", "quando": "x", "numeri": DEI_BLOCCHI}]}
    assert SceneRicordate.da_dict(sporca).scene[0].numeri == numeri_della_scena(DEI_BLOCCHI)
