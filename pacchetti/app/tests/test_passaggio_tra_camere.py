"""Passaggio di un punto da una camera all'altra (sessione 02, §19).

La camera A (240 fps) segue anca e caviglia fino a 11 m. La camera B (200 fps, partita 0,3 s dopo)
riprende da 9 m due adesivi rossi uguali, uno sull'anca e uno sulla caviglia: solo la posizione
riportata da A dice quale è quale. Gli adesivi stanno 8 cm fuori dal piano calibrato, e B li vede
spostati (parallasse): agganciando il marker lo spostamento non conta.
"""

import cv2
import numpy as np
import pytest

from tva_app.controllo import METODO_PASSAGGIO, Analisi
from tva_app.tracciamento import passa_di_camera
from tva_core import Piano, Provenienza, applica_omografia
from tva_io import LettoreFrame
from tva_io.sintetici import genera_video
from tva_vision import TINTE, DefinizioneMarker, TipoMarker

RITARDO_B = 0.3
PARALLASSE_M = 0.08
SOVRA = 4
OMOGRAFIE = {
    "A": np.array([[25.0, 0, 35], [0, -25, 160], [0.0005, 0, 1]]),
    "B": np.array([[25.0, 0, 35 - 250], [0, -25, 160], [0.0005, 0, 1]]),
}
PALINE = {"A": (0.0, 5.0, 10.0), "B": (10.0, 15.0, 20.0)}
VISTA_A = (-1.0, 11.0)
# Adesivi di 12 px: i blocchi dell'MPEG-4 li squadrano, come fanno i telefoni con quelli piccoli.
ROSSI = DefinizioneMarker("rossi", TipoMarker.COLORE, tinta=TINTE["rosso"], rotondita_minima=0.5)


def _corpo(t):
    anca = np.column_stack([5 + 9.5 * t, 1.0 + 0.04 * np.sin(2 * np.pi * t / 0.23)])
    caviglia = np.column_stack([
        5 + 9.5 * t + 0.9 * np.sin(2 * np.pi * t / 0.46),
        0.15 + 0.1 * np.clip(np.sin(2 * np.pi * t / 0.46), 0, None),
    ])  # fmt: skip
    return {"anca dx": anca, "caviglia dx": caviglia}


def _nella_b(indice):
    """Dove B vede davvero gli adesivi nel frame: fuori dal piano, quindi spostati."""
    t = RITARDO_B + np.array([indice / 200])
    return {
        punto: applica_omografia(OMOGRAFIE["B"], xy + np.array([PARALLASSE_M, 0]))[0]
        for punto, xy in _corpo(t).items()
    }


def _immagine_b(indice, larghezza, altezza):
    x = np.linspace(70, 150, larghezza * SOVRA, dtype=np.float32)
    y = np.linspace(0, 40, altezza * SOVRA, dtype=np.float32)[:, None]
    grande = np.repeat((x + y)[:, :, None], 3, axis=2).astype(np.uint8)
    for cx, cy in _nella_b(indice).values():
        centro = (round((cx + 0.5) * SOVRA - 0.5), round((cy + 0.5) * SOVRA - 0.5))
        cv2.circle(grande, centro, 6 * SOVRA, (225, 30, 35), -1, lineType=cv2.LINE_AA)
    return cv2.resize(grande, (larghezza, altezza), interpolation=cv2.INTER_AREA)


def _calibra(analisi, nome):
    righe = []
    for x in PALINE[nome]:
        for h in (0.0, 1.0, 2.0):
            punto = f"palina {x:g} m {h:g}"
            if punto not in analisi.tutti_i_punti:
                analisi.aggiungi_punto_libero(punto, fisso=True)
            analisi.vai(0)
            analisi.punto_corrente = punto
            analisi.tocca(*applica_omografia(OMOGRAFIE[nome], [(x, h)])[0])
            righe.append((punto, x, h, False))
    analisi.imposta_calibrazione(Piano.MOTO, righe)


@pytest.fixture(scope="module")
def video_b(tmp_path_factory):
    cartella = tmp_path_factory.mktemp("passaggio")
    return genera_video(
        cartella / "camera_b.mp4", [i * 450 for i in range(250)], codec="mpeg4", larghezza=320, altezza=180,
        gop=10, immagini=_immagine_b, bit_rate=4_000_000,
    )  # fmt: skip


@pytest.fixture
def due_camere(tmp_path, video_b):
    a = genera_video(tmp_path / "camera_a.mov", [i * 375 for i in range(300)], larghezza=320, altezza=180)
    analisi = Analisi.da_video(a, cartella_cache=tmp_path / "cache")
    id_a = analisi.id_video
    _calibra(analisi, "A")
    tempi = np.arange(300) / 240
    for punto, posizioni in _corpo(tempi).items():
        visti = np.flatnonzero((posizioni[:, 0] >= VISTA_A[0]) & (posizioni[:, 0] <= VISTA_A[1]))
        pixel = applica_omografia(OMOGRAFIE["A"], posizioni[visti])
        analisi.applica_inseguimento(punto, visti.tolist(), [tuple(p) for p in pixel], "prova")
    id_b = analisi.aggiungi_video(video_b, cartella_cache=tmp_path / "cache")
    analisi.scegli_video(id_b)
    _calibra(analisi, "B")
    # Sincronizzazione esatta da un evento comune: 0,55 s è il frame 132 di A e il 50 di B.
    analisi.scegli_video(id_a)
    analisi.vai(132)
    analisi.segna_evento_comune()
    analisi.scegli_video(id_b)
    analisi.vai(50)
    analisi.aggancia_a_evento_comune("lampo")
    return analisi, id_a, id_b


def _passa(analisi, passaggi, definizioni):
    video = analisi.video
    with LettoreFrame(analisi.sorgente.percorso, video.pts, video.chiave) as lettore:
        return passa_di_camera(lettore, passaggi, definizioni=definizioni)


def _errori(analisi, punto):
    traccia = analisi.traccia_punti(punto)
    indici = np.searchsorted(analisi.video.pts, traccia.pts)
    veri = np.array([_nella_b(i)[punto] for i in indici])
    return indici, np.hypot(*(traccia.xy - veri).T), traccia


def test_passaggio_sui_marker(due_camere):
    analisi, id_a, id_b = due_camere
    analisi.imposta_marker([ROSSI])
    passaggi, note = analisi.passaggi()
    assert [p.punto for p in passaggi] == ["anca dx", "caviglia dx"] and note == []
    for passaggio in passaggi:
        assert passaggio.da_video == id_a and passaggio.fino_a == 249  # l'atleta arriva da A: in avanti
        # Nella zona comune, lontano dai bordi di tutte e due: 9-11 m è tra i frame 24 e 66 di B.
        assert 24 <= passaggio.candidati[0][0] <= 66
        # E all'indietro fino all'ingresso nella camera, dove A lo vede ancora.
        assert 20 <= passaggio.fino_a_ingresso < passaggio.candidati[0][0]
        assert 5 < passaggio.raggio_px < 8  # 25 cm a 25 px/m
    righe = analisi.applica_passaggi(_passa(analisi, passaggi, [ROSSI]))
    assert all("sul marker «rossi»" in r and "all'indietro, nella zona comune" in r for r in righe)
    for passaggio in passaggi:
        indici, errori, traccia = _errori(analisi, passaggio.punto)
        # Il marker vero, non la posizione riportata 2 px più in là: nessuno scambio tra i due adesivi.
        assert np.max(errori) < 0.5 and len(indici) > 150
        assert indici[0] == passaggio.fino_a_ingresso  # fino all'ingresso, senza fermarsi prima
        assert set(traccia.provenienze) == {Provenienza.MISURATO_AUTOMATICO}
        assert any(m.startswith(f"{METODO_PASSAGGIO} (camera 1)") for m in traccia.metodi)
        assert any(m.endswith("ripreso da camera 1") for m in traccia.metodi)
        assert any("verso l'ingresso" in m for m in traccia.metodi)
    # Con i campioni sovrapposti, anche verso l'ingresso, la sincronizzazione si rifà dalla zona
    # comune: ritrova 0,3 s entro 2 ms (1 cm a 9,5 m/s), nonostante gli 8 cm di parallasse.
    stima = analisi.sincronizza_da_zona_comune(id_b, id_a)
    assert stima.ritardo_ns == pytest.approx(RITARDO_B * 1e9, abs=2e6)
    assert stima.campioni >= 60 and stima.sigma_ns < 1e6
    # La parallasse compare come scarto tra le camere (un po' scambiata con il ritardo, a velocità
    # quasi costante: 1 ms vale 1-2 cm, e il ritardo qui sopra può scostarsi di 2 ms).
    scarti = {punto: round(dx, 3) for punto, (dx, _) in stima.scarti_m.items()}
    assert all(dx == pytest.approx(PARALLASSE_M, abs=0.04) for dx in scarti.values()), scarti
    # Fatto il passaggio, i punti sono già nella camera: non si ripropongono.
    passaggi, note = analisi.passaggi()
    assert passaggi == [] and len(note) == 2 and "c'è già" in note[0]


def test_passaggio_senza_marker(due_camere):
    analisi, _, _ = due_camere
    passaggi, _ = analisi.passaggi()
    righe = analisi.applica_passaggi(_passa(analisi, passaggi[:1], []))
    assert "controllala" in righe[0]
    indici, errori, traccia = _errori(analisi, "anca dx")
    # Parte dalla posizione riportata (Dedotta), 8 cm (2 px) prima dell'adesivo, e la segue così.
    (seme,) = [k for k, p in enumerate(traccia.provenienze) if p is Provenienza.DEDOTTO]
    assert indici[seme] == passaggi[0].candidati[0][0] and indici[0] == passaggi[0].fino_a_ingresso
    assert errori[seme] == pytest.approx(PARALLASSE_M * 25, abs=0.3)
    assert len(indici) > 30 and np.median(errori) < 3


def test_passaggio_richiede_calibrazione_e_sincronizzazione(due_camere):
    analisi, _, id_b = due_camere
    analisi.togli_sincronizzazione(id_b)
    with pytest.raises(ValueError, match="sincronizza"):
        analisi.passaggi()
    analisi.scegli_video(analisi.video_della_sessione[0])
    passaggi, note = analisi.passaggi()  # A è il riferimento, ma B non è sincronizzata: niente da riprendere
    assert passaggi == [] and note == []
