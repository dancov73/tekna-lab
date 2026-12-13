"""Anagrafica degli atleti su disco (sessione 02, §15).

Un file JSON per atleta nella cartella dati dell'utente (su Linux ~/.local/share/tva/atleti),
mai nel repository. Il nome del file è l'identificativo, casuale: il nome dell'atleta, spesso
un minore, sta solo dentro il file.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import platformdirs

from tva_core import Atleta, atleta_da_dict, atleta_in_dict
from tva_io.scrittura import scrivi_testo


def cartella_anagrafica() -> Path:
    return platformdirs.user_data_path("tva", appauthor=False) / "atleti"


def nuovo_id() -> str:
    return uuid.uuid4().hex[:12]


def _file(id_atleta: str, cartella: Path | None) -> Path:
    if not id_atleta or not id_atleta.isalnum():
        raise ValueError(f"identificativo di atleta non valido: {id_atleta!r}")
    return Path(cartella or cartella_anagrafica()) / f"{id_atleta}.json"


def salva_atleta(atleta: Atleta, cartella: Path | None = None) -> Path:
    """Scrittura atomica, come per le sessioni."""
    percorso = _file(atleta.id, cartella)
    percorso.parent.mkdir(parents=True, exist_ok=True)
    return scrivi_testo(percorso, json.dumps(atleta_in_dict(atleta), indent=2, ensure_ascii=False) + "\n")


def carica_atleta(id_atleta: str, cartella: Path | None = None) -> Atleta:
    return atleta_da_dict(json.loads(_file(id_atleta, cartella).read_text(encoding="utf-8")))


def elenca_atleti(cartella: Path | None = None) -> list[Atleta]:
    """Tutti gli atleti in anagrafica, in ordine di nome. I file illeggibili si saltano."""
    cartella = Path(cartella or cartella_anagrafica())
    atleti = []
    for percorso in sorted(cartella.glob("*.json")) if cartella.is_dir() else []:
        try:
            atleti.append(atleta_da_dict(json.loads(percorso.read_text(encoding="utf-8"))))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return sorted(atleti, key=lambda a: a.nome.casefold())


def elimina_atleta(id_atleta: str, cartella: Path | None = None) -> None:
    _file(id_atleta, cartella).unlink(missing_ok=True)
