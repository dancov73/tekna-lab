"""Impronta dei file e verifica delle sorgenti alla riapertura (§11 della sessione 01).

All'import si calcola l'SHA-256 completo. Alla riapertura basta il controllo rapido su
dimensione e data di modifica; la verifica completa si fa su richiesta.
"""

from __future__ import annotations

import hashlib
from enum import StrEnum
from pathlib import Path

from tva_core import ImprontaFile, Sorgente

BLOCCO = 1 << 20


def calcola_impronta(percorso: Path) -> ImprontaFile:
    h = hashlib.sha256()
    with percorso.open("rb") as f:
        while blocco := f.read(BLOCCO):
            h.update(blocco)
    stato = percorso.stat()
    return ImprontaFile(sha256=h.hexdigest(), dimensione=stato.st_size, modificato_ns=stato.st_mtime_ns)


class StatoSorgente(StrEnum):
    INTEGRA = "integra"
    MANCANTE = "mancante"
    """Il file non è più nel percorso registrato: va ricollegato."""
    MODIFICATA = "modificata"
    """Dimensione o data di modifica diverse: serve la verifica completa."""
    DIVERSA = "diversa"
    """L'hash non coincide: non è più lo stesso file."""


def verifica_file(percorso: Path, atteso: ImprontaFile, completa: bool = False) -> StatoSorgente:
    if not percorso.is_file():
        return StatoSorgente.MANCANTE
    if not completa:
        stato = percorso.stat()
        rapido_ok = stato.st_size == atteso.dimensione and stato.st_mtime_ns == atteso.modificato_ns
        return StatoSorgente.INTEGRA if rapido_ok else StatoSorgente.MODIFICATA
    uguale = calcola_impronta(percorso).sha256 == atteso.sha256
    return StatoSorgente.INTEGRA if uguale else StatoSorgente.DIVERSA


def verifica_sorgente(sorgente: Sorgente, completa: bool = False) -> StatoSorgente:
    return verifica_file(sorgente.percorso, sorgente.impronta, completa)
