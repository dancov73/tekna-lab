"""Filtri per guardare i segnali: un passa-basso a fase zero, che toglie le oscillazioni senza ritardare.

È un Butterworth del secondo ordine applicato in avanti e poi all'indietro: il ritardo dell'andata si
annulla con quello del ritorno, e un picco resta dov'è (più basso e più largo). Serve per le curve da
guardare e per le grandezze lente; mai per gli istanti degli impatti, che durano 1-2 campioni a 200 Hz:
il rilevamento usa sempre i dati grezzi.

Il filtro presuppone campioni a passo costante: si applica a pezzi, tra un buco e l'altro (campioni
persi, o valori mancanti), e i buchi restano buchi. Con la frequenza di taglio oltre il 40% della
frequenza dei campioni (vicino a Nyquist) un pezzo resta com'è.
"""

from __future__ import annotations

import math

import numpy as np

BUCO_PERIODI = 1.5
"""Un intervallo più lungo di 1,5 periodi è un buco: lì il filtro si ferma e riparte."""
TAGLIO_MASSIMO = 0.4
"""Il taglio non può superare il 40% della frequenza dei campioni."""


def _coefficienti(taglio_hz: float, frequenza_hz: float) -> tuple[np.ndarray, np.ndarray]:
    """Butterworth del secondo ordine (Q = 1/√2), trasformata bilineare."""
    w0 = 2 * math.pi * taglio_hz / frequenza_hz
    alfa = math.sin(w0) / math.sqrt(2)
    coseno = math.cos(w0)
    b = np.array([(1 - coseno) / 2, 1 - coseno, (1 - coseno) / 2])
    a = np.array([1 + alfa, -2 * coseno, 1 - alfa])
    return b / a[0], a / a[0]


def _in_avanti(x: np.ndarray, b: np.ndarray, a: np.ndarray) -> np.ndarray:
    """Il filtro su ogni colonna, partendo dal primo valore come se fosse costante da sempre."""
    y = np.empty_like(x)
    x1 = x2 = x[0]
    y1 = y2 = x[0]  # guadagno 1 in continua: a regime l'uscita è uguale all'ingresso
    for n in range(len(x)):
        y[n] = b[0] * x[n] + b[1] * x1 + b[2] * x2 - a[1] * y1 - a[2] * y2
        x2, x1 = x1, x[n]
        y2, y1 = y1, y[n]
    return y


def _pezzo(x: np.ndarray, b: np.ndarray, a: np.ndarray, coda: int) -> np.ndarray:
    """Avanti e indietro, con i bordi allungati per riflessione dispari (niente gradini agli estremi)."""
    coda = min(coda, len(x) - 1)
    if coda > 0:
        x = np.concatenate([2 * x[0] - x[coda:0:-1], x, 2 * x[-1] - x[-2 : -coda - 2 : -1]])
    y = _in_avanti(_in_avanti(x, b, a)[::-1], b, a)[::-1]
    return y[coda : len(y) - coda] if coda > 0 else y


def passa_basso_a_fase_zero(tempi_ns: np.ndarray, valori: np.ndarray, taglio_hz: float) -> np.ndarray:
    """I valori (campioni × canali) filtrati a `taglio_hz`, a pezzi tra un buco e l'altro."""
    tempi_ns = np.asarray(tempi_ns, dtype=np.int64)
    valori = np.asarray(valori, dtype=np.float64)
    risultato = valori.copy()
    if len(tempi_ns) < 3 or taglio_hz <= 0:
        return risultato
    intervalli = np.diff(tempi_ns)
    positivi = intervalli[intervalli > 0]
    if not len(positivi):
        return risultato
    periodo_ns = float(np.median(positivi))
    frequenza = 1e9 / periodo_ns
    if taglio_hz > TAGLIO_MASSIMO * frequenza:
        return risultato
    b, a = _coefficienti(taglio_hz, frequenza)
    coda = int(3 * frequenza / taglio_hz)
    validi = np.all(np.isfinite(valori), axis=1)
    rotture = (intervalli > BUCO_PERIODI * periodo_ns) | ~validi[1:] | ~validi[:-1]
    inizi = np.concatenate([[0], np.flatnonzero(rotture) + 1])
    fini = np.concatenate([inizi[1:], [len(tempi_ns)]])
    for inizio, fine in zip(inizi, fini, strict=True):
        if fine - inizio >= 3 and validi[inizio:fine].all():
            risultato[inizio:fine] = _pezzo(valori[inizio:fine], b, a, coda)
    return risultato
