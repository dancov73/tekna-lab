from __future__ import annotations

import json
import math
import os
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from tva_app.controllo import Analisi
from tva_core import DEMPSTER_WINTER, Atleta, MisuraAtleta, Piano, Verso, applica_omografia
from tva_io import importa_segnale, leggi_anteprima, proponi_mappa, salva_atleta
from tva_io.sintetici import genera_video

PTS = [i * 3000 for i in range(30)]

# Quelle prove accendono e spengono la traduzione per conto loro.
if os.environ.get("TVA_TESTI_A_SCHERMO") or os.environ.get("TVA_LINGUA", "it") != "it":
    collect_ignore = ["test_lingua.py"]


@pytest.fixture(scope="session", autouse=True)
def lingua_delle_prove():
    """Le prove girano in italiano. Con TVA_LINGUA=en girano con i testi tradotti a schermo: il programma
    deve fare le stesse cose. Con TVA_TESTI_A_SCHERMO=<file> annotano tutti i testi che arrivano a schermo:
    servono a trovare quelli senza traduzione (`strumenti/lingua.py registro <file>`)."""
    from tva_app.lingua import Traduttore, carica_traduzioni
    from tva_app.lingua_qt import installa, rimuovi

    dove, lingua = os.environ.get("TVA_TESTI_A_SCHERMO"), os.environ.get("TVA_LINGUA", "it")
    if not dove and lingua == "it":
        yield
        return
    visti: set[str] = set()
    traduci = Traduttore(carica_traduzioni(lingua)).traduci if lingua != "it" else str
    com_era: dict[str, str] = {}

    def annota(testo: str) -> str:
        visti.add(testo)
        tradotto = traduci(testo)
        com_era[tradotto] = testo
        # Nei pulsanti delle barre Qt toglie da sé la «&» e i puntini.
        corto, corto_prima = (t.replace("&", "").removesuffix("…") for t in (tradotto, testo))
        com_era.setdefault(corto, corto_prima)
        return tradotto

    installa(annota)
    rimetti = _rileggi_in_italiano(com_era) if lingua != "it" else []
    yield
    for classe, nome, vecchio in rimetti:
        setattr(classe, nome, vecchio)
    rimuovi()
    if dove:
        Path(dove).write_text(json.dumps(sorted(visti), ensure_ascii=False, indent=0), encoding="utf-8")


def _rileggi_in_italiano(com_era: dict[str, str]) -> list[tuple[type, str, object]]:
    """Le prove leggono i testi dello schermo e li confrontano con quelli del codice, in italiano: con la
    traduzione accesa rileggono il testo da cui viene quello che c'è scritto. Il programma da
    questi testi non decide mai niente."""
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import (
        QAbstractButton,
        QDoubleSpinBox,
        QLineEdit,
        QMenu,
        QMessageBox,
        QStatusBar,
        QTableWidgetItem,
        QTabWidget,
        QWidget,
    )

    rimetti = []
    for classe, nome in (
        (QStatusBar, "currentMessage"), (QLineEdit, "placeholderText"), (QWidget, "toolTip"),
        (QWidget, "windowTitle"), (QAction, "text"), (QAction, "toolTip"), (QMenu, "title"),
        (QMessageBox, "text"), (QMessageBox, "informativeText"), (QTabWidget, "tabText"),
        (QTableWidgetItem, "text"), (QTableWidgetItem, "toolTip"), (QAbstractButton, "text"),
        (QAction, "iconText"), (QDoubleSpinBox, "text"),
    ):  # fmt: skip
        vecchio = getattr(classe, nome)

        def leggi(questo, *argomenti, _vecchio=vecchio):
            testo = _vecchio(questo, *argomenti)
            return com_era.get(testo, testo)

        rimetti.append((classe, nome, vecchio))
        setattr(classe, nome, leggi)
    return rimetti[::-1]


@pytest.fixture(scope="session", autouse=True)
def niente_in_sospeso():
    """Nelle prove il ciclo degli eventi non gira, e quello che si chiude con `deleteLater` resta lì. Una
    vista 3D ancora in piedi quando finisce Qt lo fa cadere («Must construct a QGuiApplication before a
    QPixmap»): alla fine si chiude tutto, come fa il programma uscendo."""
    yield
    from PySide6.QtCore import QCoreApplication, QEvent

    if QCoreApplication.instance() is not None:
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture(autouse=True)
def taratura_finta(tmp_path: Path, monkeypatch) -> Path:
    """La taratura degli appoggi delle prove sta in una cartella sua: quella vera dell'utente non si
    tocca mai, nemmeno salvando una sessione."""
    cartella = tmp_path / "taratura"
    monkeypatch.setattr("tva_io.taratura.cartella_taratura", lambda: cartella)
    return cartella


@pytest.fixture(autouse=True)
def scene_finte(tmp_path: Path, monkeypatch) -> Path:
    """Lo stesso per le scene ricordate di «Come l'ultima volta»: quelle vere dell'utente non si toccano
    mai, e una prova non vede i numeri salvati da un'altra."""
    cartella = tmp_path / "scene"
    monkeypatch.setattr("tva_io.scene.cartella_scene", lambda: cartella)
    return cartella


@pytest.fixture(autouse=True)
def dispositivi_finti(tmp_path: Path, monkeypatch) -> Path:
    """E per la libreria dei dispositivi e dei profili ottici: «Come farla» la legge per le ottiche."""
    cartella = tmp_path / "dispositivi"
    monkeypatch.setattr("tva_io.dispositivi.cartella_dispositivi", lambda: cartella)
    return cartella


@pytest.fixture(autouse=True)
def dok_senza_rete(monkeypatch):
    """Il cloud di Tekna Dok: nelle prove mai la rete vera né il portachiavi vero del sistema."""
    from tva_io import dok

    def rete_vietata(*_):
        raise AssertionError("nelle prove non si va nel cloud di Dok")

    memoria = dok.PortachiaviInMemoria()
    monkeypatch.setattr(dok, "trasporto_urllib", rete_vietata)
    monkeypatch.setattr(dok.PortachiaviDiSistema, "leggi", lambda self: memoria.leggi())
    monkeypatch.setattr(dok.PortachiaviDiSistema, "scrivi", lambda self, valore: memoria.scrivi(valore))
    monkeypatch.setattr(dok.PortachiaviDiSistema, "cancella", lambda self: memoria.cancella())


@pytest.fixture(autouse=True)
def vista_pulita():
    """Quello che si apre e si chiude intorno al video, quello che si vede sopra e «segui l'atleta»: una
    prova non trova le scelte lasciate da un'altra."""
    from PySide6.QtCore import QSettings

    from tva_app.pannelli import CHIAVI_DA_RICORDARE

    for chiave in CHIAVI_DA_RICORDARE:
        QSettings().remove(chiave)
    yield
    for chiave in CHIAVI_DA_RICORDARE:
        QSettings().remove(chiave)


@pytest.fixture(autouse=True)
def liste_dei_tipi_pulite():
    """Le liste dei muscoli dei tipi cambiate in una prova non passano alle altre."""
    from PySide6.QtCore import QSettings

    from tva_app.modello import LISTE_DEI_TIPI

    QSettings().remove(LISTE_DEI_TIPI)
    yield
    QSettings().remove(LISTE_DEI_TIPI)


@pytest.fixture
def video_di_prova(tmp_path: Path) -> Path:
    return genera_video(tmp_path / "prova.mp4", PTS, codec="mpeg4", larghezza=320, altezza=180, gop=10)


@pytest.fixture
def cache(tmp_path: Path) -> dict[str, Path]:
    return {"cartella_cache": tmp_path / "cache"}


# --------------------------------------------------------------------------- video con marker

SOVRA = 4


def centro_rosso(indice: int) -> tuple[float, float]:
    return 60 + 6.3 * indice, 70 + 0.45 * indice


def centro_luminoso(indice: int) -> tuple[float, float]:
    return 250 - 4.2 * indice, 30 + 0.4 * indice


def angolo_aruco_mobile(indice: int) -> tuple[int, int]:
    return 20 + 3 * indice, 110


ANGOLO_ARUCO_FERMO = (262, 112)
LATO_ARUCO = 40


def immagine_con_marker(indice: int, larghezza: int, altezza: int) -> np.ndarray:
    """Adesivo rosso e catarifrangente che si muovono a passi subpixel; ArUco 3 in moto, ArUco 5 fermo."""
    import cv2

    x = np.linspace(70, 150, larghezza * SOVRA, dtype=np.float32)
    y = np.linspace(0, 20, altezza * SOVRA, dtype=np.float32)[:, None]
    grande = np.repeat((x + y)[:, :, None], 3, axis=2).astype(np.uint8)
    for (cx, cy), raggio, colore in (
        (centro_rosso(indice), 7, (225, 30, 35)),
        (centro_luminoso(indice), 5, (255, 255, 255)),
    ):
        centro = (round((cx + 0.5) * SOVRA - 0.5), round((cy + 0.5) * SOVRA - 0.5))
        cv2.circle(grande, centro, raggio * SOVRA, colore, -1, lineType=cv2.LINE_AA)
    immagine = cv2.resize(grande, (larghezza, altezza), interpolation=cv2.INTER_AREA)
    dizionario = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    for codice, (ax, ay) in ((3, angolo_aruco_mobile(indice)), (5, ANGOLO_ARUCO_FERMO)):
        marker = cv2.aruco.generateImageMarker(dizionario, codice, LATO_ARUCO)
        immagine[ay : ay + LATO_ARUCO, ax : ax + LATO_ARUCO] = marker[:, :, None]
    return immagine


@pytest.fixture(scope="session")
def video_con_marker(tmp_path_factory) -> SimpleNamespace:
    """Il video e le posizioni vere dei marker (i test non possono importare conftest)."""
    percorso = genera_video(
        tmp_path_factory.mktemp("marker") / "marker.mp4", PTS, codec="mpeg4", larghezza=320, altezza=180,
        gop=10, immagini=immagine_con_marker,
        bit_rate=4_000_000,  # come un telefono: a bitrate basso il colore si spande nei blocchi
    )  # fmt: skip
    return SimpleNamespace(
        percorso=percorso,
        centro_rosso=centro_rosso,
        centro_luminoso=centro_luminoso,
        angolo_aruco_mobile=angolo_aruco_mobile,
        angolo_aruco_fermo=ANGOLO_ARUCO_FERMO,
        lato_aruco=LATO_ARUCO,
    )


# --------------------------------------------------------------------------- corsa simulata per le forze

FPS_CORSA = 240
MASSA, SCARPE = 60.0, 0.5
FZ, FX = 1500.0, 150.0
FASI = [("volo", 26), ("contatto", 22), ("volo", 28), ("contatto", 23), ("volo", 27), ("contatto", 5)]
EVENTI = [(0, "stacco sx"), (26, "contatto dx"), (48, "stacco dx"), (76, "contatto sx"), (99, "stacco sx"),
          (126, "contatto dx")]  # fmt: skip
VERA = np.array([[60.0, 4.0, 40.0], [-2.0, -55.0, 150.0], [0.01, 0.02, 1.0]])  # metri → pixel


def _traiettoria():
    """Centro di massa con forze costanti negli appoggi; le fasi iniziano a metà tra due frame."""
    passo_fine = 200
    n = sum(d for _, d in FASI)
    t = (np.arange(n * passo_fine) + 0.5) / FPS_CORSA / passo_fine - 0.5 / FPS_CORSA
    a = np.zeros((len(t), 2))
    a[:, 1] = -9.81
    inizio = 0
    for tipo, durata in FASI:
        if tipo == "contatto":
            a[inizio * passo_fine : (inizio + durata) * passo_fine] += (
                FX / (MASSA + SCARPE),
                FZ / (MASSA + SCARPE),
            )
        inizio += durata
    dt = 1 / FPS_CORSA / passo_fine
    v = np.array([6.0, 0.4]) + np.cumsum(a, axis=0) * dt
    xy = np.array([0.3, 1.0]) + np.cumsum(v, axis=0) * dt
    tempi = np.arange(n) / FPS_CORSA
    return np.column_stack([np.interp(tempi, t, xy[:, 0]), np.interp(tempi, t, xy[:, 1])])


def _analisi_corsa(tmp_path):
    pts = [i * 375 for i in range(sum(d for _, d in FASI))]
    video = genera_video(tmp_path / "corsa.mov", pts, larghezza=320, altezza=180)
    analisi = Analisi.da_video(video, cartella_cache=tmp_path / "cache")
    analisi.cartella_atleti = tmp_path / "atleti"
    segni = {
        "A0": (0, 0),
        "A1": (0, 1),
        "A2": (0, 2),
        "B0": (3, 0),
        "B1": (3, 1),
        "B2": (3, 2),
        "C": (1.5, 1),
    }
    for nome, reale in segni.items():
        analisi.aggiungi_punto_libero(nome, fisso=True)
        analisi.punto_corrente = nome
        analisi.tocca(*applica_omografia(VERA, [reale])[0])
    analisi.imposta_calibrazione(Piano.MOTO, [(n, *r, n == "C") for n, r in segni.items()])
    return analisi


def _corpo_nei_voli(analisi, ogni=3):
    """Tutti i punti del modello sul centro di massa vero: il centro di massa calcolato è lui."""
    xy_px = applica_omografia(VERA, _traiettoria())
    in_volo = [
        i for i in range(len(xy_px)) if not (26 <= i < 48 or 76 <= i < 99 or i >= 126) and i % ogni == 0
    ]
    for punto in DEMPSTER_WINTER.punti:
        analisi.applica_inseguimento(punto, in_volo, [tuple(xy_px[i]) for i in in_volo], "prova")
    for indice, etichetta in EVENTI:
        analisi.vai(indice)
        analisi.aggiungi_evento(etichetta)


def _atleta(analisi):
    atleta = Atleta("a1b2c3", "Atleta di prova", sesso="F")
    atleta.aggiungi(MisuraAtleta("massa", 58.0, "kg", date(2026, 1, 10), metodo="bilancia"))
    atleta.aggiungi(MisuraAtleta("massa", MASSA, "kg", date(2026, 9, 1), metodo="bilancia"))
    salva_atleta(atleta, analisi.cartella_atleti)
    return atleta


@pytest.fixture
def corsa(tmp_path) -> SimpleNamespace:
    """Analisi di una corsa simulata a 240 fps con calibrazione, e gli attrezzi per completarla."""
    return SimpleNamespace(
        analisi=_analisi_corsa(tmp_path),
        corpo_nei_voli=_corpo_nei_voli,
        atleta=_atleta,
        massa=MASSA,
        scarpe=SCARPE,
        fz=FZ,
        fx=FX,
    )


# --------------------------------------------------------------------------- due camere sovrapposte

RITARDO_CAMERE_S = 0.3
"""La camera B parte 0,3 s dopo la A: stesso istante = tempo di B + 0,3 s sull'orologio di A."""
# Dalla pista (metri, y in alto) ai pixel: A vede da −1 a 11 m, B da 9 a 21 m.
OMOGRAFIE_CAMERE = {
    "A": np.array([[25.0, 0, 35], [0, -25, 160], [0.0005, 0, 1]]),
    "B": np.array([[25.0, 0, 35 - 250], [0, -25, 160], [0.0005, 0, 1]]),
}
PALINE_CAMERE = {"A": (0.0, 5.0, 10.0), "B": (10.0, 15.0, 20.0)}
VISTA_CAMERE = {"A": (-1.0, 11.0), "B": (9.0, 21.0)}


def _corpo_camere(t):
    anca = np.column_stack([5 + 9.5 * t, 1.0 + 0.04 * np.sin(2 * np.pi * t / 0.23)])
    caviglia = np.column_stack([
        5 + 9.5 * t + 0.9 * np.sin(2 * np.pi * t / 0.46),
        0.1 + 0.25 * np.clip(np.sin(2 * np.pi * t / 0.46), 0, None),
    ])  # fmt: skip
    return {"anca dx": anca, "caviglia dx": caviglia}


def prepara_camera(analisi, nome, fps, inizio_s):
    """Paline calibrate nelle coordinate della pista e corpo seguito dove la camera lo vede."""
    video = analisi.video
    tempi_veri = inizio_s + (video.tempi_ns - video.tempi_ns[0]) / 1e9
    righe = []
    for x in PALINE_CAMERE[nome]:
        for h in (0.0, 1.0, 2.0):
            punto = f"palina {x:g} m {h:g}"
            if punto not in analisi.tutti_i_punti:
                analisi.aggiungi_punto_libero(punto, fisso=True)
            analisi.vai(0)
            analisi.punto_corrente = punto
            analisi.tocca(*applica_omografia(OMOGRAFIE_CAMERE[nome], [(x, h)])[0])
            righe.append((punto, x, h, False))
    analisi.imposta_calibrazione(Piano.MOTO, righe)
    for punto, posizioni in _corpo_camere(tempi_veri).items():
        visti = np.flatnonzero(
            (posizioni[:, 0] >= VISTA_CAMERE[nome][0]) & (posizioni[:, 0] <= VISTA_CAMERE[nome][1])
        )
        pixel = applica_omografia(OMOGRAFIE_CAMERE[nome], posizioni[visti])
        analisi.applica_inseguimento(punto, visti.tolist(), [tuple(p) for p in pixel], "prova")


@pytest.fixture
def due_camere(tmp_path):
    """Camera A a 240 fps sui primi 11 m, camera B a 200 fps da 9 a 21 m, partita 0,3 s dopo."""
    a = genera_video(tmp_path / "camera_a.mov", [i * 375 for i in range(300)], larghezza=320, altezza=180)
    b = genera_video(tmp_path / "camera_b.mov", [i * 450 for i in range(250)], larghezza=320, altezza=180)
    analisi = Analisi.da_video(a, cartella_cache=tmp_path / "cache")
    id_a = analisi.id_video
    prepara_camera(analisi, "A", 240, 0.0)
    id_b = analisi.aggiungi_video(b, cartella_cache=tmp_path / "cache")
    analisi.scegli_video(id_b)
    prepara_camera(analisi, "B", 200, RITARDO_CAMERE_S)
    return analisi, id_a, id_b


# --------------------------------------------------------------------------- punti del corpo

SCAMBIO_FINTO = (12, 17)
"""Nei frame da 12 a 17 la rete finta scambia la gamba destra con la sinistra."""
GAMBA = (13, 14, 15, 16, 20, 21, 22, 23, 24, 25)
"""I posti, fra i 26 della rete, di ginocchia, caviglie, alluci, mignoli e talloni."""


def posa_finta(indice: int, scambio: tuple[int, int] | None = SCAMBIO_FINTO) -> np.ndarray:
    """I 26 punti di un atleta finto che corre verso destra in un'immagine 320×180, visto di lato: sei
    pixel a frame, braccia e gambe che oscillano una contro l'altra e si incrociano ogni dieci frame
    (al frame 0, al 10, al 20). Fra un incrocio e l'altro destra e sinistra stanno lontane."""
    c = 60.0 + 6.0 * indice
    passo = 18.0 * np.sin(2 * np.pi * indice / 20)
    xy = np.zeros((26, 2))
    for posto, (x, y) in {0: (6, 32), 17: (0, 22), 18: (0, 44), 19: (0, 90)}.items():
        xy[posto] = (c + x, y)
    for sinistro, x, y, oscilla in (
        (1, 3, 30, 0), (3, 0, 33, 0), (5, 0, 50, 0), (7, 0, 68, -1.0), (9, 2, 84, -1.6), (11, 0, 90, 0),
        (13, 2, 115, 1.0), (15, 0, 140, 1.6), (20, 9, 147, 1.6), (22, 6, 148, 1.6), (24, -3, 146, 1.6),
    ):  # fmt: skip
        xy[sinistro] = (c + x + oscilla * passo, y)
        xy[sinistro + 1] = (c + x - oscilla * passo, y + 1)
    if scambio is not None and scambio[0] <= indice <= scambio[1]:
        for sinistro in GAMBA[::2]:
            xy[[sinistro, sinistro + 1]] = xy[[sinistro + 1, sinistro]]
    return xy


class StimatoreFinto:
    """Al posto della rete: dà i punti di `posa_finta` un frame dopo l'altro, senza guardare l'immagine.
    `voti(indice)`: i 26 voti di quel frame (per default tutti 0,9)."""

    nome = "rete finta"

    def __init__(self, primo: int = 0, voti=None, scambio=SCAMBIO_FINTO):
        self.indice, self.voti, self.scambio = primo, voti, scambio
        self.ricerche = 0
        self.forme: list[tuple[int, ...]] = []

    def persone(self, rgb: np.ndarray) -> np.ndarray:
        self.ricerche += 1
        xy = posa_finta(self.indice, self.scambio)
        fuori = np.array([[0.0, 0.0, 30.0, 30.0, 0.95]])  # uno spettatore, più sicuro ma più piccolo
        atleta = np.array([[*xy.min(axis=0), *xy.max(axis=0), 0.8]])
        return np.concatenate([fuori, atleta])

    def punti(self, rgb: np.ndarray, riquadro) -> tuple[np.ndarray, np.ndarray]:
        self.forme.append(rgb.shape)
        xy = posa_finta(self.indice, self.scambio)
        voti = np.full(26, 0.9) if self.voti is None else np.asarray(self.voti(self.indice), dtype=float)
        self.indice += 1
        return xy, voti


@pytest.fixture
def rete_finta():
    return SimpleNamespace(posa=posa_finta, Stimatore=StimatoreFinto, scambio=SCAMBIO_FINTO)


# --------------------------------------------------------------------------- due persone nel video

ALLENATRICE = np.array([20.0, 10.0, 80.0, 175.0])
"""Il riquadro dell'allenatrice finta: in piedi, ferma a sinistra, più grande dell'atleta."""


def immagine_numerata(indice: int, larghezza: int, altezza: int) -> np.ndarray:
    """Un frame grigio con il suo numero scritto in basso a sinistra, in sei quadrati chiari o scuri:
    la rete finta lo legge per sapere a che frame è, anche quando va all'indietro."""
    immagine = np.full((altezza, larghezza, 3), 90, dtype=np.uint8)
    for bit in range(6):
        immagine[altezza - 16 :, bit * 16 : (bit + 1) * 16] = 235 if indice >> bit & 1 else 20
    return immagine


def numero_del_frame(rgb: np.ndarray) -> int:
    accesi = [rgb[-12:-4, bit * 16 + 4 : bit * 16 + 12].mean() > 128 for bit in range(6)]
    return sum(1 << bit for bit, acceso in enumerate(accesi) if acceso)


def atleta_finto(indice: int) -> np.ndarray:
    """I 26 punti dell'atleta: quello di `posa_finta`, senza scambi, a destra dell'allenatrice."""
    return posa_finta(indice, None) + np.array([70.0, 0.0])


def allenatrice_finta() -> np.ndarray:
    """I 26 punti dell'allenatrice: la stessa figura, ferma, grande quanto il suo riquadro."""
    posa = posa_finta(0, None)
    minimo, massimo = posa.min(axis=0), posa.max(axis=0)
    centro, lati = (ALLENATRICE[:2] + ALLENATRICE[2:]) / 2, ALLENATRICE[2:] - ALLENATRICE[:2]
    return (posa - (minimo + massimo) / 2) / (massimo - minimo) * lati * 0.9 + centro


def riquadro_di(xy: np.ndarray) -> np.ndarray:
    return np.concatenate([xy.min(axis=0), xy.max(axis=0)])


class ReteDuePersone:
    """Al posto della rete, con due persone nel video: l'allenatrice ferma a sinistra e l'atleta che
    corre verso destra. Legge dall'immagine a che frame è. `punti` dà i punti di chi sta nel riquadro
    chiesto, con voti bassi se lì non c'è nessuno: così si vede chi viene seguito.

    `sparito(indice)`: in quel frame l'atleta non c'è (è uscito, è coperto). `non_visto(indice)`: la
    rete che trova le persone non lo vede (raccolto sui blocchi), ma nel riquadro giusto i punti sì."""

    nome = "rete finta"

    def __init__(self, sparito=lambda indice: False, non_visto=lambda indice: False):
        self.sparito, self.non_visto = sparito, non_visto
        self.ricerche = 0
        self.frame: list[int] = []
        """I frame in cui si sono chiesti i punti, nell'ordine."""

    def persone(self, rgb: np.ndarray) -> np.ndarray:
        self.ricerche += 1
        indice = numero_del_frame(rgb)
        righe = [[*ALLENATRICE, 0.9]]
        if not (self.sparito(indice) or self.non_visto(indice)):
            righe.append([*riquadro_di(atleta_finto(indice)), 0.8])
        return np.array(righe)

    def punti(self, rgb: np.ndarray, riquadro) -> tuple[np.ndarray, np.ndarray]:
        indice = numero_del_frame(rgb)
        self.frame.append(indice)
        centro = np.array([(riquadro[0] + riquadro[2]) / 2, (riquadro[1] + riquadro[3]) / 2])
        figure = [allenatrice_finta()] + ([] if self.sparito(indice) else [atleta_finto(indice)])
        vicina = min(figure, key=lambda xy: float(np.hypot(*(xy.mean(axis=0) - centro))))
        if np.hypot(*(vicina.mean(axis=0) - centro)) < 60:
            return vicina, np.full(26, 0.9)
        return np.zeros((26, 2)), np.full(26, 0.05)


@pytest.fixture
def due_persone(tmp_path: Path) -> SimpleNamespace:
    """Un video di 30 frame numerati e la rete finta che ci vede l'allenatrice e l'atleta."""
    video = genera_video(tmp_path / "due.mov", PTS, larghezza=320, altezza=180, immagini=immagine_numerata)
    return SimpleNamespace(
        video=video, Rete=ReteDuePersone, atleta=atleta_finto, allenatrice=allenatrice_finta,
        riquadro=riquadro_di, riquadro_allenatrice=ALLENATRICE,
    )  # fmt: skip


# --------------------------------------------------------------------------- un sensore sul tronco

FPS_TRONCO = 30
ANCA_FINTA = np.array([120.0, 130.0])
TRONCO_PX = 60.0


def _ruota(asse: str, angolo: float) -> np.ndarray:
    c, s = math.cos(angolo), math.sin(angolo)
    if asse == "x":
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    if asse == "y":
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


MONTAGGIO_FINTO = (
    _ruota("z", math.radians(70)) @ _ruota("x", math.radians(100)) @ _ruota("y", math.radians(12))
)
"""Dal sensore al tronco (avanti, sinistra, alto): un sensore attaccato storto."""


def piega_del_tronco(t: np.ndarray) -> np.ndarray:
    """Di quanto il tronco è piegato in avanti (rad): l'atleta arriva, sta fermo in piedi fra 1 e 2,5 s,
    si china di 45°, aspetta, e da 5 s corre rialzandosi fino a 12°."""

    def morbido(da: float, a: float) -> np.ndarray:
        x = np.clip((t - da) / (a - da), 0.0, 1.0)
        return x * x * (3 - 2 * x)

    piega = math.radians(4) * np.sin(2 * np.pi * 1.5 * t) * (t < 0.9)
    piega = piega + math.radians(45) * morbido(2.6, 3.3) - math.radians(33) * morbido(5.0, 8.5)
    return piega + math.radians(4) * np.sin(2 * np.pi * 4.5 * t) * (t > 5.0)


def csv_del_sacro(file: Path, hz: int = 200, secondi: float = 9.0) -> Path:
    """Quello che legge un IMU attaccato storto al tronco di `piega_del_tronco`, che fra 5 e 7 s
    accelera in avanti di 3 m/s²: accelerazione, velocità angolare, rollio e beccheggio."""
    t = np.arange(int(secondi * hz)) / hz
    piega = piega_del_tronco(t)
    giro = np.degrees(np.gradient(piega, 1 / hz))[:, None] * MONTAGGIO_FINTO[1][None, :]
    righe = ["t (s),ax (g),ay (g),az (g),wx (deg/s),wy (deg/s),wz (deg/s),AngleX (deg),AngleY (deg)"]
    for i, istante in enumerate(t):
        al_mondo = _ruota("y", piega[i]) @ MONTAGGIO_FINTO
        a = al_mondo.T @ np.array([3.0 if 5.0 < istante < 7.0 else 0.0, 0.0, 9.80665]) / 9.80665
        rollio = math.degrees(math.atan2(al_mondo[2, 1], al_mondo[2, 2]))
        beccheggio = math.degrees(-math.asin(al_mondo[2, 0]))
        valori = (*a, *giro[i], rollio, beccheggio)
        righe.append(f"{istante:.3f}," + ",".join(f"{v:.5f}" for v in valori))
    file.write_text("\n".join(righe) + "\n")
    return file


def scena_del_tronco(tmp_path: Path, nome: str = "imu-sacro") -> SimpleNamespace:
    """Un video di 9 s con le anche e le spalle di un atleta che corre verso destra e si piega come
    `piega_del_tronco`, e l'IMU sul sacro che lo misura (non ancora sincronizzato: parte con il video)."""
    n = 9 * FPS_TRONCO
    video = genera_video(tmp_path / "tronco.mov", [i * 3000 for i in range(n)], larghezza=320, altezza=180)
    analisi = Analisi.da_video(video, cartella_cache=tmp_path / "cache")
    analisi.dichiara_verso(Verso.DESTRA)
    piega = piega_del_tronco(np.arange(n) / FPS_TRONCO)
    spalle = ANCA_FINTA + TRONCO_PX * np.column_stack([np.sin(piega), -np.cos(piega)])
    tutti = list(range(n))
    for lato, scarto in (("dx", 0.0), ("sx", 1.0)):
        anche = [(float(ANCA_FINTA[0]) + scarto, float(ANCA_FINTA[1]))] * n
        analisi.applica_inseguimento(f"anca {lato}", tutti, anche, "prova")
        analisi.applica_inseguimento(
            f"spalla {lato}", tutti, [(float(x) + scarto, float(y)) for x, y in spalle], "prova"
        )
    file = csv_del_sacro(tmp_path / f"{nome}.csv")
    analisi.aggiungi_segnale(importa_segnale(file, proponi_mappa(leggi_anteprima(file)), nome).sorgente)
    return SimpleNamespace(
        analisi=analisi, id_sorgente=nome, piega=np.degrees(piega), frame=lambda s: round(s * FPS_TRONCO)
    )


# --------------------------------------------------------------------------- un sensore sul piede che corre

FPS_PIEDE = 200
PASSO_DEL_PIEDE_S = 0.5
PARTENZA_DEL_PIEDE_S = 3.0
PASSI_DEL_PIEDE = 8
# Dentro ogni passo doppio, contando dallo stacco (s): la frustata, il picco di rotazione all'indietro,
# la gamba che frena in aria, l'impatto; poi il piede sta a terra fino allo stacco successivo.
FRUSTATA_S, ALL_INDIETRO_S, FRENA_IN_ARIA_S, IMPATTO_S = 0.065, 0.235, 0.295, 0.385
APPOGGIO_DEL_SENSORE_S = 0.135
"""Quanto dura l'appoggio visto dal sensore, dall'impatto alla fine del tratto quieto."""
APPOGGIO_VERO_S = 0.155
"""Quanto dura l'appoggio «vero», quello che si segna sul video: 20 ms di più."""


def contatti_del_piede() -> np.ndarray:
    """Gli istanti (s) in cui il piede finto tocca terra."""
    return PARTENZA_DEL_PIEDE_S + IMPATTO_S + PASSO_DEL_PIEDE_S * np.arange(PASSI_DEL_PIEDE)


def csv_del_piede(file: Path, variante: int = 0, hz: int = FPS_PIEDE) -> Path:
    """Quello che legge un IMU attaccato storto a un piede che sta fermo in piedi e da 3 s corre: due
    gobbe forti in aria (la frustata dopo lo stacco, la gamba che frena prima dell'appoggio), la punta
    dell'impatto e, in mezzo, il tratto quieto dell'appoggio. La velocità in avanti torna a zero a ogni
    appoggio. `variante` cambia di poco le ampiezze: un'altra prova, con un altro file."""
    forza = 1 + 0.02 * variante
    t = np.arange(int((PARTENZA_DEL_PIEDE_S + (PASSI_DEL_PIEDE + 1) * PASSO_DEL_PIEDE_S) * hz)) / hz
    corre = t >= PARTENZA_DEL_PIEDE_S
    fase = np.where(corre, (t - PARTENZA_DEL_PIEDE_S) % PASSO_DEL_PIEDE_S, 0.0)
    rampa = np.clip((t - PARTENZA_DEL_PIEDE_S) / 0.05, 0.0, 1.0)
    gira = (
        -math.radians(1100) * np.cos(2 * np.pi * (fase - ALL_INDIETRO_S) / PASSO_DEL_PIEDE_S) * rampa * corre
    )
    piega = np.cumsum(gira) / hz

    def gobba(centro: float, larga: float) -> np.ndarray:
        return np.exp(-0.5 * ((t - centro) / larga) ** 2)

    avanti, alto = np.zeros_like(t), np.zeros_like(t)
    for passo in range(PASSI_DEL_PIEDE + 1):
        zero = PARTENZA_DEL_PIEDE_S + passo * PASSO_DEL_PIEDE_S
        avanti += forza * (
            9.41 * gobba(zero + FRUSTATA_S, 0.030)
            - 10.0 * gobba(zero + FRENA_IN_ARIA_S, 0.025)
            - 8.0 * gobba(zero + IMPATTO_S, 0.004)
        )
        alto += forza * (
            6.0 * gobba(zero + FRUSTATA_S, 0.030)
            - 4.0 * gobba(zero + 0.190, 0.060)
            + 16.0 * gobba(zero + IMPATTO_S, 0.004)
        )
    al_sensore = MONTAGGIO_FINTO
    righe = ["t (s),ax (g),ay (g),az (g),wx (deg/s),wy (deg/s),wz (deg/s),AngleX (deg),AngleY (deg)"]
    for i, istante in enumerate(t):
        al_mondo = _ruota("y", piega[i]) @ al_sensore
        a = al_mondo.T @ np.array([avanti[i], 0.0, alto[i] + 1.0])
        giro = math.degrees(gira[i]) * al_sensore[1]
        rollio = math.degrees(math.atan2(al_mondo[2, 1], al_mondo[2, 2]))
        beccheggio = math.degrees(-math.asin(al_mondo[2, 0]))
        righe.append(f"{istante:.3f}," + ",".join(f"{v:.5f}" for v in (*a, *giro, rollio, beccheggio)))
    file.write_text("\n".join(righe) + "\n")
    return file


def scena_del_piede(tmp_path: Path, variante: int = 0, nome: str = "imu-piede dx") -> SimpleNamespace:
    """Un video a 200 fotogrammi al secondo con la caviglia e il metatarso destri (fermi: serve solo che
    il sensore abbia un posto) e l'IMU del piede destro che corre. `segna(passi)` segna a mano contatto
    e stacco «veri» di quegli appoggi: lo stacco vero viene 20 ms dopo quello visto dal sensore."""
    cartella = tmp_path / f"prova{variante}"
    cartella.mkdir(exist_ok=True)
    n = int((PARTENZA_DEL_PIEDE_S + (PASSI_DEL_PIEDE + 1) * PASSO_DEL_PIEDE_S) * FPS_PIEDE)
    video = genera_video(cartella / "piede.mov", [i * (90000 // FPS_PIEDE) for i in range(n)])
    analisi = Analisi.da_video(video, cartella_cache=cartella / "cache")
    analisi.dichiara_verso(Verso.DESTRA)
    tutti = list(range(n))
    analisi.applica_inseguimento("caviglia dx", tutti, [(20.0, 30.0)] * n, "prova")
    analisi.applica_inseguimento("metatarso dx", tutti, [(40.0, 34.0)] * n, "prova")
    file = csv_del_piede(cartella / f"{nome}.csv", variante)
    analisi.aggiungi_segnale(importa_segnale(file, proponi_mappa(leggi_anteprima(file)), nome).sorgente)

    def frame(secondi: float) -> int:
        return round(secondi * FPS_PIEDE)

    def segna(passi: list[int]) -> None:
        for passo in passi:
            contatto = float(contatti_del_piede()[passo])
            # Un evento sta sul primo frame con il piede a terra (o in aria): l'istante vero è mezzo
            # frame prima.
            for etichetta, istante in (("contatto dx", contatto), ("stacco dx", contatto + APPOGGIO_VERO_S)):
                analisi.vai(frame(istante + 0.5 / FPS_PIEDE))
                analisi.aggiungi_evento(etichetta)

    return SimpleNamespace(analisi=analisi, id_sorgente=nome, frame=frame, segna=segna, cartella=cartella)
