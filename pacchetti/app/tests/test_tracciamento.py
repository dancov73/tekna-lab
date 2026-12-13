"""Inseguimento nel video sintetico: l'angolo del quadrato si sposta di (8, 3) pixel a frame."""

import numpy as np
import pytest

from tva_app.controllo import Analisi
from tva_app.tracciamento import insegui, riconosci_aruco
from tva_core import Provenienza
from tva_io import LettoreFrame, leggi_tabella_pts
from tva_vision import TINTE, DefinizioneMarker, TipoMarker


def _vero(indice):
    return 8 * indice + 2.0, 3 * indice + 2.0


@pytest.mark.parametrize(("partenza", "arrivo"), [(4, 29), (25, 4)], ids=["avanti", "indietro"])
def test_inseguimento_preciso_nei_due_versi(video_di_prova, partenza, arrivo):
    tabella = leggi_tabella_pts(video_di_prova)
    with LettoreFrame(video_di_prova, tabella.pts, tabella.chiave) as lettore:
        esito = insegui(lettore, partenza, _vero(partenza), arrivo)
    passo = 1 if arrivo > partenza else -1
    assert esito.indici == list(range(partenza + passo, arrivo + passo, passo))
    errori = [
        np.hypot(x - _vero(i)[0], y - _vero(i)[1]) for i, (x, y) in zip(esito.indici, esito.xy, strict=True)
    ]
    assert np.mean(errori) < 0.4 and max(errori) < 1.5  # su video compresso, con 8 px di moto a frame
    assert "Lucas-Kanade" in esito.metodo and "arrivato" in esito.motivo_fine


def test_inseguimento_annullato(video_di_prova):
    tabella = leggi_tabella_pts(video_di_prova)
    with LettoreFrame(video_di_prova, tabella.pts, tabella.chiave) as lettore:
        esito = insegui(lettore, 4, _vero(4), 29, annulla=lambda: True)
    assert esito.indici == []


def test_i_tap_del_coach_fanno_da_confine(video_di_prova, cache):
    analisi = Analisi.da_video(video_di_prova, **cache)
    analisi.punto_corrente = "caviglia dx"
    analisi.vai(4)
    with pytest.raises(ValueError, match="tocca"):
        analisi.seme_inseguimento()
    analisi.tocca(*_vero(4))
    assert analisi.seme_inseguimento() == _vero(4)
    assert analisi.limite_inseguimento(avanti=True) == 29
    analisi.vai(15)
    analisi.tocca(*_vero(15), nascosto=True)  # anche un tap "nascosto" è del coach
    analisi.vai(4)
    assert analisi.limite_inseguimento(avanti=True) == 14
    assert analisi.limite_inseguimento(avanti=False) == 0

    registrati = analisi.applica_inseguimento(
        "caviglia dx", [5, 6, 15], [(1.0, 1.0), (2.0, 2.0), (99.0, 99.0)], "algoritmo di prova"
    )
    assert registrati == 2  # il frame 15 ha un tap del coach: non si tocca
    traccia = analisi.traccia_punti("caviglia dx")
    assert traccia.provenienze.count(Provenienza.MISURATO_AUTOMATICO) == 2
    assert "algoritmo di prova" in traccia.metodi
    analisi.vai(15)
    (punto,) = analisi.punti_nel_frame()
    assert (punto.x, punto.y) == _vero(15) and punto.provenienza is Provenienza.DEDOTTO


ROSSI = DefinizioneMarker("rossi", TipoMarker.COLORE, tinta=TINTE["rosso"])
LUCI = DefinizioneMarker("catarifrangenti", TipoMarker.LUMINOSO)


@pytest.mark.parametrize(("partenza", "arrivo"), [(2, 29), (27, 0)], ids=["avanti", "indietro"])
@pytest.mark.parametrize("tipo", ["colore", "luminoso"])
def test_inseguimento_dei_marker(video_con_marker, partenza, arrivo, tipo):
    scena = video_con_marker
    definizione, centro = (ROSSI, scena.centro_rosso) if tipo == "colore" else (LUCI, scena.centro_luminoso)
    tabella = leggi_tabella_pts(scena.percorso)
    with LettoreFrame(scena.percorso, tabella.pts, tabella.chiave) as lettore:
        x, y = centro(partenza)
        seme = (x + 1.2, y - 0.8)  # il tap del coach, un po' impreciso
        esito = insegui(lettore, partenza, seme, arrivo, marker=definizione)
    passo = 1 if arrivo > partenza else -1
    assert esito.indici == list(range(partenza + passo, arrivo + passo, passo)), esito.motivo_fine
    errori = [np.hypot(*(np.array(xy) - centro(i))) for i, xy in zip(esito.indici, esito.xy, strict=True)]
    assert np.mean(errori) < 0.3 and max(errori) < 0.6
    assert esito.metodo.startswith(f"centro del marker «{definizione.nome}»")


def test_riconoscimento_aruco_nel_video(video_con_marker):
    scena = video_con_marker
    definizione = DefinizioneMarker("aruco", TipoMarker.ARUCO, punti_per_codice={3: "caviglia dx"})
    tabella = leggi_tabella_pts(scena.percorso)
    visti = []
    with LettoreFrame(scena.percorso, tabella.pts, tabella.chiave) as lettore:
        esito = riconosci_aruco(lettore, [definizione], list(range(30)), avanzamento=visti.append)
    assert visti == list(range(30)) and esito.motivo_fine == "finito"
    indici, xy = esito.punti["caviglia dx"]
    assert indici == list(range(30))
    meta = (scena.lato_aruco - 1) / 2
    errori = [
        np.hypot(*(np.array(p) - scena.angolo_aruco_mobile(i) - meta))
        for i, p in zip(indici, xy, strict=True)
    ]
    assert max(errori) < 0.6
    # Il codice 5, fermo e non associato a un punto, è solo segnalato.
    assert esito.codici_liberi == {5} and esito.metodi["caviglia dx"].endswith("codice 3")


def test_tap_sul_marker_e_scelta_dell_inseguitore(video_con_marker, cache, tmp_path):
    from tva_vision import rileva, vicino

    scena = video_con_marker
    analisi = Analisi.da_video(scena.percorso, **cache)
    with pytest.raises(ValueError, match="nome"):
        analisi.imposta_marker([ROSSI, ROSSI])
    with pytest.raises(ValueError, match="punto sconosciuto"):
        analisi.imposta_marker([DefinizioneMarker("a", TipoMarker.ARUCO, punti_per_codice={3: "coda"})])
    aruco = DefinizioneMarker("aruco", TipoMarker.ARUCO, punti_per_codice={3: "caviglia dx"})
    analisi.imposta_marker([ROSSI, LUCI, aruco])
    assert analisi.ci_sono_aruco_associati

    tabella = leggi_tabella_pts(scena.percorso)
    with LettoreFrame(scena.percorso, tabella.pts, tabella.chiave) as lettore:
        rilevati = rileva(lettore.rgb(10), analisi.definizioni_marker)
    rosso = vicino(rilevati, scena.centro_rosso(10), 3, "rossi")
    analisi.punto_corrente = "ginocchio dx"
    analisi.vai(10)
    analisi.tocca(rosso.xy[0] + 2, rosso.xy[1] - 1, marker=rosso)  # il tap cade accanto: si aggancia
    traccia = analisi.traccia_punti("ginocchio dx")
    assert tuple(traccia.xy[0]) == rosso.xy
    assert traccia.provenienze[0] is Provenienza.MISURATO_AUTOMATICO
    assert traccia.metodi[0].startswith("tap sul marker: centro del marker «rossi»")
    # È comunque un tap del coach: fa da confine e non si sovrascrive.
    analisi.vai(3)
    analisi.tocca(*scena.centro_rosso(3))
    assert analisi.limite_inseguimento(avanti=True) == 9
    assert analisi.applica_inseguimento("ginocchio dx", [10], [(0.0, 0.0)], "prova") == 0

    with LettoreFrame(scena.percorso, tabella.pts, tabella.chiave) as lettore:
        sul_marker = insegui(lettore, 10, rosso.xy, 14, marker_possibili=analisi.definizioni_marker)
        accanto = insegui(lettore, 10, (rosso.xy[0] + 6, rosso.xy[1]), 14, marker_possibili=[ROSSI])
    assert sul_marker.metodo.startswith("centro del marker «rossi»") and len(sul_marker.indici) == 4
    assert "Lucas-Kanade" in accanto.metodo  # il seme non è il centro di un marker: si segue l'aspetto

    registrati = analisi.applica_riconoscimento(
        {"caviglia dx": ([4, 5], [(1.0, 2.0), (3.0, 4.0)]), "coda": ([4], [(0.0, 0.0)])},
        {"caviglia dx": "centro del marker «aruco» (ArUco), codice 3", "coda": "?"},
    )
    assert registrati == {"caviglia dx": 2}  # un punto che non esiste si ignora
    riaperta = Analisi.da_file_sessione(analisi.salva(tmp_path / "marker.tva.json"), **cache)
    assert riaperta.definizioni_marker == analisi.definizioni_marker
