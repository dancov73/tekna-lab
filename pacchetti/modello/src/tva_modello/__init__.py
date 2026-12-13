"""Il modello dell'atleta: scheletro e muscoli calcolati con OpenSim, in un programma a parte.

Qui c'è quello che serve a chiedere e a leggere il calcolo (`scambio`, `punti`): solo NumPy. Il motore
vero (`tva_modello.motore`) usa OpenSim e si lancia con un altro Python; dove trovarlo lo dice
`tva_modello.dove`.
"""

from tva_modello.muscoli import GRUPPI, MUSCOLI, PRIMI, Muscolo, allungamento
from tva_modello.punti import ESSENZIALI, Preparati, prepara
from tva_modello.scambio import (
    MARKER,
    VERSIONE,
    ErroreScambio,
    Forma,
    Richiesta,
    Risposta,
    Scena,
    accanto_alla_sessione,
)

__all__ = [
    "ESSENZIALI",
    "GRUPPI",
    "MARKER",
    "MUSCOLI",
    "PRIMI",
    "VERSIONE",
    "ErroreScambio",
    "Forma",
    "Muscolo",
    "Preparati",
    "Richiesta",
    "Risposta",
    "Scena",
    "accanto_alla_sessione",
    "allungamento",
    "prepara",
]
