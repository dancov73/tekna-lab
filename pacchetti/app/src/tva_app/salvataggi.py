"""I file che il coach salva dalle finestre: dove proporli, con che nome, e cosa dire se non si scrivono.

Tre cose che su Linux non si notano e su Windows sì. Un nome senza cartella si apre nella cartella da cui è
partito il programma, che installato è la sua cartella di installazione. I due punti e pochi altri segni non
possono stare nel nome di un file. Un file aperto in un altro programma (Excel) non si può riscrivere.
"""

from __future__ import annotations

import re
import shutil
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QDir, QStandardPaths
from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

VIETATI = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')
"""I segni che Windows non accetta nel nome di un file."""


def nome_pulito(nome: str, riserva: str = "esportazione") -> str:
    """Il nome senza i segni vietati (al loro posto uno spazio), senza spazi doppi né punti in coda."""
    pulito = re.sub(r"\s+", " ", VIETATI.sub(" ", nome)).strip(" .")
    return pulito or riserva


def cartella_provvisoria(cartella: Path) -> bool:
    """La cartella dei file provvisori di Windows: lì la finestra «Apri» mette la copia di un file scelto da
    un telefono collegato col cavo, e Qt la cancella alla chiusura del programma. Su Linux non succede."""
    if sys.platform != "win32":
        return False
    try:
        return Path(cartella).resolve() == Path(QDir.tempPath()).resolve()
    except OSError:
        return False


def documenti() -> Path:
    cartella = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    return Path(cartella) if cartella else Path.home()


def cartella_dei_video() -> Path:
    cartella = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MoviesLocation)
    return Path(cartella) if cartella and Path(cartella).is_dir() else documenti()


CODA_DELLA_COPIA = re.compile(r"_[A-Za-z0-9]{6}$")
"""Qt chiama la copia provvisoria «nome_XXXXXX.mp4»: sei segni a caso prima dell'estensione."""


def nome_libero(percorso: Path) -> Path:
    """`percorso` se è libero, altrimenti il primo libero accanto: «video (2).mp4», «video (3).mp4»…"""
    libero, numero = percorso, 2
    while libero.exists():
        libero = percorso.with_name(f"{percorso.stem} ({numero}){percorso.suffix}")
        numero += 1
    return libero


def porta_sul_computer(genitore: QWidget | None, percorso: Path) -> Path | None:
    """Un video scelto da un telefono collegato con il cavo. Su Windows il telefono non è una cartella vera:
    la finestra «Apri» ne fa una copia tra i file provvisori, che sparisce alla chiusura del programma (e con
    lei il video della sessione). Si chiede dove tenerlo e lo si sposta lì; None se il coach rinuncia.
    Un file che sta già sul computer torna com'è, senza domande."""
    percorso = Path(percorso)
    if not cartella_provvisoria(percorso.parent):
        return percorso
    QMessageBox.information(
        genitore,
        "Video preso dal telefono",
        "Questo video viene da un telefono collegato con il cavo: Windows ne ha fatto una copia "
        "provvisoria, che sparisce quando chiudi Tekna Lab.\n\n"
        "Scegli la cartella del computer dove tenerlo.\n\n"
        "Se sul telefono, accanto al video, ci sono i file dei sensori (.json, .csv), copiali a mano nella "
        "stessa cartella.",
    )
    cartella = QFileDialog.getExistingDirectory(genitore, "Dove tenere il video", str(cartella_dei_video()))
    if not cartella:
        return None
    nome = CODA_DELLA_COPIA.sub("", percorso.stem) + percorso.suffix
    destinazione = nome_libero(Path(cartella) / nome)
    try:
        shutil.move(str(percorso), str(destinazione))
    except OSError as errore:
        QMessageBox.warning(genitore, "Video preso dal telefono", f"Il video non si è copiato.\n\n{errore}")
        return None
    return destinazione


def registrazione_dal_telefono(genitore: QWidget | None, percorso: Path) -> bool:
    """Il file di una prova (Tekna-Cam Lab, Tekna Dok) scelto dal telefono collegato con il cavo: il video e
    i sensori che gli stanno accanto sono rimasti sul telefono, e da lì non si leggono. Lo dice; True se è
    così e quindi non si può aprire."""
    if not cartella_provvisoria(Path(percorso).parent):
        return False
    QMessageBox.warning(
        genitore,
        "Registrazione presa dal telefono",
        "Questa registrazione viene da un telefono collegato con il cavo: da lì Tekna Lab non riesce a "
        "leggere il video e i sensori che le stanno accanto.\n\n"
        "Copia sul computer tutta la cartella della prova, poi aprila da lì.",
    )
    return True


def cartella_proposta(analisi: Any = None) -> Path:
    """Dove proporre di salvare: accanto alla sessione; se non è ancora salvata, accanto al video; se non
    c'è niente di meglio, in Documenti."""
    sessione = getattr(analisi, "percorso_sessione", None)
    if sessione is not None and Path(sessione).parent.is_dir():
        return Path(sessione).parent
    sorgente = getattr(analisi, "sorgente", None)
    if sorgente is not None:
        accanto = Path(sorgente.percorso).parent
        if accanto.is_dir() and not cartella_provvisoria(accanto):
            return accanto
    return documenti()


def percorso_proposto(analisi: Any, nome: str) -> str:
    """Il percorso intero da dare alla finestra «Salva»: mai un nome da solo."""
    return str(cartella_proposta(analisi) / nome)


def scrivi_o_avvisa[T](genitore: QWidget | None, titolo: str, scrivi: Callable[[], T]) -> T | None:
    """Fa la scrittura; se il file non si scrive lo dice e restituisce None."""
    try:
        return scrivi()
    except OSError as errore:
        QMessageBox.warning(
            genitore,
            titolo,
            f"Il file non si è scritto.\n\n{errore}\n\n"
            "Se è aperto in un altro programma (per esempio Excel), chiudilo e riprova.",
        )
        return None
