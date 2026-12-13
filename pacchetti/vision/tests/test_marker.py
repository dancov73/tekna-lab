"""Riconoscimento dei marker su immagini sintetiche con centri subpixel noti."""

import cv2
import numpy as np
import pytest

from tva_vision.marker import (
    TINTE,
    DefinizioneMarker,
    InseguitoreMarker,
    TipoMarker,
    foglio_aruco,
    rileva,
    vicino,
)

LARGHEZZA, ALTEZZA = 400, 260
SOVRA = 8  # disegno a risoluzione 8 volte maggiore e riduzione: bordi sfumati come in una ripresa


def _scena(dischi, sfondo=(110, 110, 110), rumore=4.0, seme=0):
    """Dischi (x, y, raggio, colore RGB) a centri subpixel su sfondo grigio con rumore."""
    grande = np.zeros((ALTEZZA * SOVRA, LARGHEZZA * SOVRA, 3), np.uint8)
    grande[:] = sfondo
    for x, y, raggio, colore in dischi:
        centro = (round((x + 0.5) * SOVRA - 0.5), round((y + 0.5) * SOVRA - 0.5))
        cv2.circle(grande, centro, round(raggio * SOVRA), colore, -1, lineType=cv2.LINE_AA)
    immagine = cv2.resize(grande, (LARGHEZZA, ALTEZZA), interpolation=cv2.INTER_AREA).astype(np.float64)
    immagine += np.random.default_rng(seme).normal(0, rumore, immagine.shape)
    return np.clip(immagine, 0, 255).astype(np.uint8)


ROSSI = DefinizioneMarker("rossi", TipoMarker.COLORE, tinta=TINTE["rosso"])
VERDI = DefinizioneMarker("verdi", TipoMarker.COLORE, tinta=TINTE["verde"])
LUMINOSI = DefinizioneMarker("catarifrangenti", TipoMarker.LUMINOSO, soglia_luminosa=200)


def test_adesivi_colorati_distinti_per_colore():
    immagine = _scena(
        [(100.3, 80.7, 6, (220, 30, 30)), (250.6, 150.2, 7, (40, 200, 60)), (320.1, 60.4, 6, (230, 25, 40))]
    )
    rossi = rileva(immagine, [ROSSI])
    assert len(rossi) == 2
    trovato = vicino(rossi, (100, 80), 5)
    assert np.hypot(trovato.xy[0] - 100.3, trovato.xy[1] - 80.7) < 0.2
    (verde,) = rileva(immagine, [VERDI])
    assert np.hypot(verde.xy[0] - 250.6, verde.xy[1] - 150.2) < 0.2
    assert len(rileva(immagine, [ROSSI, VERDI])) == 3


def test_catarifrangenti_con_centro_subpixel_e_rumore_scartato():
    immagine = _scena([(60.25, 70.75, 5, (255, 255, 255)), (300.5, 200.5, 4, (250, 250, 250))], rumore=6)
    immagine[10, 10] = 255  # un pixel isolato non è un marker
    luminosi = rileva(immagine, [LUMINOSI])
    assert len(luminosi) == 2
    assert np.hypot(*(np.array(vicino(luminosi, (60, 71), 5).xy) - (60.25, 70.75))) < 0.15


def test_forme_non_rotonde_scartate():
    immagine = _scena([(300, 60, 5, (255, 255, 255))])
    immagine[100:104, 50:150] = (230, 30, 30)  # una striscia rossa, non un adesivo
    for lato in (6, 10, 16):  # quadrati bianchi, come le celle di un ArUco
        immagine[180 : 180 + lato, 20 * lato : 21 * lato] = 255
    assert rileva(immagine, [ROSSI]) == []
    (disco,) = rileva(immagine, [LUMINOSI])
    assert np.hypot(disco.xy[0] - 300, disco.xy[1] - 60) < 0.2


def test_aruco_con_identita_automatica():
    dizionario = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    immagine = np.full((ALTEZZA, LARGHEZZA, 3), 200, np.uint8)
    for codice, (x, y) in ((7, (60, 40)), (12, (250, 120))):
        marker = cv2.aruco.generateImageMarker(dizionario, codice, 60)
        immagine[y : y + 60, x : x + 60] = marker[:, :, None]
    definizione = DefinizioneMarker(
        "aruco", TipoMarker.ARUCO, dizionario="DICT_4X4_50", punti_per_codice={7: "caviglia dx"}
    )
    rilevamenti = {r.codice: r for r in rileva(immagine, [definizione])}
    assert set(rilevamenti) == {7, 12}
    assert rilevamenti[7].punto == "caviglia dx" and rilevamenti[12].punto is None
    # Il centro del marker incollato è a metà dei 60 pixel.
    assert np.hypot(rilevamenti[7].xy[0] - 89.5, rilevamenti[7].xy[1] - 69.5) < 0.6


def test_definizione_in_dict_e_ritorno():
    definizione = DefinizioneMarker("aruco", TipoMarker.ARUCO, punti_per_codice={3: "anca dx"})
    assert DefinizioneMarker.da_dict(definizione.in_dict()) == definizione
    assert DefinizioneMarker.da_dict(VERDI.in_dict()) == VERDI


def test_immagine_non_valida():
    with pytest.raises(ValueError, match="RGB"):
        rileva(np.zeros((10, 10), np.uint8), [ROSSI])


ROSSO = (225, 30, 35)


def test_segue_un_adesivo_senza_deriva():
    percorso = [(60 + 5 * i + 0.05 * i**2, 130 + 40 * np.sin(i / 8)) for i in range(40)]
    fermo = (330.0, 40.0, 6, ROSSO)  # un altro adesivo rosso, lontano: non deve confondere
    inseguitore = InseguitoreMarker(ROSSI, _scena([(*percorso[0], 6, ROSSO), fermo]), (61, 129))
    assert "«rossi»" in inseguitore.descrizione
    for i, vero in enumerate(percorso[1:], start=1):
        passo = inseguitore.avanza(_scena([(*vero, 6, ROSSO), fermo], seme=i))
        assert not passo.perso, passo.motivo
        assert np.hypot(passo.xy[0] - vero[0], passo.xy[1] - vero[1]) < 0.25


def test_si_ferma_se_il_marker_sparisce_o_e_ambiguo():
    inseguitore = InseguitoreMarker(ROSSI, _scena([(100, 100, 6, ROSSO)]), (100, 100))
    assert inseguitore.avanza(_scena([(100, 100, 6, ROSSO)])).xy is not None
    passo = inseguitore.avanza(_scena([]))
    assert passo.perso and "non trovato" in passo.motivo
    # Due adesivi alla stessa distanza dalla posizione prevista: non si sceglie a caso.
    passo = inseguitore.avanza(_scena([(110, 100, 6, ROSSO), (90, 100, 6, ROSSO)]))
    assert passo.perso and "ambigua" in passo.motivo
    with pytest.raises(ValueError, match="nessun marker"):
        InseguitoreMarker(ROSSI, _scena([]), (100, 100))


def _aruco(posizioni):
    dizionario = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    immagine = np.full((ALTEZZA, LARGHEZZA, 3), 200, np.uint8)
    for codice, (x, y) in posizioni.items():
        immagine[y : y + 50, x : x + 50] = cv2.aruco.generateImageMarker(dizionario, codice, 50)[:, :, None]
    return immagine


def test_aruco_seguito_dal_codice():
    definizione = DefinizioneMarker("aruco", TipoMarker.ARUCO)
    inseguitore = InseguitoreMarker(definizione, _aruco({7: (40, 40), 12: (300, 150)}), (64.5, 64.5))
    assert inseguitore.descrizione.endswith("codice 7")
    passo = inseguitore.avanza(_aruco({7: (180, 120), 12: (300, 150)}))  # un salto grande: conta il codice
    assert np.hypot(passo.xy[0] - 204.5, passo.xy[1] - 144.5) < 0.6
    assert inseguitore.avanza(_aruco({12: (300, 150)})).perso


def test_foglio_aruco_da_stampare():
    pagine = foglio_aruco("DICT_4X4_50", list(range(14)), lato_mm=50, dpi=300)
    assert len(pagine) == 2 and pagine[0].shape == (3508, 2480)  # A4 a 300 dpi
    piccola = cv2.resize(pagine[0], None, fx=0.3, fy=0.3, interpolation=cv2.INTER_AREA)
    trovati = rileva(np.repeat(piccola[:, :, None], 3, axis=2), [DefinizioneMarker("a", TipoMarker.ARUCO)])
    assert sorted(r.codice for r in trovati) == list(range(9))  # 3 × 3 da 5 cm per foglio
    with pytest.raises(ValueError, match="troppo grandi"):
        foglio_aruco("DICT_4X4_50", [0], lato_mm=190)
