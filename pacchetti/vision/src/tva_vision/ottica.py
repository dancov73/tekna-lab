"""Profilo ottico: la distorsione dell'obiettivo da un bersaglio stampato (sessione 01 §7, 02 §17).

Si riprende una scacchiera (o un pannello ChArUco) da più angolazioni, con lo stesso dispositivo
e la stessa modalità di ripresa delle analisi. In ogni vista si trovano gli angoli con precisione
subpixel; con tutte le viste insieme si stimano focale, centro ottico e coefficienti di
distorsione (modello di Brown-Conrady, come in OpenCV).

Il margine d'errore è l'errore di riproiezione (Misurato-automatico). Conta però anche dove
stavano gli angoli: se il bersaglio non ha mai toccato i bordi dell'immagine, lì la distorsione
è estrapolata. Per questo si misura la copertura.

Il profilo si applica ai punti toccati, mai al video (lo fa `tva_core`, con NumPy).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

import cv2
import numpy as np


class TipoBersaglio(StrEnum):
    SCACCHIERA = "scacchiera"
    CHARUCO = "ChArUco"


@dataclass(frozen=True)
class Bersaglio:
    tipo: TipoBersaglio
    colonne: int
    """Quadrati in orizzontale (una scacchiera 10 × 7 ha 9 × 6 angoli interni)."""
    righe: int
    lato_mm: float
    lato_marker_mm: float | None = None
    """Solo ChArUco: lato del marker dentro il quadrato bianco."""
    dizionario: str = "DICT_5X5_100"

    @property
    def descrizione(self) -> str:
        testo = f"{self.tipo} {self.colonne} × {self.righe}, quadrati da {self.lato_mm:g} mm"
        return testo + (
            f", marker da {self.lato_marker_mm:g} mm" if self.tipo is TipoBersaglio.CHARUCO else ""
        )

    def tavola_charuco(self) -> cv2.aruco.CharucoBoard:
        dizionario = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, self.dizionario))
        return cv2.aruco.CharucoBoard(
            (self.colonne, self.righe), self.lato_mm, self.lato_marker_mm or 0.75 * self.lato_mm, dizionario
        )


@dataclass(frozen=True)
class Vista:
    indice: int
    """Frame del video (o numero dell'immagine)."""
    oggetto: np.ndarray
    """Punti del bersaglio in mm (N × 3, z = 0)."""
    immagine: np.ndarray
    """Gli stessi punti nell'immagine, in pixel (N × 2)."""


def in_grigio(immagine: np.ndarray) -> np.ndarray:
    return immagine if immagine.ndim == 2 else cv2.cvtColor(immagine, cv2.COLOR_RGB2GRAY)


def rileva_bersaglio(immagine: np.ndarray, bersaglio: Bersaglio, indice: int = 0) -> Vista | None:
    """Gli angoli del bersaglio nell'immagine, subpixel; None se non c'è o non si vede abbastanza."""
    grigio = in_grigio(immagine)
    if bersaglio.tipo is TipoBersaglio.SCACCHIERA:
        interni = (bersaglio.colonne - 1, bersaglio.righe - 1)
        # Il rilevatore classico con il raffinamento subpixel: nelle prove quello "SB" di OpenCV
        # spostava gli angoli in modo sistematico con la prospettiva (focale sbagliata dell'1%).
        # SB resta solo per trovare la scacchiera quando il classico non ci riesce.
        trovati, angoli = cv2.findChessboardCorners(
            grigio, interni, flags=cv2.CALIB_CB_ADAPTIVE_THRESH | cv2.CALIB_CB_NORMALIZE_IMAGE
        )
        if not trovati:
            trovati, angoli = cv2.findChessboardCornersSB(grigio, interni, flags=cv2.CALIB_CB_EXHAUSTIVE)
        if not trovati:
            return None
        angoli = _raffina(grigio, angoli.reshape(-1, 1, 2).astype(np.float32), interni)
        griglia = np.mgrid[0 : interni[0], 0 : interni[1]].T.reshape(-1, 2) * bersaglio.lato_mm
        oggetto = np.column_stack([griglia, np.zeros(len(griglia))]).astype(np.float32)
        return Vista(indice, oggetto, angoli.reshape(-1, 2).astype(np.float64))
    tavola = bersaglio.tavola_charuco()
    angoli, codici, _, _ = cv2.aruco.CharucoDetector(tavola).detectBoard(grigio)
    if codici is None or len(codici) < 6 or tavola.checkCharucoCornersCollinear(codici):
        return None  # troppo pochi angoli, o tutti su una retta: non vincolano la distorsione
    oggetto, punti = tavola.matchImagePoints(angoli, codici)
    return Vista(indice, oggetto.reshape(-1, 3).astype(np.float32), punti.reshape(-1, 2).astype(np.float64))


def _raffina(grigio: np.ndarray, angoli: np.ndarray, interni: tuple[int, int]) -> np.ndarray:
    """Angoli al subpixel, con una finestra più piccola di un quadrato (così non tocca l'angolo vicino)."""
    griglia = angoli.reshape(interni[1], interni[0], 2)
    orizzontali = np.hypot(*np.diff(griglia, axis=1).reshape(-1, 2).T)
    verticali = np.hypot(*np.diff(griglia, axis=0).reshape(-1, 2).T)
    mezza = int(np.clip(min(orizzontali.min(), verticali.min()) / 4, 2, 11))
    criteri = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_COUNT, 100, 1e-4)
    return cv2.cornerSubPix(grigio, angoli, (mezza, mezza), (-1, -1), criteri)


def copertura(viste: list[Vista], larghezza: int, altezza: int, celle: tuple[int, int] = (8, 6)) -> float:
    """Quota delle celle di una griglia sull'immagine in cui cade almeno un angolo."""
    occupate = np.zeros(celle[::-1], dtype=bool)
    for vista in viste:
        colonne = np.clip((vista.immagine[:, 0] / larghezza * celle[0]).astype(int), 0, celle[0] - 1)
        righe = np.clip((vista.immagine[:, 1] / altezza * celle[1]).astype(int), 0, celle[1] - 1)
        occupate[righe, colonne] = True
    return float(occupate.mean())


def scegli_viste(candidate: list[Vista], larghezza: int, altezza: int, massimo: int = 40) -> list[Vista]:
    """Viste diverse tra loro: una vista quasi uguale a una già presa non aggiunge informazione.

    Due viste sono quasi uguali se nessuno degli stessi angoli si sposta più del 2% della
    diagonale: conta anche una sola inclinazione diversa, che serve a stimare la focale. Oltre il
    massimo si tolgono le viste la cui assenza riduce meno la copertura.
    """
    soglia = 0.02 * float(np.hypot(larghezza, altezza))
    scelte: list[Vista] = []
    for vista in candidate:
        diversa = True
        for presa in scelte:
            stessi_angoli = np.array_equal(presa.oggetto, vista.oggetto)
            if stessi_angoli and float(np.max(np.hypot(*(presa.immagine - vista.immagine).T))) < soglia:
                diversa = False
                break
        if diversa:
            scelte.append(vista)
    while len(scelte) > massimo:
        # Si toglie la vista la cui assenza riduce meno la copertura.
        perdite = [copertura(scelte[:i] + scelte[i + 1 :], larghezza, altezza) for i in range(len(scelte))]
        scelte.pop(int(np.argmax(perdite)))
    return scelte


@dataclass(frozen=True)
class RisultatoProfilo:
    fx: float
    fy: float
    cx: float
    cy: float
    distorsione: tuple[float, float, float, float, float]
    """k1, k2, p1, p2, k3 come in OpenCV."""
    errore_rms_px: float
    larghezza: int
    altezza: int
    viste: list[int]
    """Frame delle viste usate."""
    errori_per_vista_px: list[float]
    scartate: list[int]
    """Frame di viste escluse perché molto peggiori delle altre (bersaglio mosso, sfocato…)."""
    sigma: dict[str, float]
    """Deviazione standard stimata di fx, fy, cx, cy, k1, k2, p1, p2, k3."""
    copertura: float
    avvisi: list[str] = field(default_factory=list)


def stima_profilo(
    viste: list[Vista], larghezza: int, altezza: int, *, grandangolo: bool = False
) -> RisultatoProfilo:
    """Parametri intrinseci e distorsione. Senza grandangolo k3 resta a 0: con obiettivi normali
    è instabile e peggiora il profilo invece di migliorarlo."""
    if len(viste) < 3:
        raise ValueError(f"servono almeno 3 viste del bersaglio, ce ne sono {len(viste)}")
    opzioni = 0 if grandangolo else cv2.CALIB_FIX_K3

    def calibra(scelte: list[Vista]):
        return cv2.calibrateCameraExtended(
            [v.oggetto for v in scelte], [v.immagine.astype(np.float32) for v in scelte],
            (larghezza, altezza), None, None, flags=opzioni,
        )  # fmt: skip

    usate = list(viste)
    rms, matrice, distorsione, _, _, sigma_int, _, per_vista = calibra(usate)
    per_vista = per_vista.ravel()
    anomale = per_vista > max(3 * float(np.median(per_vista)), 0.5)
    scartate = []
    if anomale.any() and (~anomale).sum() >= 3:
        scartate = [v.indice for v, a in zip(usate, anomale, strict=True) if a]
        usate = [v for v, a in zip(usate, anomale, strict=True) if not a]
        rms, matrice, distorsione, _, _, sigma_int, _, per_vista = calibra(usate)
        per_vista = per_vista.ravel()
    d = distorsione.ravel()[:5]
    nomi = ("fx", "fy", "cx", "cy", "k1", "k2", "p1", "p2", "k3")
    sigma = {n: float(v) for n, v in zip(nomi, sigma_int.ravel()[:9], strict=True)}
    risultato_copertura = copertura(usate, larghezza, altezza)
    avvisi = []
    if len(usate) < 10:
        avvisi.append(f"solo {len(usate)} viste: meglio almeno 15, da angolazioni diverse")
    if risultato_copertura < 0.6:
        avvisi.append(
            f"il bersaglio ha coperto il {risultato_copertura:.0%} dell'immagine: ai bordi la distorsione "
            "è estrapolata. Riprendilo anche vicino ai bordi e agli angoli"
        )
    if rms > 1.0:
        avvisi.append(f"errore di riproiezione alto ({rms:.2f} px): bersaglio non piano, mosso o sfocato?")
    if scartate:
        avvisi.append(f"{len(scartate)} viste scartate perché molto peggiori delle altre")
    return RisultatoProfilo(
        float(matrice[0, 0]), float(matrice[1, 1]), float(matrice[0, 2]), float(matrice[1, 2]),
        (float(d[0]), float(d[1]), float(d[2]), float(d[3]), float(d[4])), float(rms), larghezza, altezza,
        [v.indice for v in usate], [float(e) for e in per_vista], scartate, sigma, risultato_copertura,
        avvisi,
    )  # fmt: skip


def immagine_bersaglio(bersaglio: Bersaglio, dpi: int = 300, margine_mm: float = 10.0) -> np.ndarray:
    """Il bersaglio da stampare al 100 %, in scala di grigi, con un margine bianco."""

    def px(mm: float) -> int:
        return round(mm / 25.4 * dpi)

    lato = px(bersaglio.lato_mm)
    margine = px(margine_mm)
    larghezza, altezza = bersaglio.colonne * lato, bersaglio.righe * lato
    if bersaglio.tipo is TipoBersaglio.CHARUCO:
        tavola = bersaglio.tavola_charuco().generateImage((larghezza, altezza), marginSize=0, borderBits=1)
    else:
        righe, colonne = np.indices((altezza, larghezza)) // lato
        tavola = np.where((righe + colonne) % 2 == 0, 0, 255).astype(np.uint8)
    foglio = np.full((altezza + 2 * margine, larghezza + 2 * margine), 255, np.uint8)
    foglio[margine : margine + altezza, margine : margine + larghezza] = tavola
    return foglio
