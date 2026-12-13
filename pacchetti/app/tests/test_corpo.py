"""I punti del corpo riconosciuti in automatico, senza la rete vera: una rete finta dà i 26 punti di un
atleta finto, e nei frame da 12 a 17 gli scambia le gambe.

Qui si controlla tutto quello che sta attorno alla rete: come si segue l'atleta nel video, che cosa
entra nella sessione e che cosa no, i tratti da controllare e le correzioni in blocco.
"""

from datetime import datetime
from types import SimpleNamespace

import numpy as np
import pytest

from tva_app.controllo import (
    METODO_CORPO,
    NOTA_NASCOSTO,
    NOTA_SCAMBIATO,
    ORIGINE_AUTOMATICA,
    ORIGINE_RETE,
    ORIGINE_TUA,
    Analisi,
)
from tva_app.storia import Storia
from tva_app.tracciamento import EsitoCorpo, _aggancia_ai_marker, riconosci_corpo
from tva_app.visibilita import Durata
from tva_core import Provenienza
from tva_core.corpo import DA_HALPE26
from tva_io import LettoreFrame, leggi_tabella_pts

P = Provenienza
QUANDO = datetime(2026, 11, 12, 14, 20)


def _esito(rete, indici=range(30), voti=None, scambio="solito") -> EsitoCorpo:
    """Quello che darebbe `riconosci_corpo` con la rete finta, senza leggere il video."""
    scambio = rete.scambio if scambio == "solito" else scambio
    esito = EsitoCorpo(modello="rete finta", motivo_fine="finito")
    for indice in indici:
        xy = rete.posa(indice, scambio)
        esito.visti.append(indice)
        esito.indici.append(indice)
        esito.xy.append(xy)
        esito.fiducia.append(np.full(26, 0.9) if voti is None else np.asarray(voti(indice), dtype=float))
        esito.taglia.append(1.2 * float(np.ptp(xy[:, 1])))
        esito.agganciati.append(np.zeros(26, dtype=bool))
    return esito


def _al_centesimo(a, b) -> bool:
    """Nella sessione le posizioni della rete stanno al centesimo di pixel."""
    return bool(np.allclose(a, b, atol=0.006))


@pytest.fixture
def analisi(video_di_prova, cache):
    return Analisi.da_video(video_di_prova, **cache)


# --------------------------------------------------------------------------- nel video


def test_la_rete_segue_l_atleta_cercandolo_una_volta_sola(video_di_prova, rete_finta):
    tabella = leggi_tabella_pts(video_di_prova)
    stimatore = rete_finta.Stimatore()
    visti = []
    with LettoreFrame(video_di_prova, tabella.pts, tabella.chiave) as lettore:
        esito = riconosci_corpo(lettore, stimatore, list(range(30)), avanzamento=visti.append)
    assert esito.indici == esito.visti == visti == list(range(30))
    assert stimatore.ricerche == 1  # poi il riquadro viene dai punti del frame prima
    assert stimatore.forme[0] == (180, 320, 3)
    assert np.allclose(esito.xy[7], rete_finta.posa(7))
    assert esito.modello == "rete finta" and esito.motivo_fine == "finito"
    # Fra le due persone trovate si segue la più grande, non la più sicura: l'atleta, non lo spettatore.
    assert esito.taglia[0] > 100


def test_con_il_video_ruotato_la_rete_vede_l_atleta_in_piedi(video_di_prova, rete_finta):
    tabella = leggi_tabella_pts(video_di_prova)
    stimatore = rete_finta.Stimatore()
    with LettoreFrame(video_di_prova, tabella.pts, tabella.chiave) as lettore:
        esito = riconosci_corpo(lettore, stimatore, [0, 1, 2], quarti=1)
    assert stimatore.forme[0] == (320, 180, 3)  # girata di un quarto
    u, v = rete_finta.posa(1).T
    assert np.allclose(esito.xy[1], np.column_stack([320 - 1 - v, u]))  # come geometria.da_schermo


def test_l_atleta_perso_si_cerca_di_nuovo(video_di_prova, rete_finta):
    tabella = leggi_tabella_pts(video_di_prova)
    perso = lambda indice: np.full(26, 0.05 if 10 <= indice <= 13 else 0.9)  # noqa: E731
    stimatore = rete_finta.Stimatore(voti=perso)
    with LettoreFrame(video_di_prova, tabella.pts, tabella.chiave) as lettore:
        esito = riconosci_corpo(lettore, stimatore, list(range(30)))
    assert esito.visti == list(range(30))
    assert esito.indici == [*range(10), *range(14, 30)]
    assert esito.persi == [10, 11, 12, 13]  # restano senza punti, e lo si dice
    # Perso, lo si riprova dove dovrebbe essere: le persone del fotogramma si cercano solo all'inizio.
    assert stimatore.ricerche == 1


def test_fra_due_persone_si_segue_quella_segnata_dal_coach(video_di_prova, rete_finta):
    tabella = leggi_tabella_pts(video_di_prova)
    stimatore = rete_finta.Stimatore()
    semi = {0: np.array([[10.0, 10.0], [20.0, 25.0]])}  # due tap sullo spettatore in alto a sinistra
    with LettoreFrame(video_di_prova, tabella.pts, tabella.chiave) as lettore:
        riconosci_corpo(lettore, stimatore, [0, 1], semi=semi, annulla=lambda: len(stimatore.forme) > 0)
    # La rete finta non guarda l'immagine: conta che al primo frame si sia scelto il riquadro dei tap.
    assert stimatore.ricerche == 1


def test_riconoscimento_fermato(video_di_prova, rete_finta):
    tabella = leggi_tabella_pts(video_di_prova)
    with LettoreFrame(video_di_prova, tabella.pts, tabella.chiave) as lettore:
        esito = riconosci_corpo(lettore, rete_finta.Stimatore(), list(range(30)), annulla=lambda: True)
    assert esito.indici == [] and esito.motivo_fine == "fermato"


def test_i_punti_vicini_a_un_marker_prendono_il_suo_centro():
    xy = np.zeros((26, 2))
    xy[14], xy[16], xy[13] = (100.0, 100.0), (100.0, 150.0), (103.0, 101.0)
    voti = np.full(26, 0.9)
    marker = [SimpleNamespace(xy=(101.0, 99.0)), SimpleNamespace(xy=(300.0, 300.0))]
    agganciati = _aggancia_ai_marker(xy, voti, marker, raggio=6.0)
    # Il marker va al punto più vicino (il ginocchio dx), uno solo; quello lontano non prende nessuno.
    assert np.flatnonzero(agganciati).tolist() == [14]
    assert xy[14].tolist() == [101.0, 99.0] and xy[13].tolist() == [103.0, 101.0]


# --------------------------------------------------------------------------- nella sessione


def test_i_punti_della_rete_entrano_nella_sessione(analisi, rete_finta):
    voti = lambda indice: np.where(np.arange(26) == 8, 0.3, 0.9)  # noqa: E731  il gomito dx coperto
    riepilogo = analisi.applica_corpo(_esito(rete_finta, voti=voti), quando=QUANDO)
    assert (riepilogo.guardati, riepilogo.fotogrammi, riepilogo.punti) == (30, 30, 21)
    assert riepilogo.campioni == 21 * 30

    ginocchio = analisi.traccia_punti("ginocchio dx")
    assert len(ginocchio) == 30 and set(ginocchio.provenienze) == {P.MISURATO_AUTOMATICO}
    assert set(ginocchio.metodi) == {f"{METODO_CORPO}: rete finta"}
    assert _al_centesimo(ginocchio.xy[3], rete_finta.posa(3)[14])
    gomito = analisi.traccia_punti("gomito dx")
    assert set(gomito.provenienze) == {P.DEDOTTO}  # voto basso: stimato, e lo si dice
    assert set(gomito.metodi) == {f"{METODO_CORPO}: rete finta, voto basso"}
    assert analisi.traccia_punti("mandibola") is None  # la rete non ce l'ha

    registro = analisi.corpo_riconosciuto()
    assert registro["modello"] == "rete finta" and registro["quando"] == "2026-11-12T14:20"
    assert registro["fotogrammi"] == 30
    # Il centro di massa di Dempster ora c'è in ogni frame, senza un tap.
    assert analisi.centro_di_massa_nel_frame(5) is not None


def test_un_punto_con_il_voto_troppo_basso_non_si_tiene(analisi, rete_finta):
    voti = lambda indice: np.where(np.arange(26) == 9, 0.05 if indice < 10 else 0.9, 0.9)  # noqa: E731
    analisi.applica_corpo(_esito(rete_finta, voti=voti))
    assert analisi.frame_con_punto("polso sx").tolist() == list(range(10, 30))


def test_la_rete_non_scrive_mai_sopra_il_coach_ne_sopra_un_punto_seguito(analisi, rete_finta):
    analisi.punto_corrente = "ginocchio dx"
    analisi.vai(5)
    analisi.tocca(11.0, 22.0)
    analisi.vai(6)
    analisi.tocca(12.0, 23.0, nascosto=True)
    analisi.applica_inseguimento("caviglia dx", [7, 8], [(1.0, 1.0), (2.0, 2.0)], "Lucas-Kanade di prova")

    analisi.applica_corpo(_esito(rete_finta))
    ginocchio, caviglia = analisi.traccia_punti("ginocchio dx"), analisi.traccia_punti("caviglia dx")
    assert ginocchio.xy[5].tolist() == [11.0, 22.0] and ginocchio.provenienze[5] is P.MISURATO_MANUALE
    assert ginocchio.xy[6].tolist() == [12.0, 23.0] and ginocchio.metodi[6].startswith("tap stimato")
    assert caviglia.xy[7].tolist() == [1.0, 1.0] and caviglia.metodi[8] == "Lucas-Kanade di prova"
    assert len(ginocchio) == len(caviglia) == 30

    origini = {p.punto: p.origine for p in analisi.punti_nel_frame(5)}
    assert origini["ginocchio dx"] == ORIGINE_TUA and origini["anca dx"] == ORIGINE_RETE
    assert {p.punto: p.origine for p in analisi.punti_nel_frame(7)}["caviglia dx"] == ORIGINE_AUTOMATICA
    # I tap del coach restano il confine dell'inseguimento; i punti della rete no.
    analisi.vai(5)
    assert analisi.limite_inseguimento(avanti=True) == 5  # il frame 6 ha un suo tap
    analisi.vai(6)
    assert analisi.limite_inseguimento(avanti=True) == 29
    assert set(analisi.semi_del_corpo()) == {5, 6}


def test_un_nuovo_riconoscimento_sostituisce_quello_di_prima(analisi, rete_finta):
    analisi.applica_corpo(_esito(rete_finta))
    assert len(analisi.dubbi()) == 1
    analisi.vai(20)
    analisi.punto_corrente = "anca dx"
    analisi.tocca(182.0, 92.0)  # due pixel più in là di dove la mette la rete
    # Di nuovo, solo dal 10 al 29, senza lo scambio e con l'anca sx che dal 25 non si trova più.
    voti = lambda indice: np.where(np.arange(26) == 11, 0.05 if indice >= 25 else 0.9, 0.9)  # noqa: E731
    analisi.applica_corpo(_esito(rete_finta, range(10, 30), voti=voti, scambio=None))
    assert analisi.frame_con_punto("anca sx").tolist() == list(range(25))  # i vecchi punti dal 25 via
    assert analisi.traccia_punti("anca dx").xy[20].tolist() == [182.0, 92.0]
    assert _al_centesimo(analisi.traccia_punti("ginocchio dx").xy[14], rete_finta.posa(14, None)[14])
    assert analisi.dubbi() == []  # il dubbio stava nel tratto rifatto


def test_delle_misure_nuove_vanno_sul_video_solo_quelle_del_tipo(analisi, rete_finta):
    for punto, (x, y) in {"anca dx": (70, 90), "ginocchio dx": (72, 115), "caviglia dx": (70, 140)}.items():
        analisi.punto_corrente = punto
        analisi.tocca(x, y)
    prima = analisi.nomi_misure()
    assert "angolo interno ginocchio dx" in prima and len(prima) == 4  # con l'inclinazione della gamba
    analisi.applica_corpo(_esito(rete_finta))
    assert "angolo interno ginocchio sx" in analisi.nomi_misure()
    assert "separazione cosce" in analisi.nomi_misure()
    # Il tipo è l'analisi libera: sul video busto, ginocchio e anca; le altre nuove spente.
    assert analisi.visibilita("misura:angolo interno ginocchio sx").durata is Durata.NEL_FRAME
    assert analisi.visibilita("misura:angolo interno gomito sx").durata is Durata.MAI
    assert analisi.visibilita("misura:separazione cosce").durata is Durata.MAI
    assert analisi.visibilita("misura:angolo interno ginocchio dx").durata is Durata.NEL_FRAME
    # Sul video i due ginocchi (le inclinazioni e l'anca aspettano il verso di corsa).
    assert [m.nome for m in analisi.misure_da_mostrare(3)] == [
        "angolo interno ginocchio dx", "angolo interno ginocchio sx"
    ]  # fmt: skip
    # I valori ci sono tutti, nell'elenco e nei grafici: gli angoli interni, la separazione delle cosce e
    # gli angoli fra tibia e piede.
    nomi = {m.nome for m in analisi.misure_nel_frame(3)}
    assert {"separazione cosce", "angolo interno gomito dx", "angolo tibia-piede sx"} <= nomi


# --------------------------------------------------------------------------- i dubbi


def test_lo_scambio_delle_gambe_diventa_un_tratto_da_controllare(analisi, rete_finta):
    riepilogo = analisi.applica_corpo(_esito(rete_finta))
    assert riepilogo.dubbi == 1
    (dubbio,) = analisi.dubbi()
    assert (dubbio.dubbio.primo, dubbio.dubbio.ultimo, dubbio.dubbio.motivo) == (12, 17, "scambio")
    assert set(dubbio.coppie) == {"ginocchio", "caviglia", "tallone", "metatarso", "punta"}
    assert "ginocchio sx" in dubbio.nomi and "ginocchio dx" in dubbio.nomi
    assert "dal 13 al 18" in dubbio.descrizione() and "scambiate" in dubbio.descrizione()

    analisi.vai(3)
    assert analisi.dubbio_nel_frame() is None and analisi.punti_in_dubbio() == frozenset()
    assert analisi.dubbio_accanto(1).numero == 0 and analisi.dubbio_accanto(-1) is None
    analisi.vai(14)
    assert analisi.dubbio_nel_frame().numero == 0
    da_controllare = {p.punto for p in analisi.punti_da_mostrare() if p.da_controllare}
    assert "caviglia sx" in da_controllare and "anca dx" not in da_controllare
    assert analisi.dubbio_accanto(-1).numero == 0  # comincia prima di qui


def test_scambia_destra_e_sinistra_nel_tratto(analisi, rete_finta):
    analisi.applica_corpo(_esito(rete_finta))
    analisi.vai(14)
    analisi.punto_corrente = "ginocchio dx"
    analisi.tocca(33.0, 44.0)  # un tap del coach dentro il tratto: resta dov'è
    revisione = analisi.revisione

    passati = analisi.scambia_lati(0)
    # Dieci punti per sei frame, meno i due ginocchi del frame 14: quello della rete a destra l'aveva
    # già sostituito il tap, quello a sinistra cadrebbe sul tap.
    assert passati == 10 * 6 - 2
    giusta = rete_finta.posa(13, None)
    assert _al_centesimo(analisi.traccia_punti("caviglia sx").xy[13], giusta[15])
    assert _al_centesimo(analisi.traccia_punti("caviglia dx").xy[13], giusta[16])
    assert _al_centesimo(
        analisi.traccia_punti("caviglia dx").xy[11], rete_finta.posa(11)[16]
    )  # fuori: intatto
    assert analisi.traccia_punti("caviglia sx").metodi[13].endswith(NOTA_SCAMBIATO)
    ginocchio = analisi.traccia_punti("ginocchio dx")
    assert ginocchio.xy[14].tolist() == [33.0, 44.0] and len(ginocchio) == 30
    assert analisi.frame_con_punto("ginocchio sx").tolist() == [*range(14), *range(15, 30)]
    assert _al_centesimo(analisi.traccia_punti("ginocchio sx").xy[13], giusta[13])

    (dubbio,) = analisi.dubbi()
    assert dubbio.stato == "scambiato" and not dubbio.aperto
    assert analisi.dubbio_nel_frame() is None and analisi.revisione > revisione


def test_va_bene_cosi_e_nascosto(analisi, rete_finta):
    analisi.applica_corpo(_esito(rete_finta))
    prima = analisi.traccia_punti("tallone sx")
    analisi.dubbio_va_bene(0)
    assert analisi.dubbi()[0].stato == "va bene" and analisi.traccia_punti("tallone sx") is prima

    analisi.applica_corpo(_esito(rete_finta))  # di nuovo: il dubbio torna aperto
    assert analisi.dubbi()[0].aperto
    cambiati = analisi.dubbio_nascosto(0)
    assert cambiati == 10 * 6
    tallone = analisi.traccia_punti("tallone sx")
    assert [p is P.DEDOTTO for p in tallone.provenienze] == [12 <= i <= 17 for i in range(30)]
    assert tallone.metodi[12].endswith(NOTA_NASCOSTO) and tallone.metodi[11] == f"{METODO_CORPO}: rete finta"
    assert analisi.dubbi()[0].stato == "nascosto"
    assert analisi.riepilogo_del_punto("tallone sx").stimati == 6


def test_riepiloghi_per_l_elenco_e_per_la_linea_del_tempo(analisi, rete_finta):
    assert analisi.striscia_del_corpo() is None
    assert analisi.riepilogo_del_punto("anca dx").campioni == 0
    voti = lambda indice: np.where(np.arange(26) >= 5, 0.3 if indice >= 24 else 0.9, 0.9)  # noqa: E731
    analisi.applica_corpo(_esito(rete_finta, voti=voti))
    analisi.vai(8)
    analisi.punto_corrente = "anca dx"
    analisi.tocca(5.0, 5.0)

    anca = analisi.riepilogo_del_punto("anca dx")
    assert (anca.campioni, anca.tuoi, anca.della_rete, anca.stimati) == (30, 1, 29, 6)
    assert anca.copertura == ((0, 7, 2), (8, 8, 0), (9, 23, 2), (24, 29, 3))

    striscia = analisi.striscia_del_corpo()
    assert striscia.tratti == ((0, 23, False), (24, 29, True))  # dal 24 quasi tutto è stimato
    assert striscia.dubbi == ((12, 17),) and striscia.tuoi == (8,)
    assert striscia.modello == "rete finta" and striscia.controllati == 0
    assert analisi.striscia_del_corpo() is striscia  # finché non cambia un punto resta quella
    analisi.dubbio_va_bene(0)
    assert analisi.striscia_del_corpo().dubbi == () and analisi.striscia_del_corpo().controllati == 1


def test_lo_scheletro_solo_dove_c_e_la_rete(analisi, rete_finta):
    for punto, (x, y) in {"anca dx": (70, 90), "ginocchio dx": (72, 115)}.items():
        analisi.punto_corrente = punto
        analisi.tocca(x, y)
    assert Analisi.segmenti_dello_scheletro(analisi.punti_da_mostrare()) == []  # solo tap: niente linee
    analisi.applica_corpo(_esito(rete_finta))
    segmenti = Analisi.segmenti_dello_scheletro(analisi.punti_da_mostrare(3))
    assert len(segmenti) == 20  # dieci segmenti per lato
    assert {lato for _, _, lato in segmenti} == {"sx", "dx"}
    nomi = {(a.punto, b.punto) for a, b, _ in segmenti}
    assert ("anca sx", "ginocchio sx") in nomi and ("vertice", "orecchio dx") in nomi


def test_quali_frame_riconoscere(analisi):
    assert analisi.frame_del_tratto(analisi.id_video, "tutto") == list(range(30))
    assert analisi.frame_del_tratto(analisi.id_video, "fra", 20, 5) == list(range(5, 21))
    assert analisi.frame_del_tratto(analisi.id_video, "montaggio") == list(range(30))


def test_gli_stessi_istanti_nelle_altre_camere(due_camere):
    analisi, id_a, id_b = due_camere
    analisi.scegli_video(id_a)
    di_b = analisi.frame_del_tratto(id_b, "fra", 150, 200)
    secondi_a, secondi_b = analisi.secondi_camera(id_a), analisi.secondi_camera(id_b)
    assert len(di_b) > 10
    assert abs(secondi_b[di_b[0]] - secondi_a[150]) < 0.006
    assert abs(secondi_b[di_b[-1]] - secondi_a[200]) < 0.006


def test_ogni_camera_ha_i_suoi_punti_e_i_suoi_dubbi(due_camere, rete_finta):
    analisi, id_a, id_b = due_camere
    seguiti = len(analisi.traccia_punti("caviglia dx"))
    assert 0 < seguiti < 250  # la camera B vede l'atleta solo per un tratto
    analisi.scegli_video(id_a)
    analisi.applica_corpo(_esito(rete_finta), id_video=id_b)  # finito mentre si guarda l'altra camera
    assert analisi.id_video == id_a
    assert analisi.corpo_riconosciuto() is None and analisi.dubbi() == []
    assert analisi.traccia_punti("ginocchio sx") is None
    analisi.scegli_video(id_b)
    assert len(analisi.traccia_punti("ginocchio sx")) == 30
    assert analisi.dubbi()[0].dubbio.motivo == "scambio"
    # Anca e caviglia dx qui erano già seguite: dove c'erano restano loro.
    metodi = analisi.traccia_punti("caviglia dx").metodi
    assert metodi.count("prova") == seguiti and metodi[0].startswith(METODO_CORPO)


def test_salvati_riaperti_e_annullati(analisi, rete_finta, tmp_path, cache):
    storia = Storia(analisi)
    analisi.applica_corpo(_esito(rete_finta), quando=QUANDO)
    assert storia.registra()
    analisi.scambia_lati(0)
    assert storia.registra()

    percorso = analisi.salva(tmp_path / "prova.tva.json")
    riaperta = Analisi.da_file_sessione(percorso, **cache)
    assert riaperta.corpo_riconosciuto()["quando"] == "2026-11-12T14:20"
    assert riaperta.dubbi()[0].stato == "scambiato"
    assert riaperta.traccia_punti("caviglia sx").metodi[13].endswith(NOTA_SCAMBIATO)

    assert storia.annulla() and storia.solo_contenuti  # la finestra non va ricostruita
    assert analisi.dubbi()[0].aperto
    assert _al_centesimo(analisi.traccia_punti("caviglia sx").xy[13], rete_finta.posa(13)[15])
    assert storia.annulla() and storia.solo_contenuti
    assert analisi.corpo_riconosciuto() is None and analisi.traccia_punti("caviglia sx") is None
    assert set(DA_HALPE26.values()) <= set(analisi.vocabolario.punti)
