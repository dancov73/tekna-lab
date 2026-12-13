"""La ricetta degli installatori (`strumenti/pacchetto`): i numeri di versione e i nomi che devono combaciare.
Il programma costruito lo prova `--collaudo`, quando si costruisce."""

import importlib.util
import itertools
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tva_modello import dove

RADICE = Path(__file__).resolve().parents[1]
RICETTA = RADICE / "strumenti" / "pacchetto"


@pytest.fixture
def costruisci():
    descrizione = importlib.util.spec_from_file_location("costruisci", RICETTA / "costruisci.py")
    modulo = importlib.util.module_from_spec(descrizione)
    descrizione.loader.exec_module(modulo)
    return modulo


def test_una_versione_nuova_viene_dopo_quella_di_prima(costruisci, monkeypatch):
    """Per Windows quattro numeri, per Debian la sua scrittura: in tutti e due una beta viene prima della
    versione finita, se no l'aggiornamento non parte."""
    numeri, debian = [], []
    for versione in ("0.1 beta 1", "0.1 beta 2", "0.1", "0.1.1", "0.2 beta 1", "0.2", "1.0"):
        monkeypatch.setattr(costruisci, "VERSIONE", versione)
        numeri.append(costruisci.numeri())
        debian.append(costruisci.versione_debian())
    assert numeri == sorted(set(numeri)) and numeri[0] == (0, 1, 0, 1)
    assert debian[:3] == ["0.1~beta1", "0.1~beta2", "0.1"]
    if shutil.which("dpkg"):
        for prima, dopo in itertools.pairwise(debian):
            assert subprocess.run(["dpkg", "--compare-versions", prima, "lt", dopo]).returncode == 0


def test_i_nomi_sono_gli_stessi_dappertutto():
    spec = (RICETTA / "tekna-lab.spec").read_text(encoding="utf-8")
    assert f'"{dove.ESEGUIBILE.removesuffix(".exe")}"' in spec
    voce = (RICETTA / "tekna-lab.desktop").read_text(encoding="utf-8")
    assert "Exec=/opt/tekna-lab/tekna-lab %f" in voce and "Icon=tekna-lab" in voce
    windows = (RICETTA / "windows.iss").read_text(encoding="utf-8")
    assert windows.isascii()  # così si legge uguale con qualunque codifica
    valori = set(re.findall(r"\{#(\w+)\}", windows))
    ricetta = (RICETTA / "costruisci.py").read_text(encoding="utf-8")
    assert valori and all(f'"{valore}":' in ricetta for valore in valori)


@pytest.mark.skipif(
    shutil.which("git") is None or not (RADICE / ".gitattributes").exists(),
    reason="solo nel repository di lavoro",
)
def test_nel_file_del_codice_non_vanno_gli_appunti_e_i_nomi_dei_video():
    domanda = ["git", "check-attr", "export-ignore", "spike", "CLAUDE.md", "README.md", "LICENSE", "uv.lock"]
    risposta = subprocess.run(domanda, cwd=RADICE, capture_output=True, text=True, check=True).stdout
    fuori = {riga.split(":")[0] for riga in risposta.splitlines() if riga.endswith(": set")}
    assert fuori == {"spike", "CLAUDE.md"}
