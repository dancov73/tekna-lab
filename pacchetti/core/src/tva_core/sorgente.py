"""Sorgente: file acquisito, immutabile (§3 della sessione 01).

Le sorgenti sono referenziate, non copiate (§9): se il file viene spostato va ricollegato,
e l'impronta permette di riconoscerlo.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tva_core.provenienza import Valore
from tva_core.tracce import Traccia


@dataclass(frozen=True)
class ImprontaFile:
    sha256: str
    dimensione: int
    modificato_ns: int
    """Data di modifica all'import: con la dimensione serve al controllo rapido alla riapertura."""


@dataclass(frozen=True, eq=False)
class Sorgente:
    id: str
    percorso: Path
    tipo: str
    impronta: ImprontaFile
    orologio: str
    """Descrizione dell'orologio nativo, per esempio "PTS del contenitore, time base 1/90000 s"."""
    tracce: tuple[Traccia, ...]
    dispositivo: Valore[str] | None = None
    metadati: dict[str, Valore] = field(default_factory=dict)
    importazione: dict[str, Any] = field(default_factory=dict)
    """Come rileggere le tracce dal file (importatore e parametri, per esempio la mappa delle
    colonne di un CSV). Il motore la conserva senza interpretarla."""
    campi_sconosciuti: dict[str, Any] = field(default_factory=dict)
    """Campi di un file di sessione più recente: ignorati ma conservati al salvataggio."""
