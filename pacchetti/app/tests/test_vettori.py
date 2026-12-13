"""I sensori sul corpo e le frecce di velocità, accelerazione e forza: la parte di calcolo, senza finestra."""

import importlib.util
import math
from pathlib import Path

import numpy as np
import pytest

from tva_app.controllo import CENTRO_DI_MASSA, PREFISSO_IMU, Analisi
from tva_app.storia import Storia
from tva_core import DEMPSTER_WINTER, Verso, applica_omografia
from tva_core.corpo import Ancora
from tva_io import importa_segnale, leggi_anteprima, proponi_mappa
from tva_io.sintetici import genera_video

G = 9.80665

_spec = importlib.util.spec_from_file_location("finti_app", Path(__file__).with_name("conftest.py"))
finti = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(finti)


def _corsa_intera(corsa):
    """La corsa simulata con il corpo in ogni frame (tutti i punti sul centro di massa vero), l'atleta
    con la sua massa e le scarpe. Ritorna l'analisi e la traiettoria vera in metri."""
    analisi = corsa.analisi
    analisi.scegli_atleta(corsa.atleta(analisi))
    analisi.imposta_equipaggiamento(corsa.scarpe)
    vera = finti._traiettoria()
    pixel = applica_omografia(finti.VERA, vera)
    tutti = list(range(len(pixel)))
    for punto in DEMPSTER_WINTER.punti:
        analisi.applica_inseguimento(punto, tutti, [tuple(p) for p in pixel], "prova")
    return analisi, vera


def _imu(analisi, tmp_path, nome="imu-piede dx", avanti_g=0.5, su_g=0.3, secondi=1.0):
    """Un IMU fermo e dritto che misura un'accelerazione nota: `avanti_g` lungo il suo asse x, `su_g`
    verso l'alto oltre la gravità."""
    righe = ["t (s),ax (g),ay (g),az (g),AngleX (deg),AngleY (deg)"]
    righe += [f"{i / 200:.3f},{avanti_g:.4f},0,{1 + su_g:.4f},0,0" for i in range(int(200 * secondi))]
    file = tmp_path / f"{nome}.csv"
    file.write_text("\n".join(righe) + "\n")
    analisi.aggiungi_segnale(importa_segnale(file, proponi_mappa(leggi_anteprima(file)), nome).sorgente)
    return nome


# --------------------------------------------------------------------------- velocità, accelerazione, forza


def test_velocita_e_forza_del_centro_di_massa(corsa):
    analisi, vera = _corsa_intera(corsa)
    analisi.imposta_taglio_dei_vettori(60.0)  # dati senza rumore: quasi non si liscia
    movimento = analisi.moto_di(CENTRO_DI_MASSA)
    assert movimento.in_metri and len(movimento.frame) == len(vera)
    assert analisi.moto_di(CENTRO_DI_MASSA) is movimento  # una volta sola, finché non cambia niente
    # In volo (frame 10): in avanti a 6 m/s, in caduta libera.
    assert movimento.moto.velocita[10][0] == pytest.approx(6.0, abs=0.05)
    assert movimento.moto.accelerazione[10] == pytest.approx([0.0, -9.81], abs=0.15)
    # A metà del primo appoggio (frame 37): la forza del terreno è quella messa nella simulazione.
    massa = corsa.massa + corsa.scarpe
    assert analisi.massa_in_movimento() == massa
    forza = massa * (movimento.moto.accelerazione[37] + (0, G))
    assert forza == pytest.approx([corsa.fx, corsa.fz], rel=0.03)

    assert analisi.frecce_nel_frame(37) == []  # niente è acceso: niente frecce
    analisi.accendi_freccia(CENTRO_DI_MASSA, "v")
    analisi.accendi_freccia(CENTRO_DI_MASSA, "F")
    assert analisi.frecce_accese() == {CENTRO_DI_MASSA: ("v", "F")}
    velocita, forza_a_terra = analisi.frecce_nel_frame(37)
    assert (velocita.tipo, velocita.unita) == ("v", "m/s") and velocita.valore == pytest.approx(6.3, abs=0.4)
    assert velocita.testo.endswith("m/s")
    assert forza_a_terra.tipo == "F" and forza_a_terra.valore == pytest.approx(
        math.hypot(corsa.fx, corsa.fz), rel=0.03
    )
    assert forza_a_terra.testo == "1507 N · 2.5 × peso"
    # La freccia sta nel piano di moto: dalla posizione del centro di massa, lunga 0,4 m per peso.
    calibrazione = analisi.calibrazione(finti.Piano.MOTO)
    base, punta = calibrazione.in_metri(
        [[forza_a_terra.x, forza_a_terra.y], [forza_a_terra.punta_x, forza_a_terra.punta_y]]
    )
    assert base == pytest.approx(vera[37], abs=0.01)
    assert (punta - base) == pytest.approx(np.array([corsa.fx, corsa.fz]) / (massa * G) * 0.4, rel=0.04)
    # In volo la forza è (quasi) zero, e la velocità c'è lo stesso.
    in_volo = {f.tipo: f for f in analisi.frecce_nel_frame(10)}
    assert in_volo["F"].valore < 0.05 * massa * G and in_volo["v"].valore == pytest.approx(6.0, abs=0.3)

    analisi.imposta_lunghezza_frecce(2.0)
    lunga = analisi.frecce_nel_frame(37)[1]
    assert math.hypot(lunga.punta_x - lunga.x, lunga.punta_y - lunga.y) == pytest.approx(
        2 * math.hypot(forza_a_terra.punta_x - forza_a_terra.x, forza_a_terra.punta_y - forza_a_terra.y),
        rel=0.05,
    )
    analisi.imposta_numeri_sulle_frecce(False)
    assert all(f.testo == "" and f.valore is not None for f in analisi.frecce_nel_frame(37))
    analisi.accendi_freccia(CENTRO_DI_MASSA, "F", False)
    assert [f.tipo for f in analisi.frecce_nel_frame(37)] == ["v"]
    with pytest.raises(ValueError, match="non c'è"):
        analisi.accendi_freccia(CENTRO_DI_MASSA, "a")  # sul centro di massa c'è la forza, non l'accelerazione


def test_senza_massa_niente_forza_e_senza_calibrazione_niente_numeri(video_di_prova, cache, rete_finta):
    analisi = Analisi.da_video(video_di_prova, **cache)
    indici = list(range(30))
    for posto, punto in {14: "ginocchio dx", 16: "caviglia dx"}.items():
        analisi.applica_inseguimento(
            punto, indici, [tuple(rete_finta.posa(i, None)[posto]) for i in indici], "prova"
        )
    analisi.accendi_freccia("ginocchio dx", "v")
    analisi.accendi_freccia("ginocchio dx", "a")
    movimento = analisi.moto_di("ginocchio dx")
    assert not movimento.in_metri and movimento.moto.taglio_hz is None  # trenta frame: non si liscia
    velocita, accelerazione = analisi.frecce_nel_frame(5)
    assert velocita.valore is None and velocita.testo == "" and accelerazione.valore is None
    # In pixel: la freccia è la strada che il punto fa in 50 ms, nel verso in cui si muove.
    per_secondo = (rete_finta.posa(6, None)[14] - rete_finta.posa(4, None)[14]) / (2 / 30)
    assert (velocita.punta_x - velocita.x, velocita.punta_y - velocita.y) == pytest.approx(
        per_secondo * 0.05, rel=0.01
    )
    assert analisi.corsie_dei_vettori() == []  # senza numeri, niente curve
    # Un punto fisso non si muove; uno senza traccia non ha frecce; la forza senza massa non c'è.
    analisi.aggiungi_punto_libero("cono", fisso=True)
    assert analisi.moto_di("cono") is None and analisi.moto_di("mandibola") is None
    assert analisi.moto_di("non esiste") is None
    analisi.accendi_freccia(CENTRO_DI_MASSA, "F")
    assert all(f.chi != CENTRO_DI_MASSA for f in analisi.frecce_nel_frame(5))

    # Toccare il punto rifà il suo movimento, e solo il suo.
    caviglia = analisi.moto_di("caviglia dx")
    analisi.vai(5)
    analisi.punto_corrente = "ginocchio dx"
    analisi.tocca(10.0, 10.0)
    assert analisi.moto_di("ginocchio dx") is not movimento and analisi.moto_di("caviglia dx") is caviglia


def test_la_lisciatura_scelta_vale_per_tutti_i_punti(corsa):
    analisi, _ = _corsa_intera(corsa)
    assert analisi.taglio_dei_vettori is None
    automatico = analisi.moto_di(CENTRO_DI_MASSA)
    analisi.imposta_taglio_dei_vettori(8.0)
    a_otto = analisi.moto_di(CENTRO_DI_MASSA)
    assert a_otto is not automatico and a_otto.moto.taglio_hz == 8.0
    analisi.imposta_taglio_dei_vettori(None)
    assert analisi.moto_di(CENTRO_DI_MASSA) is automatico  # il conto di prima è ancora lì


# --------------------------------------------------------------------------- sensori sul corpo


def test_un_clic_mette_il_sensore_sul_segmento_e_lui_lo_segue(video_di_prova, cache, tmp_path, rete_finta):
    analisi = Analisi.da_video(video_di_prova, **cache)
    id_sorgente = _imu(analisi, tmp_path, "imu-polso")  # un nome che non dice dove sta
    (sensore,) = analisi.sensori_sul_corpo()
    assert not sensore.messo and sensore.dove() == "non è ancora sul video"
    with pytest.raises(ValueError, match="non ci sono punti del corpo"):
        analisi.metti_sensore(id_sorgente, 100.0, 100.0)
    assert analisi.frecce_accese() == {}

    indici = list(range(30))
    for posto, punto in {12: "anca dx", 14: "ginocchio dx", 16: "caviglia dx", 23: "metatarso dx"}.items():
        analisi.applica_inseguimento(
            punto, indici, [tuple(rete_finta.posa(i, None)[posto]) for i in indici], "prova"
        )
    analisi.vai(3)
    caviglia, metatarso = rete_finta.posa(3, None)[16], rete_finta.posa(3, None)[23]
    clic = caviglia + 0.4 * (metatarso - caviglia) + (0.0, -2.0)  # sul dorso del piede
    assert analisi.ancora_sotto(*clic).b == "metatarso dx"
    ancora = analisi.metti_sensore(id_sorgente, *clic)
    assert (ancora.a, ancora.b) == ("caviglia dx", "metatarso dx") and 0.1 < ancora.lungo < 0.5
    sensore = analisi.sensore_sul_corpo(id_sorgente)
    assert sensore.messo and not sensore.proposto and sensore.dove() == "fra caviglia e metatarso dx"
    assert analisi.posizione_del_sensore(id_sorgente) == pytest.approx(tuple(clic), abs=0.01)
    # Venti frame dopo il piede è altrove e girato: il sensore è con lui.
    c20, m20 = rete_finta.posa(20, None)[16], rete_finta.posa(20, None)[23]
    assert analisi.posizione_del_sensore(id_sorgente, 20) == pytest.approx(
        tuple(ancora.posizione(c20, m20)), abs=0.01
    )
    assert [s.id_sorgente for s, _, _ in analisi.sensori_nel_frame(20)] == [id_sorgente]
    # Mettendolo si accende la sua accelerazione; il video dà anche velocità e accelerazione di quel posto.
    chi = f"{PREFISSO_IMU}{id_sorgente}"
    assert analisi.frecce_accese() == {chi: ("imu",)} and analisi.frecce_possibili(chi) == ("v", "a", "imu")
    assert analisi.nome_di(chi) == "IMU imu-polso"
    analisi.accendi_freccia(chi, "v")
    assert analisi.moto_di(chi).xy[3] == pytest.approx(clic, abs=0.01)

    # Si salva, si riapre e si annulla come il resto.
    storia = Storia(analisi)
    analisi.vai(8)
    analisi.metti_sensore(id_sorgente, *rete_finta.posa(8, None)[14])  # spostato sul ginocchio
    assert storia.registra() and "ginocchio dx" in analisi.sensore_sul_corpo(id_sorgente).dove()
    percorso = analisi.salva(tmp_path / "s.tva.json")
    riaperta = Analisi.da_file_sessione(percorso, **cache)
    assert "ginocchio dx" in riaperta.sensore_sul_corpo(id_sorgente).dove()
    assert riaperta.frecce_accese() == {chi: ("v", "imu")}
    assert storia.annulla() and analisi.sensore_sul_corpo(id_sorgente).dove() == "fra caviglia e metatarso dx"


def test_il_sensore_sta_dove_sta_di_solito_finche_non_lo_si_sposta(
    video_di_prova, cache, tmp_path, rete_finta
):
    analisi = Analisi.da_video(video_di_prova, **cache)
    piede, sacro = _imu(analisi, tmp_path, "imu-piede dx"), _imu(analisi, tmp_path, "imu-sacro")
    proposti = {s.id_sorgente: s for s in analisi.sensori_sul_corpo()}
    assert proposti[piede].proposto and proposti[piede].ancora == Ancora("caviglia dx", "metatarso dx")
    assert proposti[sacro].dove() == "fra le due anche (proposto)"
    assert analisi.sensori_nel_frame() == []  # i punti del corpo non ci sono ancora
    assert analisi.frecce_accese() == {}  # e un posto proposto non accende niente da solo
    indici = list(range(30))
    for posto, punto in {11: "anca sx", 12: "anca dx", 16: "caviglia dx", 23: "metatarso dx"}.items():
        analisi.applica_inseguimento(
            punto, indici, [tuple(rete_finta.posa(i, None)[posto]) for i in indici], "prova"
        )
    in_mezzo = (rete_finta.posa(4, None)[16] + rete_finta.posa(4, None)[23]) / 2
    assert analisi.posizione_del_sensore(piede, 4) == pytest.approx(tuple(in_mezzo), abs=0.01)
    anche = (rete_finta.posa(4, None)[11] + rete_finta.posa(4, None)[12]) / 2
    assert analisi.posizione_del_sensore(sacro, 4) == pytest.approx(tuple(anche), abs=0.01)
    # Dichiarare l'asse in avanti conferma il posto proposto.
    analisi.imposta_asse_del_sensore(piede, "-y")
    confermato = analisi.sensore_sul_corpo(piede)
    assert (
        confermato.avanti == "-y" and not confermato.proposto and confermato.ancora == proposti[piede].ancora
    )
    with pytest.raises(ValueError, match="asse non valido"):
        analisi.imposta_asse_del_sensore(piede, "su")


def test_il_sensore_e_il_video_nello_stesso_posto(corsa, tmp_path):
    """Un IMU sul centro di massa di una corsa simulata: la sua freccia e quella ricavata dal video
    partono dallo stesso posto e stanno nella stessa corsia dei grafici."""
    analisi, vera = _corsa_intera(corsa)
    analisi.dichiara_verso(Verso.DESTRA)
    id_sorgente = _imu(analisi, tmp_path, "imu-sacro", avanti_g=0.5, su_g=0.3)
    analisi.vai(37)
    pixel = applica_omografia(finti.VERA, vera)
    # Qui tutti i punti del corpo stanno sul centro di massa: non c'è un segmento, il sensore va sul
    # punto più vicino (uno qualunque: sono tutti lì).
    assert analisi.metti_sensore(id_sorgente, *(pixel[37] + (0.5, 0.5))) is None
    assert analisi.sensore_sul_corpo(id_sorgente).punto is not None
    chi = f"{PREFISSO_IMU}{id_sorgente}"
    analisi.accendi_freccia(chi, "a")
    analisi.imposta_taglio_dei_vettori(60.0)
    dal_video, dal_sensore = analisi.frecce_nel_frame(37)
    assert (dal_video.tipo, dal_sensore.tipo) == ("a", "imu")
    assert (dal_video.x, dal_video.y) == pytest.approx((dal_sensore.x, dal_sensore.y), abs=1e-6)
    assert (
        dal_sensore.valore == pytest.approx(math.hypot(0.5, 0.3), abs=0.01) and dal_sensore.testo == "0.6 g"
    )
    # Dal video, a metà appoggio: (150, 1500) N su 60,5 kg, meno la gravità.
    massa = corsa.massa + corsa.scarpe
    attesa = math.hypot(corsa.fx / massa, corsa.fz / massa - G) / G
    assert dal_video.valore == pytest.approx(attesa, rel=0.05)
    # La freccia del sensore: 10 cm per g sul piano, in avanti e in alto.
    calibrazione = analisi.calibrazione(finti.Piano.MOTO)
    base, punta = calibrazione.in_metri(
        [[dal_sensore.x, dal_sensore.y], [dal_sensore.punta_x, dal_sensore.punta_y]]
    )
    assert (punta - base) == pytest.approx([0.05, 0.03], abs=0.002)

    (corsia,) = analisi.corsie_dei_vettori()
    assert corsia.titolo == "IMU imu-sacro · accelerazione" and corsia.unita == "g"
    assert [c.tipo for c in corsia.curve] == ["a", "imu"]
    video, sensore = corsia.curve
    assert len(video.tempi_s) == len(vera) and video.valori[37] == pytest.approx(attesa, rel=0.05)
    assert np.nanmax(sensore.valori) == pytest.approx(math.hypot(0.5, 0.3), abs=0.01)
    analisi.accendi_freccia(chi, "v")
    assert [c.unita for c in analisi.corsie_dei_vettori()] == ["m/s", "g"]


def test_le_sessioni_di_prima_restano_come_erano(tmp_path):
    """Il sensore associato a un suo punto, come si faceva prima: resta lì e la sua freccia è accesa."""
    video = genera_video(tmp_path / "v.mov", [i * 375 for i in range(60)], larghezza=64, altezza=48)
    analisi = Analisi.da_video(video, cartella_cache=tmp_path / "cache")
    id_sorgente = _imu(analisi, tmp_path, "imu")
    analisi.aggiungi_punto_libero("imu sacro", fisso=False)
    analisi.imposta_imu_sul_video(id_sorgente, "imu sacro", "+x")
    analisi.dichiara_verso(Verso.DESTRA)
    analisi.vai(10)
    analisi.punto_corrente = "imu sacro"
    analisi.tocca(30.0, 20.0)
    sensore = analisi.sensore_sul_corpo(id_sorgente)
    assert sensore.punto == "imu sacro" and sensore.dove() == "sul punto «imu sacro»"
    (freccia,) = analisi.frecce_nel_frame()
    assert (freccia.tipo, freccia.x, freccia.y) == ("imu", 30.0, 20.0)
    # Senza calibrazione: 30 pixel per g, in avanti (a destra) e in alto.
    assert (freccia.punta_x - 30.0, freccia.punta_y - 20.0) == pytest.approx((15.0, -9.0), abs=0.1)
    analisi.accendi_freccia(f"{PREFISSO_IMU}{id_sorgente}", "imu", False)  # e si può spegnere
    assert analisi.frecce_nel_frame() == [] and analisi.frecce_accese() == {}
