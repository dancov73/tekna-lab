"""Scrivere un file senza lasciarlo a metà: prima un file provvisorio accanto, poi la sostituzione.

Su Windows la sostituzione non riesce (`PermissionError`) se in quel momento un altro programma tiene aperto
uno dei due file: l'antivirus che guarda il file appena scritto, la sincronizzazione di OneDrive, un programma
di copie. Quasi sempre dura un attimo, quindi si riprova qualche volta prima di arrendersi. Su Linux non
succede: lì un file aperto da altri si sostituisce lo stesso.
"""

from __future__ import annotations

import os
import time
from contextlib import suppress
from pathlib import Path

TENTATIVI = 5
PAUSA_S = 0.2
"""In tutto meno di un secondo: chi salva aspetta, ma non si accorge di niente."""


def sostituisci(provvisorio: Path, destinazione: Path) -> None:
    """Mette `provvisorio` al posto di `destinazione` (file o cartella). Se dopo i tentativi non riesce, il
    provvisorio si toglie e l'errore passa a chi ha chiamato: la destinazione resta com'era."""
    for tentativo in range(TENTATIVI):
        try:
            os.replace(provvisorio, destinazione)
            return
        except PermissionError:
            if tentativo == TENTATIVI - 1:
                with suppress(OSError):
                    Path(provvisorio).unlink()
                raise
            time.sleep(PAUSA_S)


def scrivi_testo(percorso: Path, testo: str) -> Path:
    """Scrive un file di testo (UTF-8) tutto o niente: chi lo legge non lo trova mai a metà."""
    percorso = Path(percorso)
    provvisorio = percorso.with_name(percorso.name + ".tmp")
    provvisorio.write_text(testo, encoding="utf-8")
    sostituisci(provvisorio, percorso)
    return percorso
