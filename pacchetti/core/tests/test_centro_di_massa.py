import json
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from tva_core import (
    DE_LEVA_FEMMINE,
    DE_LEVA_MASCHI,
    DEMPSTER_WINTER,
    MODELLI,
    VERSIONE,
    VOCABOLARIO_MANUALE,
    ImprontaFile,
    Operazione,
    Orientamento,
    OrigineTimestamp,
    Provenienza,
    Ricetta,
    RicettaCentroDiMassa,
    RiferimentoTraccia,
    Sessione,
    Sorgente,
    TracciaPunti,
    TracciaVideo,
    Verso,
    centro_di_massa,
    estende,
    sessione_da_dict,
    sessione_in_dict,
    sorgente_da_dict,
)

P = Provenienza
VIDEO = RiferimentoTraccia("cam", "video")

# Una posa di corsa vista di lato (pixel, y in basso), con tutti i punti dei due modelli.
POSA = {
    "vertice": (505, 95), "mandibola": (512, 140), "orecchio dx": (505, 125), "orecchio sx": (503, 126),
    "spalla dx": (500, 190), "spalla sx": (494, 192), "gomito dx": (540, 260), "gomito sx": (450, 250),
    "polso dx": (590, 230), "polso sx": (430, 320), "mano dx": (605, 222), "mano sx": (425, 338),
    "anca dx": (480, 370), "anca sx": (476, 372), "ginocchio dx": (580, 420), "ginocchio sx": (440, 500),
    "caviglia dx": (560, 560), "caviglia sx": (380, 560), "metatarso dx": (600, 585),
    "metatarso sx": (370, 600), "tallone dx": (545, 575), "tallone sx": (365, 575),
    "punta dx": (615, 588), "punta sx": (372, 610),
}  # fmt: skip


def _tracce(posa, provenienze=None, frame=0):
    tracce = {}
    for punto, (x, y) in posa.items():
        prov = (provenienze or {}).get(punto, P.MISURATO_MANUALE)
        tracce[punto] = TracciaPunti.vuota(punto, VIDEO, VOCABOLARIO_MANUALE.id, punto).con_campione(
            frame, x, y, prov
        )
    return tracce


def _cm(modello, posa, **opzioni):
    ricetta = RicettaCentroDiMassa(modello.id, VIDEO, {p: p for p in modello.punti})
    return centro_di_massa("cm", ricetta, _tracce(posa, **opzioni))


def test_coefficienti_delle_fonti():
    """Valori copiati dalle tabelle: questo test li blocca contro errori di battitura."""
    dempster = {s.nome: (s.massa, s.posizione) for s in DEMPSTER_WINTER.segmenti}
    assert dempster["testa e collo"] == (0.081, 0.0)
    assert dempster["tronco"] == (0.497, 0.50)
    assert dempster["avambraccio e mano dx"] == (0.022, 0.682)
    assert dempster["coscia sx"] == (0.100, 0.433)
    assert dempster["gamba dx"] == (0.0465, 0.433)
    maschi = {s.nome: (s.massa, s.posizione) for s in DE_LEVA_MASCHI.segmenti}
    femmine = {s.nome: (s.massa, s.posizione) for s in DE_LEVA_FEMMINE.segmenti}
    assert maschi["coscia dx"] == pytest.approx((0.1416, 0.4095))
    assert femmine["coscia dx"] == pytest.approx((0.1478, 0.3612))
    assert maschi["tronco"] == pytest.approx((0.4346, 0.4310))  # dalle spalle alle anche
    assert femmine["mano sx"] == pytest.approx((0.0056, 0.7474))
    for modello in MODELLI.values():
        assert modello.massa_totale == pytest.approx(1.0, abs=2e-4)
        assert modello.punti <= set(VOCABOLARIO_MANUALE.punti)


@pytest.mark.parametrize("modello", list(MODELLI.values()), ids=lambda m: m.id)
def test_proprieta_fisiche(modello):
    tutti_uguali = _cm(modello, dict.fromkeys(POSA, (7.0, 9.0)))
    assert tutti_uguali.xy[0] == pytest.approx((7.0, 9.0))
    base = _cm(modello, POSA).xy[0]
    spostata = _cm(modello, {p: (x + 13, y - 5) for p, (x, y) in POSA.items()}).xy[0]
    assert spostata == pytest.approx(base + np.array([13, -5]))


def test_peso_del_ginocchio_con_dempster():
    base = _cm(DEMPSTER_WINTER, POSA).xy[0]
    x, y = POSA["ginocchio dx"]
    spostata = _cm(DEMPSTER_WINTER, {**POSA, "ginocchio dx": (x + 10, y)}).xy[0]
    # Il ginocchio è la fine della coscia (43,3% da anca) e l'origine della gamba (43,3% da ginocchio).
    peso = 0.100 * 0.433 + 0.0465 * (1 - 0.433)
    assert spostata - base == pytest.approx((10 * peso, 0))


@pytest.mark.parametrize("modello", list(MODELLI.values()), ids=lambda m: m.id)
def test_lato_lontano_non_toccato(modello):
    base = _cm(modello, POSA).xy[0]
    senza = {p: v for p, v in POSA.items() if p not in ("anca sx", "spalla sx")}
    ridotta = _cm(modello, senza)  # anca e spalla lontane: si usano quelle vicine
    assert len(ridotta) == 1
    assert np.hypot(*(ridotta.xy[0] - base)) < 2.0  # pochi pixel: le due anche sono vicine
    senza_ginocchio_sx = {p: v for p, v in POSA.items() if p != "ginocchio sx"}
    assert len(_cm(modello, senza_ginocchio_sx)) == 0  # il ginocchio non si sostituisce: dato assente


@pytest.mark.parametrize("modello", list(MODELLI.values()), ids=lambda m: m.id)
def test_tanti_frame_insieme_come_uno_alla_volta(modello):
    """In una prova i punti mancano qua e là e le provenienze cambiano da un frame all'altro: il
    centro di massa di tutti i frame insieme è quello di ogni frame calcolato da solo."""
    rng = np.random.default_rng(4)
    frame = [0, 3000, 6000, 9000, 12000, 15000]
    pose = []
    for n in frame:
        posa = {p: (x + n / 300 + rng.normal(0, 3), y + rng.normal(0, 3)) for p, (x, y) in POSA.items()}
        provenienze = {p: P.MISURATO_AUTOMATICO for p in posa}
        pose.append((posa, provenienze))
    del pose[1][0]["anca sx"], pose[1][0]["spalla sx"]  # il lato lontano non toccato: si sostituisce
    del pose[2][0]["ginocchio sx"]  # manca un segmento: dato assente
    pose[3][1]["gomito dx"] = P.DEDOTTO  # un punto stimato
    pose[4][0].clear()  # nessun punto in questo frame
    pose[5][1]["polso sx"] = P.MISURATO_MANUALE
    tracce: dict[str, TracciaPunti] = {}
    for n, (posa, provenienze) in zip(frame, pose, strict=True):
        for punto, (x, y) in posa.items():
            traccia = tracce.get(punto) or TracciaPunti.vuota(punto, VIDEO, VOCABOLARIO_MANUALE.id, punto)
            tracce[punto] = traccia.con_campione(n, x, y, provenienze[punto])
    ricetta = RicettaCentroDiMassa(modello.id, VIDEO, {p: p for p in modello.punti})
    insieme = centro_di_massa("cm", ricetta, tracce)
    assert insieme.pts.tolist() == [0, 3000, 9000, 15000]
    for n, (posa, provenienze) in zip(frame, pose, strict=True):
        da_solo = centro_di_massa("cm", ricetta, _tracce(posa, provenienze, frame=n))
        if not len(da_solo):
            assert n not in insieme.pts
            continue
        riga = int(np.flatnonzero(insieme.pts == n)[0])
        assert np.array_equal(insieme.xy[riga], da_solo.xy[0])
        assert insieme.provenienze[riga] is da_solo.provenienze[0]
    assert insieme.provenienze == (P.DICHIARATO, P.DICHIARATO, P.DEDOTTO, P.DICHIARATO)
    assert tracce["gomito dx"].forze.tolist() == [0, 0, 0, 3, 0]  # il posto nell'ordine di forza
    with pytest.raises(ValueError):
        tracce["gomito dx"].forze[0] = 1


def test_provenienza():
    assert _cm(DEMPSTER_WINTER, POSA).provenienze == (P.DICHIARATO,)  # il modello è un'ipotesi
    nascosto = _cm(DEMPSTER_WINTER, POSA, provenienze={"gomito sx": P.DEDOTTO})
    assert nascosto.provenienze == (P.DEDOTTO,)
    assert nascosto.metodi == ("dempster-winter",)


def test_vocabolario_esteso_in_modo_compatibile():
    ridotto = replace(
        VOCABOLARIO_MANUALE,
        punti=tuple(
            p for p in VOCABOLARIO_MANUALE.punti if p not in {"vertice", "mandibola", "mano dx", "mano sx"}
        ),
    )
    assert estende(VOCABOLARIO_MANUALE, ridotto)
    alterato = replace(ridotto, guida={**ridotto.guida, "punta dx": "altro"})
    assert not estende(VOCABOLARIO_MANUALE, alterato)


def test_centro_di_massa_nella_sessione_e_nel_file():
    video = TracciaVideo("video", np.array([0, 3000]), Fraction(1, 90000), np.array([True, False]),
                         1280, 720, 0, OrigineTimestamp.DISPOSITIVO)  # fmt: skip
    s = Sessione("s")
    s.aggiungi_sorgente(Sorgente("cam", Path("/c.mp4"), "video", ImprontaFile("x", 1, 1), "pts", (video,)))
    s.vocabolari[VOCABOLARIO_MANUALE.id] = VOCABOLARIO_MANUALE
    for traccia in _tracce(POSA).values():
        s.imposta_derivata(traccia)
    s.imposta_punto_calcolato("cm", RicettaCentroDiMassa("de-leva-1996-maschi", VIDEO, {p: p for p in POSA}))
    s.imposta_misura("piede", Ricetta(Operazione.DISTANZA_IN_AVANTI, ("cm", "metatarso dx")))
    s.imposta_orientamento(VIDEO, Orientamento.dichiarato(Verso.DESTRA))
    cm = s.calcola_punto("cm")
    avanti = s.calcola_misura("piede")
    assert avanti.valori[0] == pytest.approx(POSA["metatarso dx"][0] - cm.xy[0][0])
    assert avanti.provenienze == (P.DICHIARATO,)

    dati = json.loads(json.dumps(sessione_in_dict(s)))
    assert dati["versione"] == "{}.{}".format(*VERSIONE)
    sorgente = sorgente_da_dict(
        dati["sorgenti"][0], lambda *_: (np.array([0, 3000]), np.array([True, False]))
    )
    riaperta = sessione_da_dict(dati, {"cam": sorgente})
    assert riaperta.calcola_punto("cm").xy[0] == pytest.approx(cm.xy[0])
    assert riaperta.calcola_misura("piede").valori[0] == pytest.approx(avanti.valori[0])


def test_il_centro_di_massa_si_ricalcola_solo_quando_cambia_un_suo_punto():
    video = TracciaVideo("video", np.array([0, 3000]), Fraction(1, 90000), np.array([True, False]),
                         1280, 720, 0, OrigineTimestamp.DISPOSITIVO)  # fmt: skip
    s = Sessione("s")
    s.aggiungi_sorgente(Sorgente("cam", Path("/c.mp4"), "video", ImprontaFile("x", 1, 1), "pts", (video,)))
    s.vocabolari[VOCABOLARIO_MANUALE.id] = VOCABOLARIO_MANUALE
    tracce = _tracce(POSA)
    for traccia in tracce.values():
        s.imposta_derivata(traccia)
    s.imposta_punto_calcolato("cm", RicettaCentroDiMassa("de-leva-1996-maschi", VIDEO, {p: p for p in POSA}))
    s.imposta_misura("piede", Ricetta(Operazione.DISTANZA_IN_AVANTI, ("cm", "metatarso dx")))
    s.imposta_orientamento(VIDEO, Orientamento.dichiarato(Verso.DESTRA))
    cm = s.calcola_punto("cm")
    assert s.calcola_punto("cm") is cm and s.traccia_punti("cm") is cm  # lo stesso, non rifatto
    prima = s.calcola_misura("piede").valori[0]
    # Un punto del modello spostato di 40 pixel: il centro di massa è un altro, e la misura lo segue.
    spalla = tracce["spalla dx"]
    s.imposta_derivata(replace(spalla, xy=spalla.xy + np.array([40.0, 0.0])))
    spostato = s.calcola_punto("cm")
    assert spostato is not cm and spostato.xy[0][0] > cm.xy[0][0]
    assert s.calcola_misura("piede").valori[0] == pytest.approx(prima - (spostato.xy[0][0] - cm.xy[0][0]))
    # Una ricetta nuova (un altro modello) non riusa il conto di prima.
    s.punti_calcolati.pop("cm")
    s.imposta_punto_calcolato("cm", RicettaCentroDiMassa("dempster-winter", VIDEO, {p: p for p in POSA}))
    assert s.calcola_punto("cm") is not spostato
    assert '"_calcolati"' not in json.dumps(sessione_in_dict(s))  # e non finisce nel file
