"""Il piede a due pezzi (scelta dell'utente del 3/12/2026, tavole AQ1 e AQ3).

Nello sprint il piede si piega sull'articolazione fra metatarso e dita: nella spinta le dita restano a terra e
il resto del piede ruota su di loro. Con le chiodate si piega meno che scalzi, ma si piega: l'escursione cala
del 17,9% (Smith, Lake e Lees 2014, «Metatarsophalangeal joint function during sprinting: a comparison of
barefoot and sprint spike shod foot conditions», J Appl Biomech 30(2):206-212). Un piede tutto d'un pezzo
sarebbe sbagliato proprio nella spinta. Qui il piede è fatto di due pezzi rigidi:

- **il piede**: tallone, caviglia e metatarso (la testa del quinto metatarso, il punto del vocabolario);
- **le dita**: dal metatarso alla punta.

La cerniera è il metatarso. Nell'appoggio metatarso e punta stanno fermi a terra (con la camera ferma: fermi
anche nell'immagine), perciò una correzione del coach vale per tutto l'appoggio.

La forma si impara dalle correzioni del coach: dove sta il metatarso rispetto al tallone e alla caviglia, in
un riferimento che va dal tallone alla caviglia e si misura in lunghezze tallone-caviglia (così vale anche se
l'atleta è più vicino o più lontano dalla camera); quanto sono lunghe le dita, nella stessa misura; e da che
parte va il terreno nell'immagine (le dita in appoggio stanno lungo il terreno). Dalla forma, in un appoggio
non ancora corretto, si propongono metatarso e punta a partire dal tallone e dalla caviglia della rete, che li
trova meglio delle dita: la rete non ha un punto sul metatarso (il suo «metatarso» è la punta del mignolo).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

ESEMPI_MINIMI = 2
"""Da quanti appoggi corretti il programma comincia a proporre i successivi."""
TALLONE_CAVIGLIA_MINIMO_PX = 3.0
"""Sotto questa distanza tallone e caviglia non dicono da che parte è girato il piede."""

type Punto = tuple[float, float]


def segno_del_piede(tallone: Punto, caviglia: Punto, metatarso: Punto) -> int:
    """Da che parte della retta tallone-caviglia sta il metatarso: +1 o -1 (0 se non si può dire). Non
    cambia quando il piede ruota sulla cerniera, solo specchiandolo: chi corre a destra e chi a sinistra."""
    a = np.asarray(caviglia, float) - np.asarray(tallone, float)
    b = np.asarray(metatarso, float) - np.asarray(tallone, float)
    prodotto = float(a[0] * b[1] - a[1] * b[0])
    return 0 if prodotto == 0 else (1 if prodotto > 0 else -1)


def _riferimento(tallone: np.ndarray, caviglia: np.ndarray, segno: int) -> tuple | None:
    """Il riferimento del piede: origine nel tallone, asse x verso la caviglia, asse y perpendicolare dalla
    parte del metatarso (`segno`, da `segno_del_piede`), unità la distanza fra tallone e caviglia. None se
    tallone e caviglia coincidono. Il verso dell'asse y è del piede, non del fotogramma: con il tallone molto
    alto la perpendicolare guarda all'indietro, e il riferimento non si deve girare."""
    asse = caviglia - tallone
    lunghezza = float(np.hypot(*asse))
    if lunghezza < TALLONE_CAVIGLIA_MINIMO_PX:
        return None
    x = asse / lunghezza
    y = np.array([-x[1], x[0]]) * (1 if segno >= 0 else -1)
    return tallone, x, y, lunghezza


def nel_piede(tallone: Punto, caviglia: Punto, punto: Punto, segno: int) -> tuple[float, float] | None:
    """Dove sta `punto` nel riferimento del piede (in lunghezze tallone-caviglia); None se non si può dire."""
    rif = _riferimento(np.asarray(tallone, float), np.asarray(caviglia, float), segno)
    if rif is None:
        return None
    origine, x, y, lunghezza = rif
    d = np.asarray(punto, float) - origine
    return float(d @ x) / lunghezza, float(d @ y) / lunghezza


def dal_piede(tallone: Punto, caviglia: Punto, uv: tuple[float, float], segno: int) -> Punto | None:
    """L'inverso di `nel_piede`."""
    rif = _riferimento(np.asarray(tallone, float), np.asarray(caviglia, float), segno)
    if rif is None:
        return None
    origine, x, y, lunghezza = rif
    p = origine + lunghezza * (uv[0] * x + uv[1] * y)
    return float(p[0]), float(p[1])


@dataclass(frozen=True)
class FormaDelPiede:
    """Il piede a due pezzi di un atleta in una ripresa, imparato dalle correzioni del coach."""

    metatarso: tuple[float, float]
    """Il metatarso nel riferimento del piede (vedi `nel_piede`)."""
    dita: float
    """La lunghezza delle dita (metatarso-punta), in lunghezze tallone-caviglia."""
    a_terra: tuple[float, float]
    """La direzione del terreno nell'immagine, verso la punta: lungo questa stanno le dita in appoggio."""
    segno: int
    """Da che parte della retta tallone-caviglia sta il metatarso (`segno_del_piede`): uno per la ripresa."""
    appoggi: int
    """Da quanti appoggi corretti è imparata."""


@dataclass(frozen=True)
class Esempio:
    """Un appoggio corretto dal coach: metatarso e punta suoi, e per ogni fotogramma dell'appoggio il tallone
    e la caviglia che ci sono (della rete o suoi)."""

    metatarso: Punto
    punta: Punto | None
    talloni: Sequence[Punto]
    caviglie: Sequence[Punto]


def impara_la_forma(esempi: Sequence[Esempio]) -> FormaDelPiede | None:
    """La forma dagli appoggi corretti: per ognuno la mediana sui suoi fotogrammi (metatarso e punta sono
    fermi, tallone e caviglia ruotano sulla cerniera e la forma resta la stessa), poi la mediana fra gli
    appoggi. None se gli appoggi corretti, con la punta, sono meno di ESEMPI_MINIMI."""
    con_punta = [e for e in esempi if e.punta is not None and len(e.talloni)]
    if len(con_punta) < ESEMPI_MINIMI:
        return None
    direzioni = []
    for esempio in con_punta:
        d = np.asarray(esempio.punta, float) - np.asarray(esempio.metatarso, float)
        if np.hypot(*d) > 0:
            direzioni.append(d / np.hypot(*d))
    if not direzioni:
        return None
    media = np.median(np.array(direzioni), axis=0)
    a_terra = media / (np.hypot(*media) or 1.0)
    # Il verso del piede: quello della maggior parte dei fotogrammi (un tallone sbagliato non lo gira).
    segni = [
        segno_del_piede(t, c, e.metatarso)
        for e in con_punta
        for t, c in zip(e.talloni, e.caviglie, strict=True)
    ]
    segno = 1 if sum(segni) >= 0 else -1
    metatarsi, dita = [], []
    for esempio in con_punta:
        posti, lunghe = [], []
        for tallone, caviglia in zip(esempio.talloni, esempio.caviglie, strict=True):
            uv = nel_piede(tallone, caviglia, esempio.metatarso, segno)
            if uv is None:
                continue
            posti.append(uv)
            lunghezza = float(np.hypot(*(np.asarray(caviglia, float) - np.asarray(tallone, float))))
            lunghe.append(
                float(np.hypot(*(np.asarray(esempio.punta) - np.asarray(esempio.metatarso)))) / lunghezza
            )
        if posti:
            metatarsi.append(np.median(np.array(posti), axis=0))
            dita.append(float(np.median(lunghe)))
    if len(metatarsi) < ESEMPI_MINIMI:
        return None
    m = np.median(np.array(metatarsi), axis=0)
    return FormaDelPiede(
        (float(m[0]), float(m[1])),
        float(np.median(dita)),
        (float(a_terra[0]), float(a_terra[1])),
        segno,
        len(metatarsi),
    )


def proponi(
    forma: FormaDelPiede,
    talloni: Sequence[Punto],
    caviglie: Sequence[Punto],
    metatarso: Punto | None = None,
) -> tuple[Punto, Punto] | None:
    """Metatarso e punta proposti per un appoggio, dal tallone e dalla caviglia nei suoi fotogrammi: il
    metatarso di ogni fotogramma secondo la forma, e la mediana (nell'appoggio è fermo); la punta lungo il
    terreno, lunga quanto le dita, a partire dal metatarso proposto o da quello dato (`metatarso`: messo
    dal coach). None se nessun fotogramma ha tallone e caviglia utili."""
    metatarsi, lunghezze = [], []
    for tallone, caviglia in zip(talloni, caviglie, strict=True):
        m = dal_piede(tallone, caviglia, forma.metatarso, forma.segno)
        if m is None:
            continue
        metatarsi.append(m)
        lunghezze.append(float(np.hypot(*(np.asarray(caviglia, float) - np.asarray(tallone, float)))))
    if not metatarsi:
        return None
    m = np.median(np.array(metatarsi), axis=0) if metatarso is None else np.asarray(metatarso, float)
    p = m + forma.dita * float(np.median(lunghezze)) * np.asarray(forma.a_terra)
    return (float(m[0]), float(m[1])), (float(p[0]), float(p[1]))


# --------------------------------------------------------------------------- quanto piegano le dita

DITA_IN_SU = 50.0
"""Di quanti gradi al più le dita si piegano in su rispetto al piede: l'escursione della cerniera nello
sprint, scalzi, è 50,0° ± 4,6 (con le chiodate 35,6° ± 3,8), su quattro velocisti (Smith e Lake, «Foot
function in sprinting: barefoot and sprint spike conditions», ISBS). Un limite largo: vale anche scalzi."""
DITA_IN_GIU = 10.0
"""Di quanti gradi le dita possono stare sotto la linea del piede: una tolleranza per gli errori, non una
misura; più in giù le dita si piegherebbero sotto il piede."""


def angolo_delle_dita(tallone: Punto, caviglia: Punto, metatarso: Punto, punta: Punto) -> float | None:
    """Di quanti gradi le dita sono piegate rispetto al piede (la retta dal tallone al metatarso): positivo
    in su, verso il dorso del piede (dalla parte della caviglia), negativo in giù. None se non si può dire."""
    t, c, m, p = (np.asarray(v, float) for v in (tallone, caviglia, metatarso, punta))
    asse = m - t
    lunghezza = float(np.hypot(*asse))
    dita = p - m
    if lunghezza < TALLONE_CAVIGLIA_MINIMO_PX or float(np.hypot(*dita)) == 0:
        return None
    x = asse / lunghezza
    n = np.array([-x[1], x[0]])
    if float((c - t) @ n) < 0:
        n = -n
    return float(np.degrees(np.arctan2(dita @ n, dita @ x)))
