"""Velocità e accelerazione di un punto dal suo movimento nel video.

Le posizioni di un punto (segnate a mano, seguite o riconosciute dalla rete) tremano di qualche
millimetro da un fotogramma all'altro, e derivarle amplifica il tremolio: poco la velocità, moltissimo
l'accelerazione (con 4 mm di errore a 240 fotogrammi al secondo, decine di g). Prima di derivare si
liscia, come si fa in biomeccanica (Winter, *Biomechanics and Motor Control of Human Movement*):

- **il filtro** è il passa-basso di Butterworth del secondo ordine passato avanti e indietro, a fase
  zero (`tva_core.filtri`). Passato due volte taglia più in basso di quanto gli si chiede: il guadagno
  scende a 1/√2 a 0,802 volte il taglio, perché (f/fc)⁴ = √2 − 1. Qui il taglio si corregge, sulla
  frequenza già deformata dalla trasformata bilineare, così quello dichiarato è quello vero;
- **il taglio** si sceglie sui dati con l'analisi dei residui: lo scarto fra i dati e i dati lisciati,
  al variare del taglio. Dove c'è solo rumore (le frequenze alte) lo scarto scende in linea retta;
  la retta prolungata fino a zero dice quant'è il rumore, e il taglio buono è quello che toglie proprio
  quel tanto. Lo scarto si calcola dallo spettro, una volta per tutti i tagli;
- **le derivate** sono alle differenze centrate, sui tempi veri dei fotogrammi.

Quello che esce è buono per i movimenti lenti rispetto al taglio: il tronco, il centro di massa,
l'oscillazione di gambe e braccia. Gli impatti, che durano pochi millisecondi, spariscono: per quelli
serve il sensore. I buchi restano buchi: ogni tratto di fotogrammi consecutivi si tratta per conto suo.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from tva_core.filtri import BUCO_PERIODI, TAGLIO_MASSIMO, passa_basso_a_fase_zero

FATTORE_DOPPIO_PASSAGGIO = (math.sqrt(2) - 1) ** 0.25
"""0,802: dove arriva a −3 dB il filtro del secondo ordine passato due volte, rispetto al suo taglio."""
TAGLIO_MINIMO_HZ = 3.0
"""Sotto, il taglio scelto dai residui non si accetta: si perderebbe il movimento stesso."""
CODA_DEI_RESIDUI = (0.25, TAGLIO_MASSIMO)
"""Fra queste frazioni della frequenza dei campioni si suppone che ci sia solo rumore."""
CAMPIONI_PER_I_RESIDUI = 64
"""Un tratto più corto non basta a distinguere il rumore dal movimento: il taglio non si stima."""


def frequenza_dei_campioni(tempi_ns: np.ndarray) -> float | None:
    """La frequenza (Hz) dal periodo mediano; None con meno di due tempi distinti."""
    intervalli = np.diff(np.asarray(tempi_ns, dtype=np.int64))
    positivi = intervalli[intervalli > 0]
    return 1e9 / float(np.median(positivi)) if len(positivi) else None


def taglio_corretto(taglio_hz: float, frequenza_hz: float) -> float:
    """Il taglio da chiedere al filtro a fase zero perché, passato due volte, tagli a `taglio_hz`."""
    deformato = math.tan(math.pi * taglio_hz / frequenza_hz) / FATTORE_DOPPIO_PASSAGGIO
    return math.atan(deformato) * frequenza_hz / math.pi


def _tratti(tempi_ns: np.ndarray, validi: np.ndarray) -> list[tuple[int, int]]:
    """I tratti [inizio, fine) di campioni validi e consecutivi (senza buchi nei tempi)."""
    n = len(tempi_ns)
    if n == 0:
        return []
    intervalli = np.diff(tempi_ns)
    positivi = intervalli[intervalli > 0]
    periodo = float(np.median(positivi)) if len(positivi) else 0.0
    rotture = (intervalli > BUCO_PERIODI * periodo) | ~validi[1:] | ~validi[:-1]
    inizi = np.concatenate([[0], np.flatnonzero(rotture) + 1])
    fini = np.concatenate([inizi[1:], [n]])
    return [(int(i), int(f)) for i, f in zip(inizi, fini, strict=True) if validi[i:f].all()]


def liscia(tempi_ns: np.ndarray, valori: np.ndarray, taglio_hz: float) -> np.ndarray:
    """I valori (campioni × colonne) lisciati a `taglio_hz` vero, a fase zero. Con il taglio troppo
    vicino alla metà della frequenza dei campioni restano come sono."""
    frequenza = frequenza_dei_campioni(tempi_ns)
    valori = np.asarray(valori, dtype=np.float64)
    if frequenza is None or taglio_hz <= 0 or taglio_hz >= TAGLIO_MASSIMO * frequenza:
        return valori.copy()
    richiesto = min(taglio_corretto(taglio_hz, frequenza), TAGLIO_MASSIMO * frequenza)
    return passa_basso_a_fase_zero(tempi_ns, valori, richiesto)


def taglio_dai_residui(tempi_ns: np.ndarray, valori: np.ndarray) -> float | None:
    """Il taglio (Hz) scelto con l'analisi dei residui di Winter; None se i dati non bastano (tratti
    corti, frequenza troppo bassa) o se di rumore non ce n'è."""
    tempi_ns = np.asarray(tempi_ns, dtype=np.int64)
    frequenza = frequenza_dei_campioni(tempi_ns)
    if frequenza is None:
        return None
    valori = np.asarray(valori, dtype=np.float64).reshape(len(tempi_ns), -1)
    tagli = np.arange(1.0, TAGLIO_MASSIMO * frequenza + 1e-9, max(0.5, frequenza / 240))
    coda = (tagli >= CODA_DEI_RESIDUI[0] * frequenza) & (tagli <= CODA_DEI_RESIDUI[1] * frequenza)
    if coda.sum() < 4:
        return None
    deformati = np.tan(np.pi * tagli / frequenza)
    quadrati, campioni = np.zeros(len(tagli)), 0
    for inizio, fine in _tratti(tempi_ns, np.all(np.isfinite(valori), axis=1)):
        n = fine - inizio
        if n < CAMPIONI_PER_I_RESIDUI:
            continue
        pezzo = valori[inizio:fine]
        # Senza la retta fra il primo e l'ultimo campione il pezzo comincia e finisce a zero, come
        # vuole lo spettro; al filtro una retta passa intera, e ai residui non cambia niente.
        pezzo = pezzo - np.linspace(pezzo[0], pezzo[-1], n)
        potenza = (np.abs(np.fft.rfft(pezzo, axis=0)) ** 2).sum(axis=1)
        potenza[1:] *= 2
        if n % 2 == 0:
            potenza[-1] /= 2
        frequenze = np.fft.rfftfreq(n, 1 / frequenza)
        rapporto = (
            np.tan(np.minimum(np.pi * frequenze / frequenza, np.pi / 2 - 1e-9))[None, :] / deformati[:, None]
        )
        guadagno = 1 / (1 + (math.sqrt(2) - 1) * rapporto**4)
        quadrati += ((1 - guadagno) ** 2 * potenza[None, :]).sum(axis=1) / n
        campioni += n
    if not campioni:
        return None
    residui = np.sqrt(quadrati / campioni)
    pendenza, rumore = np.polyfit(tagli[coda], residui[coda], 1)
    if rumore <= 0 or pendenza >= 0:
        return None
    sotto = np.flatnonzero(residui <= rumore)
    if not len(sotto):
        return None
    scelto = float(tagli[sotto[0]])
    return round(float(np.clip(scelto, TAGLIO_MINIMO_HZ, CODA_DEI_RESIDUI[0] * frequenza)), 1)


@dataclass(frozen=True)
class Moto:
    """Il movimento di un punto: per ogni campione posizione lisciata, velocità e accelerazione
    (campioni × 2, nelle unità delle posizioni al secondo e al secondo quadrato). NaN dove non si
    possono calcolare: ai bordi di un tratto e nei tratti troppo corti."""

    posizione: np.ndarray
    velocita: np.ndarray
    accelerazione: np.ndarray
    taglio_hz: float | None
    """Il taglio usato per lisciare; None se i dati sono rimasti com'erano."""


def moto(tempi_ns: np.ndarray, posizioni: np.ndarray, taglio_hz: float | None = None) -> Moto:
    """Il movimento dalle posizioni (campioni × 2). `taglio_hz`: il taglio del filtro; None: scelto
    dai residui, e se non si può stimare i dati non si lisciano."""
    tempi_ns = np.asarray(tempi_ns, dtype=np.int64)
    posizioni = np.asarray(posizioni, dtype=np.float64).reshape(len(tempi_ns), 2)
    if taglio_hz is None:
        taglio_hz = taglio_dai_residui(tempi_ns, posizioni)
    frequenza = frequenza_dei_campioni(tempi_ns)
    if taglio_hz is not None and (frequenza is None or taglio_hz >= TAGLIO_MASSIMO * frequenza):
        taglio_hz = None
    lisce = posizioni if taglio_hz is None else liscia(tempi_ns, posizioni, taglio_hz)
    velocita = np.full_like(lisce, np.nan)
    accelerazione = np.full_like(lisce, np.nan)
    secondi = tempi_ns / 1e9
    for inizio, fine in _tratti(tempi_ns, np.all(np.isfinite(lisce), axis=1)):
        if fine - inizio < 2:
            continue
        t, x = secondi[inizio:fine], lisce[inizio:fine]
        velocita[inizio:fine] = np.gradient(x, t, axis=0)
        if fine - inizio >= 3:
            prima, dopo = (t[1:-1] - t[:-2])[:, None], (t[2:] - t[1:-1])[:, None]
            accelerazione[inizio + 1 : fine - 1] = (
                2 * ((x[2:] - x[1:-1]) / dopo - (x[1:-1] - x[:-2]) / prima) / (prima + dopo)
            )
    return Moto(lisce, velocita, accelerazione, taglio_hz)
