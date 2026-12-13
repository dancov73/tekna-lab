"""Inseguimento di un punto frame per frame (sessione 02, §13).

Lucas-Kanade piramidale, subpixel, con due controlli che fermano l'inseguimento invece di
lasciarlo andare alla deriva:
- avanti-indietro: seguito dal frame precedente al nuovo e poi all'indietro, il punto deve
  tornare dove era partito;
- somiglianza: la zona attorno al punto deve somigliare a quella del frame di partenza (se il
  punto viene coperto, o cambia troppo aspetto, ci si ferma).

Dopo ogni passo la posizione si riaggancia all'aspetto iniziale del punto, cercando nei dintorni
il massimo di somiglianza con precisione subpixel: così la piccola deriva di Lucas-Kanade non si
accumula frame dopo frame.

Lavora su immagini in scala di grigi (array NumPy): non sa nulla del video né della sessione.
Coordinate come OpenCV: il centro del primo pixel è (0, 0).
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class ParametriInseguimento:
    finestra: int = 21
    livelli: int = 3
    soglia_avanti_indietro_px: float = 0.5
    soglia_somiglianza: float = 0.6
    lato_modello: int = 15
    contrasto_minimo: float = 4.0
    """Deviazione standard minima dei livelli di grigio attorno al punto di partenza."""
    raggio_aggancio: int = 3
    """Pixel attorno alla stima di Lucas-Kanade in cui si cerca l'aspetto iniziale (0 = niente aggancio)."""

    @property
    def descrizione(self) -> str:
        """Il nome dell'algoritmo con i parametri: va nel metodo di ogni campione seguito."""
        return (
            f"Lucas-Kanade piramidale (finestra {self.finestra}, {self.livelli} livelli), "
            f"avanti-indietro ≤ {self.soglia_avanti_indietro_px:g} px, "
            f"somiglianza ≥ {self.soglia_somiglianza:g}, aggancio ±{self.raggio_aggancio} px"
        )


@dataclass(frozen=True)
class Passo:
    xy: tuple[float, float] | None
    errore_avanti_indietro_px: float
    somiglianza: float
    perso: bool
    motivo: str | None = None


def in_grigio(immagine: np.ndarray) -> np.ndarray:
    """Da RGB a scala di grigi (pesi BT.601), per seguire l'aspetto di un frame letto a colori."""
    return cv2.cvtColor(immagine, cv2.COLOR_RGB2GRAY)


def _ritaglio(immagine: np.ndarray, xy: np.ndarray, lato: int) -> np.ndarray:
    return cv2.getRectSubPix(immagine, (lato, lato), (float(xy[0]), float(xy[1])))


def _vertice_parabola(sinistra: float, centro: float, destra: float) -> float:
    """Scostamento subpixel del massimo di una parabola per tre punti equidistanti."""
    denominatore = sinistra - 2 * centro + destra
    return 0.0 if denominatore >= 0 else float(np.clip(0.5 * (sinistra - destra) / denominatore, -0.5, 0.5))


class Inseguitore:
    def __init__(
        self, immagine: np.ndarray, xy: tuple[float, float], parametri: ParametriInseguimento | None = None
    ):
        self.parametri = parametri or ParametriInseguimento()
        self._precedente = self._grigia(immagine)
        self._xy = np.asarray(xy, dtype=np.float32)
        altezza, larghezza = self._precedente.shape
        margine = self.parametri.lato_modello / 2
        if not (margine <= xy[0] < larghezza - margine and margine <= xy[1] < altezza - margine):
            raise ValueError("punto troppo vicino al bordo dell'immagine")
        self._modello = _ritaglio(self._precedente, self._xy, self.parametri.lato_modello)
        if float(self._modello.std()) < self.parametri.contrasto_minimo:
            raise ValueError("punto senza contrasto: non c'è niente da seguire (serve un marker o un bordo)")

    @property
    def descrizione(self) -> str:
        return self.parametri.descrizione

    @staticmethod
    def _grigia(immagine: np.ndarray) -> np.ndarray:
        if immagine.ndim != 2 or immagine.dtype != np.uint8:
            raise ValueError("serve un'immagine in scala di grigi a 8 bit")
        return immagine

    def _flusso(self, da: np.ndarray, a: np.ndarray, punto: np.ndarray) -> tuple[np.ndarray, bool]:
        p = self.parametri
        arrivo, stato, _ = cv2.calcOpticalFlowPyrLK(
            da, a, punto.reshape(1, 1, 2), None, winSize=(p.finestra, p.finestra), maxLevel=p.livelli
        )
        return arrivo.reshape(2), bool(stato.ravel()[0])

    def _aggancia(self, immagine: np.ndarray, stima: np.ndarray) -> np.ndarray:
        """Il massimo di somiglianza con l'aspetto iniziale attorno alla stima, subpixel."""
        raggio = self.parametri.raggio_aggancio
        if raggio <= 0:
            return stima
        lato = self.parametri.lato_modello + 2 * raggio
        zona = _ritaglio(immagine, stima, lato)
        mappa = cv2.matchTemplate(zona, self._modello, cv2.TM_CCOEFF_NORMED)
        if not np.all(np.isfinite(mappa)):
            return stima
        riga, colonna = np.unravel_index(int(np.argmax(mappa)), mappa.shape)
        if not (0 < riga < mappa.shape[0] - 1 and 0 < colonna < mappa.shape[1] - 1):
            return stima  # massimo sul bordo della ricerca: meglio fidarsi di Lucas-Kanade
        dx = _vertice_parabola(*mappa[riga, colonna - 1 : colonna + 2])
        dy = _vertice_parabola(*mappa[riga - 1 : riga + 2, colonna])
        return stima + np.array([colonna - raggio + dx, riga - raggio + dy], dtype=np.float32)

    def avanza(self, immagine: np.ndarray) -> Passo:
        """Segue il punto nella nuova immagine. Se lo perde, resta fermo all'ultima posizione buona."""
        immagine = self._grigia(immagine)
        nuovo, trovato = self._flusso(self._precedente, immagine, self._xy)
        if not trovato:
            return Passo(None, float("inf"), 0.0, True, "flusso non trovato")
        ritorno, tornato = self._flusso(immagine, self._precedente, nuovo)
        errore = float(np.hypot(*(ritorno - self._xy))) if tornato else float("inf")
        if errore > self.parametri.soglia_avanti_indietro_px:
            return Passo(None, errore, 0.0, True, f"avanti e indietro non tornano ({errore:.2f} px)")
        altezza, larghezza = immagine.shape
        margine = self.parametri.lato_modello / 2
        if not (margine <= nuovo[0] < larghezza - margine and margine <= nuovo[1] < altezza - margine):
            return Passo(None, errore, 0.0, True, "uscito dall'immagine")
        nuovo = self._aggancia(immagine, nuovo)
        zona = _ritaglio(immagine, nuovo, self.parametri.lato_modello)
        somiglianza = float(cv2.matchTemplate(zona, self._modello, cv2.TM_CCOEFF_NORMED)[0, 0])
        if not np.isfinite(somiglianza) or somiglianza < self.parametri.soglia_somiglianza:
            return Passo(
                None, errore, somiglianza, True, f"aspetto cambiato, forse coperto ({somiglianza:.2f})"
            )
        self._precedente, self._xy = immagine, nuovo
        return Passo((float(nuovo[0]), float(nuovo[1])), errore, somiglianza, False)
