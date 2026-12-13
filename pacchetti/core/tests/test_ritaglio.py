"""Il ritaglio delle tracce: la sessione lavora sulla parte tenuta, la registrazione intera resta da
parte con i punti e gli eventi segnati fuori; nel file si scrive tutto, più gli estremi del ritaglio."""

from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from tva_core import (
    VOCABOLARIO_MANUALE,
    Canale,
    Evento,
    ImprontaFile,
    Montaggio,
    OrigineTimestamp,
    Pezzo,
    Provenienza,
    RiferimentoTraccia,
    Ritaglio,
    Sessione,
    Sorgente,
    TracciaEventi,
    TracciaPunti,
    TracciaSegnale,
    TracciaVideo,
    Vocabolario,
    sessione_da_dict,
    sessione_in_dict,
)
from tva_core.ritaglio import dividi_derivata, ritaglia_sorgente, unisci_derivata

MADRE = RiferimentoTraccia("camera", "video")
PASSO = 9000  # tick da 1/90000 s: un fotogramma ogni 0,1 s
PASSO_NS = 100_000_000
CON_FISSI = Vocabolario("prova.fissi", "paline", "paline nella scena", ("palina",), fissi=("palina",))


def _camera(frame: int = 20) -> Sorgente:
    traccia = TracciaVideo(
        "video",
        np.arange(frame, dtype=np.int64) * PASSO,
        Fraction(1, 90000),
        np.arange(frame) % 5 == 0,
        64,
        48,
        0,
        OrigineTimestamp.DISPOSITIVO,
    )
    return Sorgente(
        "camera", Path("/nessuno/camera.mp4"), "video", ImprontaFile("c", 0, 0), "pts", (traccia,)
    )


def _sensore(campioni: int = 400) -> Sorgente:
    tempi = np.arange(campioni, dtype=np.int64) * 10_000_000  # 100 Hz, 4 s
    traccia = TracciaSegnale(
        "imu",
        tempi,
        np.arange(campioni, dtype=np.float64).reshape(-1, 1),
        (Canale("ax", "accelerazione", "m/s²", "x"),),
        OrigineTimestamp.DISPOSITIVO,
    )
    return Sorgente("imu", Path("/nessuno/imu.csv"), "segnale", ImprontaFile("i", 0, 0), "ns", (traccia,))


def _punti(frame: list[int]) -> TracciaPunti:
    n = len(frame)
    return TracciaPunti(
        "anca dx",
        MADRE,
        VOCABOLARIO_MANUALE.id,
        "anca dx",
        np.array(frame, dtype=np.int64) * PASSO,
        np.column_stack([np.array(frame, dtype=float), np.full(n, 7.0)]),
        (Provenienza.MISURATO_MANUALE,) * n,
        (None,) * n,
    )


def _eventi(frame: list[int]) -> TracciaEventi:
    return TracciaEventi(
        "eventi",
        MADRE,
        tuple(Evento(f * PASSO, f"contatto {f}", Provenienza.MISURATO_MANUALE) for f in frame),
    )


@pytest.fixture
def sessione() -> Sessione:
    s = Sessione("prova")
    s.aggiungi_sorgente(_camera())
    s.aggiungi_sorgente(_sensore())
    s.imposta_riferimento("camera")
    s.vocabolari[VOCABOLARIO_MANUALE.id] = VOCABOLARIO_MANUALE
    s.vocabolari[CON_FISSI.id] = CON_FISSI
    s.imposta_derivata(_punti([0, 3, 8, 12, 19]))
    s.imposta_derivata(_eventi([2, 9, 17]))
    palina = TracciaPunti.vuota("palina", MADRE, CON_FISSI.id, "palina", fisso=True)
    s.imposta_derivata(palina.con_campione(PASSO, 30.0, 40.0, Provenienza.MISURATO_MANUALE))
    return s


def test_il_ritaglio_e_le_sue_fette():
    assert Ritaglio().intero and not Ritaglio(inizio_ns=5).intero
    with pytest.raises(ValueError):
        Ritaglio(10, 5)
    assert Ritaglio.da_dict(Ritaglio(3, None).in_dict()) == Ritaglio(3, None)
    camera = ritaglia_sorgente(_camera(), Ritaglio(5 * PASSO_NS, 14 * PASSO_NS))
    video = camera.tracce[0]
    assert video.pts.tolist() == [f * PASSO for f in range(5, 15)]  # estremi compresi
    assert video.chiave.tolist() == [f % 5 == 0 for f in range(5, 15)]
    assert int(video.tempi_ns[0]) == 5 * PASSO_NS
    sensore = ritaglia_sorgente(_sensore(), Ritaglio(None, 1_000_000_000)).tracce[0]
    assert len(sensore) == 101 and sensore.valori[-1, 0] == 100
    assert ritaglia_sorgente(_camera(), Ritaglio()) is not None
    with pytest.raises(ValueError, match="non resta nulla"):
        ritaglia_sorgente(_camera(), Ritaglio(5 * PASSO_NS, 5 * PASSO_NS))  # un solo fotogramma


def test_punti_ed_eventi_si_dividono_e_si_riuniscono():
    punti = _punti([0, 3, 8, 12, 19])
    dentro, fuori = dividi_derivata(punti, 3 * PASSO, 12 * PASSO)
    assert dentro.pts.tolist() == [3 * PASSO, 8 * PASSO, 12 * PASSO]
    assert fuori.pts.tolist() == [0, 19 * PASSO] and fuori.xy[:, 0].tolist() == [0.0, 19.0]
    intera = unisci_derivata(dentro, fuori)
    assert intera.pts.tolist() == punti.pts.tolist() and np.array_equal(intera.xy, punti.xy)
    assert dividi_derivata(punti, 0, 19 * PASSO) == (punti, None)  # tutto dentro: la traccia stessa
    eventi = _eventi([2, 9, 17])
    dentro, fuori = dividi_derivata(eventi, 3 * PASSO, 12 * PASSO)
    assert [e.etichetta for e in dentro.eventi] == ["contatto 9"]
    assert [e.etichetta for e in fuori.eventi] == ["contatto 2", "contatto 17"]
    assert unisci_derivata(dentro, fuori).eventi == eventi.eventi
    # Un'altra traccia con lo stesso nome (un altro video): quello che era da parte non si mischia.
    altrove = TracciaEventi("eventi", RiferimentoTraccia("altra", "video"), ())
    assert unisci_derivata(altrove, fuori) is altrove


def test_la_sessione_lavora_sulla_parte_tenuta(sessione):
    intera = sessione.sorgenti["camera"]
    sessione.imposta_ritaglio("camera", Ritaglio(3 * PASSO_NS, 12 * PASSO_NS))
    video = sessione.traccia(MADRE)
    assert len(video) == 10 and int(video.pts[0]) == 3 * PASSO
    assert sessione.intera("camera") is intera and sessione.sorgenti_intere()["camera"] is intera
    assert sessione.intera("imu") is sessione.sorgenti["imu"]
    # Punti ed eventi: solo quelli dei frame tenuti; la palina, fissa, resta dov'è.
    assert sessione.derivate["anca dx"].pts.tolist() == [3 * PASSO, 8 * PASSO, 12 * PASSO]
    assert [e.etichetta for e in sessione.derivate["eventi"].eventi] == ["contatto 9"]
    assert len(sessione.derivate["palina"]) == 1
    # Un punto nuovo si segna solo su un frame che c'è.
    sessione.imposta_derivata(
        sessione.derivate["anca dx"].con_campione(5 * PASSO, 5.0, 7.0, Provenienza.MISURATO_MANUALE)
    )
    with pytest.raises(ValueError, match="frame inesistenti"):
        sessione.imposta_derivata(
            sessione.derivate["anca dx"].con_campione(0, 0.0, 7.0, Provenienza.MISURATO_MANUALE)
        )
    # Le tracce intere: tutto, con il punto nuovo; chiesto due volte, gli stessi oggetti.
    intere = {d.nome: d for d in sessione.derivate_intere()}
    assert intere["anca dx"].pts.tolist() == [f * PASSO for f in (0, 3, 5, 8, 12, 19)]
    assert all(a is b for a, b in zip(sessione.derivate_intere(), intere.values(), strict=True))
    # Il ritaglio si allarga: rientra quello che torna dentro.
    sessione.imposta_ritaglio("camera", Ritaglio(None, 12 * PASSO_NS))
    assert sessione.derivate["anca dx"].pts.tolist() == [f * PASSO for f in (0, 3, 5, 8, 12)]
    assert [e.etichetta for e in sessione.derivate["eventi"].eventi] == ["contatto 2", "contatto 9"]
    # E si toglie: tutto come prima, più il punto nuovo.
    sessione.imposta_ritaglio("camera", None)
    assert sessione.sorgenti["camera"] is intera and not sessione.ritagli
    assert sessione.derivate["anca dx"].pts.tolist() == [f * PASSO for f in (0, 3, 5, 8, 12, 19)]
    assert len(sessione.derivate["eventi"].eventi) == 3
    assert sessione.derivate_intere() == list(sessione.derivate.values())


def test_un_ritaglio_che_non_lascia_nulla_non_cambia_nulla(sessione):
    sessione.imposta_ritaglio("imu", Ritaglio(1_000_000_000, 2_000_000_000))
    prima = sessione.sorgenti["imu"]
    with pytest.raises(ValueError):
        sessione.imposta_ritaglio("imu", Ritaglio(9_000_000_000, None))
    assert sessione.sorgenti["imu"] is prima and sessione.ritagli["imu"] == Ritaglio(
        1_000_000_000, 2_000_000_000
    )
    assert len(sessione.traccia(RiferimentoTraccia("imu", "imu"))) == 101


def test_una_traccia_tolta_non_torna_con_il_ritaglio(sessione):
    sessione.imposta_ritaglio("camera", Ritaglio(3 * PASSO_NS, 12 * PASSO_NS))
    sessione.rimuovi_derivata("eventi")
    sessione.imposta_ritaglio("camera", None)
    assert "eventi" not in sessione.derivate and len(sessione.derivate_intere()) == 2


def test_una_sorgente_nuova_al_posto_della_vecchia_tiene_il_ritaglio(sessione):
    sessione.imposta_ritaglio("imu", Ritaglio(1_000_000_000, 2_000_000_000))
    nuova = _sensore(300)
    sessione.sostituisci_sorgente(nuova)
    assert sessione.intera("imu") is nuova and len(sessione.sorgenti["imu"].tracce[0]) == 101
    sessione.sostituisci_sorgente(_sensore(50))  # mezzo secondo: il ritaglio non lascia nulla, resta intera
    assert "imu" not in sessione.ritagli and len(sessione.sorgenti["imu"].tracce[0]) == 50


def test_nel_file_c_e_tutto_e_alla_riapertura_il_ritaglio_torna(sessione):
    sessione.imposta_ritaglio("camera", Ritaglio(3 * PASSO_NS, 12 * PASSO_NS))
    sessione.imposta_ritaglio("imu", Ritaglio(None, 1_000_000_000))
    dati = sessione_in_dict(sessione)
    assert dati["versione"] == "0.15"
    assert dati["ritagli"] == [
        {"sorgente": "camera", "inizio_ns": 3 * PASSO_NS, "fine_ns": 12 * PASSO_NS},
        {"sorgente": "imu", "inizio_ns": None, "fine_ns": 1_000_000_000},
    ]
    assert next(s for s in dati["sorgenti"] if s["id"] == "camera")["tracce"][0]["frame"] == 20
    assert next(s for s in dati["sorgenti"] if s["id"] == "imu")["tracce"][0]["campioni"] == 400
    anca = next(d for d in dati["derivate"] if d["nome"] == "anca dx")
    assert anca["pts"] == [f * PASSO for f in (0, 3, 8, 12, 19)]  # anche la parte tagliata
    # Alla riapertura le sorgenti arrivano intere, come le rilegge tva_io.
    riaperta = sessione_da_dict(dati, {"camera": _camera(), "imu": _sensore()})
    assert riaperta.ritagli == sessione.ritagli
    assert len(riaperta.traccia(MADRE)) == 10 and len(riaperta.sorgenti["imu"].tracce[0]) == 101
    assert riaperta.derivate["anca dx"].pts.tolist() == [3 * PASSO, 8 * PASSO, 12 * PASSO]
    assert sessione_in_dict(riaperta) == dati
    # Annulla e ripeti: senza le tracce nel testo, con quelle intere date a parte.
    leggero = sessione_in_dict(sessione, con_derivate=False)
    tornata = sessione_da_dict(leggero, sessione.sorgenti_intere(), sessione.derivate_intere())
    assert sessione_in_dict(tornata) == dati
    # Un file cambiato, più corto del ritaglio: la sorgente resta intera, senza errori.
    corta = sessione_da_dict({**dati, "derivate": []}, {"camera": _camera(3), "imu": _sensore()})
    assert "camera" not in corta.ritagli and len(corta.traccia(MADRE)) == 3


def test_il_montaggio_segue_il_ritaglio():
    montaggio = Montaggio(
        (Pezzo(0.0, 2.0), Pezzo(2.0, 2.0, 1.0, 1.5), Pezzo(2.0, 5.0, 0.25), Pezzo(6.0, 8.0)),
        (("camera 2", 4.0),),
    )
    # Tolto il primo secondo e mezzo e tutto dopo i 7 s: i tempi ripartono da zero.
    dopo = montaggio.sul_tratto(0.0, 5.5, -1.5)
    assert [(p.inizio_s, p.fine_s, p.velocita) for p in dopo.pezzi] == [
        (0.0, 0.5, 1.0), (0.5, 0.5, 1.0), (0.5, 3.5, 0.25), (4.5, 5.5, 1.0),
    ]  # fmt: skip
    assert dopo.pezzi[1].fermo_s == 1.5 and dopo.cambi == (("camera 2", 2.5),)
    # Il fermo immagine cade fuori: sparisce. Non resta nessun pezzo: None, vale tutta la sessione.
    assert [p.fermo for p in montaggio.sul_tratto(2.5, 4.0).pezzi] == [False]
    assert montaggio.sul_tratto(10.0, 12.0) is None
    assert Montaggio((Pezzo(1.0, 3.0),)).sul_tratto(0.0, 9.0) == Montaggio((Pezzo(1.0, 3.0),))
