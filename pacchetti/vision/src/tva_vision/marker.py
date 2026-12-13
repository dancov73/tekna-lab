"""Riconoscimento dei marker nel frame (sessione 02, §13).

I marker possono essere di tipi diversi; se ne dichiarano uno o più, ciascuno con i suoi
parametri, e il rilevamento li cerca tutti:
- adesivo colorato: pixel della tinta scelta, abbastanza saturi e luminosi, in una macchia rotonda;
- catarifrangente o luminoso: macchia chiara sopra una soglia;
- ArUco stampato: codice riconosciuto, quindi identità automatica.

Il centro si calcola con precisione subpixel: momenti pesati dall'intensità per le macchie,
media dei quattro angoli raffinati per gli ArUco. Immagini RGB a 8 bit; coordinate come OpenCV.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Any

import cv2
import numpy as np


class TipoMarker(StrEnum):
    COLORE = "adesivo colorato"
    LUMINOSO = "catarifrangente o luminoso"
    ARUCO = "ArUco stampato"


TINTE = {
    "rosso": (170, 10),
    "arancione": (8, 22),
    "giallo": (22, 35),
    "verde": (40, 85),
    "azzurro": (85, 105),
    "blu": (105, 130),
    "fucsia": (140, 170),
}
"""Intervalli di tinta di OpenCV (0-179). Il rosso scavalca lo zero."""

DIZIONARI_ARUCO = ("DICT_4X4_50", "DICT_5X5_50", "DICT_6X6_50", "DICT_APRILTAG_36h11")


@dataclass(frozen=True)
class DefinizioneMarker:
    nome: str
    tipo: TipoMarker
    tinta: tuple[int, int] = TINTE["rosso"]
    saturazione_minima: int = 90
    luminosita_minima: int = 70
    soglia_luminosa: int = 200
    area_minima: int = 12
    area_massima: int = 6000
    rotondita_minima: float = 0.7
    """Area della macchia divisa per quella del cerchio più piccolo che la contiene: un disco vale
    circa 0,85 (i bordi a pixel), un quadrato 0,64, una macchia allungata dal mosso meno."""
    dizionario: str = "DICT_4X4_50"
    punti_per_codice: dict[int, str] = field(default_factory=dict)
    """Solo ArUco: quale punto del vocabolario porta ciascun codice."""

    def in_dict(self) -> dict[str, Any]:
        dati = {k: getattr(self, k) for k in self.__dataclass_fields__}
        dati["tipo"] = str(self.tipo)
        dati["tinta"] = list(self.tinta)
        dati["punti_per_codice"] = {str(k): v for k, v in self.punti_per_codice.items()}
        return dati

    @classmethod
    def da_dict(cls, dati: dict[str, Any]) -> DefinizioneMarker:
        base = cls(dati["nome"], TipoMarker(dati["tipo"]))
        valori = {
            k: v for k, v in dati.items() if k in cls.__dataclass_fields__ and k not in ("nome", "tipo")
        }
        if "tinta" in valori:
            valori["tinta"] = tuple(valori["tinta"])
        if "punti_per_codice" in valori:
            valori["punti_per_codice"] = {int(k): v for k, v in valori["punti_per_codice"].items()}
        return replace(base, **valori)


@dataclass(frozen=True)
class Rilevamento:
    xy: tuple[float, float]
    definizione: str
    tipo: TipoMarker
    area: float
    codice: int | None = None
    punto: str | None = None
    """Solo ArUco con il codice associato a un punto."""


def _maschera_colore(hsv: np.ndarray, definizione: DefinizioneMarker) -> np.ndarray:
    basso, alto = definizione.tinta
    minimi = (definizione.saturazione_minima, definizione.luminosita_minima)
    if basso <= alto:
        return cv2.inRange(hsv, (basso, *minimi), (alto, 255, 255))
    # Tinta che scavalca lo zero (il rosso): due intervalli.
    return cv2.inRange(hsv, (basso, *minimi), (179, 255, 255)) | cv2.inRange(
        hsv, (0, *minimi), (alto, 255, 255)
    )


def _macchie(
    maschera: np.ndarray, pesi: np.ndarray, definizione: DefinizioneMarker
) -> list[tuple[tuple[float, float], float]]:
    """Centri subpixel (pesati) delle macchie rotonde della maschera, con la loro area."""
    maschera = cv2.morphologyEx(maschera, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, etichette, statistiche, _ = cv2.connectedComponentsWithStats(maschera, connectivity=8)
    risultati = []
    for k in range(1, n):
        area = int(statistiche[k, cv2.CC_STAT_AREA])
        if not definizione.area_minima <= area <= definizione.area_massima:
            continue
        x, y, larghezza, altezza = (int(statistiche[k, c]) for c in range(4))
        # Un bordo di un pixel attorno: i pixel parzialmente coperti affinano il centro.
        x0, y0 = max(x - 1, 0), max(y - 1, 0)
        x1, y1 = min(x + larghezza + 1, maschera.shape[1]), min(y + altezza + 1, maschera.shape[0])
        propria = (etichette[y0:y1, x0:x1] == k).astype(np.uint8)
        contorni, _ = cv2.findContours(propria, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        if not contorni:
            continue
        # Il contorno passa per i centri dei pixel di bordo: mezza diagonale di pixel in più.
        _, raggio = cv2.minEnclosingCircle(contorni[0])
        rotondita = area / (np.pi * (raggio + np.sqrt(0.5)) ** 2)
        if rotondita < definizione.rotondita_minima:
            continue
        regione = cv2.dilate(propria, np.ones((3, 3), np.uint8)).astype(np.float64) * pesi[y0:y1, x0:x1]
        totale = regione.sum()
        if totale <= 0:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1]
        risultati.append(
            ((float((regione * xx).sum() / totale), float((regione * yy).sum() / totale)), float(area))
        )
    return risultati


def _rileva_aruco(grigio: np.ndarray, definizione: DefinizioneMarker) -> list[Rilevamento]:
    dizionario = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, definizione.dizionario))
    parametri = cv2.aruco.DetectorParameters()
    parametri.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    angoli, codici, _ = cv2.aruco.ArucoDetector(dizionario, parametri).detectMarkers(grigio)
    if codici is None:
        return []
    risultati = []
    for quattro, codice in zip(angoli, codici.ravel(), strict=True):
        punti = quattro.reshape(4, 2)
        centro = punti.mean(axis=0)
        area = float(cv2.contourArea(punti.astype(np.float32)))
        risultati.append(
            Rilevamento(
                (float(centro[0]), float(centro[1])),
                definizione.nome,
                TipoMarker.ARUCO,
                area,
                int(codice),
                definizione.punti_per_codice.get(int(codice)),
            )
        )
    return risultati


def rileva(
    immagine: np.ndarray, definizioni: list[DefinizioneMarker] | tuple[DefinizioneMarker, ...]
) -> list[Rilevamento]:
    """Tutti i marker dei tipi dichiarati presenti nell'immagine RGB."""
    if immagine.ndim != 3 or immagine.shape[2] != 3 or immagine.dtype != np.uint8:
        raise ValueError("serve un'immagine RGB a 8 bit")
    grigio = cv2.cvtColor(immagine, cv2.COLOR_RGB2GRAY)
    hsv = None
    risultati: list[Rilevamento] = []
    for definizione in definizioni:
        if definizione.tipo is TipoMarker.ARUCO:
            risultati += _rileva_aruco(grigio, definizione)
            continue
        if definizione.tipo is TipoMarker.COLORE:
            hsv = hsv if hsv is not None else cv2.cvtColor(immagine, cv2.COLOR_RGB2HSV)
            maschera = _maschera_colore(hsv, definizione)
            pesi = hsv[:, :, 1].astype(np.float64) * (maschera > 0)
        else:
            maschera = np.where(grigio >= definizione.soglia_luminosa, 255, 0).astype(np.uint8)
            pesi = np.clip(grigio.astype(np.float64) - definizione.soglia_luminosa + 1, 0, None)
        for xy, area in _macchie(maschera, pesi, definizione):
            risultati.append(Rilevamento(xy, definizione.nome, definizione.tipo, area))
    return risultati


def vicino(
    rilevamenti: list[Rilevamento], xy: tuple[float, float], raggio: float, definizione: str | None = None
) -> Rilevamento | None:
    """Il marker più vicino a (x, y) entro `raggio` pixel, eventualmente di una sola definizione."""
    candidati = [r for r in rilevamenti if definizione is None or r.definizione == definizione]
    if not candidati:
        return None
    distanze = [np.hypot(r.xy[0] - xy[0], r.xy[1] - xy[1]) for r in candidati]
    i = int(np.argmin(distanze))
    return candidati[i] if distanze[i] <= raggio else None


# --------------------------------------------------------------------------- inseguimento


@dataclass(frozen=True)
class ParametriMarker:
    raggio_ricerca_px: float = 25.0
    """Di quanto il marker può scostarsi dalla posizione prevista a velocità costante (il doppio
    al primo passo, quando la velocità non si conosce ancora)."""
    ambiguita: float = 1.5
    """Se un secondo candidato è vicino alla previsione quasi quanto il primo, la scelta è
    ambigua e ci si ferma: meglio un buco che un marker scambiato con un altro."""


@dataclass(frozen=True)
class PassoMarker:
    xy: tuple[float, float] | None
    perso: bool
    motivo: str | None = None
    scarto_px: float = 0.0
    """Distanza tra il centro trovato e la posizione prevista."""


class InseguitoreMarker:
    """Segue un marker frame per frame cercandolo vicino a dove dovrebbe essere.

    Non segue l'aspetto dell'immagine, come Lucas-Kanade, ma il centro del marker rilevato in
    ogni frame: la precisione è quella del rilevamento, senza deriva. Un ArUco si riconosce dal
    codice e non ha bisogno della previsione.
    """

    def __init__(
        self,
        definizione: DefinizioneMarker,
        immagine: np.ndarray,
        xy: tuple[float, float],
        parametri: ParametriMarker | None = None,
        raggio_partenza_px: float = 3.0,
    ):
        self.definizione, self.parametri = definizione, parametri or ParametriMarker()
        partenza = vicino(rileva(immagine, [definizione]), xy, raggio_partenza_px)
        if partenza is None:
            raise ValueError(f"nessun marker «{definizione.nome}» nel punto di partenza")
        self.partenza = partenza
        self._xy = np.array(partenza.xy)
        self._velocita = np.zeros(2)
        self._primo = True
        self._lato = max(4.0, float(np.sqrt(partenza.area)))

    @property
    def descrizione(self) -> str:
        """Il metodo di ogni campione seguito: che marker, e come lo si è cercato."""
        base = f"centro del marker «{self.definizione.nome}» ({self.definizione.tipo})"
        if self.definizione.tipo is TipoMarker.ARUCO:
            return f"{base}, codice {self.partenza.codice}"
        return f"{base}, ricerca ±{self.parametri.raggio_ricerca_px:g} px dalla posizione prevista"

    def _candidati(self, immagine: np.ndarray, previsto: np.ndarray, raggio: float) -> list[Rilevamento]:
        if self.definizione.tipo is TipoMarker.ARUCO:
            return [r for r in rileva(immagine, [self.definizione]) if r.codice == self.partenza.codice]
        # Solo attorno alla previsione: più veloce, e i marker lontani non confondono.
        mezzo = int(np.ceil(raggio + 2 * self._lato + 2))
        altezza, larghezza = immagine.shape[:2]
        x0, y0 = max(int(previsto[0]) - mezzo, 0), max(int(previsto[1]) - mezzo, 0)
        x1, y1 = min(int(previsto[0]) + mezzo + 1, larghezza), min(int(previsto[1]) + mezzo + 1, altezza)
        if x1 - x0 < 3 or y1 - y0 < 3:
            return []
        ritaglio = np.ascontiguousarray(immagine[y0:y1, x0:x1])
        return [replace(r, xy=(r.xy[0] + x0, r.xy[1] + y0)) for r in rileva(ritaglio, [self.definizione])]

    def avanza(self, immagine: np.ndarray) -> PassoMarker:
        """Cerca il marker nella nuova immagine RGB. Se non lo trova, o è ambiguo, si ferma."""
        previsto = self._xy + self._velocita
        raggio = self.parametri.raggio_ricerca_px * (2 if self._primo else 1)
        candidati = self._candidati(immagine, previsto, raggio)
        distanze = sorted((float(np.hypot(*(np.array(r.xy) - previsto))), i) for i, r in enumerate(candidati))
        if self.definizione.tipo is TipoMarker.ARUCO:
            if not distanze:
                return PassoMarker(None, True, f"codice {self.partenza.codice} non visibile")
        else:
            distanze = [(d, i) for d, i in distanze if d <= raggio]
            if not distanze:
                return PassoMarker(
                    None, True, f"marker non trovato entro {raggio:g} px dalla posizione prevista"
                )
            if len(distanze) > 1 and distanze[1][0] < self.parametri.ambiguita * distanze[0][0] + 2:
                return PassoMarker(None, True, "due marker candidati: scelta ambigua")
        scarto, i = distanze[0]
        trovato = candidati[i]
        nuovo = np.array(trovato.xy)
        self._velocita, self._xy, self._primo = nuovo - self._xy, nuovo, False
        self._lato = 0.5 * self._lato + 0.5 * max(4.0, float(np.sqrt(trovato.area)))
        return PassoMarker((float(nuovo[0]), float(nuovo[1])), False, None, scarto)


# --------------------------------------------------------------------------- stampa


def foglio_aruco(
    dizionario: str, codici: list[int], lato_mm: float = 50.0, dpi: int = 300
) -> list[np.ndarray]:
    """Pagine A4 (in scala di grigi) con i marker ArUco da stampare al 100 %, con codice e lato."""

    def px(mm: float) -> int:
        return round(mm / 25.4 * dpi)

    pagina_l, pagina_a, margine, spazio = px(210), px(297), px(15), px(12)
    lato = px(lato_mm)
    etichetta = px(8)
    colonne = max(1, (pagina_l - 2 * margine + spazio) // (lato + spazio))
    righe = max(1, (pagina_a - 2 * margine + spazio) // (lato + etichetta + spazio))
    if lato > pagina_l - 2 * margine:
        raise ValueError("marker troppo grandi per un foglio A4")
    origine = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, dizionario))
    pagine = []
    per_pagina = colonne * righe
    for inizio in range(0, len(codici), per_pagina):
        pagina = np.full((pagina_a, pagina_l), 255, np.uint8)
        for n, codice in enumerate(codici[inizio : inizio + per_pagina]):
            x = margine + (n % colonne) * (lato + spazio)
            y = margine + (n // colonne) * (lato + etichetta + spazio)
            pagina[y : y + lato, x : x + lato] = cv2.aruco.generateImageMarker(origine, int(codice), lato)
            cv2.putText(
                pagina, f"{codice}  ({dizionario}, {lato_mm:g} mm)", (x, y + lato + etichetta - px(2)),
                cv2.FONT_HERSHEY_SIMPLEX, dpi / 300 * 0.9, 0, max(1, dpi // 150), cv2.LINE_AA,
            )  # fmt: skip
        pagine.append(pagina)
    return pagine
