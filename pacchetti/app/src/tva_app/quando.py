"""Quando si vede una cosa sul video: un angolo, una misura, una freccia, un disegno, il centro di massa o la
sua verticale (tavole AO2 e AU1, scelte dell'utente del 03 e del 13/12/2026).

Quattro modi: sempre, nell'appoggio (del piede del suo lato, o di tutti e due se un lato non ce l'ha), intorno
a un evento o a un fotogramma, a tratti. «Intorno a» conta in fotogrammi: quanti prima comincia e quanti ne
dura; con un evento vale ogni volta che l'evento torna. La regola sta nella presentazione della sessione, una
voce per ogni cosa; chi non ne ha si vede sempre. Vale a schermo e nei video esportati.
"""

from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass
from typing import Any

SEMPRE, APPOGGIO, INTORNO, A_TRATTI = "sempre", "appoggio", "intorno", "tratti"
MODI_QUANDO_SI_VEDE = {
    SEMPRE: "sempre",
    APPOGGIO: "nell'appoggio",
    INTORNO: "intorno a un evento o a un fotogramma",
    A_TRATTI: "a tratti",
}
COSA_CENTRO = "sul video: centro di massa"
COSA_VERTICALE = "sul video: verticale del centro di massa"
COSA_FORZA = "sul video: forza del piede"
PREFISSO_FRECCIA = "freccia: "
PREFISSO_DISEGNO = "disegno: "
"""Le voci delle cose che non sono misure: le misure hanno la loro chiave così com'è."""
PRIMA_DI_PARTENZA, DURA_DI_PARTENZA = 2, 9
"""«Intorno a»: da quanti fotogrammi prima comincia e quanti ne dura, finché il coach non scrive altro."""


def cosa_freccia(chi: str, tipo: str) -> str:
    return f"{PREFISSO_FRECCIA}{tipo}: {chi}"


def freccia_della_cosa(chiave: str) -> tuple[str, str] | None:
    """(chi, tipo) di una freccia, None se la cosa non lo è."""
    if not chiave.startswith(PREFISSO_FRECCIA):
        return None
    tipo, _, chi = chiave.removeprefix(PREFISSO_FRECCIA).partition(": ")
    return chi, tipo


def cosa_disegno(id_disegno: str) -> str:
    return f"{PREFISSO_DISEGNO}{id_disegno}"


def disegno_della_cosa(chiave: str) -> str | None:
    return chiave.removeprefix(PREFISSO_DISEGNO) if chiave.startswith(PREFISSO_DISEGNO) else None


@dataclass(frozen=True)
class Quando:
    modo: str = SEMPRE
    tratti: tuple[tuple[float, float], ...] = ()
    """A tratti: in secondi della sessione."""
    evento: str = ""
    """Intorno a un evento: la sua etichetta; «contatto» o «stacco» da soli valgono per tutti e due i piedi.
    Vuota: intorno a un fotogramma."""
    pts: int | None = None
    """Intorno a un fotogramma: quale, con il tempo che ha nel file (resta quello anche ritagliando)."""
    video: str = ""
    """La camera di cui si contano i fotogrammi: nelle altre vale lo stesso tempo."""
    prima: int = PRIMA_DI_PARTENZA
    dura: int = DURA_DI_PARTENZA

    def in_dict(self) -> dict[str, Any]:
        if self.modo == A_TRATTI:
            return {"modo": A_TRATTI, "tratti": [[da, a] for da, a in self.tratti]}
        if self.modo == INTORNO:
            dove = {"evento": self.evento} if self.evento else {"pts": self.pts}
            return {"modo": INTORNO, **dove, "video": self.video, "prima": self.prima, "dura": self.dura}
        return {"modo": self.modo}

    @classmethod
    def da_dict(cls, dati: Any) -> Quando:
        """Quello che non si capisce (un modo di una versione più nuova, un numero rovinato) vale sempre."""
        if not isinstance(dati, dict):
            return cls()
        modo = dati.get("modo")
        if modo == APPOGGIO:
            return cls(APPOGGIO)
        if modo == A_TRATTI:
            tratti = []
            for tratto in dati.get("tratti", []):
                with suppress(TypeError, ValueError, IndexError):
                    da, a = float(tratto[0]), float(tratto[1])
                    if a > da:
                        tratti.append((da, a))
            return cls(A_TRATTI, tuple(sorted(tratti)))
        if modo == INTORNO:
            with suppress(TypeError, ValueError):
                evento, pts = str(dati.get("evento") or ""), dati.get("pts")
                if evento or pts is not None:
                    return cls(
                        INTORNO,
                        evento=evento,
                        pts=None if evento else int(pts),
                        video=str(dati.get("video") or ""),
                        prima=max(0, int(dati.get("prima", PRIMA_DI_PARTENZA))),
                        dura=max(1, int(dati.get("dura", DURA_DI_PARTENZA))),
                    )
        return cls()
