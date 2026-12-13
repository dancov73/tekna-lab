"""Dove sta il registro degli errori del programma, nella cartella dei registri dell'utente (su Windows
`%LOCALAPPDATA%\\tva\\Logs`, su Linux `~/.local/state/tva/log`). Chi lo scrive è `tva_app.errori`."""

from __future__ import annotations

from pathlib import Path

import platformdirs

NOME_DEL_FILE = "tva.log"


def percorso_registro() -> Path:
    return platformdirs.user_log_path("tva", appauthor=False) / NOME_DEL_FILE
