import json
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from tva_core import (
    VERSIONE,
    VOCABOLARIO_MANUALE,
    Evento,
    ImprontaFile,
    Operazione,
    OrigineTimestamp,
    Provenienza,
    Ricetta,
    RiferimentoTraccia,
    Sessione,
    Sorgente,
    TracciaEventi,
    TracciaPunti,
    TracciaVideo,
    calcola,
    sessione_da_dict,
    sessione_in_dict,
    sorgente_da_dict,
)

P = Provenienza
TB = Fraction(1, 90000)
PTS = [i * 194 for i in range(10)]
VIDEO = RiferimentoTraccia("cam", "video")
VOC = VOCABOLARIO_MANUALE.id


def _punti(nome, campioni, madre=VIDEO, punto="ginocchio dx"):
    traccia = TracciaPunti.vuota(nome, madre, VOC, punto)
    for pts, x, y, *prov in campioni:
        traccia = traccia.con_campione(pts, x, y, prov[0] if prov else P.MISURATO_MANUALE, "tap")
    return traccia


def test_distanza_e_angolo():
    a = _punti("a", [(0, 0.0, 0.0)])
    b = _punti("b", [(0, 3.0, 4.0)])
    c = _punti("c", [(0, 6.0, 0.0)])
    assert calcola("d", Ricetta(Operazione.DISTANZA, ("a", "b")), [a, b]).valori.tolist() == [5.0]
    angolo = calcola("ang", Ricetta(Operazione.ANGOLO, ("a", "b", "c")), [a, b, c])
    assert angolo.valori[0] == pytest.approx(2 * np.degrees(np.arctan2(3, 4)))
    assert (angolo.unita, angolo.piano) == ("gradi", "immagine")
    dritto = calcola("x", Ricetta(Operazione.ANGOLO, ("a", "b", "c")), [a, _punti("b", [(0, 3.0, 0.0)]), c])
    assert dritto.valori[0] == pytest.approx(180.0)


def test_misura_solo_dove_ci_sono_tutti_i_punti():
    a = _punti("a", [(0, 0, 0), (194, 0, 0), (388, 0, 0)])
    b = _punti("b", [(0, 1, 0), (388, 2, 0)])  # manca al frame 194: dato assente
    misura = calcola("d", Ricetta(Operazione.DISTANZA, ("a", "b")), [a, b])
    assert misura.pts.tolist() == [0, 388]
    assert misura.valori.tolist() == [1.0, 2.0]


def test_provenienza_piu_debole_campione_per_campione():
    a = _punti("a", [(0, 0, 0, P.MISURATO_AUTOMATICO), (194, 0, 0, P.MISURATO_AUTOMATICO)])
    b = _punti("b", [(0, 1, 0, P.MISURATO_MANUALE), (194, 1, 0, P.DEDOTTO)])
    misura = calcola("d", Ricetta(Operazione.DISTANZA, ("a", "b")), [a, b])
    assert misura.provenienze == (P.MISURATO_MANUALE, P.DEDOTTO)


def test_angolo_senza_segmento_e_dato_assente():
    a, b = _punti("a", [(0, 1, 1), (194, 0, 0)]), _punti("b", [(0, 1, 1), (194, 1, 0)])
    c = _punti("c", [(0, 2, 2), (194, 1, 1)])
    misura = calcola("ang", Ricetta(Operazione.ANGOLO, ("a", "b", "c")), [a, b, c])
    assert misura.pts.tolist() == [194]


def test_ricetta_e_ingredienti_validi():
    with pytest.raises(ValueError):
        Ricetta(Operazione.ANGOLO, ("a", "b"))
    altro_video = RiferimentoTraccia("altra", "video")
    with pytest.raises(ValueError):
        calcola(
            "d", Ricetta(Operazione.DISTANZA, ("a", "b")), [_punti("a", []), _punti("b", [], altro_video)]
        )


def test_correggere_un_campione_lo_sostituisce():
    traccia = _punti("a", [(0, 1, 1), (388, 3, 3)]).con_campione(194, 2, 2, P.MISURATO_MANUALE)
    assert traccia.pts.tolist() == [0, 194, 388]
    corretta = traccia.con_campione(194, 9, 9, P.MISURATO_MANUALE, "correzione")
    assert corretta.xy[1].tolist() == [9, 9] and corretta.metodi[1] == "correzione"
    assert len(corretta) == 3 and len(corretta.senza_campione(194)) == 2


# --------------------------------------------------------------------------- nella sessione


@pytest.fixture
def sessione():
    video = TracciaVideo(
        "video", np.array(PTS), TB, np.arange(10) == 0, 1280, 720, 0, OrigineTimestamp.DISPOSITIVO
    )
    s = Sessione("s")
    s.aggiungi_sorgente(Sorgente("cam", Path("/c.mp4"), "video", ImprontaFile("x", 1, 1), "pts", (video,)))
    s.vocabolari[VOC] = VOCABOLARIO_MANUALE
    for nome, x in (("anca dx", 0.0), ("ginocchio dx", 1.0), ("caviglia dx", 2.0)):
        s.imposta_derivata(_punti(nome, [(p, x, float(p % 3)) for p in PTS[:5]], punto=nome))
    s.imposta_misura("ginocchio", Ricetta(Operazione.ANGOLO, ("anca dx", "ginocchio dx", "caviglia dx")))
    return s


def test_la_misura_segue_la_correzione_del_punto(sessione):
    prima = sessione.calcola_misura("ginocchio").valori.copy()
    ginocchio = sessione.derivate["ginocchio dx"]
    sessione.imposta_derivata(ginocchio.con_campione(PTS[0], 1.0, 50.0, P.MISURATO_MANUALE, "correzione"))
    dopo = sessione.calcola_misura("ginocchio").valori
    assert dopo[0] != prima[0]
    assert np.array_equal(dopo[1:], prima[1:])


def test_validazioni(sessione):
    with pytest.raises(ValueError, match="frame inesistenti"):
        sessione.imposta_derivata(_punti("x", [(193, 0, 0)], punto="polso dx"))
    with pytest.raises(ValueError, match="non è nel vocabolario"):
        sessione.imposta_derivata(_punti("x", [(0, 0, 0)], punto="gomito centrale"))
    with pytest.raises(KeyError):
        sessione.imposta_derivata(TracciaPunti.vuota("x", VIDEO, "vocabolario.ignoto", "anca dx"))
    with pytest.raises(ValueError, match="usata dalle misure"):
        sessione.rimuovi_derivata("anca dx")
    with pytest.raises(KeyError):
        sessione.imposta_misura("m", Ricetta(Operazione.DISTANZA, ("anca dx", "inesistente")))


def test_tempi_locali_dalla_madre(sessione):
    tempi = sessione.tempi_locali(sessione.derivate["anca dx"])
    assert tempi.tolist() == [round(p * 10**9 / 90000) for p in PTS[:5]]


def test_derivate_e_misure_nel_file_di_sessione(sessione):
    eventi = TracciaEventi("appoggi", VIDEO, ()).con_evento(
        Evento(PTS[3], "contatto dx", P.MISURATO_MANUALE, "tap")
    )
    sessione.imposta_derivata(eventi.con_evento(Evento(PTS[1], "stacco sx", P.MISURATO_MANUALE, "tap")))
    dati = json.loads(json.dumps(sessione_in_dict(sessione)))
    assert dati["versione"] == "{}.{}".format(*VERSIONE)

    def carica(_sorgente, _traccia):
        return np.array(PTS), np.arange(10) == 0

    riaperta = sessione_da_dict(dati, {"cam": sorgente_da_dict(dati["sorgenti"][0], carica)})
    assert riaperta.vocabolari[VOC] == VOCABOLARIO_MANUALE
    assert [e.etichetta for e in riaperta.derivate["appoggi"].eventi] == ["stacco sx", "contatto dx"]
    originale, ricalcolata = sessione.calcola_misura("ginocchio"), riaperta.calcola_misura("ginocchio")
    assert np.array_equal(originale.valori, ricalcolata.valori)
    assert originale.provenienze == ricalcolata.provenienze
    assert riaperta.derivate["anca dx"].metodi == ("tap",) * 5


def test_campioni_a_blocchi_sostituiscono_quelli_negli_stessi_frame():
    base = _punti("a", [(0, 1, 1), (194, 2, 2), (388, 3, 3)])
    seguita = base.con_campioni(np.array([194, 582]), np.array([[9, 9], [7, 7]]), P.MISURATO_AUTOMATICO, "lk")
    assert seguita.pts.tolist() == [0, 194, 388, 582]
    assert seguita.xy[1].tolist() == [9, 9] and seguita.xy[3].tolist() == [7, 7]
    assert seguita.provenienze == (
        P.MISURATO_MANUALE,
        P.MISURATO_AUTOMATICO,
        P.MISURATO_MANUALE,
        P.MISURATO_AUTOMATICO,
    )
    assert seguita.metodi == ("tap", "lk", "tap", "lk")


def test_campioni_a_blocchi_ognuno_con_la_sua_provenienza():
    base = _punti("a", [(0, 1, 1), (194, 2, 2)])
    nuova = base.con_campioni(
        np.array([388, 582]),
        np.array([[3, 3], [4, 4]]),
        [P.MISURATO_AUTOMATICO, P.DEDOTTO],
        ["rete", "rete, voto basso"],
    )
    assert nuova.provenienze[2:] == (P.MISURATO_AUTOMATICO, P.DEDOTTO)
    assert nuova.metodi == ("tap", "tap", "rete", "rete, voto basso")
    with pytest.raises(ValueError, match="per campione"):
        base.con_campioni(np.array([388, 582]), np.array([[3, 3], [4, 4]]), [P.DEDOTTO], "rete")


def test_togliere_tanti_campioni_insieme():
    base = _punti("a", [(0, 1, 1), (194, 2, 2), (388, 3, 3)])
    assert base.senza_campioni(np.array([776])) is base
    ridotta = base.senza_campioni(np.array([0, 388, 776]))
    assert ridotta.pts.tolist() == [194] and ridotta.xy.tolist() == [[2, 2]]
    assert ridotta.provenienze == (P.MISURATO_MANUALE,) and ridotta.metodi == ("tap",)
