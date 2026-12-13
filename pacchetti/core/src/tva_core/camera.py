"""La camera nello spazio: dove sta e come è girata, rispetto al piano della corsa.

La calibrazione di scena porta un piano dell'immagine su un piano reale (`tva_core.calibrazione`): di quello
che sta fuori dal piano non dice niente. Con il profilo ottico della camera (la sua matrice K) dalla stessa
calibrazione si ricava anche la posa: l'omografia del piano è H = λ K [r1 r2 t], dove r1 e r2 sono le prime
due colonne della rotazione e t la traslazione (OpenCV, «Basic concepts of the homography explained through
code», Demo 1: «Pose estimation from coplanar points»). La terza colonna è r1 × r2; la rotazione si rimette
ortogonale, e poi la posa si rifinisce perché i riferimenti della calibrazione cadano dove li mette
l'omografia.

Lo spazio è quello del piano della corsa con una terza direzione: x in avanti, y in alto, z verso la destra
di chi corre (x × y). Con la posa un punto qualunque dello spazio si riporta sull'immagine: serve a
disegnare gli oggetti che hanno una larghezza, come l'ostacolo.

Quanto ci si può fidare (provato su dati inventati, `tekna-lab-tipi-di-analisi.md` §4.2): con 6 riferimenti
ben distanti e i clic precisi a un pixel, un punto a 60 cm dal piano cade entro un centimetro o due; con 4
riferimenti due o tre volte peggio. Senza il profilo ottico la posa non si può avere.

Per una calibrazione vera lo dice `incertezza_della_camera`: rifà la posa tante volte spostando a caso i
riferimenti di quanto sbagliano i clic, e guarda di quanto si sposta sul video un punto al bordo della
corsia. Conta solo i clic: una focale sbagliata nel profilo ottico non la vede.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from tva_core.calibrazione import (
    Calibrazione,
    ErroreCalibrazione,
    ProfiloOttico,
    applica_omografia,
    scala_locale,
    stima_omografia,
)

GIRI_DI_RIFINITURA = 8
BORDO_DELLA_CORSIA_M = 0.6
"""Quanto dista dal piano della corsa il bordo di una corsia: lì si guarda quanto sbaglia la camera."""
CLIC_SUPPOSTO_PX = 1.0
"""Quanto si suppone sbagli un clic su un riferimento, quando la calibrazione non lo sa dire."""
PROVE_DI_INCERTEZZA = 24


@dataclass(frozen=True)
class CameraNelloSpazio:
    rotazione: np.ndarray
    """Dallo spazio (x avanti, y alto, z a destra di chi corre) alla camera (x a destra, y in basso, z in
    avanti): 3 × 3."""
    traslazione: np.ndarray
    profilo: ProfiloOttico
    scarto_px: float
    """Di quanto, in media, i riferimenti della calibrazione riportati con questa posa cadono lontano da
    dove li mette l'omografia: dice se piano e profilo ottico vanno d'accordo."""

    @property
    def centro(self) -> np.ndarray:
        """Dove sta la camera nello spazio, in metri."""
        return -self.rotazione.T @ self.traslazione

    def in_pixel(self, punti: np.ndarray) -> np.ndarray:
        """Dallo spazio all'immagine, distorsione compresa (n × 3 → n × 2). Un punto dietro la camera non
        si vede: lì il risultato non è un numero."""
        punti = np.asarray(punti, dtype=np.float64).reshape(-1, 3)
        nella_camera = punti @ self.rotazione.T + self.traslazione
        davanti = nella_camera[:, 2] > 1e-9
        profondo = np.where(davanti, nella_camera[:, 2], 1.0)
        ideali = np.column_stack(
            [
                nella_camera[:, 0] / profondo * self.profilo.fx + self.profilo.cx,
                nella_camera[:, 1] / profondo * self.profilo.fy + self.profilo.cy,
            ]
        )
        pixel = self.profilo.distorci(ideali)
        pixel[~davanti] = np.nan
        return pixel


def _matrice(profilo: ProfiloOttico) -> np.ndarray:
    return np.array([[profilo.fx, 0.0, profilo.cx], [0.0, profilo.fy, profilo.cy], [0.0, 0.0, 1.0]])


def _giro(vettore: np.ndarray) -> np.ndarray:
    """La rotazione attorno a un vettore, di tanti radianti quanto è lungo (formula di Rodrigues)."""
    angolo = float(np.linalg.norm(vettore))
    if angolo < 1e-12:
        return np.eye(3)
    a = vettore / angolo
    incrocio = np.array([[0.0, -a[2], a[1]], [a[2], 0.0, -a[0]], [-a[1], a[0], 0.0]])
    return np.eye(3) + np.sin(angolo) * incrocio + (1 - np.cos(angolo)) * incrocio @ incrocio


def posa_dall_omografia(omografia: np.ndarray, k: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Rotazione e traslazione dall'omografia che porta i pixel (ideali) sul piano, e dalla matrice K."""
    m = np.linalg.inv(k) @ np.linalg.inv(omografia)
    scala = 2.0 / (np.linalg.norm(m[:, 0]) + np.linalg.norm(m[:, 1]))
    if m[2, 2] * scala < 0:  # il piano sta davanti alla camera
        scala = -scala
    r1, r2, traslazione = scala * m[:, 0], scala * m[:, 1], scala * m[:, 2]
    u, _, vt = np.linalg.svd(np.column_stack([r1, r2, np.cross(r1, r2)]))
    rotazione = u @ vt  # la rotazione più vicina
    if np.linalg.det(rotazione) < 0:
        rotazione = u @ np.diag([1.0, 1.0, -1.0]) @ vt
    return rotazione, traslazione


def _sui_pixel(
    k: np.ndarray, rotazione: np.ndarray, traslazione: np.ndarray, piano: np.ndarray
) -> np.ndarray:
    """Dove cadono, in pixel ideali, dei punti del piano (z = 0)."""
    nella_camera = piano @ rotazione[:, :2].T + traslazione
    return nella_camera[:, :2] / nella_camera[:, 2:3] * [k[0, 0], k[1, 1]] + [k[0, 2], k[1, 2]]


def _rifinisci(
    k: np.ndarray, rotazione: np.ndarray, traslazione: np.ndarray, piano: np.ndarray, pixel: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Gauss-Newton sui sei numeri della posa: rende minimo lo scarto dei riferimenti sull'immagine."""
    passo = 1e-6
    for _ in range(GIRI_DI_RIFINITURA):
        scarti = (_sui_pixel(k, rotazione, traslazione, piano) - pixel).ravel()
        pendenze = np.empty((len(scarti), 6))
        for i in range(6):
            poco = np.zeros(6)
            poco[i] = passo
            mosso = _sui_pixel(k, _giro(poco[:3]) @ rotazione, traslazione + poco[3:], piano)
            pendenze[:, i] = ((mosso - pixel).ravel() - scarti) / passo
        correzione = np.linalg.lstsq(pendenze, -scarti, rcond=None)[0]
        rotazione, traslazione = _giro(correzione[:3]) @ rotazione, traslazione + correzione[3:]
    return rotazione, traslazione


def _riferimenti(calibrazione: Calibrazione) -> np.ndarray:
    """I punti del piano usati nella calibrazione, senza quelli di controllo."""
    return np.array([r.reale for r in calibrazione.ricetta.riferimenti if not r.controllo], dtype=np.float64)


def _posa(
    omografia: np.ndarray, profilo: ProfiloOttico, piano: np.ndarray
) -> tuple[np.ndarray, np.ndarray, float] | None:
    """Rotazione, traslazione e scarto sui riferimenti; None se i conti non tornano."""
    k = _matrice(profilo)
    try:
        pixel = applica_omografia(np.linalg.inv(omografia), piano)
        rotazione, traslazione = posa_dall_omografia(omografia, k)
        rotazione, traslazione = _rifinisci(k, rotazione, traslazione, piano, pixel)
    except np.linalg.LinAlgError:
        return None
    scarti = _sui_pixel(k, rotazione, traslazione, piano) - pixel
    if not np.all(np.isfinite(scarti)) or traslazione[2] <= 0:
        return None
    return rotazione, traslazione, float(np.sqrt(np.mean(np.sum(scarti**2, axis=1))))


def camera_nello_spazio(calibrazione: Calibrazione | None) -> CameraNelloSpazio | None:
    """La posa della camera dalla calibrazione di un piano, con il profilo ottico che porta. None senza
    calibrazione, senza profilo ottico o se i conti non tornano (un piano visto di taglio)."""
    if calibrazione is None or calibrazione.profilo is None:
        return None
    piano = _riferimenti(calibrazione)
    posa = _posa(calibrazione.omografia, calibrazione.profilo, piano) if len(piano) >= 4 else None
    return None if posa is None else CameraNelloSpazio(posa[0], posa[1], calibrazione.profilo, posa[2])


@dataclass(frozen=True)
class IncertezzaDellaCamera:
    """Quanto può sbagliare la camera nello spazio per via dei clic sui riferimenti."""

    al_bordo_m: float
    """Di quanto si sposta, in media, un punto al bordo della corsia (a 60 cm dal piano della corsa), in
    metri misurati sul piano."""
    clic_px: float
    """Quanto si è contato che sbagli un clic."""
    supposto: bool
    """L'errore dei clic non viene dalla calibrazione (che non lo sa dire): è supposto di un pixel."""


def incertezza_della_camera(
    calibrazione: Calibrazione | None, clic_px: float | None = None, seme: int = 0
) -> IncertezzaDellaCamera | None:
    """Di quanto può sbagliare sul video un punto fuori dal piano della corsa, per i clic imprecisi sui
    riferimenti. La posa si rifà tante volte con i riferimenti spostati a caso di `clic_px` (se non è
    dato: l'errore della calibrazione, riportato in pixel; se la calibrazione non lo quantifica, un
    pixel), e si guarda di quanto si spostano dei punti al bordo della corsia, a terra e in alto, lungo
    tutto il tratto dei riferimenti. None dove la camera nello spazio non c'è."""
    camera = camera_nello_spazio(calibrazione)
    if camera is None:
        return None
    piano = _riferimenti(calibrazione)
    ideali = applica_omografia(np.linalg.inv(calibrazione.omografia), piano)
    per_metro = float(np.mean([1.0 / scala_locale(calibrazione.omografia, tuple(p)) for p in ideali]))
    supposto = clic_px is None and calibrazione.errore_m is None
    if clic_px is None:
        clic_px = CLIC_SUPPOSTO_PX if supposto else calibrazione.errore_m * per_metro
    (x0, y0), (x1, y1) = piano.min(axis=0), piano.max(axis=0)
    prova = np.array(
        [
            (x, y, z)
            for x in (x0, (x0 + x1) / 2, x1)
            for y in (y0, (y0 + y1) / 2)
            for z in (-BORDO_DELLA_CORSIA_M, BORDO_DELLA_CORSIA_M)
        ]
    )
    k = _matrice(calibrazione.profilo)

    def sul_video(rotazione: np.ndarray, traslazione: np.ndarray) -> np.ndarray:
        nella_camera = prova @ rotazione.T + traslazione
        return nella_camera[:, :2] / nella_camera[:, 2:3] * [k[0, 0], k[1, 1]]

    veri = sul_video(camera.rotazione, camera.traslazione)
    caso = np.random.default_rng(seme)
    spostamenti = []
    for _ in range(PROVE_DI_INCERTEZZA):
        try:
            omografia = stima_omografia(ideali + caso.normal(0.0, clic_px, ideali.shape), piano)
        except ErroreCalibrazione:
            continue
        posa = _posa(omografia, calibrazione.profilo, piano)
        if posa is not None:
            spostamenti.append(np.sum((sul_video(posa[0], posa[1]) - veri) ** 2, axis=1))
    if not spostamenti:
        return None
    in_pixel = float(np.sqrt(np.mean(spostamenti)))
    return IncertezzaDellaCamera(in_pixel / per_metro, float(clic_px), supposto)
