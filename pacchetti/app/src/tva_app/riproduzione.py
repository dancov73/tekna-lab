"""Riproduzione continua del video, senza Qt (sessione 02, §18).

Il frame da mostrare si calcola dal tempo trascorso sull'orologio e dai PTS dei frame, mai dal
numero di frame: così la velocità è quella vera anche con i video a frequenza variabile dei
telefoni. A ⅛× un video a 480 fps mostra 60 frame al secondo, tutti; a 1× si mostra il frame
del momento e si saltano quelli che il PC non fa in tempo a decodificare.

Il ciclo ripete un tratto (tutto il video, o tra un inizio e una fine segnati dal coach).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

VELOCITA = (1.0, 0.5, 0.25, 0.125, 1 / 16, 1 / 32)
ETICHETTE_VELOCITA = {1.0: "1×", 0.5: "½×", 0.25: "¼×", 0.125: "⅛×", 1 / 16: "1/16×", 1 / 32: "1/32×"}


@dataclass
class Riproduzione:
    tempi_s: np.ndarray
    """Tempo di ogni frame (s), dai PTS."""
    velocita: float = 0.125
    """Frazione del tempo reale: 1 = tempo reale, 0,125 = otto volte più lento."""
    ciclo: bool = False
    inizio: int = 0
    fine: int | None = None
    """Ultimo frame del tratto; None: fino alla fine del video."""
    _partenza: tuple[int, float] | None = None
    """Frame e istante dell'orologio da cui si conta."""

    @property
    def attiva(self) -> bool:
        return self._partenza is not None

    @property
    def ultimo(self) -> int:
        return len(self.tempi_s) - 1 if self.fine is None else min(self.fine, len(self.tempi_s) - 1)

    def avvia(self, indice: int, adesso: float) -> None:
        """Parte dal frame corrente; se è fuori dal tratto (o alla sua fine), dall'inizio del tratto."""
        if not self.inizio <= indice < self.ultimo:
            indice = self.inizio
        self._partenza = (indice, adesso)

    def ferma(self) -> None:
        self._partenza = None

    def cambia_velocita(self, velocita: float, indice: int, adesso: float) -> None:
        """Nuova velocità senza salti: si riparte dal frame mostrato."""
        self.velocita = velocita
        if self.attiva:
            self._partenza = (indice, adesso)

    def segna_tratto(self, inizio: int | None, fine: int | None) -> None:
        self.inizio = 0 if inizio is None else inizio
        self.fine = fine
        if self.fine is not None and self.fine <= self.inizio:
            self.inizio, self.fine = self.fine, self.inizio

    def frame(self, adesso: float) -> tuple[int, bool]:
        """Il frame da mostrare adesso, e se la riproduzione è arrivata alla fine (e si è fermata)."""
        if self._partenza is None:
            raise RuntimeError("la riproduzione non è attiva")
        indice, orologio = self._partenza
        t = self.tempi_s[indice] + self.velocita * (adesso - orologio)
        fine_tratto = self.tempi_s[self.ultimo]
        if t >= fine_tratto:
            durata = fine_tratto - self.tempi_s[self.inizio]
            if not self.ciclo or durata <= 0:
                self._partenza = None
                return self.ultimo, True
            # Si ricomincia dall'inizio del tratto, portandosi dietro il tempo in più.
            avanzo = (t - fine_tratto) % durata
            self._partenza = (self.inizio, adesso - avanzo / self.velocita)
            t = self.tempi_s[self.inizio] + avanzo
        # Un nanosecondo di tolleranza: 10/240 + 0,0625 in virgola mobile cade appena sotto 25/240.
        return int(np.searchsorted(self.tempi_s, t + 1e-9, side="right") - 1), False

    def frame_al_secondo(self) -> float:
        """Quanti frame del video passano in un secondo a questa velocità."""
        intervalli = np.diff(self.tempi_s)
        return float(self.velocita / np.median(intervalli)) if len(intervalli) else 0.0
