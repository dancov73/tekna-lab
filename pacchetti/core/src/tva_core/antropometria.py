"""Centro di massa con il metodo segmentale (sessione 02, §9).

Ogni segmento ha una frazione della massa corporea e il suo centro a una frazione della
lunghezza dall'origine. Il centro di massa del corpo è la media dei centri dei segmenti pesata
con le masse: non serve la massa dell'atleta.

Modelli, a scelta del coach:
- Dempster, come riportato da Winter (Biomechanics and Motor Control of Human Movement,
  tabella 4.1). Usa i punti del vocabolario: la testa ha il centro al condotto uditivo.
- de Leva (1996), J. Biomech. 29(9):1223-1230, tabella 4, valori per maschi e femmine.
  Busto dal centro delle spalle al centro delle anche; servono anche vertice, angolo della
  mandibola e mano.

Scostamenti dichiarati rispetto alle fonti, dovuti ai punti visibili di lato:
- piede di Dempster fino alla testa del quinto metatarso (la fonte usa il secondo);
- gamba di Dempster fino al malleolo laterale (la fonte usa il mediale);
- piede di de Leva fino alla punta della scarpa (la fonte usa la punta del dito più lungo).

Nella vista laterale le due anche, e le due spalle, si proiettano quasi nello stesso punto (la
rotazione del bacino le separa di pochi centimetri). Perciò:
- il tronco va dalla media delle anche presenti alla media delle spalle presenti;
- coscia e braccio partono dall'anca o dalla spalla del proprio lato, oppure, se quella non è
  stata toccata, da quella dell'altro lato. L'effetto sul centro di massa è di pochi millimetri.
Ginocchi, caviglie, piedi, gomiti e polsi non si sostituiscono mai: un segmento senza punti rende
assente il centro di massa in quel frame. Nessuna stima nascosta.
Il modello è un'ipotesi dichiarata: il centro di massa è al massimo *Dichiarato*, e diventa
*Dedotto* nei frame in cui un punto usato è stato stimato (tap su un punto nascosto).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from tva_core.derivate import RiferimentoTraccia, TracciaPunti
from tva_core.provenienza import ORDINE_DI_FORZA, Provenienza

LATI = ("dx", "sx")


@dataclass(frozen=True)
class Riferimento:
    nomi: tuple[str, ...]
    media: bool = False
    """True: media dei punti presenti. False: il primo presente, nell'ordine dato."""

    def posizione(self, posizioni: dict[str, np.ndarray]) -> np.ndarray | None:
        presenti = [posizioni[n] for n in self.nomi if n in posizioni]
        if not presenti:
            return None
        return np.mean(presenti, axis=0) if self.media else presenti[0]


def punto(*nomi: str) -> Riferimento:
    return Riferimento(nomi)


def media(*nomi: str) -> Riferimento:
    return Riferimento(nomi, media=True)


@dataclass(frozen=True)
class Segmento:
    nome: str
    origine: Riferimento
    fine: Riferimento | None
    """None: il centro del segmento coincide con l'origine."""
    massa: float
    """Frazione della massa corporea."""
    posizione: float
    """Frazione della lunghezza del segmento, dall'origine."""

    @property
    def punti(self) -> set[str]:
        return set(self.origine.nomi) | set(self.fine.nomi if self.fine else ())


@dataclass(frozen=True)
class ModelloAntropometrico:
    id: str
    descrizione: str
    fonte: str
    segmenti: tuple[Segmento, ...]

    @property
    def punti(self) -> set[str]:
        return set().union(*(s.punti for s in self.segmenti))

    @property
    def massa_totale(self) -> float:
        return sum(s.massa for s in self.segmenti)


def _per_lato(nome: str, origine: str, fine: str, massa: float, posizione: float) -> list[Segmento]:
    segmenti = []
    for lato, altro in (("dx", "sx"), ("sx", "dx")):
        # Anca e spalla del lato lontano, se mancano, si proiettano su quelle del lato vicino.
        sostituibile = origine in ("anca", "spalla")
        riferimento = (
            punto(f"{origine} {lato}", f"{origine} {altro}") if sostituibile else punto(f"{origine} {lato}")
        )
        segmenti.append(Segmento(f"{nome} {lato}", riferimento, punto(f"{fine} {lato}"), massa, posizione))
    return segmenti


ANCHE = media("anca dx", "anca sx")
SPALLE = media("spalla dx", "spalla sx")

DEMPSTER_WINTER = ModelloAntropometrico(
    id="dempster-winter",
    descrizione="Dempster, dalle tabelle di Winter",
    fonte="Winter, Biomechanics and Motor Control of Human Movement, tabella 4.1 (Dempster)",
    segmenti=(
        Segmento("testa e collo", media("orecchio dx", "orecchio sx"), None, 0.081, 0.0),
        Segmento("tronco", ANCHE, SPALLE, 0.497, 0.50),
        *_per_lato("braccio", "spalla", "gomito", 0.028, 0.436),
        *_per_lato("avambraccio e mano", "gomito", "polso", 0.022, 0.682),
        *_per_lato("coscia", "anca", "ginocchio", 0.100, 0.433),
        *_per_lato("gamba", "ginocchio", "caviglia", 0.0465, 0.433),
        *_per_lato("piede", "caviglia", "metatarso", 0.0145, 0.50),
    ),
)


def _de_leva(sesso: str, v: dict[str, tuple[float, float]]) -> ModelloAntropometrico:
    """`v`: per segmento, massa in % e posizione del centro in % dall'origine (tabella 4)."""

    def frazioni(nome: str) -> tuple[float, float]:
        massa, posizione = v[nome]
        return massa / 100, posizione / 100

    return ModelloAntropometrico(
        id=f"de-leva-1996-{sesso}",
        descrizione=f"de Leva (1996), {sesso}",
        fonte="de Leva, J. Biomech. 29(9):1223-1230, 1996, tabella 4",
        segmenti=(
            Segmento("testa", punto("vertice"), punto("mandibola"), *frazioni("testa")),
            Segmento("tronco", SPALLE, ANCHE, *frazioni("tronco")),
            *_per_lato("braccio", "spalla", "gomito", *frazioni("braccio")),
            *_per_lato("avambraccio", "gomito", "polso", *frazioni("avambraccio")),
            *_per_lato("mano", "polso", "mano", *frazioni("mano")),
            *_per_lato("coscia", "anca", "ginocchio", *frazioni("coscia")),
            *_per_lato("gamba", "ginocchio", "caviglia", *frazioni("gamba")),
            *_per_lato("piede", "tallone", "punta", *frazioni("piede")),
        ),
    )


# Tabella 4: testa VERT→MIDG, tronco MIDS→MIDH, braccio SJC→EJC, avambraccio EJC→WJC,
# mano WJC→MET3, coscia HJC→KJC, gamba KJC→LMAL, piede HEEL→TTIP.
DE_LEVA_MASCHI = _de_leva(
    "maschi",
    {
        "testa": (6.94, 59.76), "tronco": (43.46, 43.10), "braccio": (2.71, 57.72),
        "avambraccio": (1.62, 45.74), "mano": (0.61, 79.00), "coscia": (14.16, 40.95),
        "gamba": (4.33, 44.59), "piede": (1.37, 44.15),
    },
)  # fmt: skip
DE_LEVA_FEMMINE = _de_leva(
    "femmine",
    {
        "testa": (6.68, 58.94), "tronco": (42.57, 37.82), "braccio": (2.55, 57.54),
        "avambraccio": (1.38, 45.59), "mano": (0.56, 74.74), "coscia": (14.78, 36.12),
        "gamba": (4.81, 44.16), "piede": (1.29, 40.14),
    },
)  # fmt: skip

MODELLI = {m.id: m for m in (DEMPSTER_WINTER, DE_LEVA_MASCHI, DE_LEVA_FEMMINE)}


@dataclass(frozen=True)
class RicettaCentroDiMassa:
    modello: str
    """Id del modello antropometrico."""
    madre: RiferimentoTraccia
    tracce: dict[str, str]
    """Per ogni punto del modello, il nome della traccia di punti che lo fornisce."""

    def __post_init__(self) -> None:
        if self.modello not in MODELLI:
            raise ValueError(f"modello antropometrico sconosciuto: {self.modello}")


def centro_di_massa(
    nome: str, ricetta: RicettaCentroDiMassa, tracce: dict[str, TracciaPunti]
) -> TracciaPunti:
    """Traiettoria del centro di massa. `tracce`: le tracce di punti della sessione, per nome."""
    modello = MODELLI[ricetta.modello]
    disponibili = {
        punto: tracce[nome_traccia]
        for punto, nome_traccia in ricetta.tracce.items()
        if nome_traccia in tracce and punto in modello.punti
    }
    for traccia in disponibili.values():
        if traccia.madre != ricetta.madre:
            raise ValueError("i punti del centro di massa devono venire dallo stesso video")

    # Tutti i frame insieme: per ogni punto, dov'è in ogni frame candidato (e se c'è).
    candidati = np.unique(np.concatenate([t.pts for t in disponibili.values()] or [np.empty(0, np.int64)]))
    n = len(candidati)
    posizioni: dict[str, np.ndarray] = {}
    presenti: dict[str, np.ndarray] = {}
    forza = np.full(n, ORDINE_DI_FORZA.index(Provenienza.DICHIARATO))  # la più debole dei punti usati
    for punto, traccia in disponibili.items():
        if not len(traccia):
            continue
        righe = np.minimum(np.searchsorted(traccia.pts, candidati), len(traccia) - 1)
        presente = traccia.pts[righe] == candidati
        xy = np.zeros((n, 2))
        xy[presente] = traccia.xy[righe[presente]]
        posizioni[punto], presenti[punto] = xy, presente
        forza[presente] = np.maximum(forza[presente], traccia.forze[righe[presente]])

    def posizione(riferimento: Riferimento) -> tuple[np.ndarray, np.ndarray]:
        """La posizione del riferimento in ogni frame, e dove c'è: come `Riferimento.posizione`."""
        somma, quanti = np.zeros((n, 2)), np.zeros(n, dtype=np.int64)
        for nome_punto in riferimento.nomi:
            if nome_punto not in posizioni:
                continue
            # Media: tutti i presenti. Altrimenti il primo presente, nell'ordine dato.
            da_prendere = presenti[nome_punto] if riferimento.media else presenti[nome_punto] & (quanti == 0)
            somma[da_prendere] += posizioni[nome_punto][da_prendere]
            quanti[da_prendere] += 1
        c_e = quanti > 0
        somma[c_e] /= quanti[c_e][:, None]
        return somma, c_e

    # Manca un segmento: dato assente in quel frame.
    somma, completo = np.zeros((n, 2)), np.ones(n, dtype=bool)
    for segmento in modello.segmenti:
        origine, c_e_origine = posizione(segmento.origine)
        fine, c_e_fine = posizione(segmento.fine) if segmento.fine else (origine, c_e_origine)
        completo &= c_e_origine & c_e_fine
        somma += segmento.massa * (origine + segmento.posizione * (fine - origine))
    pts = candidati[completo]
    xy = somma[completo] / modello.massa_totale
    provenienze = tuple(ORDINE_DI_FORZA[i] for i in forza[completo].tolist())

    return TracciaPunti(
        nome=nome,
        madre=ricetta.madre,
        vocabolario=modello.id,
        punto="centro di massa",
        pts=np.asarray(pts, dtype=np.int64),
        xy=np.asarray(xy, dtype=np.float64).reshape(-1, 2),
        provenienze=tuple(provenienze),
        metodi=(modello.id,) * len(pts),
    )
