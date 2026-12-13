"""La libreria delle scene su disco: un file per scena, con un identificativo casuale e mai con il nome; i
file rotti si saltano. Scene inventate."""

import json

import pytest

from tva_core import Piano, ProfiloOttico, Provenienza, Valore
from tva_core.libreria_scene import CameraDellaScena, RiferimentoSalvato, ScenaDellaLibreria
from tva_core.oggetti import OggettoMesso
from tva_io.scene import (
    elenca_la_libreria,
    leggi_dalla_libreria,
    salva_in_libreria,
    togli_dalla_libreria,
)


def _scena(id_scena="a1b2c3", nome="Test 30 m · corsia 4", tipo="blocchi"):
    errore = Valore(0.3, Provenienza.MISURATO_AUTOMATICO)
    profilo = ProfiloOttico(1450.0, 1450.0, 960.0, 540.0, (0.0,) * 5, errore, 1920, 1080, "telefono di prova")
    camera = CameraDellaScena(
        1920, 1080, 0, profilo, "destra", 0.0, {"distanza_m": 6.0, "altezza_m": 1.15},
        {Piano.MOTO: (RiferimentoSalvato("A0", (0.0, 0.0), False, (100.0, 800.0)),
                      RiferimentoSalvato("C", (2.0, 1.0), True, None))},
    )  # fmt: skip
    return ScenaDellaLibreria(
        id_scena, nome, tipo, "2026-12-01T10:00:00", (camera,), {"corsie": 8},
        {"linea": OggettoMesso(posti={"0": (400.0, 820.0)})}, None, 0.0,
    )  # fmt: skip


def test_una_scena_si_scrive_e_si_rilegge_uguale(tmp_path):
    scena = _scena()
    percorso = salva_in_libreria(scena, tmp_path)
    assert percorso.name == "a1b2c3.json" and not list(tmp_path.glob("*.tmp"))
    dentro = json.loads(percorso.read_text(encoding="utf-8"))
    assert dentro["formato"] == "k3iron.tva.scena" and dentro["nome"] == "Test 30 m · corsia 4"
    assert leggi_dalla_libreria("a1b2c3", tmp_path) == scena
    assert scena.con_i_clic is False  # il punto di controllo non è sul video


def test_l_elenco_e_per_nome_e_per_tipo_e_salta_i_file_rotti(tmp_path):
    salva_in_libreria(_scena("b2", "zeta"), tmp_path)
    salva_in_libreria(_scena("a1", "Alfa"), tmp_path)
    salva_in_libreria(_scena("c3", "corsa lanciata", tipo="corsa"), tmp_path)
    (tmp_path / "rotto.json").write_text("{non è json", encoding="utf-8")
    (tmp_path / "altro.json").write_text(json.dumps({"formato": "altro"}), encoding="utf-8")
    assert [s.nome for s in elenca_la_libreria(tmp_path)] == ["Alfa", "corsa lanciata", "zeta"]
    assert [s.nome for s in elenca_la_libreria(tmp_path, tipo="blocchi")] == ["Alfa", "zeta"]
    assert elenca_la_libreria(tmp_path / "non-c-e") == []


def test_si_toglie_e_i_nomi_dei_file_non_escono_dalla_cartella(tmp_path):
    salva_in_libreria(_scena(), tmp_path)
    togli_dalla_libreria("a1b2c3", tmp_path)
    assert elenca_la_libreria(tmp_path) == []
    with pytest.raises(ValueError):
        leggi_dalla_libreria("../fuori", tmp_path)


def test_una_versione_che_non_si_capisce_si_salta(tmp_path):
    salva_in_libreria(_scena(), tmp_path)
    percorso = tmp_path / "a1b2c3.json"
    dati = json.loads(percorso.read_text(encoding="utf-8"))
    percorso.write_text(json.dumps({**dati, "versione": "2.0", "nuovo": 1}), encoding="utf-8")
    assert elenca_la_libreria(tmp_path) == []
    percorso.write_text(json.dumps({**dati, "versione": "1.3", "nuovo": 1}), encoding="utf-8")
    (scena,) = elenca_la_libreria(tmp_path)
    assert scena.campi_sconosciuti == {"nuovo": 1}  # una voce più nuova si tiene, e si riscrive


def test_una_scena_da_fare_tiene_dove_piazzare_la_camera(tmp_path):
    camera = CameraDellaScena(
        1920, 1080, 0, None, "destra", 0.0, {"distanza_m": 7.0, "altezza_m": 1.15},
        {Piano.MOTO: (RiferimentoSalvato("A0", (0.0, 0.0)), RiferimentoSalvato("B0", (4.0, 0.0)))},
        {"avanti_m": 3.6, "girata_gradi": 0.0, "da": "linea", "preparata": "senza video"},
        ((0.0, (0.0, 1.0)), (4.0, ()), (2.0, (0.5,))),
    )  # fmt: skip
    scena = ScenaDellaLibreria("d4", "Da fare: lanciati", "corsa", "2026-12-02T10:00:00", (camera,))
    salva_in_libreria(scena, tmp_path)
    riletta = leggi_dalla_libreria("d4", tmp_path)
    assert riletta == scena and riletta.da_fare and not riletta.con_i_clic and riletta.preparata_senza_video
    assert not _scena().da_fare  # salvata da una prova: ha i clic e non ha una camera da piazzare
