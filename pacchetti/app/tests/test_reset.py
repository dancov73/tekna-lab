"""Il reset dei sensori nel controllo: il fermo trovato da solo e quello dato dal coach, l'inclinazione
accanto a quella del video, la barretta, la corsia, l'accelerazione con l'avanti giusto."""

import importlib.util
import math
from pathlib import Path

import numpy as np
import pytest

from tva_app.controllo import (
    PREFISSO_IMU,
    STATO_A_MANO,
    STATO_ALLINEATO,
    STATO_INCERTO,
    STATO_MANCA,
    Analisi,
)
from tva_app.storia import Storia
from tva_io import importa_segnale, leggi_anteprima, proponi_mappa

_spec = importlib.util.spec_from_file_location("finti_app_reset", Path(__file__).with_name("conftest.py"))
finti = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(finti)


@pytest.fixture
def scena(tmp_path):
    return finti.scena_del_tronco(tmp_path)


def test_il_sensore_si_allinea_da_solo_sul_fermo_in_piedi(scena):
    analisi, id_sorgente = scena.analisi, scena.id_sorgente
    chi = f"{PREFISSO_IMU}{id_sorgente}"
    assert analisi.si_puo_allineare(id_sorgente) and analisi.reset_scelto is None
    primo_frame = int(analisi.video.tempi_ns[0])
    fermo = analisi.fermo_dei_sensori()
    # In piedi, non più tardi quando aspetta piegato.
    assert (fermo[0] - primo_frame) / 1e9 == pytest.approx(1.1, abs=0.3)
    assert (fermo[1] - primo_frame) / 1e9 == pytest.approx(2.5, abs=0.3)
    assert analisi.indice_del_fermo() == pytest.approx(scena.frame(1.8), abs=6)

    stato = analisi.allineamento_del_sensore(id_sorgente)
    assert stato.stato == STATO_ALLINEATO and stato.motivi == () and stato.fermo and not stato.scelto
    assert stato.fermo_s == pytest.approx((1.1, 2.5), abs=0.3)
    assert "il lato dal" in stato.descrizione and "storto di" in stato.descrizione
    assert analisi.allineamento_del_sensore(id_sorgente) is stato  # una volta sola, finché non cambia niente
    assert analisi.allineamento_del_sensore("non c'è") is None

    # Allineato, può mostrare inclinazione e rotazione; di acceso, da solo, non c'è niente.
    assert analisi.frecce_possibili(chi) == ("v", "a", "imu", "inc", "rot")
    assert analisi.frecce_accese() == {} and analisi.corsie_dei_vettori() == []
    assert analisi.frecce_nel_frame(scena.frame(4.0)) == []  # la barretta non è una freccia

    # Piegato in attesa (4 s): 45° in avanti, per il sensore e per il video.
    quattro = scena.frame(4.0)
    inclinazione = analisi.inclinazione_del_sensore(id_sorgente, quattro)
    assert inclinazione.in_avanti == pytest.approx(45.0, abs=1.5)
    assert inclinazione.dal_video == pytest.approx(45.0, abs=1.5) and inclinazione.segmento == "tronco"
    assert abs(inclinazione.di_lato) < 1.5 and abs(inclinazione.rotazione) < 2.0
    assert analisi.valori_delle_frecce(chi, quattro)["inc"] == "45° in avanti"
    assert analisi.valori_delle_frecce(chi, quattro)["rot"].endswith("°/s")
    in_piedi = analisi.inclinazione_del_sensore(id_sorgente, scena.frame(1.8))
    assert in_piedi.in_avanti == pytest.approx(0, abs=1) and in_piedi.dal_video == pytest.approx(0, abs=1)
    # In corsa segue il tronco, fotogramma per fotogramma.
    for secondi in (5.5, 6.5, 8.0):
        indice = scena.frame(secondi)
        assert analisi.inclinazione_del_sensore(id_sorgente, indice).in_avanti == pytest.approx(
            scena.piega[indice], abs=2.0
        )

    # La barretta c'è da sola, parallela al tronco: da anca a spalla, nel frame (le y vanno in basso).
    (barretta,) = analisi.barrette_nel_frame(quattro)
    assert barretta.chi == chi and not barretta.incerta and barretta.gradi == pytest.approx(45.0, abs=1.5)
    assert barretta.testo == ""  # i gradi accanto solo con l'inclinazione accesa
    assert (barretta.dx, barretta.dy) == pytest.approx(
        (math.sin(math.radians(45)), -math.cos(math.radians(45))), abs=0.03
    )
    assert (barretta.x, barretta.y) == pytest.approx((120.5, 130.0), abs=0.1)  # fra le due anche
    analisi.accendi_freccia(chi, "inc")
    assert analisi.barrette_nel_frame(quattro)[0].testo == "45°"
    analisi.imposta_numeri_sulle_frecce(False)
    assert analisi.barrette_nel_frame(quattro)[0].testo == ""

    # L'accelerazione del sensore ha l'avanti giusto: 3 m/s² fra 5 e 7 s, niente in alto.
    analisi.accendi_freccia(chi, "imu")
    assert analisi.frecce_accese() == {chi: ("imu", "inc")}
    vettore = analisi.vettore_imu(id_sorgente, scena.frame(6.0))
    assert vettore.avanti == pytest.approx(3.0, abs=0.15) and abs(vettore.su) < 0.15
    assert abs(analisi.vettore_imu(id_sorgente, quattro).avanti) < 0.1


def test_la_corsia_dell_inclinazione_ha_il_sensore_e_il_video(scena):
    analisi, id_sorgente = scena.analisi, scena.id_sorgente
    chi = f"{PREFISSO_IMU}{id_sorgente}"
    analisi.accendi_freccia(chi, "inc")
    (corsia,) = analisi.corsie_dei_vettori()
    assert corsia.titolo == "IMU imu-sacro · inclinazione" and corsia.unita == "°" and corsia.con_segno
    assert corsia.fermo_s == pytest.approx((1.1, 2.5), abs=0.3)
    sensore, video = corsia.curve
    assert (sensore.tipo, sensore.nome) == ("inc", "dal sensore")
    assert (video.tipo, video.nome) == ("inc_video", "dal video (tronco)")
    assert len(sensore.tempi_s) == 1800 and len(video.tempi_s) == 270
    assert np.interp(4.0, sensore.tempi_s, sensore.valori) == pytest.approx(45.0, abs=1.5)
    assert np.interp(4.0, video.tempi_s, video.valori) == pytest.approx(45.0, abs=1.5)
    assert float(np.max(np.abs(np.interp(video.tempi_s, sensore.tempi_s, sensore.valori) - video.valori))) < 3

    analisi.accendi_freccia(chi, "rot")
    _, rotazione = analisi.corsie_dei_vettori()
    assert rotazione.titolo.endswith("rotazione") and rotazione.unita == "°/s" and rotazione.con_segno
    del_sensore, del_video = rotazione.curve
    # Mentre si china (2,6-3,3 s) gira in avanti, per tutti e due; in mezzo a più di 60 °/s.
    assert np.interp(2.95, del_sensore.tempi_s, del_sensore.valori) == pytest.approx(96, abs=10)
    assert np.interp(2.95, del_video.tempi_s, np.nan_to_num(del_video.valori)) > 60
    analisi.accendi_freccia(chi, "inc", False)
    analisi.accendi_freccia(chi, "rot", False)
    assert analisi.corsie_dei_vettori() == [] and len(analisi.barrette_nel_frame(120)) == 1


def test_azzera_qui_sposta_il_fermo_e_torna_indietro(scena, tmp_path):
    analisi, id_sorgente = scena.analisi, scena.id_sorgente
    storia = Storia(analisi)
    # Il coach azzera mentre l'atleta aspetta piegato: fermo sì, in piedi no.
    analisi.vai(scena.frame(4.0))
    assert analisi.azzera_qui() == {id_sorgente: True}
    assert storia.registra() and analisi.reset_scelto is not None
    stato = analisi.allineamento_del_sensore(id_sorgente)
    assert stato.scelto and stato.fermo_s == pytest.approx((3.5, 4.5), abs=0.05)
    assert analisi.inclinazione_del_sensore(id_sorgente).in_avanti == pytest.approx(0.0, abs=1.0)
    # …e il programma se ne accorge: correndo, il tronco risulta piegato all'indietro.
    assert stato.stato == STATO_INCERTO
    assert any("piegato all'indietro" in motivo and "in piedi?" in motivo for motivo in stato.motivi)
    assert analisi.barrette_nel_frame()[0].incerta
    # La barretta resta sul tronco: riparte da com'era il tronco nel nuovo fermo.
    (barretta,) = analisi.barrette_nel_frame(scena.frame(1.8))
    assert (barretta.dx, barretta.dy) == pytest.approx((0.0, -1.0), abs=0.03)
    assert barretta.gradi == pytest.approx(-45.0, abs=1.5)

    # In un momento in cui si muove (si sta chinando) il reset non lo prende.
    analisi.vai(scena.frame(2.95))
    assert analisi.azzera_qui() == {id_sorgente: False}
    stato = analisi.allineamento_del_sensore(id_sorgente)
    assert stato.stato == STATO_MANCA and "si muove" in stato.descrizione and not stato.fermo
    chi = f"{PREFISSO_IMU}{id_sorgente}"
    assert analisi.frecce_possibili(chi) == ("v", "a", "imu") and analisi.barrette_nel_frame() == []
    assert analisi.inclinazione_del_sensore(id_sorgente) is None

    # Si salva e si riapre com'era; «da solo» e Ctrl+Z tornano al fermo trovato dal programma.
    analisi.vai(scena.frame(4.0))
    analisi.azzera_qui()
    percorso = analisi.salva(tmp_path / "s.tva.json")
    riaperta = Analisi.da_file_sessione(percorso, cartella_cache=tmp_path / "cache")
    assert riaperta.reset_scelto == analisi.reset_scelto
    assert riaperta.allineamento_del_sensore(id_sorgente).stato == STATO_INCERTO
    analisi.fermo_da_solo()
    assert storia.registra() and analisi.reset_scelto is None
    assert analisi.allineamento_del_sensore(id_sorgente).stato == STATO_ALLINEATO
    assert storia.annulla() and analisi.reset_scelto is not None  # di nuovo il reset del coach
    assert storia.annulla() and analisi.reset_scelto is None  # e poi com'era all'inizio
    assert analisi.allineamento_del_sensore(id_sorgente).stato == STATO_ALLINEATO


def test_inverti_e_l_asse_scelto_a_mano(scena):
    analisi, id_sorgente = scena.analisi, scena.id_sorgente
    quattro = scena.frame(4.0)
    analisi.inverti_sensore(id_sorgente)
    assert analisi.sensore_invertito(id_sorgente)
    assert analisi.inclinazione_del_sensore(id_sorgente, quattro).in_avanti == pytest.approx(-45.0, abs=1.5)
    stato = analisi.allineamento_del_sensore(id_sorgente)
    # Il video non è d'accordo, e lo dice.
    assert stato.stato == STATO_INCERTO and any("Inverti" in motivo for motivo in stato.motivi)
    analisi.inverti_sensore(id_sorgente)
    assert not analisi.sensore_invertito(id_sorgente)
    assert analisi.allineamento_del_sensore(id_sorgente).stato == STATO_ALLINEATO

    # A mano: l'asse del sensore più vicino all'avanti vero. Vale quello, e lo stato lo dice.
    montaggio = analisi.allineamento_del_sensore(id_sorgente).allineamento
    avanti = montaggio.avanti
    quale = int(np.argmax(np.abs(avanti)))
    asse = f"{'+' if avanti[quale] > 0 else '-'}{'xyz'[quale]}"
    analisi.imposta_asse_del_sensore(id_sorgente, asse)
    stato = analisi.allineamento_del_sensore(id_sorgente)
    assert stato.stato == STATO_A_MANO and f"l'asse {asse}, scelto a mano" in stato.descrizione
    # Meno preciso di quello trovato dal reset, ma dalla parte giusta.
    assert analisi.inclinazione_del_sensore(id_sorgente, quattro).in_avanti > 20
    with pytest.raises(ValueError, match="asse non valido"):
        analisi.imposta_asse_del_sensore(id_sorgente, "+w")
    analisi.imposta_asse_del_sensore(id_sorgente, None)
    assert not analisi.asse_scelto_a_mano(id_sorgente)
    assert analisi.allineamento_del_sensore(id_sorgente).stato == STATO_ALLINEATO
    # Una sessione di prima del reset con un asse diverso da +x: l'aveva scelto il coach, e resta.
    analisi.sessione.presentazione["segnali"]["sul_video"][id_sorgente] = {"avanti": asse}
    analisi.modificata = True
    assert analisi.asse_scelto_a_mano(id_sorgente) == (asse != "+x")
    analisi.imposta_asse_del_sensore(id_sorgente, None)
    assert analisi.inclinazione_del_sensore(id_sorgente, quattro).in_avanti == pytest.approx(45.0, abs=1.5)


def test_senza_giroscopio_o_senza_fermo_resta_il_modo_di_prima(scena, tmp_path):
    analisi = scena.analisi
    # Un IMU senza giroscopio: niente reset, l'asse in avanti resta quello scelto a mano.
    righe = ["t (s),ax (g),ay (g),az (g),AngleX (deg),AngleY (deg)"]
    righe += [f"{i / 200:.3f},0.5,0,1.3,0,0" for i in range(1800)]
    file = tmp_path / "imu-dorso.csv"
    file.write_text("\n".join(righe) + "\n")
    analisi.aggiungi_segnale(
        importa_segnale(file, proponi_mappa(leggi_anteprima(file)), "imu-dorso").sorgente
    )
    assert not analisi.si_puo_allineare("imu-dorso")
    stato = analisi.allineamento_del_sensore("imu-dorso")
    assert stato.stato == STATO_MANCA and "giroscopio" in stato.descrizione and not stato.fermo
    assert analisi.frecce_possibili(f"{PREFISSO_IMU}imu-dorso") == ("v", "a", "imu")
    assert analisi.azzera_qui(scena.frame(1.8)) == {scena.id_sorgente: True}  # lui non conta
    analisi.fermo_da_solo()
    analisi.accendi_freccia(f"{PREFISSO_IMU}imu-dorso", "imu")
    vettore = analisi.vettore_imu("imu-dorso", 30)
    assert vettore.avanti == pytest.approx(0.5 * 9.80665, abs=0.01)  # lungo il suo asse x, come prima
    # Il fermo dell'altro sensore non cambia: chi non ha il giroscopio non entra nel conto.
    assert analisi.allineamento_del_sensore(scena.id_sorgente).stato == STATO_ALLINEATO
    analisi.rimuovi_segnale("imu-dorso")
    analisi.inverti_sensore(scena.id_sorgente)
    analisi.rimuovi_segnale(scena.id_sorgente)
    assert analisi.sessione.presentazione["vettori"]["invertiti"] == []
    assert analisi.fermo_dei_sensori() is None and analisi.indice_del_fermo() is None
