"""Ritaglio delle tracce: la parte di una registrazione su cui si lavora.

Una registrazione comincia spesso prima di quello che serve: i sensori partono due minuti prima del
video, il video un minuto prima della partenza. Il ritaglio dice da dove a dove una sorgente vale,
sul suo orologio. Quello che resta fuori esce dal lavoro: non si vede, non entra nei calcoli, non va
nel video esportato. Il file non si tocca e il ritaglio si può sempre togliere.

La sessione tiene da parte la sorgente intera e mette al suo posto quella ritagliata (vedi
`Sessione.imposta_ritaglio`): il resto del programma lavora sulle tracce accorciate senza saperlo. I
punti e gli eventi segnati nella parte tagliata restano da parte anche loro e tornano quando il
ritaglio si allarga. Un punto fisso (una palina, una linea) vale in tutti i frame e non si nasconde.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from tva_core.derivate import TracciaDerivata, TracciaPunti
from tva_core.sorgente import Sorgente
from tva_core.tracce import Traccia, TracciaSegnale, TracciaVideo

MINIMO = 2
"""Quanti fotogrammi o campioni devono restare: con uno solo il tempo non scorre."""


@dataclass(frozen=True)
class Ritaglio:
    inizio_ns: int | None = None
    fine_ns: int | None = None
    """Tempo locale della sorgente (ns), estremi compresi. None: dal principio, o fino alla fine."""

    def __post_init__(self) -> None:
        if self.inizio_ns is not None and self.fine_ns is not None and self.fine_ns < self.inizio_ns:
            raise ValueError("un ritaglio finisce dopo il suo inizio")

    @property
    def intero(self) -> bool:
        return self.inizio_ns is None and self.fine_ns is None

    def in_dict(self) -> dict[str, Any]:
        return {"inizio_ns": self.inizio_ns, "fine_ns": self.fine_ns}

    @classmethod
    def da_dict(cls, dati: dict[str, Any]) -> Ritaglio:
        inizio, fine = dati.get("inizio_ns"), dati.get("fine_ns")
        return cls(None if inizio is None else int(inizio), None if fine is None else int(fine))


def fetta(tempi_ns: np.ndarray, ritaglio: Ritaglio) -> slice:
    """I campioni (o i fotogrammi) dentro il ritaglio, dati i loro tempi locali in ordine."""
    primo = 0 if ritaglio.inizio_ns is None else int(np.searchsorted(tempi_ns, ritaglio.inizio_ns, "left"))
    ultimo = (
        len(tempi_ns)
        if ritaglio.fine_ns is None
        else int(np.searchsorted(tempi_ns, ritaglio.fine_ns, "right"))
    )
    return slice(primo, max(ultimo, primo))


def ritaglia_traccia(traccia: Traccia, ritaglio: Ritaglio) -> Traccia:
    """La traccia con i soli fotogrammi o campioni dentro il ritaglio. L'audio è descritto, non letto:
    resta com'è."""
    if isinstance(traccia, TracciaVideo):
        dentro = fetta(traccia.tempi_ns, ritaglio)
        return replace(traccia, pts=traccia.pts[dentro], chiave=traccia.chiave[dentro])
    if isinstance(traccia, TracciaSegnale):
        dentro = fetta(traccia.tempi_ns, ritaglio)
        return replace(traccia, tempi_ns=traccia.tempi_ns[dentro], valori=traccia.valori[dentro])
    return traccia


def ritaglia_sorgente(sorgente: Sorgente, ritaglio: Ritaglio) -> Sorgente:
    """La sorgente con le tracce ritagliate; ValueError se di una traccia non resta quasi nulla."""
    if ritaglio.intero:
        return sorgente
    tracce = tuple(ritaglia_traccia(t, ritaglio) for t in sorgente.tracce)
    for traccia in tracce:
        if isinstance(traccia, TracciaVideo | TracciaSegnale) and len(traccia) < MINIMO:
            raise ValueError(f"{sorgente.id}: con questo ritaglio non resta nulla")
    return replace(sorgente, tracce=tracce)


def _campioni(traccia: TracciaPunti, tieni: np.ndarray) -> TracciaPunti:
    return replace(
        traccia,
        pts=traccia.pts[tieni],
        xy=traccia.xy[tieni],
        provenienze=tuple(p for p, t in zip(traccia.provenienze, tieni, strict=True) if t),
        metodi=tuple(m for m, t in zip(traccia.metodi, tieni, strict=True) if t),
    )


def dividi_derivata(
    derivata: TracciaDerivata, primo_pts: int, ultimo_pts: int
) -> tuple[TracciaDerivata, TracciaDerivata | None]:
    """La traccia di punti o di eventi divisa in due: quello che cade fra i due frame (compresi) e
    quello che resta fuori, None se non resta fuori nulla."""
    if isinstance(derivata, TracciaPunti):
        if derivata.fisso:
            return derivata, None
        fuori = (derivata.pts < primo_pts) | (derivata.pts > ultimo_pts)
        if not fuori.any():
            return derivata, None
        return _campioni(derivata, ~fuori), _campioni(derivata, fuori)
    fuori = tuple(e for e in derivata.eventi if not primo_pts <= e.pts <= ultimo_pts)
    if not fuori:
        return derivata, None
    dentro = tuple(e for e in derivata.eventi if primo_pts <= e.pts <= ultimo_pts)
    return replace(derivata, eventi=dentro), replace(derivata, eventi=fuori)


def unisci_derivata(visibile: TracciaDerivata, nascosta: TracciaDerivata) -> TracciaDerivata:
    """La traccia intera: quella su cui si lavora più quello che il ritaglio teneva da parte. Se nel
    frattempo la traccia è diventata un'altra cosa (un altro video, un altro tipo), vale lei."""
    if type(visibile) is not type(nascosta) or visibile.madre != nascosta.madre:
        return visibile
    if isinstance(visibile, TracciaPunti):
        if visibile.fisso or not len(nascosta):
            return visibile
        nuovi = _campioni(nascosta, ~np.isin(nascosta.pts, visibile.pts))
        return visibile.con_campioni(nuovi.pts, nuovi.xy, nuovi.provenienze, nuovi.metodi)
    eventi = sorted({*visibile.eventi, *nascosta.eventi}, key=lambda e: (e.pts, e.etichetta))
    return replace(visibile, eventi=tuple(eventi))
