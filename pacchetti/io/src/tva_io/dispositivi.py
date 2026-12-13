"""Libreria dei dispositivi su disco: un file JSON per dispositivo e modalità di ripresa.

Sta nella cartella dati dell'utente (su Linux ~/.local/share/tva/dispositivi). Non contiene dati
personali: marca, modello, modalità e profilo ottico.
"""

from __future__ import annotations

import json
from pathlib import Path

import platformdirs

from tva_core.dispositivi import ProfiloDispositivo, dispositivo_da_dict, dispositivo_in_dict
from tva_io.scrittura import scrivi_testo


def cartella_dispositivi() -> Path:
    return platformdirs.user_data_path("tva", appauthor=False) / "dispositivi"


def _file(id_profilo: str, cartella: Path | None) -> Path:
    if not id_profilo or not id_profilo.isalnum():
        raise ValueError(f"identificativo di profilo non valido: {id_profilo!r}")
    return Path(cartella or cartella_dispositivi()) / f"{id_profilo}.json"


def salva_dispositivo(profilo: ProfiloDispositivo, cartella: Path | None = None) -> Path:
    percorso = _file(profilo.id, cartella)
    percorso.parent.mkdir(parents=True, exist_ok=True)
    testo = json.dumps(dispositivo_in_dict(profilo), indent=2, ensure_ascii=False)
    return scrivi_testo(percorso, testo + "\n")


def elenca_dispositivi(cartella: Path | None = None) -> list[ProfiloDispositivo]:
    """I profili della libreria, in ordine di nome. I file illeggibili si saltano."""
    cartella = Path(cartella or cartella_dispositivi())
    profili = []
    for percorso in sorted(cartella.glob("*.json")) if cartella.is_dir() else []:
        try:
            profili.append(dispositivo_da_dict(json.loads(percorso.read_text(encoding="utf-8"))))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return sorted(profili, key=lambda p: p.nome.casefold())


def elimina_dispositivo(id_profilo: str, cartella: Path | None = None) -> None:
    _file(id_profilo, cartella).unlink(missing_ok=True)
