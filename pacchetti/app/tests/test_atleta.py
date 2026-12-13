"""Più persone nel video: la rete si ferma a chiedere chi è l'atleta, segue quello indicato dal coach
(anche all'indietro), e se lo perde non passa a un'altra figura."""

import numpy as np
import pytest

from tva_app import tracciamento
from tva_app.controllo import VIDEO, Analisi
from tva_app.storia import Storia
from tva_app.tracciamento import riconosci_corpo, riconosci_nel_tratto
from tva_io import LettoreFrame, leggi_tabella_pts

TUTTI = list(range(30))


@pytest.fixture
def lettore(due_persone):
    tabella = leggi_tabella_pts(due_persone.video)
    with LettoreFrame(due_persone.video, tabella.pts, tabella.chiave) as lettore:
        yield lettore


def _e_l_atleta(scena, esito) -> bool:
    return all(np.allclose(xy, scena.atleta(i)) for i, xy in zip(esito.indici, esito.xy, strict=True))


def test_con_due_persone_la_rete_si_ferma_a_chiedere(due_persone, lettore):
    rete = due_persone.Rete()
    esito = riconosci_corpo(lettore, rete, TUTTI)
    assert (esito.motivo_fine, esito.da_scegliere) == ("da scegliere", 0)
    assert esito.indici == [] and esito.visti == []  # quel frame è ancora da fare
    assert np.allclose(esito.persone[0], due_persone.riquadro_allenatrice)
    assert np.allclose(esito.persone[1], due_persone.riquadro(due_persone.atleta(0)))
    assert rete.frame == []  # nessun punto cercato prima di sapere chi è
    # Un punto dell'atleta già segnato dal coach in quel frame basta: non si chiede.
    semi = {0: due_persone.atleta(0)[[11]]}
    esito = riconosci_corpo(lettore, due_persone.Rete(), TUTTI, semi=semi)
    assert esito.motivo_fine == "finito" and esito.indici == TUTTI and _e_l_atleta(due_persone, esito)


def test_si_segue_la_figura_indicata(due_persone, lettore):
    rete = due_persone.Rete()
    indicazioni = {0: due_persone.riquadro(due_persone.atleta(0))}
    esito = riconosci_corpo(lettore, rete, TUTTI, indicazioni=indicazioni)
    assert esito.motivo_fine == "finito" and esito.indici == TUTTI and esito.persi == []
    assert _e_l_atleta(due_persone, esito)
    assert rete.ricerche == 0  # il riquadro del coach basta: le persone non si cercano nemmeno
    # Indicata l'allenatrice, si segue lei: vale quello che dice il coach.
    esito = riconosci_corpo(
        lettore, due_persone.Rete(), TUTTI, indicazioni={0: due_persone.riquadro_allenatrice}
    )
    assert all(np.allclose(xy, due_persone.allenatrice()) for xy in esito.xy)
    # Una rete che non vede l'atleta raccolto sui blocchi: da sola prende l'allenatrice, senza chiedere;
    # con il riquadro del coach segue l'atleta lo stesso.
    cieca = due_persone.Rete(non_visto=lambda indice: indice < 8)
    da_sola = riconosci_corpo(lettore, cieca, TUTTI)
    assert da_sola.motivo_fine == "finito" and np.allclose(da_sola.xy[0], due_persone.allenatrice())
    cieca = due_persone.Rete(non_visto=lambda indice: indice < 8)
    assert _e_l_atleta(due_persone, riconosci_corpo(lettore, cieca, TUTTI, indicazioni=indicazioni))


def test_perso_l_atleta_non_si_passa_all_allenatrice(due_persone, lettore, monkeypatch):
    monkeypatch.setattr(tracciamento, "RIPROVA_FRAME", 3)
    indicazioni = {0: due_persone.riquadro(due_persone.atleta(0))}
    # L'atleta sparisce dal frame 12 (coperto, uscito) e l'allenatrice resta: nessun punto, mai i suoi.
    rete = due_persone.Rete(sparito=lambda indice: indice >= 12)
    esito = riconosci_corpo(lettore, rete, TUTTI, indicazioni=indicazioni)
    assert esito.indici == list(range(12)) and esito.persi == list(range(12, 30))
    assert _e_l_atleta(due_persone, esito) and esito.visti == TUTTI
    assert rete.ricerche == 2  # dopo i frame di riprova, ogni dieci: c'è solo l'allenatrice, lontana
    # Se torna dove lo si aspettava, lo si ritrova fra le persone del fotogramma.
    rete = due_persone.Rete(sparito=lambda indice: 12 <= indice < 20)
    esito = riconosci_corpo(lettore, rete, TUTTI, indicazioni=indicazioni)
    assert esito.indici == [*range(12), *range(26, 30)] and esito.persi == list(range(12, 26))
    assert _e_l_atleta(due_persone, esito)


def test_coperto_per_poco_si_ritrova_senza_cercare(due_persone, lettore):
    indicazioni = {0: due_persone.riquadro(due_persone.atleta(0))}
    rete = due_persone.Rete(sparito=lambda indice: 12 <= indice < 16)
    esito = riconosci_corpo(lettore, rete, TUTTI, indicazioni=indicazioni)
    assert esito.indici == [*range(12), *range(16, 30)] and esito.persi == [12, 13, 14, 15]
    assert _e_l_atleta(due_persone, esito) and rete.ricerche == 0  # lo si aspettava lì, ed era lì


def test_basta_indicarlo_in_un_fotogramma_qualsiasi(due_persone, lettore):
    rete = due_persone.Rete(non_visto=lambda indice: indice < 8)
    indicazioni = {15: due_persone.riquadro(due_persone.atleta(15))}
    fatti = []
    esito = riconosci_nel_tratto(lettore, rete, TUTTI, indicazioni=indicazioni, avanzamento=fatti.append)
    # Dal frame indicato in avanti fino alla fine, poi all'indietro fino all'inizio: tutti, in ordine.
    assert rete.frame == [*range(15, 30), *range(15, -1, -1)]
    assert esito.indici == TUTTI == esito.visti and esito.motivo_fine == "finito"
    assert _e_l_atleta(due_persone, esito) and len(esito.taglia) == len(esito.agganciati) == 30
    assert fatti == list(range(1, 31))  # quanti frame sono fatti, non quale
    # Un'indicazione fuori dal tratto non conta: si parte dall'inizio, e lì le persone sono due.
    esito = riconosci_nel_tratto(lettore, due_persone.Rete(), list(range(10)), indicazioni=indicazioni)
    assert esito.motivo_fine == "da scegliere"
    # Fermato a metà dell'andata, l'indietro non parte.
    rete = due_persone.Rete()
    esito = riconosci_nel_tratto(
        lettore, rete, TUTTI, indicazioni=indicazioni, annulla=lambda: len(rete.frame) >= 5
    )
    assert esito.motivo_fine == "fermato" and esito.indici == list(range(15, 20))


def test_l_indicazione_sta_nella_sessione(due_persone, tmp_path):
    analisi = Analisi.da_video(due_persone.video, cartella_cache=tmp_path / "cache")
    storia = Storia(analisi)
    assert analisi.atleta_indicato() == {}
    analisi.vai(4)
    analisi.indica_atleta((200.0, 150.0, 120.0, 20.0))  # trascinato dal basso a destra: si mette in ordine
    analisi.indica_atleta((10.0, 10.0, 60.0, 90.0), indice=20)
    assert sorted(analisi.atleta_indicato()) == [4, 20]
    assert analisi.atleta_indicato()[4].tolist() == [120.0, 20.0, 200.0, 150.0]
    analisi.indica_atleta((121.0, 21.0, 201.0, 151.0))  # di nuovo nello stesso frame: prende il suo posto
    assert analisi.atleta_indicato()[4].tolist() == [121.0, 21.0, 201.0, 151.0]
    assert storia.registra()
    # Salvata e riaperta c'è ancora.
    file = analisi.salva(tmp_path / "due.tva.json")
    riaperta = Analisi.da_file_sessione(file, cartella_cache=tmp_path / "cache")
    assert sorted(riaperta.atleta_indicato()) == [4, 20]
    # Sta sul fotogramma, non sul suo numero: con il video ritagliato segue il suo fotogramma, e se
    # quello è tagliato via non conta (torna quando il ritaglio si toglie).
    analisi.comincia_da(analisi.tempo_master_ns(2), VIDEO)
    assert sorted(analisi.atleta_indicato()) == [2, 18]
    analisi.comincia_da(analisi.tempo_master_ns(5), VIDEO)
    assert sorted(analisi.atleta_indicato()) == [13]
    analisi.rimetti_tracce()
    assert sorted(analisi.atleta_indicato()) == [4, 20]
    # Tolta; e annullando torna, senza rifare la finestra.
    analisi.togli_atleta_indicato()
    assert analisi.atleta_indicato() == {}
    storia.registra()
    assert storia.annulla() and storia.solo_contenuti and sorted(analisi.atleta_indicato()) == [4, 20]
