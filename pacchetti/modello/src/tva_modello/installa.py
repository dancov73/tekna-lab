"""I file del modello con i muscoli: come arrivano sul PC.

Sono di Pose2Sim (https://github.com/perfanalytics/pose2sim, BSD-3-Clause): il modello OpenSim con i
muscoli, i marker dello schema Halpe26, le impostazioni per adattarlo e muoverlo, le forme delle ossa.
Non fanno parte del programma e non stanno nel repository: stanno nella cartella dati dell'utente (su
Linux `~/.local/share/tva/opensim/modello`) e si scaricano una volta sola, dopo una conferma, dal
pacchetto di Pose2Sim su PyPI.

Dell'archivio si controlla l'impronta SHA-256 prima di aprirlo, e se ne estrae solo la cartella
`OpenSim_Setup`: i quattro file che servono al motore e le forme delle ossa, scritti con il loro nome e
basta. Il resto dell'archivio non tocca il disco. L'impronta è quella dell'archivio pubblicato su PyPI il
10 luglio 2026.

Il modello deriva da modelli di altri autori (Beaucage-Gauvreau e altri, Rajagopal e altri), che hanno le
loro licenze: prima di distribuire Tekna Lab insieme a questi file va verificato.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import time
import urllib.request
import zipfile
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from tva_modello.dove import cartella_opensim
from tva_modello.motore import CINEMATICA, MARKER_DEL_MODELLO, MODELLO, SCALA

BLOCCO = 1 << 20
DENTRO = "Pose2Sim/OpenSim_Setup/"
"""La cartella dell'archivio da cui si prende, e solo da lì."""
SERVONO = (MODELLO, MARKER_DEL_MODELLO, SCALA, CINEMATICA)
OSSA = "Geometry"


@dataclass(frozen=True)
class ArchivioDelModello:
    nome: str
    indirizzo: str
    byte: int
    sha256: str


ARCHIVIO = ArchivioDelModello(
    "pose2sim-0.10.49-py3-none-any.whl",
    "https://files.pythonhosted.org/packages/ca/dc/28c3bfe0523a6daab7768c0a1b88b961463a08d111ef57784ecc6441d36b/"
    "pose2sim-0.10.49-py3-none-any.whl",
    51_189_031,
    "403e0dc4065898ba6a595e72a8970950310979253d60e24c2e00b16b36bf21e1",
)


class ErroreInstallazione(Exception):
    """I file del modello non si sono potuti scaricare o installare: il messaggio dice perché."""


def cartella_modello(cartella: Path | None = None) -> Path:
    return (cartella or cartella_opensim()) / "modello"


TENTATIVI, PAUSA_S = 5, 0.3


def metti_al_suo_posto(provvisoria: Path, destinazione: Path) -> None:
    """La cartella provvisoria, finita, prende il nome di quella vera.

    Su Windows una cartella non si rinomina mentre un altro programma tiene aperto uno dei suoi file, e
    l'antivirus guarda proprio i file appena scritti: si riprova qualche volta prima di arrendersi. La
    cartella di prima si mette da parte e si toglie solo a cose fatte: se è in uso (un calcolo in corso) lo
    si dice senza toccare niente, e se la nuova non riesce a prendere il suo posto torna quella di prima."""
    vecchia = destinazione.with_name(destinazione.name + ".vecchia")
    shutil.rmtree(vecchia, ignore_errors=True)
    if destinazione.exists():
        try:
            os.replace(destinazione, vecchia)
        except OSError as errore:
            raise ErroreInstallazione(
                "la cartella del modello è in uso: chiudi i calcoli in corso e riprova"
            ) from errore
    for tentativo in range(TENTATIVI):
        try:
            os.replace(provvisoria, destinazione)
            break
        except PermissionError:
            if tentativo == TENTATIVI - 1:
                if vecchia.exists():
                    with suppress(OSError):
                        os.replace(vecchia, destinazione)
                raise
            time.sleep(PAUSA_S)
    shutil.rmtree(vecchia, ignore_errors=True)


def modello_installato(cartella: Path | None = None) -> bool:
    return all((cartella_modello(cartella) / nome).is_file() for nome in SERVONO)


def _impronta(percorso: Path) -> str:
    conto = hashlib.sha256()
    with open(percorso, "rb") as file:
        while blocco := file.read(BLOCCO):
            conto.update(blocco)
    return conto.hexdigest()


def _da_estrarre(nomi: list[str]) -> dict[str, Path]:
    """Per ogni voce dell'archivio che serve, dove scriverla dentro la cartella del modello: i quattro
    file nella cartella, le forme delle ossa in `Geometry`. Il nome viene solo dall'ultima parte."""
    scelti = {}
    for nome in nomi:
        if not nome.startswith(DENTRO) or nome.endswith("/"):
            continue
        parti = nome.removeprefix(DENTRO).split("/")
        if len(parti) == 1 and parti[0] in SERVONO:
            scelti[nome] = Path(parti[0])
        elif len(parti) == 2 and parti[0] == OSSA and parti[1] not in ("", ".", ".."):
            scelti[nome] = Path(OSSA) / parti[1]
    return scelti


def installa_archivio(archivio: Path, cartella: Path | None = None) -> Path:
    """Dall'archivio scaricato ai file del modello pronti all'uso. L'archivio non si apre se l'impronta
    non è quella attesa; i file si scrivono in una cartella provvisoria, che prende il suo nome alla fine."""
    if _impronta(archivio) != ARCHIVIO.sha256:
        raise ErroreInstallazione("l'archivio del modello non è quello atteso: non lo apro")
    destinazione = cartella_modello(cartella)
    destinazione.parent.mkdir(parents=True, exist_ok=True)
    provvisoria = destinazione.with_name(destinazione.name + ".parte")
    shutil.rmtree(provvisoria, ignore_errors=True)
    try:
        with zipfile.ZipFile(archivio) as zip_:
            scelti = _da_estrarre(zip_.namelist())
            if not {str(p) for p in scelti.values()} >= set(SERVONO):
                raise ErroreInstallazione("nell'archivio non trovo tutti i file del modello")
            for voce, dove in scelti.items():
                file = provvisoria / dove
                file.parent.mkdir(parents=True, exist_ok=True)
                with zip_.open(voce) as origine, open(file, "wb") as scritto:
                    shutil.copyfileobj(origine, scritto, BLOCCO)
        metti_al_suo_posto(provvisoria, destinazione)
    except zipfile.BadZipFile as errore:
        raise ErroreInstallazione("l'archivio del modello è rovinato") from errore
    finally:
        shutil.rmtree(provvisoria, ignore_errors=True)
    return destinazione


def scarica_modello(
    cartella: Path | None = None,
    avanzamento: Callable[[int, int], None] | None = None,
    annulla: Callable[[], bool] | None = None,
) -> Path | None:
    """Scarica l'archivio di Pose2Sim da PyPI e installa i file del modello. `avanzamento`: byte arrivati
    e byte in tutto. None se è stato fermato."""
    destinazione = cartella_modello(cartella)
    destinazione.parent.mkdir(parents=True, exist_ok=True)
    archivio = destinazione.with_name(ARCHIVIO.nome + ".parte")
    try:
        with urllib.request.urlopen(ARCHIVIO.indirizzo, timeout=30) as risposta, open(archivio, "wb") as file:
            arrivati = 0
            while blocco := risposta.read(BLOCCO):
                if annulla is not None and annulla():
                    return None
                file.write(blocco)
                arrivati += len(blocco)
                if avanzamento is not None:
                    avanzamento(arrivati, ARCHIVIO.byte)
        return installa_archivio(archivio, cartella)
    except OSError as errore:  # rete assente, sito che non risponde, disco pieno
        raise ErroreInstallazione(f"non riesco a scaricare i file del modello: {errore}") from errore
    finally:
        archivio.unlink(missing_ok=True)
