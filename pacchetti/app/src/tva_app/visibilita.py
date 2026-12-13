"""Per quanto resta visibile un oggetto (punto, misura, centro di massa, eventi) — sessione 02, §11.

Un oggetto è un dato solo nei frame in cui c'è. Negli altri frame si può continuare a mostrare
il suo ultimo campione, secondo una regola: è solo visualizzazione, a schermo è sbiadito e non
entra in nessun calcolo (nessuna interpolazione non etichettata, §16 della sessione 01).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

import numpy as np


class Durata(StrEnum):
    NEL_FRAME = "solo nel suo frame"
    SEMPRE = "sempre"
    FRAME = "per N frame"
    SECONDI = "per N secondi"
    FINO_A_EVENTO = "fino all'evento"
    MAI = "mai (nascosto)"


@dataclass(frozen=True)
class Visibilita:
    durata: Durata = Durata.NEL_FRAME
    quantita: float = 0.0
    """Frame o secondi, per le durate che la richiedono."""
    evento: str | None = None
    """Etichetta dell'evento che fa sparire l'oggetto."""

    def in_dict(self) -> dict[str, Any]:
        return {"durata": str(self.durata), "quantita": self.quantita, "evento": self.evento}

    @classmethod
    def da_dict(cls, dati: dict[str, Any]) -> Visibilita:
        return cls(Durata(dati["durata"]), float(dati.get("quantita", 0.0)), dati.get("evento"))

    def descrizione(self) -> str:
        if self.durata is Durata.FRAME:
            return f"per {self.quantita:g} frame"
        if self.durata is Durata.SECONDI:
            return f"per {self.quantita:g} s"
        if self.durata is Durata.FINO_A_EVENTO:
            return f"fino a «{self.evento}»"
        return str(self.durata)


PREDEFINITA = Visibilita()


def campione_visibile(
    regola: Visibilita,
    campioni: np.ndarray,
    indice: int,
    tempo_ms: Callable[[int], float],
    eventi: Sequence[tuple[int, str]] = (),
) -> tuple[int, bool] | None:
    """Quale campione mostrare nel frame `indice`, e se è "tenuto" da un frame precedente.

    `campioni`: indici dei frame in cui l'oggetto c'è, crescenti. None: niente da mostrare.
    Con "fino all'evento" l'oggetto sparisce nel frame dell'evento.
    """
    if regola.durata is Durata.MAI:
        return None
    campioni = np.asarray(campioni, dtype=np.int64)
    if np.any(campioni == indice):
        return indice, False
    precedenti = campioni[campioni < indice]
    if regola.durata is Durata.NEL_FRAME or not len(precedenti):
        return None
    ultimo = int(precedenti[-1])
    if regola.durata is Durata.SEMPRE:
        visibile = True
    elif regola.durata is Durata.FRAME:
        visibile = indice - ultimo <= regola.quantita
    elif regola.durata is Durata.SECONDI:
        # Tempo dai PTS, non dal numero di frame: vale anche con frequenza variabile.
        visibile = tempo_ms(indice) - tempo_ms(ultimo) <= regola.quantita * 1000
    else:
        visibile = not any(ultimo < e <= indice and etichetta == regola.evento for e, etichetta in eventi)
    return (ultimo, True) if visibile else None
