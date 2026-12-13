"""Tracce derivate: prodotte dal coach o da un algoritmo su una traccia madre (§3 e §6 della sessione 01).

Punti ed eventi sono indicizzati dal PTS dei frame della traccia video madre: il loro tempo si
ricava sempre dalla madre, così una dichiarazione successiva (per esempio il fattore di un
rallentatore) resta coerente.

I punti sono in pixel del frame così come è codificato (§11): la conversione in metri usa la
calibrazione, che è un oggetto separato. Un frame senza punto è un dato assente (§6).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from functools import cached_property

import numpy as np

from tva_core.provenienza import ORDINE_DI_FORZA, Provenienza
from tva_core.tracce import Famiglia


@dataclass(frozen=True)
class Vocabolario:
    """Insieme dichiarato di nomi di punti. Lo stesso nome ("anca") può voler dire cose diverse
    in vocabolari diversi: centro articolare, repere cutaneo, landmark di una rete (§6)."""

    id: str
    descrizione: str
    significato: str
    punti: tuple[str, ...]
    guida: dict[str, str] = field(default_factory=dict)
    """Dove si tocca ciascun punto: riduce le differenze tra due operatori sullo stesso video."""
    fissi: tuple[str, ...] = ()
    """Punti fermi nella scena (linee, blocchi): si toccano una volta e valgono in tutti i frame."""


_GUIDA_CENTRALI = {
    "vertice": "punto più alto della testa",
    "mandibola": "angolo della mandibola, lato visibile",
}

_GUIDA_MANUALE = {
    "orecchio": "trago dell'orecchio",
    "spalla": "centro della spalla, sotto l'acromion",
    "gomito": "centro del gomito (epicondilo laterale dell'omero)",
    "polso": "centro del polso",
    "mano": "nocca del dito medio (testa del terzo metacarpo)",
    "anca": "grande trocantere",
    "ginocchio": "centro del ginocchio (epicondilo laterale del femore)",
    "caviglia": "malleolo laterale",
    "tallone": "parte posteriore del calcagno",
    "metatarso": "testa del quinto metatarso",
    "punta": "punta della scarpa",
}

VOCABOLARIO_MANUALE = Vocabolario(
    id="k3iron.manuale.v1",
    descrizione="Punti per il tap manuale nella vista laterale",
    significato=(
        "posizione stimata a vista dal coach nella vista laterale, sul riferimento anatomico "
        "indicato nella guida di ciascun punto"
    ),
    punti=(
        *_GUIDA_CENTRALI,
        *(f"{parte} {lato}" for parte in _GUIDA_MANUALE for lato in ("dx", "sx")),
    ),
    guida={
        **_GUIDA_CENTRALI,
        **{f"{parte} {lato}": dove for parte, dove in _GUIDA_MANUALE.items() for lato in ("dx", "sx")},
    },
)
"""Sessione 02, §8. Sostituisce k3iron.manuale.v0, dove "punta" univa metatarso e punta della scarpa.

Estensione compatibile (§9): vertice, mandibola e mano per il modello di de Leva. I punti già
presenti non cambiano significato, quindi l'id resta lo stesso."""


def estende(nuovo: Vocabolario, vecchio: Vocabolario) -> bool:
    """Vero se `nuovo` aggiunge punti a `vecchio` senza cambiare quelli che c'erano."""
    return (
        nuovo.id == vecchio.id
        and set(vecchio.punti) <= set(nuovo.punti)
        and all(nuovo.guida.get(p) == g for p, g in vecchio.guida.items())
    )


@dataclass(frozen=True)
class RiferimentoTraccia:
    sorgente: str
    traccia: str


@dataclass(frozen=True, eq=False)
class TracciaPunti:
    """Posizione di un punto, frame per frame: una traiettoria."""

    nome: str
    madre: RiferimentoTraccia
    vocabolario: str
    punto: str
    pts: np.ndarray
    """Tick dei frame della madre in cui il punto c'è, crescenti."""
    xy: np.ndarray
    """Coordinate in pixel, forma (n, 2)."""
    provenienze: tuple[Provenienza, ...]
    metodi: tuple[str | None, ...]
    fisso: bool = False
    """Punto fermo nella scena: un solo campione, valido in tutti i frame con la camera ferma."""

    famiglia = Famiglia.DERIVATA

    def __post_init__(self) -> None:
        n = len(self.pts)
        if self.fisso and n > 1:
            raise ValueError("un punto fisso ha una sola posizione")
        if self.xy.shape != (n, 2) or len(self.provenienze) != n or len(self.metodi) != n:
            raise ValueError("pts, xy, provenienze e metodi devono avere la stessa lunghezza")
        if n > 1 and np.any(np.diff(self.pts) <= 0):
            raise ValueError("i pts devono essere strettamente crescenti")

    @classmethod
    def vuota(
        cls, nome: str, madre: RiferimentoTraccia, vocabolario: str, punto: str, fisso: bool = False
    ) -> TracciaPunti:
        return cls(nome, madre, vocabolario, punto, np.empty(0, np.int64), np.empty((0, 2)), (), (), fisso)

    def __len__(self) -> int:
        return len(self.pts)

    @cached_property
    def forze(self) -> np.ndarray:
        """Il posto della provenienza di ogni campione nell'ordine di forza (0 la più forte). Serve a
        trovare la più debole fra tanti punti in tutti i frame insieme; si calcola una volta, la
        traccia non cambia."""
        posto = {provenienza: n for n, provenienza in enumerate(ORDINE_DI_FORZA)}
        forze = np.fromiter((posto[p] for p in self.provenienze), dtype=np.int64, count=len(self))
        forze.setflags(write=False)
        return forze

    def con_campione(
        self, pts: int, x: float, y: float, provenienza: Provenienza, metodo: str | None = None
    ) -> TracciaPunti:
        """Aggiunge il punto a un frame, o lo sostituisce se c'era già. Un punto fisso si sposta."""
        base = (
            replace(self, pts=self.pts[:0], xy=self.xy[:0], provenienze=(), metodi=()) if self.fisso else self
        )
        base = base.senza_campione(pts)
        i = int(np.searchsorted(base.pts, pts))
        return replace(
            base,
            pts=np.insert(base.pts, i, pts),
            xy=np.insert(base.xy, i, [x, y], axis=0),
            provenienze=(*base.provenienze[:i], provenienza, *base.provenienze[i:]),
            metodi=(*base.metodi[:i], metodo, *base.metodi[i:]),
        )

    def con_campioni(
        self,
        pts: np.ndarray,
        xy: np.ndarray,
        provenienza: Provenienza | Sequence[Provenienza],
        metodo: str | Sequence[str | None] | None = None,
    ) -> TracciaPunti:
        """Molti campioni insieme (da un inseguimento): sostituiscono quelli negli stessi frame.
        Provenienza e metodo valgono per tutti, oppure sono uno per campione."""
        pts = np.asarray(pts, dtype=np.int64)
        if self.fisso:
            raise ValueError("un punto fisso ha una sola posizione")
        nuove = [provenienza] * len(pts) if isinstance(provenienza, Provenienza) else list(provenienza)
        nuovi = [metodo] * len(pts) if metodo is None or isinstance(metodo, str) else list(metodo)
        if len(nuove) != len(pts) or len(nuovi) != len(pts):
            raise ValueError("serve una provenienza e un metodo per campione")
        tieni = ~np.isin(self.pts, pts)
        tutti_pts = np.concatenate([self.pts[tieni], pts])
        ordine = np.argsort(tutti_pts, kind="stable")
        provenienze = [p for p, t in zip(self.provenienze, tieni, strict=True) if t] + nuove
        metodi = [m for m, t in zip(self.metodi, tieni, strict=True) if t] + nuovi
        return replace(
            self,
            pts=tutti_pts[ordine],
            xy=np.concatenate([self.xy[tieni], np.asarray(xy, dtype=np.float64).reshape(-1, 2)])[ordine],
            provenienze=tuple(provenienze[i] for i in ordine),
            metodi=tuple(metodi[i] for i in ordine),
        )

    def senza_campioni(self, pts: np.ndarray) -> TracciaPunti:
        """Senza i campioni di questi frame (quelli che ci sono)."""
        tieni = ~np.isin(self.pts, np.asarray(pts, dtype=np.int64))
        if tieni.all():
            return self
        return replace(
            self,
            pts=self.pts[tieni],
            xy=self.xy[tieni],
            provenienze=tuple(p for p, t in zip(self.provenienze, tieni, strict=True) if t),
            metodi=tuple(m for m, t in zip(self.metodi, tieni, strict=True) if t),
        )

    def senza_campione(self, pts: int) -> TracciaPunti:
        dove = np.flatnonzero(self.pts == pts)
        if len(dove) == 0:
            return self
        i = int(dove[0])
        return replace(
            self,
            pts=np.delete(self.pts, i),
            xy=np.delete(self.xy, i, axis=0),
            provenienze=self.provenienze[:i] + self.provenienze[i + 1 :],
            metodi=self.metodi[:i] + self.metodi[i + 1 :],
        )


@dataclass(frozen=True)
class Evento:
    pts: int
    """Tick del frame della madre."""
    etichetta: str
    provenienza: Provenienza
    metodo: str | None = None


@dataclass(frozen=True, eq=False)
class TracciaEventi:
    """Annotazioni puntuali sulla timeline (contatto, stacco…): non sono misure (§6)."""

    nome: str
    madre: RiferimentoTraccia
    eventi: tuple[Evento, ...]

    famiglia = Famiglia.DERIVATA

    def __post_init__(self) -> None:
        tick = [e.pts for e in self.eventi]
        if tick != sorted(tick):
            raise ValueError("gli eventi devono essere in ordine di tempo")

    @property
    def pts(self) -> np.ndarray:
        return np.array([e.pts for e in self.eventi], dtype=np.int64)

    def con_evento(self, evento: Evento) -> TracciaEventi:
        eventi = sorted((*self.eventi, evento), key=lambda e: e.pts)
        return replace(self, eventi=tuple(eventi))

    def senza_evento(self, evento: Evento) -> TracciaEventi:
        return replace(self, eventi=tuple(e for e in self.eventi if e != evento))


type TracciaDerivata = TracciaPunti | TracciaEventi
