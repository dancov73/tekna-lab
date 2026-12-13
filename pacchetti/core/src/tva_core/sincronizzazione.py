"""Sincronizzazione di due camere dalla zona comune (sessione 02, §19).

Due camere che si sovrappongono vedono lo stesso atleta nello stesso istante. Con entrambe
calibrate nelle stesse coordinate della pista (x dalla linea di partenza, y in alto), la stessa
parte del corpo deve trovarsi nello stesso punto: il ritardo tra i due orologi è quello che fa
coincidere le due traiettorie.

Per ogni punto visto da tutte e due si ammette uno scarto costante (la calibrazione di due camere
non coincide mai al centimetro, e un punto fuori dal piano calibrato è visto da angoli opposti).
Ma allora a velocità costante uno scarto in x non si distingue da un ritardo: il tempo lo danno
le parti che accelerano e frenano, come i piedi e l'oscillazione verticale del corpo. Se i punti
si muovono troppo uniformemente, l'incertezza lo dice.

Tra un campione e l'altro della prima camera la traiettoria si interpola in modo lineare, solo per
stimare il ritardo: nessun dato nuovo entra nella sessione.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

PASSO_RICERCA_NS = 250_000
"""La ricerca del ritardo procede a passi di 0,25 ms, poi si affina con una parabola."""


@dataclass(frozen=True)
class RitardoStimato:
    ritardo_ns: float
    """Da aggiungere al tempo della camera B per avere il tempo della camera A nello stesso istante."""
    sigma_ns: float
    campioni: int
    punti: list[str]
    scarti_m: dict[str, tuple[float, float]]
    """Scarto costante di ogni punto (B − A) in x e y: le due calibrazioni nella zona comune."""
    residuo_m: float
    """Scarto quadratico medio dopo l'allineamento."""
    t_centro_b_ns: int
    """Metà della zona comune sull'orologio di B: dove si mette la coppia di tempi."""
    avvisi: list[str] = field(default_factory=list)


type Traiettoria = tuple[np.ndarray, np.ndarray]
"""Tempi locali (ns interi) e posizioni (N × 2, metri nelle coordinate della pista)."""


def _ritardo_iniziale(a: dict[str, Traiettoria], b: dict[str, Traiettoria]) -> float | None:
    """Dal passaggio per la stessa x: dove le due traiettorie orizzontali si sovrappongono."""
    stime = []
    for nome in a:
        (ta, xa), (tb, xb) = (a[nome][0], a[nome][1][:, 0]), (b[nome][0], b[nome][1][:, 0])
        basso, alto = max(xa.min(), xb.min()), min(xa.max(), xb.max())
        if alto <= basso:
            continue
        x = (basso + alto) / 2
        # Il primo passaggio per x in ognuna (l'atleta corre in avanti).
        ia, ib = int(np.argmax(xa >= x)), int(np.argmax(xb >= x))
        if ia and ib:
            stime.append(float(np.interp(x, xa[ia - 1 : ia + 1], ta[ia - 1 : ia + 1]))
                         - float(np.interp(x, xb[ib - 1 : ib + 1], tb[ib - 1 : ib + 1])))  # fmt: skip
    return float(np.median(stime)) if stime else None


def _velocita(t: np.ndarray, p: np.ndarray, semifinestra_ns: float = 20e6) -> np.ndarray:
    """Velocità (m/s) da una retta sui campioni entro ±20 ms: più robusta al rumore delle differenze."""
    velocita = np.zeros_like(p)
    for j in range(len(t)):
        vicini = np.abs(t - t[j]) <= semifinestra_ns
        if vicini.sum() >= 3:
            secondi = (t[vicini] - t[j]) / 1e9
            velocita[j] = np.polyfit(secondi, p[vicini], 1)[0]
    return velocita


def _costo(
    a: dict[str, Traiettoria], b: dict[str, Traiettoria], ritardo: float
) -> tuple[float, int, dict, list[np.ndarray]]:
    """Somma dei quadrati degli scarti (tolto lo scarto costante di ogni punto), campioni usati,
    scarti costanti e tempi di B usati."""
    totale, usati, scarti, tempi = 0.0, 0, {}, []
    for nome in b:
        ta, pa = a[nome]
        tb, pb = b[nome]
        t = tb.astype(np.float64) + ritardo
        dentro = (t >= ta[0]) & (t <= ta[-1])
        if dentro.sum() < 3:
            continue
        # Niente interpolazione attraverso i buchi della prima camera: lì non si sa dove fosse il punto.
        periodo = float(np.median(np.diff(ta)))
        destra = np.clip(np.searchsorted(ta, t[dentro]), 1, len(ta) - 1)
        vicini = (ta[destra] - ta[destra - 1]) <= 2.5 * periodo
        if vicini.sum() < 3:
            continue
        tt = t[dentro][vicini]
        interpolata = np.column_stack([np.interp(tt, ta, pa[:, 0]), np.interp(tt, ta, pa[:, 1])])
        differenze = pb[dentro][vicini] - interpolata
        scarto = differenze.mean(axis=0)
        totale += float(np.sum((differenze - scarto) ** 2))
        usati += len(tt)
        scarti[nome] = (float(scarto[0]), float(scarto[1]))
        tempi.append(tb[dentro][vicini])
    return totale, usati, scarti, tempi


def stima_ritardo(
    a: dict[str, Traiettoria],
    b: dict[str, Traiettoria],
    ritardo_iniziale_ns: float | None = None,
    semiampiezza_ns: float = 0.1e9,
) -> RitardoStimato:
    """Il ritardo tra l'orologio di B e quello di A dai punti visti da entrambe nella zona comune."""
    comuni = sorted(n for n in set(a) & set(b) if len(a[n][0]) >= 4 and len(b[n][0]) >= 4)
    if not comuni:
        raise ValueError("nessun punto seguito in tutte e due le camere")
    a = {n: (np.asarray(a[n][0], np.int64), np.asarray(a[n][1], np.float64)) for n in comuni}
    b = {n: (np.asarray(b[n][0], np.int64), np.asarray(b[n][1], np.float64)) for n in comuni}
    centro = ritardo_iniziale_ns if ritardo_iniziale_ns is not None else _ritardo_iniziale(a, b)
    if centro is None:
        raise ValueError("le due camere non vedono gli stessi punti nella stessa zona della pista")

    ritardi = centro + np.arange(-semiampiezza_ns, semiampiezza_ns + 1, PASSO_RICERCA_NS)
    # Il costo si confronta per grado di libertà (campioni meno scarti costanti stimati): con pochi
    # campioni sovrapposti lo scarto costante assorbe quasi tutto e il costo sembrerebbe piccolo.
    costi = []
    for ritardo in ritardi:
        costo, usati, scarti, _ = _costo(a, b, float(ritardo))
        liberi = 2 * usati - 2 * len(scarti)
        costi.append(costo / liberi if usati >= 10 and liberi > 0 else np.inf)
    costi = np.asarray(costi)
    if not np.isfinite(costi).any():
        raise ValueError("troppo pochi campioni nella zona comune")
    migliore = int(np.nanargmin(np.where(np.isfinite(costi), costi, np.nan)))
    avvisi = []
    if migliore in (0, len(ritardi) - 1):
        avvisi.append("il ritardo migliore è al bordo della ricerca: controlla punti e calibrazioni")

    # Affinamento con una parabola sulla somma dei quadrati (non normalizzata) attorno al minimo.
    passo = PASSO_RICERCA_NS
    ritardo = float(ritardi[migliore])
    tre = [_costo(a, b, ritardo + d * passo)[0] for d in (-1, 0, 1)]
    curvatura = (tre[0] - 2 * tre[1] + tre[2]) / passo**2
    if curvatura > 0:
        ritardo -= passo * 0.5 * (tre[2] - tre[0]) / (tre[0] - 2 * tre[1] + tre[2])
    costo, usati, scarti, tempi_usati = _costo(a, b, ritardo)
    liberi = 2 * usati - 2 * len(scarti) - 1
    varianza = costo / max(liberi, 1)
    # Incertezza linearizzata: un ritardo sposta ogni campione della sua velocità. Con lo scarto
    # costante libero conta solo quanto la velocità varia nella zona comune: a velocità costante
    # l'informazione sul ritardo è nulla, e l'incertezza lo dice.
    informazione = 0.0
    for nome, tempi in zip(scarti, tempi_usati, strict=True):
        ta, pa = a[nome]
        velocita = _velocita(ta, pa)
        t = tempi.astype(np.float64) + ritardo
        v = np.column_stack([np.interp(t, ta, velocita[:, 0]), np.interp(t, ta, velocita[:, 1])])
        informazione += float(np.sum((v - v.mean(axis=0)) ** 2))
    sigma = float(np.sqrt(varianza / informazione) * 1e9) if informazione > 0 else float("inf")
    if usati < 20:
        avvisi.append(f"solo {usati} campioni nella zona comune: tocca o segui più frame, o più punti")
    if sigma > 2e6:
        avvisi.append(
            "ritardo poco definito: i punti si muovono troppo uniformemente. Aggiungi un piede, una "
            "caviglia o un marker sulla gamba, che accelerano e frenano"
        )
    for nome, (sx, sy) in scarti.items():
        if np.hypot(sx, sy) > 0.05:
            avvisi.append(
                f"«{nome}»: le due camere lo vedono a {np.hypot(sx, sy) * 100:.0f} cm di distanza "
                "(calibrazioni diverse, o punto fuori dal piano visto da angoli opposti)"
            )
    tempi_b = np.concatenate(tempi_usati) if tempi_usati else np.array([0])
    return RitardoStimato(
        ritardo, sigma, usati, sorted(scarti), scarti, float(np.sqrt(costo / max(usati, 1))),
        int(np.median(tempi_b)), avvisi,
    )  # fmt: skip
