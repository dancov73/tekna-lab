"""Gli errori imprevisti: scritti in un file e detti al coach, invece di sparire.

Il programma installato parte dal menu, senza un terminale. Quello che Python scriverebbe lì (l'errore non
previsto di un pulsante, di un lavoro in secondo piano) non lo vedrebbe nessuno: il clic «non fa niente» e chi
sviluppa non ha niente da leggere. Su Windows, in un programma senza console, `sys.stdout` e `sys.stderr` non
ci sono proprio. `installa`, chiamata all'avvio, apre il registro (`tva_io.registro`), ci scrive ogni errore
non previsto con tutta la sua traccia e lo dice una volta al coach, con il file da mandare.

Dalla cartella del progetto niente cambia per chi guarda il terminale: l'errore si scrive anche lì.
"""

from __future__ import annotations

import platform
import sys
import threading
import traceback
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from typing import TextIO

from PySide6.QtCore import QThread, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from tva_io.registro import percorso_registro

RIGHE_MASSIME, RIGHE_DA_TENERE = 4000, 2000
"""Il registro non cresce senza fine: oltre le righe massime, all'avvio restano le ultime."""
AVVISI_MASSIMI = 3
"""Quanti errori diversi si dicono al coach in una volta d'uso: gli altri vanno solo nel registro (un errore
che si ripete a ogni ridisegno aprirebbe una finestra dopo l'altra)."""


def apri_registro(percorso: Path) -> TextIO | None:
    """Il file del registro, aperto in coda; None se lì non si può scrivere (il programma va lo stesso)."""
    try:
        percorso.parent.mkdir(parents=True, exist_ok=True)
        if percorso.is_file():
            righe = percorso.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
            if len(righe) > RIGHE_MASSIME:
                percorso.write_text("".join(righe[-RIGHE_DA_TENERE:]), encoding="utf-8")
        return percorso.open("a", encoding="utf-8", errors="backslashreplace", buffering=1)
    except OSError:
        return None


class Errori:
    """Riceve gli errori che nessuno ha preso (`sys.excepthook`, `threading.excepthook`)."""

    def __init__(self, file: TextIO | None, percorso: Path | None) -> None:
        self.file, self.percorso = file, percorso
        self._detti: set[tuple[str, str]] = set()
        self._aperto = False

    def nel_programma(self, tipo, valore, traccia) -> None:
        if issubclass(tipo, KeyboardInterrupt):
            sys.__excepthook__(tipo, valore, traccia)
            return
        self._scrivi("".join(traceback.format_exception(tipo, valore, traccia)))
        applicazione = QApplication.instance()
        if applicazione is None or QThread.currentThread() is not applicazione.thread():
            return
        ultimo = traceback.extract_tb(traccia)[-1:] if traccia is not None else []
        dove = f"{ultimo[0].filename}:{ultimo[0].lineno}" if ultimo else ""
        chiave = (tipo.__name__, dove)
        if chiave in self._detti or len(self._detti) >= AVVISI_MASSIMI:
            return
        self._detti.add(chiave)
        # Dopo, non qui dentro: l'errore può venire da un ridisegno o da un evento a metà.
        QTimer.singleShot(0, lambda: self._avvisa(f"{tipo.__name__}: {valore}"))

    def in_un_lavoro(self, argomenti) -> None:
        """Un lavoro in secondo piano caduto: solo nel registro (una finestra si apre dal filo principale)."""
        if argomenti.exc_type is SystemExit:
            return
        nome = argomenti.thread.name if argomenti.thread is not None else "?"
        testo = traceback.format_exception(argomenti.exc_type, argomenti.exc_value, argomenti.exc_traceback)
        self._scrivi(f"Nel lavoro «{nome}»:\n" + "".join(testo))

    def _scrivi(self, testo: str) -> None:
        adesso = f"--- {datetime.now():%Y-%m-%d %H:%M:%S}\n"
        for uscita in {id(u): u for u in (self.file, sys.stderr) if u is not None}.values():
            with suppress(Exception):  # scrivere l'errore non deve farne un altro
                uscita.write(adesso + testo if uscita is self.file else testo)
                uscita.flush()

    def _avvisa(self, errore: str) -> None:
        if self._aperto:
            return
        self._aperto = True
        try:
            dettagli = (
                f"I dettagli sono in questo file, da mandare a chi segue il programma:\n{self.percorso}"
                if self.percorso is not None
                else "Non sono riuscito a scrivere i dettagli nel registro degli errori."
            )
            QMessageBox.warning(
                QApplication.activeWindow(),
                "Tekna Lab",
                "Qualcosa è andato storto e l'operazione non è riuscita.\n\n"
                f"{errore}\n\n"
                "Il programma resta aperto e il lavoro è ancora qui.\n\n" + dettagli,
            )
        finally:
            self._aperto = False


def installa(percorso: Path | None = None, cosa: str = "Tekna Lab") -> Errori:
    """Da chiamare all'avvio, prima di creare la finestra."""
    percorso = Path(percorso) if percorso is not None else percorso_registro()
    file = apri_registro(percorso)
    if file is not None:
        with suppress(OSError):  # disco pieno: il programma parte lo stesso
            file.write(f"=== {datetime.now():%Y-%m-%d %H:%M:%S} avvio: {cosa} · {platform.platform()}\n")
        # Senza console (Windows) non c'è dove scrivere: `print` e gli avvisi di Python darebbero errore.
        if sys.stdout is None:
            sys.stdout = file
        if sys.stderr is None:
            sys.stderr = file
    errori = Errori(file, percorso if file is not None else None)
    sys.excepthook = errori.nel_programma
    threading.excepthook = errori.in_un_lavoro
    return errori
