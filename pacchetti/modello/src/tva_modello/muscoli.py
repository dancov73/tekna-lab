"""I muscoli del modello, con il nome che si dice in palestra.

Il modello di Pose2Sim ne ha 318, con le sigle dei modelli da cui deriva: quelle delle gambe vengono dal
modello di Rajagopal e altri (2016), quaranta per gamba; quelle del tronco dal modello della colonna
lombare di Christophy e altri (2012), a fasci. Il modello completo (`tva_modello.completo`) aggiunge le
braccia di MoBL-ARMS (Saul e altri 2015, che riprende Holzbaur e altri 2005): cinquanta muscoli per lato,
dalla spalla alla mano. Qui ogni sigla ha il suo nome in italiano, e i muscoli che il modello divide in fasci
(grande gluteo, grande adduttore, gran pettorale, i muscoli della schiena, i flessori e gli estensori delle
dita) sono una voce sola: la sua lunghezza è la media dei fasci, ognuno in percento della sua lunghezza in
piedi.

Da una camera di fianco il modello si muove solo nel piano della corsa: la lunghezza dei muscoli che
lavorano di lato (adduttori, medio e piccolo gluteo, deltoide medio) o che ruotano l'omero (cuffia dei
rotatori) vale poco.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from tva_modello.scambio import Risposta

LATI = {"dx": "_r", "sx": "_l"}
"""Il lato dell'atleta e come finisce il nome dei suoi muscoli nel modello."""


@dataclass(frozen=True)
class Muscolo:
    chiave: str
    nome: str
    fasci: tuple[str, ...]
    """Le sigle del modello, senza il lato. Una che finisce con * vale per tutte quelle che cominciano
    così."""


@dataclass(frozen=True)
class GruppoDiMuscoli:
    nome: str
    muscoli: tuple[Muscolo, ...]
    zona: str = ""
    """Dove sta, in una parola: si legge accanto al muscolo nell'elenco."""
    nota: str = ""
    """Che cosa va saputo dei suoi muscoli, se c'è."""


def _uno(sigla: str, nome: str) -> Muscolo:
    return Muscolo(sigla, nome, (sigla,))


GRUPPI = (
    GruppoDiMuscoli(
        "Dietro la coscia",
        (
            _uno("bflh", "bicipite femorale, capo lungo"),
            _uno("bfsh", "bicipite femorale, capo breve"),
            _uno("semiten", "semitendinoso"),
            _uno("semimem", "semimembranoso"),
        ),
        "coscia",
    ),
    GruppoDiMuscoli(
        "Davanti alla coscia",
        (
            _uno("recfem", "retto femorale"),
            _uno("vaslat", "vasto laterale"),
            _uno("vasmed", "vasto mediale"),
            _uno("vasint", "vasto intermedio"),
            _uno("sart", "sartorio"),
        ),
        "coscia",
    ),
    GruppoDiMuscoli(
        "Flessori dell'anca",
        (
            _uno("psoas", "grande psoas"),
            _uno("iliacus", "iliaco"),
            _uno("tfl", "tensore della fascia lata"),
        ),
        "anca",
    ),
    GruppoDiMuscoli(
        "Glutei",
        (
            Muscolo("glmax", "grande gluteo", ("glmax1", "glmax2", "glmax3")),
            Muscolo("glmed", "medio gluteo", ("glmed1", "glmed2", "glmed3")),
            Muscolo("glmin", "piccolo gluteo", ("glmin1", "glmin2", "glmin3")),
            _uno("piri", "piriforme"),
        ),
        "anca",
    ),
    GruppoDiMuscoli(
        "Adduttori",
        (
            Muscolo("addmag", "grande adduttore", ("addmagDist", "addmagIsch", "addmagMid", "addmagProx")),
            _uno("addlong", "adduttore lungo"),
            _uno("addbrev", "adduttore breve"),
            _uno("grac", "gracile"),
        ),
        "coscia",
    ),
    GruppoDiMuscoli(
        "Polpaccio e piede",
        (
            _uno("gasmed", "gastrocnemio mediale"),
            _uno("gaslat", "gastrocnemio laterale"),
            _uno("soleus", "soleo"),
            _uno("tibpost", "tibiale posteriore"),
            _uno("fdl", "flessore lungo delle dita"),
            _uno("fhl", "flessore lungo dell'alluce"),
            _uno("perlong", "peroneo lungo"),
            _uno("perbrev", "peroneo breve"),
        ),
        "polpaccio",
    ),
    GruppoDiMuscoli(
        "Davanti alla gamba",
        (
            _uno("tibant", "tibiale anteriore"),
            _uno("edl", "estensore lungo delle dita"),
            _uno("ehl", "estensore lungo dell'alluce"),
        ),
        "gamba",
    ),
    GruppoDiMuscoli(
        "Tronco",
        (
            _uno("rect_abd", "retto dell'addome"),
            Muscolo("EO", "obliquo esterno", ("EO*",)),
            Muscolo("IO", "obliquo interno", ("IO*",)),
            Muscolo("Ps", "grande psoas, fasci lombari", ("Ps_*",)),
            Muscolo("QL", "quadrato dei lombi", ("QL_*",)),
            Muscolo("MF", "multifido", ("MF_*",)),
            Muscolo("IL", "ileocostale", ("IL_*",)),
            Muscolo("LTp", "lunghissimo del dorso", ("LTpT_*", "LTpL_*")),
            Muscolo("LD", "gran dorsale", ("LD_*",)),
        ),
        "tronco",
    ),
    GruppoDiMuscoli(
        "Spalla",
        (
            _uno("DELT1", "deltoide anteriore"),
            _uno("DELT2", "deltoide medio"),
            _uno("DELT3", "deltoide posteriore"),
            _uno("PECM1", "gran pettorale, capo clavicolare"),
            Muscolo("PECMst", "gran pettorale, capo sternocostale", ("PECM2", "PECM3")),
            _uno("SUPSP", "sovraspinato"),
            _uno("INFSP", "sottospinato"),
            _uno("SUBSC", "sottoscapolare"),
            _uno("TMIN", "piccolo rotondo"),
            _uno("TMAJ", "grande rotondo"),
            _uno("CORB", "coracobrachiale"),
        ),
        "spalla",
    ),
    GruppoDiMuscoli(
        "Braccio",
        (
            _uno("BIClong", "bicipite, capo lungo"),
            _uno("BICshort", "bicipite, capo breve"),
            _uno("BRA", "brachiale"),
            _uno("TRIlong", "tricipite, capo lungo"),
            _uno("TRIlat", "tricipite, capo laterale"),
            _uno("TRImed", "tricipite, capo mediale"),
            _uno("ANC", "anconeo"),
        ),
        "braccio",
    ),
    GruppoDiMuscoli(
        "Avambraccio e mano",
        (
            _uno("BRD", "brachioradiale"),
            _uno("PT", "pronatore rotondo"),
            _uno("PQ", "pronatore quadrato"),
            _uno("SUP", "supinatore"),
            _uno("ECRL", "estensore radiale lungo del carpo"),
            _uno("ECRB", "estensore radiale breve del carpo"),
            _uno("ECU", "estensore ulnare del carpo"),
            _uno("FCR", "flessore radiale del carpo"),
            _uno("FCU", "flessore ulnare del carpo"),
            _uno("PL", "palmare lungo"),
            Muscolo("FDS", "flessore superficiale delle dita", ("FDSL", "FDSR", "FDSM", "FDSI")),
            Muscolo("FDP", "flessore profondo delle dita", ("FDPL", "FDPR", "FDPM", "FDPI")),
            Muscolo("EDC", "estensore delle dita", ("EDCL", "EDCR", "EDCM", "EDCI")),
            _uno("EDM", "estensore del mignolo"),
            _uno("EIP", "estensore dell'indice"),
            _uno("EPL", "estensore lungo del pollice"),
            _uno("EPB", "estensore breve del pollice"),
            _uno("FPL", "flessore lungo del pollice"),
            _uno("APL", "abduttore lungo del pollice"),
        ),
        "avambraccio",
        "polso e rotazione dell'avambraccio sono fermi: questi muscoli cambiano lunghezza solo con il gomito",
    ),
)
MUSCOLI = {muscolo.chiave: muscolo for gruppo in GRUPPI for muscolo in gruppo.muscoli}
PRIMI = ("bflh", "semiten", "recfem", "gasmed", "psoas", "glmax")
"""Quelli che nello sprint si guardano per primi: stanno sempre in elenco."""


def fasci_nel_modello(muscolo: Muscolo, lato: str, nomi: tuple[str, ...]) -> list[int]:
    """Dove stanno, fra i muscoli di una risposta, i fasci di un muscolo dal lato dell'atleta (dx o sx)."""
    coda = LATI[lato]
    posti = []
    for posto, nome in enumerate(nomi):
        if not nome.endswith(coda):
            continue
        sigla = nome.removesuffix(coda)
        if any(sigla.startswith(f[:-1]) if f.endswith("*") else sigla == f for f in muscolo.fasci):
            posti.append(posto)
    return posti


def allungamento(risposta: Risposta, chiave: str, lato: str) -> np.ndarray | None:
    """Di quanto un muscolo è più lungo (o più corto, sotto zero) che con l'atleta in piedi, in percento,
    fotogramma per fotogramma: la media dei suoi fasci. None se nella risposta quel muscolo non c'è."""
    posti = fasci_nel_modello(MUSCOLI[chiave], lato, risposta.muscoli)
    if not posti:
        return None
    rapporti = risposta.lunghezze_m[:, posti] / risposta.in_piedi_m[posti]
    return (rapporti.mean(axis=1) - 1.0) * 100.0
