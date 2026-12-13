"""Disegni sul video: linee, frecce, figure, testo e misure tracciate a mano (entità di presentazione).

Un disegno appartiene a un video e sta nel frame codificato, come i punti. Ogni vertice può essere
agganciato a un punto del corpo: allora segue quel punto in ogni frame in cui c'è. Il disegno si
vede in un intervallo di fotogrammi (da, a; None è aperto); fuori non si vede.

I disegni di misura (angolo, angolo con la verticale, distanza) danno un valore calcolato dai vertici
del frame: gradi nel piano dell'immagine o, con il piano di moto calibrato, gradi e metri veri.
Non sono dati di misura salvati: si ricalcolano sempre dai vertici.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Any

import numpy as np


class TipoDisegno(StrEnum):
    LINEA = "linea"
    FRECCIA = "freccia"
    FRECCIA_CURVA = "freccia curva"
    POLILINEA = "polilinea"
    MATITA = "matita"
    CERCHIO = "cerchio"
    RETTANGOLO = "rettangolo"
    ETICHETTA = "etichetta"
    NUMERO = "numero"
    ANGOLO = "angolo"
    INCLINAZIONE = "angolo con la verticale"
    DISTANZA = "distanza"
    RIFLETTORE = "riflettore"
    LENTE = "lente"


VERTICI_FISSI = {
    TipoDisegno.LINEA: 2,
    TipoDisegno.FRECCIA: 2,
    TipoDisegno.CERCHIO: 2,
    TipoDisegno.RETTANGOLO: 2,
    TipoDisegno.ETICHETTA: 1,
    TipoDisegno.NUMERO: 1,
    TipoDisegno.ANGOLO: 3,
    TipoDisegno.INCLINAZIONE: 2,
    TipoDisegno.DISTANZA: 2,
    TipoDisegno.RIFLETTORE: 2,
    TipoDisegno.LENTE: 2,
}
"""Quanti vertici ha ogni tipo; polilinea, freccia curva e matita ne hanno quanti se ne mettono (≥ 2).
Il cerchio: centro e un punto del bordo. Il rettangolo: due angoli opposti. L'angolo: primo estremo,
vertice, secondo estremo. L'angolo con la verticale: in basso e in alto. Riflettore e lente: centro e
un punto del bordo, come il cerchio."""

MISURE = (TipoDisegno.ANGOLO, TipoDisegno.INCLINAZIONE, TipoDisegno.DISTANZA)


class Tratto(StrEnum):
    PIENO = "pieno"
    TRATTEGGIATO = "tratteggiato"
    PUNTINI = "a puntini"


@dataclass(frozen=True)
class Stile:
    colore: str = "#FF9900"
    spessore: float = 4.0
    """In pixel del video: così l'immagine esportata è come a schermo, a qualsiasi zoom."""
    tratto: Tratto = Tratto.PIENO
    decimali: int = 1
    """Per i disegni di misura."""

    def in_dict(self) -> dict[str, Any]:
        return {
            "colore": self.colore,
            "spessore": self.spessore,
            "tratto": str(self.tratto),
            "decimali": self.decimali,
        }

    @classmethod
    def da_dict(cls, dati: dict[str, Any]) -> Stile:
        return cls(
            str(dati.get("colore", "#FF9900")),
            float(dati.get("spessore", 4.0)),
            Tratto(dati.get("tratto", Tratto.PIENO)),
            int(dati.get("decimali", 1)),
        )


@dataclass(frozen=True)
class Disegno:
    id: str
    tipo: TipoDisegno
    video: str
    """Id della sorgente video: i vertici sono nel suo frame codificato."""
    punti: tuple[tuple[float, float], ...]
    ancore: tuple[str | None, ...] = ()
    """Per ogni vertice, il punto del corpo che segue; None (o vuoto) se resta dov'è."""
    frame: int = 0
    """Il fotogramma in cui è stato disegnato: lì i vertici liberi hanno le coordinate salvate."""
    da: int | None = None
    a: int | None = None
    """Primo e ultimo fotogramma in cui si vede; None: dall'inizio, fino alla fine."""
    stile: Stile = field(default_factory=Stile)
    testo: str = ""
    """Il testo dell'etichetta, il numero."""

    def __post_init__(self) -> None:
        attesi = VERTICI_FISSI.get(self.tipo)
        if attesi is not None and len(self.punti) != attesi:
            raise ValueError(f"{self.tipo}: servono {attesi} vertici, non {len(self.punti)}")
        if attesi is None and len(self.punti) < 2:
            raise ValueError(f"{self.tipo}: servono almeno 2 vertici")
        if self.ancore and len(self.ancore) != len(self.punti):
            raise ValueError("un'ancora per vertice")
        if self.da is not None and self.a is not None and self.da > self.a:
            raise ValueError("il primo fotogramma viene dopo l'ultimo")

    def ancora(self, vertice: int) -> str | None:
        return self.ancore[vertice] if self.ancore else None

    @property
    def agganciato(self) -> bool:
        return any(self.ancore)

    def visibile_in(self, indice: int) -> bool:
        return (self.da is None or indice >= self.da) and (self.a is None or indice <= self.a)

    def con(self, **modifiche: Any) -> Disegno:
        return replace(self, **modifiche)

    def in_dict(self) -> dict[str, Any]:
        dati: dict[str, Any] = {
            "id": self.id,
            "tipo": str(self.tipo),
            "video": self.video,
            "punti": [list(p) for p in self.punti],
            "frame": self.frame,
            "da": self.da,
            "a": self.a,
            "stile": self.stile.in_dict(),
        }
        if self.agganciato:
            dati["ancore"] = list(self.ancore)
        if self.testo:
            dati["testo"] = self.testo
        return dati

    @classmethod
    def da_dict(cls, dati: dict[str, Any]) -> Disegno:
        return cls(
            id=str(dati["id"]),
            tipo=TipoDisegno(dati["tipo"]),
            video=str(dati["video"]),
            punti=tuple((float(x), float(y)) for x, y in dati["punti"]),
            ancore=tuple(dati.get("ancore", ())),
            frame=int(dati.get("frame", 0)),
            da=dati.get("da"),
            a=dati.get("a"),
            stile=Stile.da_dict(dati.get("stile", {})),
            testo=str(dati.get("testo", "")),
        )


# --------------------------------------------------------------------------- valori delle misure

type InMetri = Callable[[np.ndarray], np.ndarray]
"""Dai pixel del frame codificato ai metri del piano calibrato (Calibrazione.in_metri)."""


@dataclass(frozen=True)
class ValoreDisegno:
    valore: float
    unita: str
    """"gradi", "m" o "px"."""
    calibrato: bool


def _angolo_gradi(u: np.ndarray, v: np.ndarray) -> float:
    prodotto = float(u @ v) / max(float(np.linalg.norm(u) * np.linalg.norm(v)), 1e-12)
    return float(np.degrees(np.arccos(np.clip(prodotto, -1.0, 1.0))))


def valore_del_disegno(
    tipo: TipoDisegno,
    punti: Sequence[tuple[float, float]],
    in_metri: InMetri | None = None,
) -> ValoreDisegno | None:
    """Il valore di un disegno di misura con i vertici dati; None per gli altri disegni.

    Con `in_metri` (piano di moto calibrato) angoli e distanze sono veri, nel piano; senza, sono
    nel piano dell'immagine: gradi apparenti e pixel. L'angolo con la verticale senza calibrazione
    usa la verticale dell'immagine (asse y del frame, verso l'alto)."""
    if tipo not in MISURE:
        return None
    xy = np.asarray(punti, dtype=float)
    calibrato = in_metri is not None
    if calibrato:
        xy = np.asarray(in_metri(xy), dtype=float)
        su = np.array([0.0, 1.0])  # nel piano calibrato y è in alto
    else:
        su = np.array([0.0, -1.0])  # nell'immagine y cresce verso il basso
    if tipo is TipoDisegno.ANGOLO:
        a, vertice, c = xy
        return ValoreDisegno(_angolo_gradi(a - vertice, c - vertice), "gradi", calibrato)
    if tipo is TipoDisegno.INCLINAZIONE:
        basso, alto = xy
        return ValoreDisegno(_angolo_gradi(alto - basso, su), "gradi", calibrato)
    lunghezza = float(np.linalg.norm(xy[1] - xy[0]))
    return ValoreDisegno(lunghezza, "m" if calibrato else "px", calibrato)


def formatta(valore: ValoreDisegno, decimali: int = 1) -> str:
    """Come le altre misure del programma: gradi, metri in centimetri, pixel."""
    if valore.unita == "gradi":
        return f"{valore.valore:.{decimali}f}°"
    if valore.unita == "m":
        return f"{valore.valore * 100:.{decimali}f} cm"
    return f"{valore.valore:.{decimali}f} px"
