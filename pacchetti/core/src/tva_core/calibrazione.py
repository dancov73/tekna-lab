"""Calibrazione (entità 9) — §7 della sessione 01, sessione 02 §13.

Livello 1, profilo ottico: corregge la distorsione dell'obiettivo (modello di Brown-Conrady).
Si stima con OpenCV nel pacchetto `vision` e si applica qui, con NumPy, ai soli punti: il video
non si tocca mai.

Livello 2, calibrazione di scena: un'omografia porta un piano dell'immagine su un piano reale.
Il piano va dichiarato:
- terreno: posizioni dei piedi, lunghezza dei passi, distanze in pista; non per angoli o altezze;
- piano di moto (verticale, sagittale): cinematica articolare; servono riferimenti verticali.
Coordinate reali in metri, con gli assi dell'ISB (Wu e Cavanagh 1995, J Biomech 28:1257): x orizzontale
positiva nel verso di corsa, y verticale in su, z di traverso, positiva verso la destra di chi corre verso +x
(la terna x, y, z è destrorsa). Il piano di moto ha x e y, il terreno x e z: nei riferimenti di una
calibrazione `reale` è la coppia (x, y) o (x, z). Se il coach misura la z del terreno al contrario, chi mette
il terreno nello spazio se ne accorge e la gira (`tva_core.prospettiva.segno_del_terreno`).

Riferimenti: punti fissi toccati (posizione nell'immagine) e coordinate reali misurate dal coach
(*Dichiarato*). Minimo 6 punti, oppure 4 più punti di controllo esclusi dal calcolo e usati per
verificare l'errore in metri. Con meno, la calibrazione vale ma il margine non è quantificato.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

import numpy as np

from tva_core.derivate import RiferimentoTraccia, TracciaPunti
from tva_core.provenienza import Provenienza, Valore

MINIMO_SENZA_CONTROLLO = 6
MINIMO = 4


class ErroreCalibrazione(ValueError):
    pass


class Piano(StrEnum):
    TERRENO = "terreno"
    MOTO = "piano di moto"


# --------------------------------------------------------------------------- profilo ottico


@dataclass(frozen=True)
class ProfiloOttico:
    """Parametri intrinseci e di distorsione di dispositivo + modalità di ripresa (§7)."""

    fx: float
    fy: float
    cx: float
    cy: float
    distorsione: tuple[float, float, float, float, float]
    """k1, k2, p1, p2, k3 come in OpenCV."""
    errore_riproiezione_px: Valore[float]
    """Il margine d'errore del profilo (Misurato-automatico, con la scacchiera)."""
    larghezza: int | None = None
    altezza: int | None = None
    """Risoluzione del frame codificato a cui vale il profilo: un'altra risoluzione è un'altra ottica."""
    descrizione: str = ""
    """Dispositivo, modalità e come è stato misurato, per chi legge la sessione."""

    def vale_per(self, larghezza: int, altezza: int) -> bool:
        return self.larghezza is None or (self.larghezza, self.altezza) == (larghezza, altezza)

    def in_dict(self) -> dict:
        errore = self.errore_riproiezione_px
        return {
            "fx": self.fx, "fy": self.fy, "cx": self.cx, "cy": self.cy, "distorsione": list(self.distorsione),
            "errore_riproiezione_px": {"valore": errore.valore, "provenienza": str(errore.provenienza),
                                       "metodo": errore.metodo},
            "larghezza": self.larghezza, "altezza": self.altezza, "descrizione": self.descrizione,
        }  # fmt: skip

    @classmethod
    def da_dict(cls, dati: dict) -> ProfiloOttico:
        errore = dati["errore_riproiezione_px"]
        return cls(
            dati["fx"], dati["fy"], dati["cx"], dati["cy"], tuple(dati["distorsione"]),
            Valore(errore["valore"], Provenienza(errore["provenienza"]), errore.get("metodo")),
            dati.get("larghezza"), dati.get("altezza"), dati.get("descrizione", ""),
        )  # fmt: skip

    def distorci(self, xy: np.ndarray) -> np.ndarray:
        """Da pixel ideali a pixel distorti (il modello diretto, usato nelle verifiche)."""
        x, y = self._normalizzati(np.asarray(xy, dtype=np.float64))
        xd, yd = self._applica(x, y)
        return np.column_stack([xd * self.fx + self.cx, yd * self.fy + self.cy])

    def correggi(self, xy: np.ndarray) -> np.ndarray:
        """Da pixel distorti (quelli toccati) a pixel ideali, per iterazione come in OpenCV."""
        xd, yd = self._normalizzati(np.asarray(xy, dtype=np.float64))
        x, y = xd.copy(), yd.copy()
        for _ in range(50):
            k1, k2, p1, p2, k3 = self.distorsione
            r2 = x * x + y * y
            radiale = 1 + k1 * r2 + k2 * r2**2 + k3 * r2**3
            dx = 2 * p1 * x * y + p2 * (r2 + 2 * x * x)
            dy = p1 * (r2 + 2 * y * y) + 2 * p2 * x * y
            x, y = (xd - dx) / radiale, (yd - dy) / radiale
        return np.column_stack([x * self.fx + self.cx, y * self.fy + self.cy])

    def _normalizzati(self, xy: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        xy = xy.reshape(-1, 2)
        return (xy[:, 0] - self.cx) / self.fx, (xy[:, 1] - self.cy) / self.fy

    def _applica(self, x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        k1, k2, p1, p2, k3 = self.distorsione
        r2 = x * x + y * y
        radiale = 1 + k1 * r2 + k2 * r2**2 + k3 * r2**3
        return (
            x * radiale + 2 * p1 * x * y + p2 * (r2 + 2 * x * x),
            y * radiale + p1 * (r2 + 2 * y * y) + 2 * p2 * x * y,
        )


# --------------------------------------------------------------------------- omografia


def _normalizzazione(punti: np.ndarray) -> np.ndarray:
    """Trasformazione di Hartley: baricentro nell'origine, distanza media √2."""
    centro = punti.mean(axis=0)
    distanza = np.mean(np.hypot(*(punti - centro).T))
    if distanza <= 0:
        raise ErroreCalibrazione("i punti di riferimento coincidono")
    s = np.sqrt(2) / distanza
    return np.array([[s, 0, -s * centro[0]], [0, s, -s * centro[1]], [0, 0, 1]])


def stima_omografia(immagine: np.ndarray, reali: np.ndarray) -> np.ndarray:
    """Omografia H (3×3) da punti dell'immagine a punti del piano reale: DLT normalizzata."""
    immagine, reali = np.asarray(immagine, np.float64), np.asarray(reali, np.float64)
    if len(immagine) < MINIMO:
        raise ErroreCalibrazione(f"servono almeno {MINIMO} punti, ce ne sono {len(immagine)}")
    if np.linalg.matrix_rank(immagine - immagine.mean(axis=0), tol=1e-6) < 2:
        raise ErroreCalibrazione("i punti nell'immagine sono allineati: non definiscono un piano")
    if np.linalg.matrix_rank(reali - reali.mean(axis=0), tol=1e-9) < 2:
        raise ErroreCalibrazione("le coordinate reali sono allineate: non definiscono un piano")
    ti, tr = _normalizzazione(immagine), _normalizzazione(reali)
    a = np.column_stack([immagine, np.ones(len(immagine))]) @ ti.T
    b = np.column_stack([reali, np.ones(len(reali))]) @ tr.T
    righe = []
    for (x, y, _), (u, v, _) in zip(a, b, strict=True):
        righe.append([-x, -y, -1, 0, 0, 0, u * x, u * y, u])
        righe.append([0, 0, 0, -x, -y, -1, v * x, v * y, v])
    _, _, vt = np.linalg.svd(np.asarray(righe))
    h = vt[-1].reshape(3, 3)
    omografia = np.linalg.inv(tr) @ h @ ti
    if abs(np.linalg.det(omografia)) < 1e-12:
        raise ErroreCalibrazione("configurazione dei punti degenere")
    return omografia / omografia[2, 2]


def applica_omografia(omografia: np.ndarray, xy: np.ndarray) -> np.ndarray:
    xy = np.asarray(xy, np.float64).reshape(-1, 2)
    omogenei = np.column_stack([xy, np.ones(len(xy))]) @ omografia.T
    return omogenei[:, :2] / omogenei[:, 2:3]


def scala_locale(omografia: np.ndarray, xy: tuple[float, float]) -> float:
    """Metri per pixel attorno a un punto dell'immagine (media dei valori singolari dello jacobiano)."""
    x, y = xy
    passo = 0.5
    centro = applica_omografia(omografia, [x, y])[0]
    dx = (applica_omografia(omografia, [x + passo, y])[0] - centro) / passo
    dy = (applica_omografia(omografia, [x, y + passo])[0] - centro) / passo
    return float(np.mean(np.linalg.svd(np.column_stack([dx, dy]), compute_uv=False)))


# --------------------------------------------------------------------------- calibrazione di scena


@dataclass(frozen=True)
class Riferimento:
    traccia: str
    """Nome della traccia di un punto fisso toccato nel video."""
    reale: tuple[float, float]
    """Coordinate misurate dal coach, in metri (Dichiarato): (x, y) sul piano di moto, (x, z) sul terreno."""
    controllo: bool = False
    """Escluso dal calcolo: serve a verificare l'errore in metri."""


@dataclass(frozen=True)
class RicettaCalibrazione:
    madre: RiferimentoTraccia
    piano: Piano
    riferimenti: tuple[Riferimento, ...]


@dataclass(frozen=True)
class Calibrazione:
    ricetta: RicettaCalibrazione
    omografia: np.ndarray
    residui_m: dict[str, float]
    """Scarto di ogni punto usato nel calcolo."""
    errori_controllo_m: dict[str, float]
    """Scarto di ogni punto di controllo: l'errore vero, su punti non usati."""
    quantificata: bool
    errore_m: float | None
    """Controlli se ci sono, altrimenti residui corretti per i gradi di libertà; None se non quantificata."""
    profilo: ProfiloOttico | None = None
    provenienza: Provenienza = Provenienza.DICHIARATO
    """Le coordinate reali sono misurate dal coach: le misure in metri sono al massimo Dichiarate."""
    note: list[str] = field(default_factory=list)

    def in_metri(self, xy: np.ndarray) -> np.ndarray:
        xy = np.asarray(xy, np.float64).reshape(-1, 2)
        if self.profilo is not None:
            xy = self.profilo.correggi(xy)
        return applica_omografia(self.omografia, xy)

    def in_pixel(self, xy_m: np.ndarray) -> np.ndarray:
        """Dal piano reale all'immagine, distorsione compresa: per disegnare sul video."""
        ideali = applica_omografia(np.linalg.inv(self.omografia), xy_m)
        return self.profilo.distorci(ideali) if self.profilo is not None else ideali

    def mm_per_pixel(self, xy: tuple[float, float]) -> float:
        return 1000 * scala_locale(self.omografia, xy)


def stima_calibrazione(
    ricetta: RicettaCalibrazione, tracce: dict[str, TracciaPunti], profilo: ProfiloOttico | None = None
) -> Calibrazione:
    posizioni: dict[str, np.ndarray] = {}
    mancanti = []
    for riferimento in ricetta.riferimenti:
        traccia = tracce.get(riferimento.traccia)
        if traccia is None or not len(traccia):
            mancanti.append(riferimento.traccia)
        elif not traccia.fisso:
            raise ErroreCalibrazione(f"{riferimento.traccia}: i riferimenti devono essere punti fissi")
        else:
            posizioni[riferimento.traccia] = traccia.xy[0]
    if mancanti:
        raise ErroreCalibrazione("punti da toccare: " + ", ".join(mancanti))

    usati = [r for r in ricetta.riferimenti if not r.controllo]
    controlli = [r for r in ricetta.riferimenti if r.controllo]

    def pixel(riferimenti: list[Riferimento]) -> np.ndarray:
        xy = np.array([posizioni[r.traccia] for r in riferimenti], dtype=np.float64).reshape(-1, 2)
        return profilo.correggi(xy) if profilo is not None else xy

    reali_usati = np.array([r.reale for r in usati], dtype=np.float64)
    omografia = stima_omografia(pixel(usati), reali_usati)
    scarti = np.hypot(*(applica_omografia(omografia, pixel(usati)) - reali_usati).T)
    residui = {r.traccia: float(d) for r, d in zip(usati, scarti, strict=True)}
    errori_controllo = {}
    if controlli:
        reali_controllo = np.array([r.reale for r in controlli], dtype=np.float64)
        distanze = np.hypot(*(applica_omografia(omografia, pixel(controlli)) - reali_controllo).T)
        errori_controllo = {r.traccia: float(d) for r, d in zip(controlli, distanze, strict=True)}

    quantificata = len(usati) >= MINIMO_SENZA_CONTROLLO or bool(controlli)
    if errori_controllo:
        errore = float(np.sqrt(np.mean(np.square(list(errori_controllo.values())))))
    elif len(usati) >= MINIMO_SENZA_CONTROLLO:
        # Ogni punto dà 2 equazioni, l'omografia ha 8 incognite: si corregge per i gradi di libertà.
        errore = float(np.sqrt(np.sum(scarti**2) * 2 / (2 * len(usati) - 8)))
    else:
        errore = None
    note = [] if quantificata else ["margine non quantificato: servono 6 punti, o 4 più punti di controllo"]
    return Calibrazione(
        ricetta, omografia, residui, errori_controllo, quantificata, errore, profilo, note=note
    )
