"""Le scene ricordate su disco, per «Come l'ultima volta» (`tva_core.ultima_scena`).

Un file JSON nella cartella dati dell'utente (su Linux ~/.local/share/tva/scene/ultime.json), mai nel
repository. Contiene solo numeri e chiavi: per tipo di analisi e per atleta, le distanze, le dimensioni e
la gara dette l'ultima volta. Dell'atleta c'è l'identificativo casuale dell'anagrafica: niente nomi,
niente video.

Nella stessa cartella, sotto «libreria», le scene con un nome da riusare per il ragazzo dopo
(`tva_core.libreria_scene`): un file per scena, chiamato con un identificativo casuale e mai con il nome.
"""

from __future__ import annotations

import json
from pathlib import Path

import platformdirs

from tva_core.libreria_scene import ScenaDellaLibreria, scena_da_dict, scena_in_dict
from tva_core.ultima_scena import SceneRicordate
from tva_io.scrittura import scrivi_testo

NOME_DEL_FILE = "ultime.json"


def cartella_scene() -> Path:
    return platformdirs.user_data_path("tva", appauthor=False) / "scene"


def leggi_scene(cartella: Path | None = None) -> SceneRicordate:
    """Le scene ricordate; nessuna se il file non c'è ancora o non si legge."""
    percorso = Path(cartella or cartella_scene()) / NOME_DEL_FILE
    try:
        return SceneRicordate.da_dict(json.loads(percorso.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return SceneRicordate()


def salva_scene(scene: SceneRicordate, cartella: Path | None = None) -> Path:
    """Scrittura atomica, come per le sessioni."""
    percorso = Path(cartella or cartella_scene()) / NOME_DEL_FILE
    percorso.parent.mkdir(parents=True, exist_ok=True)
    return scrivi_testo(percorso, json.dumps(scene.in_dict(), indent=2, ensure_ascii=False) + "\n")


# --------------------------------------------------------------------------- la libreria delle scene


def cartella_libreria() -> Path:
    """La libreria delle scene: dentro la cartella delle scene, così le prove la tengono fuori da quella
    vera."""
    return cartella_scene() / "libreria"


def _file(id_scena: str, cartella: Path | None) -> Path:
    if not id_scena.isalnum():
        raise ValueError(f"identificativo di scena non valido: {id_scena!r}")
    return Path(cartella or cartella_libreria()) / f"{id_scena}.json"


def salva_in_libreria(scena: ScenaDellaLibreria, cartella: Path | None = None) -> Path:
    """Scrive (o riscrive) la scena; scrittura atomica."""
    percorso = _file(scena.id, cartella)
    percorso.parent.mkdir(parents=True, exist_ok=True)
    return scrivi_testo(percorso, json.dumps(scena_in_dict(scena), indent=2, ensure_ascii=False) + "\n")


def leggi_dalla_libreria(id_scena: str, cartella: Path | None = None) -> ScenaDellaLibreria:
    return scena_da_dict(json.loads(_file(id_scena, cartella).read_text(encoding="utf-8")))


def elenca_la_libreria(cartella: Path | None = None, tipo: str | None = None) -> list[ScenaDellaLibreria]:
    """Le scene della libreria (di un tipo, se è detto), in ordine di nome. I file che non si leggono si
    saltano; una cartella che non c'è è una libreria vuota."""
    scene = []
    for percorso in sorted(Path(cartella or cartella_libreria()).glob("*.json")):
        try:
            scena = scena_da_dict(json.loads(percorso.read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
            continue
        if tipo is None or scena.tipo == tipo:
            scene.append(scena)
    return sorted(scene, key=lambda s: s.nome.casefold())


def togli_dalla_libreria(id_scena: str, cartella: Path | None = None) -> None:
    """La conferma la chiede chi chiama: qui il file se ne va."""
    _file(id_scena, cartella).unlink(missing_ok=True)
