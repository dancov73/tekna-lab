"""La taratura degli appoggi dei sensori, che si fa da sola.

Il sensore di un piede vede l'appoggio come un tratto quieto (`tva_core.appoggi_quieti`), ma dove
finisce davvero il contatto lo dice solo il video. Ogni volta che il coach segna a mano contatto e
stacco di un appoggio, e il sensore quell'appoggio lo ha misurato, c'è un confronto in più: la durata
segnata e quella vista dal sensore. La **correzione** è la mediana delle differenze, e si applica allo
stacco di tutti gli appoggi di tutte le prove.

Si tara la durata, non l'istante: quando comincia l'appoggio sul video si mescola con il ritardo con
cui ogni sensore arriva via Bluetooth, che si ricava dagli stessi eventi segnati. Per convenzione il
contatto del sensore coincide con quello segnato, e la differenza sta tutta sullo stacco.

I confronti si mettono insieme da prove diverse: con i video ripresi da vicino ce ne sono uno o due
per prova. Di ogni prova si tiene l'impronta del file del sensore, non un nome. Sotto `CAMPIONI_MINIMI`
confronti la correzione non si applica: pochi appoggi segnati male la porterebbero fuori strada.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

CAMPIONI_MINIMI = 5
"""Con meno confronti la correzione non si applica."""
FUORI_MISURA_MS = 80.0
"""Una differenza più grande non è un errore di taratura: l'appoggio segnato non è quello del sensore."""


@dataclass(frozen=True)
class CampioneTaratura:
    prova: str
    """L'impronta (sha256) del file del sensore: dice di quale registrazione è, senza nomi."""
    lato: str
    contatto_ms: int
    """Il contatto visto dal sensore, in ms sul suo orologio: distingue gli appoggi della stessa prova."""
    segnato_ms: float
    """La durata dell'appoggio segnato a mano sul video."""
    sensore_ms: float
    """La durata vista dal sensore, senza correzione."""
    giorno: str
    """Quando è entrato nella taratura (aaaa-mm-gg)."""

    @property
    def differenza_ms(self) -> float:
        return self.segnato_ms - self.sensore_ms


@dataclass(frozen=True)
class Taratura:
    campioni: tuple[CampioneTaratura, ...] = ()

    @property
    def validi(self) -> tuple[CampioneTaratura, ...]:
        return tuple(c for c in self.campioni if abs(c.differenza_ms) <= FUORI_MISURA_MS)

    @property
    def prove(self) -> int:
        return len({c.prova for c in self.validi})

    @property
    def pronta(self) -> bool:
        return len(self.validi) >= CAMPIONI_MINIMI

    def correzione_ms(self) -> float | None:
        """Di quanto il contatto vero dura più di quello visto dal sensore: la mediana delle
        differenze. None finché i confronti sono pochi."""
        if not self.pronta:
            return None
        return float(np.median([c.differenza_ms for c in self.validi]))

    def precisione_ms(self) -> float | None:
        """Di quanto, tolta la correzione, il sensore sbaglia di solito la durata: lo scarto mediano
        dalla mediana, riportato a una deviazione standard. None finché i confronti sono pochi."""
        if not self.pronta:
            return None
        differenze = np.array([c.differenza_ms for c in self.validi])
        return float(1.4826 * np.median(np.abs(differenze - np.median(differenze))))

    def della_prova(self, prova: str) -> tuple[CampioneTaratura, ...]:
        return tuple(c for c in self.campioni if c.prova == prova)

    def con_prova(self, prova: str, lato: str, campioni: list[CampioneTaratura]) -> Taratura:
        """La taratura con i confronti di un piede di una prova messi al posto di quelli che aveva:
        salvare due volte la stessa prova non li conta due volte."""
        altri = tuple(c for c in self.campioni if (c.prova, c.lato) != (prova, lato))
        return replace(self, campioni=(*altri, *campioni))

    def in_dict(self) -> dict:
        return {
            "formato": "tva.taratura.appoggi",
            "versione": 1,
            "campioni": [
                {
                    "prova": c.prova, "lato": c.lato, "contatto_ms": c.contatto_ms,
                    "segnato_ms": round(c.segnato_ms, 1), "sensore_ms": round(c.sensore_ms, 1),
                    "giorno": c.giorno,
                }
                for c in self.campioni
            ],
        }  # fmt: skip

    @classmethod
    def da_dict(cls, dati: dict) -> Taratura:
        return cls(
            tuple(
                CampioneTaratura(
                    str(c["prova"]), str(c["lato"]), int(c["contatto_ms"]), float(c["segnato_ms"]),
                    float(c["sensore_ms"]), str(c.get("giorno", "")),
                )
                for c in dati.get("campioni", [])
            )
        )  # fmt: skip
