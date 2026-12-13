"""La pagella della rete: di quanto sbagliano le reti che riconoscono i punti del corpo, sui video del coach.

Il riferimento sono i punti che il coach segna a mano nei **fotogrammi di prova**: scelti a caso e sparsi su
tutta la prova (uno per ogni tratto uguale), non quelli in cui ha corretto la rete. Le correzioni cadono
dove la rete ha sbagliato: misurata lì sembrerebbe peggio di com'è.

Nei fotogrammi di prova si rifanno girare le reti, anche quella in uso (lì i suoi punti li ha sostituiti il
coach), e per ogni punto segnato si misura la distanza fra il punto della rete e il suo: in metri sul piano
calibrato, se c'è la calibrazione, altrimenti in pixel. La pagella dà, per ogni punto e ogni rete, l'errore
medio, quante volte la rete non l'ha trovato e i fotogrammi in cui sbaglia di più. Le reti si confrontano
sugli stessi fotogrammi: quelli in cui hanno girato tutte; gli altri aspettano che girino anche lì.

Non ci sono soglie del giusto e dello sbagliato: la precisione che serve dipende da che cosa si misura. Le
reti si confrontano fra loro, sugli stessi fotogrammi.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise

import numpy as np

PARTI_DEL_CORPO = (
    ("piede", ("punta", "metatarso", "tallone", "caviglia")),
    ("gamba", ("ginocchio", "anca")),
    ("braccio", ("spalla", "gomito", "polso")),
    ("testa", ("orecchio", "vertice")),
)
"""I punti che la rete riconosce, a gruppi, nell'ordine della pagella: dal piede alla testa."""
QUANTI_DI_PROVA = 20
"""I fotogrammi di prova la prima volta."""
QUANTI_IN_PIU = 10
"""Quanti se ne aggiungono ogni volta che si chiede di averne di più."""
PEGGIORI = 3
"""Quanti fotogrammi peggiori si tengono per ogni punto e ogni rete."""

type Punti = Mapping[str, Sequence[float]]
"""Per punto del vocabolario: x, y (e, dalla rete, il voto di fiducia), nel frame codificato."""


def punti_in_ordine() -> list[str]:
    """I punti della pagella nel loro ordine: «punta dx», «punta sx», … «vertice»."""
    nomi = []
    for _, basi in PARTI_DEL_CORPO:
        for base in basi:
            nomi += [base] if base == "vertice" else [f"{base} dx", f"{base} sx"]
    return nomi


def parte_del_corpo(punto: str) -> str:
    """«metatarso dx» → «piede»; un punto che non c'è → «»."""
    base = punto.rsplit(" ", 1)[0] if punto.endswith((" dx", " sx")) else punto
    return next((parte for parte, basi in PARTI_DEL_CORPO if base in basi), "")


def scegli_fotogrammi(
    candidati: Sequence[int],
    quanti: int,
    gia: Sequence[int] = (),
    generatore: np.random.Generator | None = None,
) -> list[int]:
    """`quanti` fotogrammi a caso fra i candidati, sparsi su tutti: i candidati non ancora scelti (`gia`) si
    dividono in `quanti` tratti di pari numero, e da ognuno se ne prende uno a caso. Tutti, se sono meno."""
    liberi = sorted(set(int(c) for c in candidati) - set(int(g) for g in gia))
    if len(liberi) <= quanti:
        return liberi
    caso = generatore or np.random.default_rng()
    confini = np.linspace(0, len(liberi), quanti + 1).round().astype(int)
    return sorted(liberi[int(caso.integers(a, b))] for a, b in pairwise(confini))


@dataclass(frozen=True)
class Scarto:
    """Di quanto la rete sbaglia un punto in un fotogramma di prova."""

    frame: int
    punto: str
    rete: str
    distanza: float
    """In metri sul piano calibrato, oppure in pixel: vedi `Pagella.unita`."""


@dataclass(frozen=True)
class Voce:
    """Un punto, una rete: com'è andata su tutti i fotogrammi di prova in cui il coach ha segnato il punto."""

    punto: str
    rete: str
    media: float | None
    """L'errore medio sui fotogrammi in cui la rete ha trovato il punto; None se non l'ha mai trovato."""
    misurati: int
    """In quanti fotogrammi la rete l'ha trovato."""
    mancati: int
    """In quanti fotogrammi il coach l'ha segnato e la rete no."""
    peggiori: tuple[Scarto, ...]
    """I fotogrammi in cui sbaglia di più, dal peggiore."""


@dataclass(frozen=True)
class Pagella:
    unita: str
    """ "m" se le distanze sono in metri sul piano calibrato, "px" se in pixel."""
    reti: tuple[str, ...]
    punti: tuple[str, ...]
    """I punti segnati dal coach in almeno un fotogramma di prova, nell'ordine della pagella."""
    voci: dict[tuple[str, str], Voce]
    """Per (punto, rete)."""
    fotogrammi: int
    """I fotogrammi di prova in cui il coach ha segnato almeno un punto."""
    confrontati: int
    """Quanti di loro entrano nel confronto: quelli in cui hanno girato tutte le reti."""
    scarti: tuple[Scarto, ...]
    conti: dict[str, int]
    """Per punto, in quanti fotogrammi confrontati il coach l'ha segnato."""

    def voce(self, punto: str, rete: str) -> Voce | None:
        return self.voci.get((punto, rete))

    def segnati(self, punto: str) -> int:
        """In quanti fotogrammi confrontati il coach ha segnato il punto."""
        return self.conti.get(punto, 0)

    def in_tutto(self, rete: str) -> float | None:
        """L'errore medio della rete su tutti i punti di tutti i fotogrammi di prova."""
        suoi = [s.distanza for s in self.scarti if s.rete == rete]
        return float(np.mean(suoi)) if suoi else None

    def mancati(self, rete: str) -> int:
        return sum(v.mancati for (_, r), v in self.voci.items() if r == rete)

    def migliore(self, punto: str) -> str | None:
        """La rete che sbaglia di meno su quel punto, fra quelle che l'hanno perso meno volte: una rete
        che non l'ha trovato in tre fotogrammi non vince perché nei pochi rimasti era precisa."""
        voci = [v for r in self.reti if (v := self.voci.get((punto, r))) is not None and v.media is not None]
        if len(voci) < 2:
            return None
        return min(voci, key=lambda v: (v.mancati, v.media)).rete


def calcola_pagella(
    tuoi: Mapping[int, Punti],
    reti: Mapping[str, Mapping[int, Punti]],
    distanze: Callable[[str, np.ndarray, np.ndarray], np.ndarray] | None = None,
    solo_i_punti: Mapping[str, set[str]] | None = None,
) -> Pagella:
    """La pagella. `tuoi`: per fotogramma di prova, i punti segnati dal coach. `reti`: per rete, per
    fotogramma, i punti che ha trovato (un fotogramma che manca non è stato calcolato). Si confrontano solo
    i fotogrammi in cui hanno girato tutte le reti: una rete non vince perché ha girato su fotogrammi più
    facili. `distanze(punto, a, b)`: la distanza fra le righe di `a` e di `b` (n × 2, pixel) in metri sul
    piano; senza, in pixel. `solo_i_punti`: per le «reti» che stimano solo alcuni punti (lo scheletro,
    solo gli arti), quali: gli altri per loro non ci sono, né misurati né mancati."""
    ordine = {nome: posto for posto, nome in enumerate(punti_in_ordine())}
    scarti: list[Scarto] = []
    voci: dict[tuple[str, str], Voce] = {}
    segnati_qui = {f: [p for p in punti if p in ordine] for f, punti in tuoi.items()}
    marcati = {f for f, punti in segnati_qui.items() if punti}
    comuni = set(marcati)
    for della_rete in reti.values():
        comuni &= set(della_rete)
    if not reti:
        comuni = set()
    segnati = {punto for f in marcati for punto in segnati_qui[f]}
    conti = {punto: sum(1 for f in comuni if punto in segnati_qui[f]) for punto in segnati}
    for nome_rete, della_rete in reti.items():
        for punto in segnati:
            if (
                solo_i_punti is not None
                and nome_rete in solo_i_punti
                and punto not in solo_i_punti[nome_rete]
            ):
                continue
            frame = [f for f in sorted(comuni) if punto in tuoi[f]]
            trovati = [f for f in frame if punto in della_rete[f]]
            suoi: list[Scarto] = []
            if trovati:
                a = np.array([tuoi[f][punto][:2] for f in trovati], dtype=np.float64)
                b = np.array([della_rete[f][punto][:2] for f in trovati], dtype=np.float64)
                lunghezze = np.hypot(*(a - b).T) if distanze is None else np.asarray(distanze(punto, a, b))
                suoi = [
                    Scarto(f, punto, nome_rete, float(d)) for f, d in zip(trovati, lunghezze, strict=True)
                ]
            scarti += suoi
            voci[(punto, nome_rete)] = Voce(
                punto,
                nome_rete,
                float(np.mean([s.distanza for s in suoi])) if suoi else None,
                len(trovati),
                len(frame) - len(trovati),
                tuple(sorted(suoi, key=lambda s: -s.distanza)[:PEGGIORI]),
            )
    return Pagella(
        "px" if distanze is None else "m",
        tuple(reti),
        tuple(sorted(segnati, key=lambda p: ordine[p])),
        voci,
        len(marcati),
        len(comuni),
        tuple(scarti),
        conti,
    )
