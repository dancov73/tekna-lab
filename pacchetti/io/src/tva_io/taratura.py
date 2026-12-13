"""La taratura degli appoggi dei sensori su disco.

Un file JSON nella cartella dati dell'utente (su Linux ~/.local/share/tva/taratura/appoggi.json), mai
nel repository. Contiene solo numeri: per ogni appoggio segnato a mano, l'impronta del file del
sensore, il piede, la durata segnata e quella vista dal sensore. Niente nomi, niente video.
"""

from __future__ import annotations

import json
from pathlib import Path

import platformdirs

from tva_core.taratura_appoggi import Taratura
from tva_io.scrittura import scrivi_testo

NOME_DEL_FILE = "appoggi.json"


def cartella_taratura() -> Path:
    return platformdirs.user_data_path("tva", appauthor=False) / "taratura"


def leggi_taratura(cartella: Path | None = None) -> Taratura:
    """La taratura salvata; vuota se non c'è ancora o se il file non si legge."""
    percorso = Path(cartella or cartella_taratura()) / NOME_DEL_FILE
    try:
        return Taratura.da_dict(json.loads(percorso.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError):
        return Taratura()


def salva_taratura(taratura: Taratura, cartella: Path | None = None) -> Path:
    """Scrittura atomica, come per le sessioni."""
    percorso = Path(cartella or cartella_taratura()) / NOME_DEL_FILE
    percorso.parent.mkdir(parents=True, exist_ok=True)
    return scrivi_testo(percorso, json.dumps(taratura.in_dict(), indent=2, ensure_ascii=False) + "\n")
