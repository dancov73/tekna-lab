"""Dove stanno il Python con OpenSim e i file del modello, e come si lancia il motore.

Non fanno parte del programma e non stanno nel repository. Si cercano, in ordine:

1. nelle variabili d'ambiente `TVA_MOTORE_PYTHON` (il Python che ha OpenSim) e `TVA_MOTORE_MODELLO` (la
   cartella `OpenSim_Setup` di Pose2Sim, con il modello con i muscoli e i marker di Halpe26, o una cartella
   con il modello completo);
2. nella cartella dati dell'utente (su Linux `~/.local/share/tva/opensim`): `ambiente/bin/python`, e
   `completo/` (il modello con le braccia di MoBL-ARMS, `tva_modello.completo`) o altrimenti `modello/`;
3. per il Python soltanto: quello che sta eseguendo il programma, se ha OpenSim installato.

Se manca una delle due cose il motore non c'è, e Tekna Lab non mostra quello che ne dipende.

Nel programma installato non c'è nessun Python da cercare: OpenSim arriva insieme, e il motore è un secondo
eseguibile accanto a Tekna Lab (`ESEGUIBILE`, fatto con `strumenti/pacchetto/motore.py`).
"""

from __future__ import annotations

import importlib.util
import os
import sys
from dataclasses import dataclass
from pathlib import Path

import platformdirs

from tva_modello.motore import MODELLI, MODELLO, MODELLO_COMPLETO

PYTHON, CARTELLA_MODELLO = "TVA_MOTORE_PYTHON", "TVA_MOTORE_MODELLO"


ESEGUIBILE = "TeknaLabMotore.exe" if sys.platform == "win32" else "tekna-lab-motore"
"""Il motore del programma installato."""


def motore_installato() -> Path | None:
    """Il motore accanto al programma installato; None dalla cartella del progetto, dove si usa un Python."""
    if not getattr(sys, "frozen", False):
        return None
    accanto = Path(sys.executable).with_name(ESEGUIBILE)
    return accanto if accanto.is_file() else None


def cartella_opensim() -> Path:
    return platformdirs.user_data_path("tva", appauthor=False) / "opensim"


@dataclass(frozen=True)
class Motore:
    python: Path
    """Il Python che ha OpenSim, o il motore del programma installato."""
    modello: Path
    """La cartella con il modello, i marker e le impostazioni (`OpenSim_Setup` di Pose2Sim)."""

    def comando(self, richiesta: Path, risposta: Path, scena: Path | None = None) -> list[str]:
        """Con `scena` il motore scrive anche quello che serve a disegnare il modello in 3D."""
        comando = [*self._lancia("motore"), str(richiesta), str(risposta), str(self.modello)]
        return comando if scena is None else [*comando, str(scena)]

    @property
    def con_le_braccia(self) -> bool:
        """Usa il modello completo, con le braccia di MoBL-ARMS e i loro muscoli."""
        return (self.modello / MODELLO_COMPLETO).is_file()

    def comando_completo(self, cartella: Path, archivio: Path) -> list[str]:
        """Il comando che costruisce il modello completo con il file delle braccia
        (`tva_modello.completo`)."""
        return [*self._lancia("completo"), str(cartella), str(archivio)]

    def _lancia(self, quale: str) -> list[str]:
        if self.python == motore_installato():
            return [str(self.python), quale]
        return [str(self.python), "-m", f"tva_modello.{quale}"]

    def ambiente(self) -> dict[str, str]:
        """Le variabili d'ambiente con cui lanciarlo: quel Python deve trovare `tva_modello`."""
        pacchetto = str(Path(__file__).resolve().parent.parent)
        return {**os.environ, "PYTHONPATH": pacchetto, "PYTHONNOUSERSITE": "1"}


def _python(cartella: Path) -> Path | None:
    if getattr(sys, "frozen", False):
        return motore_installato()
    indicato = os.environ.get(PYTHON)
    if indicato:
        return Path(indicato) if Path(indicato).is_file() else None
    candidati = [cartella / "ambiente" / "bin" / "python", cartella / "ambiente" / "Scripts" / "python.exe"]
    for candidato in candidati:
        if candidato.is_file():
            return candidato
    return Path(sys.executable) if importlib.util.find_spec("opensim") is not None else None


def _modello(cartella: Path) -> Path | None:
    indicata = os.environ.get(CARTELLA_MODELLO)
    if indicata:
        return Path(indicata) if any((Path(indicata) / nome).is_file() for nome in MODELLI) else None
    for candidata, nome in ((cartella / "completo", MODELLO_COMPLETO), (cartella / "modello", MODELLO)):
        if (candidata / nome).is_file():
            return candidata
    return None


def python_del_motore(cartella: Path | None = None) -> Path | None:
    """Il Python che ha OpenSim, anche se i file del modello non ci sono ancora: se c'è, basta scaricarli."""
    return _python(cartella or cartella_opensim())


def trova_motore(cartella: Path | None = None) -> Motore | None:
    """Il motore, se ci sono tutte e due le cose che gli servono; None se ne manca una."""
    cartella = cartella or cartella_opensim()
    python, modello = _python(cartella), _modello(cartella)
    return None if python is None or modello is None else Motore(python, modello)
