"""Forze dal centro di massa: la forza media di ogni appoggio (sessione 02, §15).

Sul corpo agiscono solo il peso, la forza del terreno e l'aria: F_terreno = m·(a_cm + g) + aria.
Derivare due volte la posizione amplifica troppo il rumore, quindi si usa l'impulso:
- in volo il centro di massa è un proiettile, con accelerazione nota (g in basso, l'aria in
  avanti): una retta più la parabola nota, stimata sui frame di volo, dà la velocità esatta
  al contatto e allo stacco;
- tra il volo prima e il volo dopo di un appoggio, la variazione di velocità è l'impulso
  dell'appoggio; diviso per il tempo di contatto dà la forza media, orizzontale e verticale.

I frame di contatto non servono. L'impulso non dipende da dove cade il contatto dentro il frame
(la parabola si allunga di quanto si accorcia l'appoggio), la forza media sì: eredita
l'incertezza del tempo di contatto, fino a un frame per estremo.

Convenzioni degli eventi: "contatto" nel primo frame con il piede a terra, "stacco" nel primo
frame con il piede in aria. Coordinate nel piano di moto calibrato: x in avanti, y in alto (m).
Valgono anche i momenti chiave che lo dicono nel nome ("contatto sx 2", "primo appoggio sx"):
vedi `etichetta_standard`.

Controllo incorporato: nei voli con almeno 4 frame si stima anche g, che deve tornare 9,81 m/s².
Se non torna, sono sbagliati la scala della calibrazione o i punti del corpo.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import pairwise
from typing import Any

import numpy as np

from tva_core.provenienza import Provenienza

G = 9.81
RHO_ARIA = 1.2
"""kg/m³, aria a circa 20 °C al livello del mare."""
CD = 0.9
"""Coefficiente di resistenza di un corridore (Arsac e Locatelli 2002, come in Samozino et al. 2016)."""
TOLLERANZA_G = 0.03
"""Scarto relativo di g oltre il quale, se anche statisticamente chiaro, si avvisa."""


def area_frontale(statura_m: float, massa_kg: float) -> float:
    """Area frontale del corpo (m²): superficie corporea di DuBois per 0,266 (Arsac e Locatelli 2002)."""
    return 0.2025 * statura_m**0.725 * massa_kg**0.425 * 0.266


def resistenza_aria(velocita: float, statura_m: float, massa_kg: float, vento: float = 0.0) -> float:
    """Forza dell'aria (N) contro il corridore, positiva all'indietro. Vento positivo a favore."""
    relativa = velocita - vento
    return 0.5 * RHO_ARIA * CD * area_frontale(statura_m, massa_kg) * relativa * abs(relativa)


@dataclass(frozen=True)
class Volo:
    stacco: Any
    """Dove è stato segnato lo stacco che apre il volo (il primo frame in aria)."""
    contatto: Any
    """Dove è stato segnato il contatto che lo chiude (il primo frame di nuovo a terra)."""
    punti: int
    """Frame di volo con il centro di massa."""
    g_stimata: float | None = None
    sigma_g: float | None = None


@dataclass(frozen=True)
class Appoggio:
    lato: str
    contatto: Any
    """Dove è stato segnato il contatto: il frame, o camera e frame."""
    stacco: Any
    durata_s: float
    impulso_avanti_ns: float
    impulso_verticale_ns: float
    forza_avanti_n: float
    forza_verticale_n: float
    incertezza_avanti_n: float | None
    incertezza_verticale_n: float | None
    velocita_prima: tuple[float, float]
    velocita_dopo: tuple[float, float]
    aria_n: float
    """Resistenza media dell'aria durante l'appoggio, già compresa nella forza in avanti."""
    massa_kg: float
    t_contatto_s: float = 0.0
    t_stacco_s: float = 0.0
    """Istanti stimati del contatto e dello stacco, sul tempo dell'analisi."""

    @property
    def risultante_n(self) -> float:
        return float(np.hypot(self.forza_avanti_n, self.forza_verticale_n))

    @property
    def angolo_gradi(self) -> float:
        """Inclinazione della forza dalla verticale: positiva se spinge in avanti."""
        return float(np.degrees(np.arctan2(self.forza_avanti_n, self.forza_verticale_n)))

    @property
    def rapporto_forze(self) -> float:
        """Quota orizzontale della forza (RF di Morin): forza in avanti sulla risultante."""
        return self.forza_avanti_n / self.risultante_n

    @property
    def in_pesi_corporei(self) -> float:
        return self.risultante_n / (self.massa_kg * G)


@dataclass(frozen=True)
class Forze:
    appoggi: list[Appoggio]
    voli: list[Volo]
    massa_kg: float
    g_misurata: float | None = None
    sigma_g: float | None = None
    sigma_posizione_m: float | None = None
    """Scarto dei punti di volo dalla parabola: il rumore del centro di massa."""
    avvisi: list[str] = field(default_factory=list)
    provenienza: Provenienza = Provenienza.DEDOTTO
    metodo: str = (
        "impulso di ogni appoggio dalla velocità del centro di massa nei voli prima e dopo "
        "(parabola con g nota), diviso per il tempo di contatto"
    )


@dataclass(frozen=True)
class EventoNelTempo:
    """Un contatto o uno stacco sul tempo dell'analisi, da qualunque camera sia stato segnato."""

    istante_s: float
    """Stima dell'istante: metà tra l'ultimo frame prima dell'evento e il primo frame dopo."""
    etichetta: str
    periodo_s: float
    """Periodo di frame della camera che l'ha visto: l'istante vero cade dentro quel periodo."""
    chiave: Any = None
    """Dove è stato segnato (un frame, o camera e frame): torna negli appoggi e nei voli."""
    descrizione: str = ""
    """Per gli avvisi, per esempio "al frame 27"."""

    @property
    def dove(self) -> str:
        return self.descrizione or f"a {self.istante_s * 1000:.0f} ms"


TIPI_EVENTO = {"contatto": "contatto", "appoggio": "contatto", "stacco": "stacco"}
LATI_EVENTO = {"dx": "dx", "destro": "dx", "destra": "dx", "sx": "sx", "sinistro": "sx", "sinistra": "sx"}
ORDINALI = ("primo", "secondo", "terzo", "quarto", "quinto", "sesto", "settimo", "ottavo", "nono", "decimo")
PAROLE_DI_CONTORNO = frozenset(
    [
        *ORDINALI,
        *(o[:-1] + "a" for o in ORDINALI),
        "ultimo",
        "ultima",
        "piede",
        "del",
        "dello",
        "di",
        "n",
        "nr",
    ]
)
"""Parole che possono accompagnare tipo e lato senza cambiare il senso: "primo appoggio sx"."""


@lru_cache(maxsize=4096)
def etichetta_standard(etichetta: str) -> str:
    """ "contatto dx", "stacco sx"… anche da un momento chiave che lo dice nel nome, con un numero o un
    ordinale ("contatto sx 2", "primo appoggio sx", "Stacco destro"); altrimenti l'etichetta com'è.
    Un nome con altre parole ("massima flessione in appoggio sx") resta un momento chiave."""
    parole = re.findall(r"[^\W_]+", etichetta.lower())
    tipi = [TIPI_EVENTO[p] for p in parole if p in TIPI_EVENTO]
    lati = [LATI_EVENTO[p] for p in parole if p in LATI_EVENTO]
    altre = [p for p in parole if p not in TIPI_EVENTO and p not in LATI_EVENTO]
    if len(tipi) == 1 and len(lati) == 1 and all(p.isdigit() or p in PAROLE_DI_CONTORNO for p in altre):
        return f"{tipi[0]} {lati[0]}"
    return etichetta


def _tipo(evento: EventoNelTempo) -> str:
    return etichetta_standard(evento.etichetta).split()[0]


def appoggi_da_eventi(
    eventi: Sequence[EventoNelTempo], avvisi: list[str] | None = None
) -> list[tuple[str, EventoNelTempo, EventoNelTempo]]:
    """(lato, contatto, stacco) dagli eventi, in ordine di contatto."""
    avvisi = [] if avvisi is None else avvisi
    risultato = []
    confini = [e for e in eventi if _tipo(e) in ("contatto", "stacco")]
    ultimo = max((e.istante_s for e in confini), default=None)
    for lato in ("dx", "sx"):
        contatti, stacchi = (
            sorted((e for e in eventi if etichetta_standard(e.etichetta) == f"{tipo} {lato}"),
                   key=lambda e: e.istante_s)
            for tipo in ("contatto", "stacco")
        )  # fmt: skip
        for n, contatto in enumerate(contatti):
            prossimo = contatti[n + 1].istante_s if n + 1 < len(contatti) else None
            dopo = [
                s for s in stacchi
                if s.istante_s > contatto.istante_s and (prossimo is None or s.istante_s <= prossimo)
            ]  # fmt: skip
            if dopo:
                risultato.append((lato, contatto, dopo[0]))
            elif (
                contatto.istante_s != ultimo
            ):  # l'ultimo contatto chiude il volo prima: lo stacco può mancare
                avvisi.append(f"contatto {lato} {contatto.dove} senza stacco")
    return sorted(risultato, key=lambda a: a[1].istante_s)


def _stima_retta(t: np.ndarray, valori: np.ndarray, tau: float) -> tuple[float, float, np.ndarray]:
    """Retta valori = a + b·(t − tau) ai minimi quadrati: b, fattore di varianza di b, residui."""
    progetto = np.column_stack([np.ones_like(t), t - tau])
    coefficienti, *_ = np.linalg.lstsq(progetto, valori, rcond=None)
    fattore = float(np.linalg.inv(progetto.T @ progetto)[1, 1])
    return float(coefficienti[1]), fattore, valori - progetto @ coefficienti


def stima_forze(
    tempi_s: np.ndarray,
    frame: np.ndarray,
    xy_m: np.ndarray,
    eventi: Sequence[tuple[int, str]],
    massa_kg: float,
    statura_m: float | None = None,
) -> Forze:
    """Forze medie di ogni appoggio in un video.

    `tempi_s`: tempo di ogni frame del video; `frame`: frame in cui c'è il centro di massa;
    `xy_m`: la sua posizione (in avanti, in alto) nel piano di moto; `eventi`: (frame, etichetta).
    """
    tempi_s = np.asarray(tempi_s, dtype=np.float64)
    periodo = float(np.median(np.diff(tempi_s))) if len(tempi_s) > 1 else 0.0

    def istante(indice: int) -> float:
        # L'evento cade tra l'ultimo frame prima e il primo frame dopo: si prende il punto medio.
        return float(tempi_s[indice - 1] + tempi_s[indice]) / 2 if indice > 0 else float(tempi_s[0])

    nel_tempo = [
        EventoNelTempo(istante(i), etichetta, periodo, i, f"al frame {i + 1}") for i, etichetta in set(eventi)
    ]
    return stima_forze_nel_tempo(
        tempi_s[np.asarray(frame, dtype=np.int64)], xy_m, nel_tempo, massa_kg, statura_m
    )


def stima_forze_nel_tempo(
    tempi_s: np.ndarray,
    xy_m: np.ndarray,
    eventi: Sequence[EventoNelTempo],
    massa_kg: float,
    statura_m: float | None = None,
) -> Forze:
    """Forze medie di ogni appoggio da campioni del centro di massa ed eventi sullo stesso tempo.

    I campioni e gli eventi possono venire da più camere sincronizzate: conta solo il tempo.
    """
    tempi_s = np.asarray(tempi_s, dtype=np.float64)
    xy_m = np.asarray(xy_m, dtype=np.float64).reshape(-1, 2)
    ordine = np.argsort(tempi_s, kind="stable")
    tempi_s, xy_m = tempi_s[ordine], xy_m[ordine]
    avvisi: list[str] = []
    appoggi = appoggi_da_eventi(eventi, avvisi)
    if statura_m is None:
        avvisi.append("senza statura la resistenza dell'aria è trascurata (circa 25 N a 10 m/s)")
    if len(tempi_s) > 1 and xy_m[-1, 0] < xy_m[0, 0]:
        avvisi.append("il centro di massa va verso x negative: il piano di moto va calibrato con x in avanti")

    # Voli: da uno stacco (di un piede qualsiasi) al contatto successivo. Il primo e l'ultimo
    # appoggio hanno bisogno dello stacco prima e del contatto dopo, anche dell'altro piede.
    confini = sorted((e for e in eventi if _tipo(e) in ("contatto", "stacco")), key=lambda e: e.istante_s)
    voli: list[tuple[EventoNelTempo, EventoNelTempo, np.ndarray]] = []
    for inizio, fine in pairwise(confini):
        if _tipo(inizio) == "stacco" and _tipo(fine) == "contatto":
            dentro = np.flatnonzero((tempi_s >= inizio.istante_s) & (tempi_s < fine.istante_s))
            voli.append((inizio, fine, dentro))
        elif _tipo(inizio) == "contatto" and _tipo(fine) == "contatto" and fine.istante_s > inizio.istante_s:
            avvisi.append(f"due contatti di fila, {inizio.dove} e {fine.dove}: manca uno stacco")

    def aria(vx: float) -> float:
        return 0.0 if statura_m is None else resistenza_aria(vx, statura_m, massa_kg)

    def velocita(righe: np.ndarray, tau: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Velocità (vx, vy) al tempo tau, fattori di varianza e residui, con l'accelerazione nota."""
        t = tempi_s[righe]
        x, y = xy_m[righe, 0], xy_m[righe, 1]
        vx_grezza, *_ = _stima_retta(t, x, tau)
        ax = -aria(vx_grezza) / massa_kg
        vx, fx, rx = _stima_retta(t, x - 0.5 * ax * (t - tau) ** 2, tau)
        vy, fy, ry = _stima_retta(t, y + 0.5 * G * (t - tau) ** 2, tau)
        return np.array([vx, vy]), np.array([fx, fy]), np.concatenate([rx, ry])

    # Rumore del centro di massa: scarti dalle parabole dei voli con almeno 3 campioni.
    somma, gradi = 0.0, 0
    for _, _, righe in voli:
        if len(righe) >= 3:
            _, _, residui = velocita(righe, float(tempi_s[righe[0]]))
            somma += float(residui @ residui)
            gradi += 2 * (len(righe) - 2)
    sigma = float(np.sqrt(somma / gradi)) if gradi else None
    if sigma is None and voli:
        avvisi.append("incertezza dei punti non stimabile: servono almeno 3 frame con il corpo in un volo")

    risultati = []
    for lato, contatto, stacco in appoggi:
        prima = next((r for _, c, r in voli if c is contatto), None)
        dopo = next((r for s, _, r in voli if s is stacco), None)
        if prima is None or dopo is None:
            avvisi.append(
                f"appoggio {lato} {contatto.dove}: segna lo stacco prima e il contatto dopo "
                "(anche dell'altro piede), che delimitano i voli"
            )
            continue
        if len(prima) < 2 or len(dopo) < 2:
            avvisi.append(
                f"appoggio {lato} {contatto.dove}: servono almeno 2 frame con il corpo "
                "nel volo prima e nel volo dopo"
            )
            continue
        t_tocco, t_stacco = contatto.istante_s, stacco.istante_s
        durata = t_stacco - t_tocco
        v1, f1, _ = velocita(prima, t_tocco)
        v2, f2, _ = velocita(dopo, t_stacco)
        resistenza = aria(0.5 * (v1[0] + v2[0]))
        impulso = massa_kg * (v2 - v1) + np.array([resistenza, massa_kg * G]) * durata
        forza = impulso / durata
        # Ogni estremo è uniforme dentro il periodo di frame della sua camera.
        sigma_t = np.hypot(contatto.periodo_s, stacco.periodo_s) / np.sqrt(12)
        incertezze: list[float | None] = []
        for asse in (0, 1):
            tempo = (forza[asse] * sigma_t / durata) ** 2
            punti = 0.0 if sigma is None else (massa_kg / durata) ** 2 * sigma**2 * (f1[asse] + f2[asse])
            incertezze.append(float(np.sqrt(tempo + punti)) if sigma is not None else None)
        risultati.append(
            Appoggio(
                lato,
                contatto.chiave,
                stacco.chiave,
                durata,
                float(impulso[0]),
                float(impulso[1]),
                float(forza[0]),
                float(forza[1]),
                incertezze[0],
                incertezze[1],
                (float(v1[0]), float(v1[1])),
                (float(v2[0]), float(v2[1])),
                resistenza,
                massa_kg,
                t_tocco,
                t_stacco,
            )
        )

    # Controllo di g: parabola libera nei voli con almeno 4 campioni.
    elenco_voli, stime = [], []
    for stacco, contatto, righe in voli:
        g_volo = sigma_g = None
        if len(righe) >= 4 and sigma is not None:
            t = tempi_s[righe] - tempi_s[righe].mean()
            progetto = np.column_stack([np.ones_like(t), t, t**2])
            coefficienti, *_ = np.linalg.lstsq(progetto, xy_m[righe, 1], rcond=None)
            g_volo = -2 * float(coefficienti[2])
            sigma_g = 2 * sigma * float(np.sqrt(np.linalg.inv(progetto.T @ progetto)[2, 2]))
            stime.append((g_volo, sigma_g))
        elenco_voli.append(Volo(stacco.chiave, contatto.chiave, len(righe), g_volo, sigma_g))
    g_misurata = sigma_media = None
    if stime:
        pesi = np.array([1 / s**2 for _, s in stime])
        g_misurata = float(np.sum(pesi * np.array([g for g, _ in stime])) / pesi.sum())
        sigma_media = float(1 / np.sqrt(pesi.sum()))
        scarto = abs(g_misurata - G)
        if scarto > 2 * sigma_media and scarto > TOLLERANZA_G * G:
            avvisi.append(
                f"in volo g risulta {g_misurata:.2f} ± {sigma_media:.2f} m/s² invece di {G}: "
                "controlla la calibrazione (scala, atleta nel piano) e i punti del corpo"
            )
    return Forze(risultati, elenco_voli, massa_kg, g_misurata, sigma_media, sigma, avvisi)
