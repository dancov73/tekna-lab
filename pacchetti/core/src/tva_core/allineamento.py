"""Come è montato un sensore inerziale sul corpo, e di quanto è inclinato: il «reset».

Un IMU si attacca come capita: i suoi tre assi non sono «in avanti», «di lato» e «in alto» dell'atleta.
Per leggerlo servono due direzioni, e tutte e due si ricavano dai suoi stessi dati:

- **in alto**: mentre l'atleta sta fermo in piedi (il «fermo»), la verticale che il sensore sente è
  l'alto del pezzo di corpo su cui sta, nella sua posa di riposo. Lì si legge anche lo zero del
  giroscopio;
- **di lato**: quando poi l'atleta si piega per mettersi in posizione, o corre, quel pezzo di corpo
  gira quasi solo attorno all'asse che va da un fianco all'altro. È l'asse attorno a cui la velocità
  angolare ha più energia (il primo asse principale); se ne tiene la parte orizzontale.

«In avanti» è perpendicolare ai due. Con questa terna l'accelerazione si scompone in avanti e in alto
anche quando il piede è girato di 90°, e l'**inclinazione** è di quanto il sensore è ruotato rispetto
al fermo: in avanti (attorno all'asse di lato) e di lato.

La verticale istante per istante viene dagli angoli di rollio e beccheggio che il sensore calcola a
bordo: lui integra tutti i suoi campioni, mentre via Bluetooth qualche pacchetto si perde, e integrare
qui il giroscopio porta fuori strada (sulle prove di campo del 14 ottobre 2026, 50-90° a fine corsa
sui piedi). L'imbardata e la bussola non servono.

Che cosa si è visto su quelle prove (14, piedi e sacro, sensori a 200 e 50 Hz):
- un secondo da fermo c'è sempre (0,2-3 °/s, 1,00 g);
- sui piedi il 76-79% della rotazione in corsa è attorno a un asse solo, orizzontale entro 3-4°;
- sul sacro in corsa no (55%), ma il primo movimento dopo il fermo (0,7 s, 28-58°) è per il 96%
  attorno a un asse orizzontale: fa da inchino.
Limiti: sui piedi, durante gli impatti, l'orientamento di bordo è incerto e l'accelerometro satura
(±16 g): la verticale media in corsa risulta 0,64-0,74 g invece di 1. Il confronto con il video serve
a questo.

**Il verso** (da che parte è avanti) lo dice la corsa stessa: l'atleta va in avanti, quindi la velocità
che il sensore guadagna nei primi secondi, sommando la sua accelerazione orizzontale, deve essere in
avanti. Sulle 12 prove con corsa: sul sacro esce 5-14 m/s e coincide sempre con il verso del primo
piegamento; sui piedi (il piede in volo va fino al doppio dell'atleta: 10-26 m/s) coincide in 20 prove
su 22 con un secondo indizio, il piede che dopo ogni impatto ruota in avanti. Due regole più semplici
non reggono e non si usano: «il primo movimento del piede è in avanti» (dai blocchi è all'indietro) e
«le rotazioni più veloci del piede sono all'indietro» (a caso). Senza corsa resta il piegamento, che
vale solo per il tronco, e il verso si segna come incerto.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np

G = 9.80665

FERMO = math.radians(5.0)
"""Sotto questa velocità angolare media (rad/s) il sensore è fermo. Lo zero del giroscopio, da solo,
arriva a 1,7 °/s; un atleta in piedi oscilla di 1-3 °/s."""
FINESTRA_FERMO_S = 0.4
"""Su quanto si fa la media per dire «fermo»."""
DURATA_FERMO_S = 0.7
"""Quanto deve durare il fermo per trovarlo. La regola delle registrazioni è un secondo in piedi prima
di mettersi in posizione; qui ne bastano 0,7, perché la media su 0,4 s ne mangia i bordi."""
BUCO_MASSIMO_S = 0.25
"""Un buco più lungo nei campioni interrompe il fermo: lì non si sa che cosa è successo."""
MOVIMENTO = math.radians(20.0)
"""Il primo movimento dopo il fermo comincia quando la velocità angolare supera questa…"""
QUIETE = math.radians(10.0)
"""…e finisce quando torna sotto questa, non prima di mezzo secondo e non oltre tre."""
PRIMO_MOVIMENTO_S = (0.5, 3.0)
PIEGAMENTO_MINIMO = math.radians(15.0)
"""Un primo movimento più piccolo non dice attorno a che cosa si gira."""
CORSA = math.radians(50.0)
"""In corsa contano i campioni in cui il sensore gira più di così."""
ORIZZONTALE = math.radians(25.0)
"""Un asse che esce dall'orizzontale più di così non è l'asse di lato (un piede che fa perno gira
attorno alla verticale)."""
QUOTA_SICURA = 0.65
"""La parte della rotazione attorno all'asse trovato: sotto, l'asse c'è ma non è sicuro."""
VERSO_MINIMO = math.radians(10.0)
"""Per decidere il verso dal primo movimento, attorno all'asse di lato deve girare almeno così."""
AVVIO_S = 1.0
"""La corsa comincia nel primo secondo in cui il sensore gira forte per più di metà del tempo…"""
RINCORSA_S = 3.0
"""…e il verso si decide sulla velocità guadagnata in questi secondi."""
VELOCITA_MINIMA = 2.0
"""Sotto (m/s) la velocità guadagnata non basta a dire da che parte si va."""
CAMPIONI_MINIMI = 20

VERSO_DALLA_CORSA = "corsa"
VERSO_DAL_PIEGAMENTO = "piegamento"
VERSO_IGNOTO = "ignoto"
VERSO_A_MANO = "a mano"
VERSO_INVERTITO = "invertito"

DAL_PIEGAMENTO = "piegamento"
DALLA_CORSA = "corsa"
A_MANO = "a mano"


def verticale_dagli_angoli(rollio: np.ndarray, beccheggio: np.ndarray) -> np.ndarray:
    """Il versore «in alto» visto dal sensore (campioni × 3), dagli angoli che calcola a bordo (rad).
    È la terza riga di Ry(beccheggio) · Rx(rollio): a riposo coincide con quello che misura
    l'accelerometro (sulle registrazioni reali restano 0,004 g di orizzontale)."""
    rollio, beccheggio = np.asarray(rollio, dtype=np.float64), np.asarray(beccheggio, dtype=np.float64)
    return np.column_stack([
        -np.sin(beccheggio),
        np.cos(beccheggio) * np.sin(rollio),
        np.cos(beccheggio) * np.cos(rollio),
    ])  # fmt: skip


def _norma(giro: np.ndarray) -> np.ndarray:
    """Il modulo della velocità angolare; dove un valore manca è infinito (non si sa: non è fermo)."""
    norma = np.linalg.norm(np.asarray(giro, dtype=np.float64), axis=1)
    return np.where(np.isfinite(norma), norma, np.inf)


def tratti_fermi(
    tempi_ns: np.ndarray, giro: np.ndarray, durata_s: float = DURATA_FERMO_S
) -> list[tuple[int, int]]:
    """I tratti [inizio, fine) di campioni in cui il sensore sta fermo per almeno `durata_s`: la
    velocità angolare media su 0,4 s resta sotto `FERMO`, senza buchi nei campioni."""
    tempi = np.asarray(tempi_ns, dtype=np.int64)
    n = len(tempi)
    if n < 3:
        return []
    norma = np.minimum(_norma(giro), 1e6)
    meta = round(FINESTRA_FERMO_S * 1e9 / 2)
    da = np.searchsorted(tempi, tempi - meta, side="left")
    a = np.searchsorted(tempi, tempi + meta, side="right")
    somma = np.concatenate([[0.0], np.cumsum(norma)])
    fermi = (somma[a] - somma[da]) / (a - da) < FERMO
    # Un tratto finisce dove il sensore si muove o dove mancano campioni.
    stacchi = np.flatnonzero((fermi[1:] != fermi[:-1]) | (np.diff(tempi) > BUCO_MASSIMO_S * 1e9)) + 1
    inizi = np.concatenate([[0], stacchi])
    fini = np.concatenate([stacchi, [n]])
    return [
        (int(i), int(f))
        for i, f in zip(inizi, fini, strict=True)
        if fermi[i] and tempi[f - 1] - tempi[i] >= durata_s * 1e9
    ]


def fermo_comune(
    sensori: Sequence[tuple[np.ndarray, np.ndarray]], durata_s: float = DURATA_FERMO_S
) -> tuple[int, int] | None:
    """Il primo intervallo di tempo [da, a] (ns) in cui tutti i sensori stanno fermi per almeno
    `durata_s`. `sensori`: per ognuno i tempi dei campioni, su un orologio comune, e la velocità
    angolare. Il primo, non il più fermo: la regola è stare in piedi prima di mettersi in posizione, e
    in posizione si sta più fermi che in piedi."""
    comuni: list[tuple[int, int]] | None = None
    for tempi_ns, giro in sensori:
        tempi = np.asarray(tempi_ns, dtype=np.int64)
        suoi = [(int(tempi[i]), int(tempi[f - 1])) for i, f in tratti_fermi(tempi, giro, durata_s)]
        if comuni is None:
            comuni = suoi
            continue
        comuni = [
            (max(a0, b0), min(a1, b1)) for a0, a1 in comuni for b0, b1 in suoi if min(a1, b1) > max(a0, b0)
        ]
    lunghi = [(da, a) for da, a in sorted(comuni or []) if a - da >= durata_s * 1e9]
    return lunghi[0] if lunghi else None


def campioni_fra(tempi_ns: np.ndarray, da_ns: int, a_ns: int) -> tuple[int, int]:
    """Gli indici [inizio, fine) dei campioni fra due tempi, estremi compresi."""
    tempi = np.asarray(tempi_ns, dtype=np.int64)
    return int(np.searchsorted(tempi, da_ns, side="left")), int(np.searchsorted(tempi, a_ns, side="right"))


def campioni_mancanti(tempi_ns: np.ndarray) -> float:
    """La parte dei campioni che non è arrivata (0-1), contando quanti ne starebbero nei buchi."""
    intervalli = np.diff(np.asarray(tempi_ns, dtype=np.int64))
    positivi = intervalli[intervalli > 0]
    if not len(positivi):
        return 0.0
    periodo = float(np.median(positivi))
    persi = float(np.sum(np.maximum(np.rint(positivi / periodo) - 1, 0)))
    return persi / (persi + len(intervalli) + 1)


def asse_principale(giro: np.ndarray) -> tuple[np.ndarray, float] | None:
    """L'asse attorno a cui la velocità angolare ha più energia, e la parte dell'energia che gli
    spetta (0-1). None con troppi pochi campioni o senza movimento."""
    giro = np.asarray(giro, dtype=np.float64)
    validi = giro[np.all(np.isfinite(giro), axis=1)]
    if len(validi) < CAMPIONI_MINIMI:
        return None
    valori, vettori = np.linalg.eigh(validi.T @ validi)
    if valori[-1] <= 0:
        return None
    return vettori[:, -1], float(valori[-1] / valori.sum())


def primo_movimento(tempi_ns: np.ndarray, giro: np.ndarray, da: int) -> tuple[int, int] | None:
    """Il primo movimento dal campione `da` in poi: [inizio, fine) da quando la velocità angolare
    supera `MOVIMENTO` a quando torna sotto `QUIETE` (non prima di mezzo secondo, non oltre tre)."""
    tempi = np.asarray(tempi_ns, dtype=np.int64)
    norma = _norma(giro)
    mossi = np.flatnonzero((norma[da:] > MOVIMENTO) & np.isfinite(norma[da:]))
    if not len(mossi):
        return None
    inizio = da + int(mossi[0])
    presto = int(np.searchsorted(tempi, tempi[inizio] + round(PRIMO_MOVIMENTO_S[0] * 1e9)))
    tardi = int(np.searchsorted(tempi, tempi[inizio] + round(PRIMO_MOVIMENTO_S[1] * 1e9)))
    calmi = np.flatnonzero(norma[presto:tardi] < QUIETE)
    fine = presto + int(calmi[0]) if len(calmi) else tardi
    return (inizio, fine) if fine - inizio >= CAMPIONI_MINIMI else None


def _giro_attorno(tempi_ns: np.ndarray, giro: np.ndarray, asse: np.ndarray, tratto: tuple[int, int]) -> float:
    """Di quanto si è girato attorno a un asse in un tratto (rad, con il segno). I buchi contano come
    fermi: meglio un giro in meno che uno inventato."""
    inizio, fine = tratto
    attorno = np.nan_to_num(np.asarray(giro, dtype=np.float64)[inizio:fine] @ asse)
    passi = np.diff(np.asarray(tempi_ns, dtype=np.int64)[inizio:fine]) / 1e9
    passi = np.where(passi > BUCO_MASSIMO_S, 0.0, passi)
    return float(np.sum(0.5 * (attorno[1:] + attorno[:-1]) * passi))


def _orizzontale(asse: np.ndarray, su: np.ndarray) -> tuple[np.ndarray, float] | None:
    """La parte orizzontale di un asse (versore) e di quanto ne usciva (rad); None se usciva troppo."""
    fuori = math.asin(min(abs(float(asse @ su)), 1.0))
    piano = asse - (asse @ su) * su
    lungo = float(np.linalg.norm(piano))
    if fuori > ORIZZONTALE or lungo < 1e-9:
        return None
    return piano / lungo, fuori


@dataclass(frozen=True, eq=False)
class Allineamento:
    """Come è montato un sensore: le direzioni del pezzo di corpo, scritte negli assi del sensore."""

    su: np.ndarray
    """In alto, quando l'atleta sta fermo in piedi (versore)."""
    lato: np.ndarray
    """Di lato, verso la sinistra dell'atleta (versore orizzontale): piegarsi in avanti è girare
    attorno a questo asse nel verso positivo."""
    zero_giro: np.ndarray
    """La velocità angolare letta da fermo (rad/s): lo zero del giroscopio."""
    fermo: tuple[int, int]
    """I campioni [inizio, fine) del fermo."""
    origine: str
    """Da dove viene l'asse di lato: `DAL_PIEGAMENTO`, `DALLA_CORSA` o `A_MANO`."""
    quota: float | None
    """La parte della rotazione che avviene attorno all'asse trovato (0-1); None se scelto a mano."""
    fuori_piano: float
    """Di quanto l'asse trovato usciva dall'orizzontale prima di raddrizzarlo (rad)."""
    verso: str
    """Come si è deciso da che parte è avanti: dalla corsa, dal piegamento (meno sicuro), a mano,
    invertito dal coach, oppure ignoto."""
    peso: float
    """Il modulo dell'accelerazione nel fermo, in g: da fermi deve fare 1."""
    velocita: float | None = None
    """La velocità in avanti guadagnata nei primi secondi di corsa (m/s), se c'è una corsa."""

    @property
    def avanti(self) -> np.ndarray:
        """In avanti, orizzontale, quando l'atleta sta fermo in piedi."""
        return np.cross(self.lato, self.su)

    @property
    def sicuro(self) -> bool:
        """L'asse di lato è netto e il verso viene dalla corsa (o l'ha deciso il coach)."""
        return (
            self.origine != A_MANO
            and self.quota is not None
            and self.quota >= QUOTA_SICURA
            and self.verso in (VERSO_DALLA_CORSA, VERSO_INVERTITO)
        )

    def invertito(self) -> Allineamento:
        """Lo stesso montaggio con avanti e dietro scambiati."""
        return replace(self, lato=-self.lato, verso=VERSO_INVERTITO)

    def montaggio(self) -> tuple[str, float, str]:
        """In parole povere: l'asse del sensore più vicino all'alto ("+y"), di quanto ne è storto (rad),
        e l'asse più vicino al lato."""
        alto, storto = asse_vicino(self.su)
        return alto, storto, asse_vicino(self.lato)[0]


def asse_vicino(direzione: np.ndarray) -> tuple[str, float]:
    """L'asse del sensore più vicino a una direzione ("+x", "-z"…) e l'angolo che li separa (rad)."""
    direzione = np.asarray(direzione, dtype=np.float64)
    quale = int(np.argmax(np.abs(direzione)))
    lungo = float(np.linalg.norm(direzione)) or 1.0
    angolo = math.acos(min(abs(float(direzione[quale])) / lungo, 1.0))
    return f"{'+' if direzione[quale] >= 0 else '-'}{'xyz'[quale]}", angolo


def versore_dell_asse(asse: str) -> np.ndarray:
    """ "+x", "-z"… come versore."""
    versore = np.zeros(3)
    versore["xyz".index(asse[1])] = 1.0 if asse[0] == "+" else -1.0
    return versore


def _velocita_guadagnata(
    tempi_ns: np.ndarray, in_avanti: np.ndarray, norma: np.ndarray, da: int
) -> float | None:
    """La velocità in avanti (m/s, con il segno) che il sensore raggiunge nei primi secondi di corsa
    dopo il campione `da`: il valore più lontano da zero della somma dell'accelerazione in avanti.
    Chi corre va in avanti, e anche il piede, che in volo arriva al doppio della velocità dell'atleta:
    il segno dice se «avanti» è dalla parte giusta. None se dopo `da` non si corre."""
    tempi = np.asarray(tempi_ns, dtype=np.int64)
    if len(tempi) - da < CAMPIONI_MINIMI:
        return None
    forte = np.concatenate([[0.0], np.cumsum(norma > CORSA)])
    fine = np.searchsorted(tempi, tempi + round(AVVIO_S * 1e9), side="right")
    quanti = fine - np.arange(len(tempi))
    corre = (forte[fine] - forte[:-1]) / quanti > 0.5
    avvii = np.flatnonzero(corre[da:] & (quanti[da:] >= CAMPIONI_MINIMI))
    if not len(avvii):
        return None
    inizio = da + int(avvii[0])
    ultimo = int(np.searchsorted(tempi, tempi[inizio] + round(RINCORSA_S * 1e9)))
    if ultimo - inizio < CAMPIONI_MINIMI:
        return None
    passi = np.diff(tempi[inizio:ultimo]) / 1e9
    passi = np.where(passi > BUCO_MASSIMO_S, 0.0, passi)  # in un buco non si sa: non si somma niente
    velocita = np.cumsum(np.nan_to_num(in_avanti[inizio : ultimo - 1]) * passi)
    return float(velocita[np.argmax(np.abs(velocita))])


def allinea(
    tempi_ns: np.ndarray,
    accelerazione: np.ndarray,
    giro: np.ndarray,
    rollio: np.ndarray,
    beccheggio: np.ndarray,
    fermo: tuple[int, int],
    avanti: str | None = None,
) -> Allineamento | None:
    """Il montaggio di un sensore dal suo fermo (campioni [inizio, fine)) e dal movimento che segue.

    `accelerazione` in m/s², `giro` in rad/s, gli angoli in rad, tutti nei suoi assi. `avanti`: l'asse
    del sensore che punta in avanti, se lo ha scelto il coach ("+x"…): allora vale quello.
    None se nel fermo mancano i dati o se, senza una scelta a mano, il sensore non si muove mai."""
    tempi = np.asarray(tempi_ns, dtype=np.int64)
    giro = np.asarray(giro, dtype=np.float64)
    inizio, fine = fermo
    if fine - inizio < 3:
        return None
    alto = np.nanmean(verticale_dagli_angoli(rollio[inizio:fine], beccheggio[inizio:fine]), axis=0)
    zero = np.nanmean(giro[inizio:fine], axis=0)
    pesante = np.nanmean(np.asarray(accelerazione, dtype=np.float64)[inizio:fine], axis=0)
    lungo = float(np.linalg.norm(alto))
    if not np.all(np.isfinite(alto)) or not np.all(np.isfinite(zero)) or lungo < 0.5:
        return None
    su = alto / lungo
    peso = float(np.linalg.norm(pesante)) / G if np.all(np.isfinite(pesante)) else float("nan")
    pulito = giro - zero
    movimento = primo_movimento(tempi, pulito, fine)

    if avanti is not None:
        di_lato = np.cross(su, versore_dell_asse(avanti))
        if float(np.linalg.norm(di_lato)) < 0.3:
            return None  # l'asse scelto è quasi verticale: non può essere quello in avanti
        di_lato /= np.linalg.norm(di_lato)
        return Allineamento(su, di_lato, zero, (inizio, fine), A_MANO, None, 0.0, VERSO_A_MANO, peso)

    candidati: list[tuple[float, str, np.ndarray, float]] = []
    if movimento is not None:
        trovato = asse_principale(pulito[movimento[0] : movimento[1]])
        piano = None if trovato is None else _orizzontale(trovato[0], su)
        if piano is not None and abs(_giro_attorno(tempi, pulito, piano[0], movimento)) >= PIEGAMENTO_MINIMO:
            candidati.append((trovato[1], DAL_PIEGAMENTO, *piano))
    veloci = pulito[_norma(pulito) > CORSA]
    trovato = asse_principale(veloci[np.all(np.isfinite(veloci), axis=1)])
    piano = None if trovato is None else _orizzontale(trovato[0], su)
    if piano is not None:
        candidati.append((trovato[1], DALLA_CORSA, *piano))
    if not candidati:
        return None
    quota, origine, di_lato, fuori = max(candidati, key=lambda c: c[0])

    # Il verso: chi corre va in avanti. Senza corsa resta il primo movimento, che da fermo in piedi è
    # un piegarsi in avanti (vale per il tronco, non per i piedi).
    provvisorio = Allineamento(su, di_lato, zero, (inizio, fine), origine, quota, fuori, VERSO_IGNOTO, peso)
    in_avanti, _ = nel_piano(provvisorio, accelerazione, rollio, beccheggio)
    guadagnata = _velocita_guadagnata(tempi, in_avanti, _norma(pulito), fine)
    piegato = 0.0 if movimento is None else _giro_attorno(tempi, pulito, di_lato, movimento)
    if guadagnata is not None and abs(guadagnata) >= VELOCITA_MINIMA:
        segno, verso = math.copysign(1.0, guadagnata), VERSO_DALLA_CORSA
    elif abs(piegato) >= VERSO_MINIMO:
        segno, verso, guadagnata = math.copysign(1.0, piegato), VERSO_DAL_PIEGAMENTO, None
    else:
        segno, verso, guadagnata = 1.0, VERSO_IGNOTO, None
    return replace(
        provvisorio,
        lato=di_lato * segno,
        verso=verso,
        velocita=None if guadagnata is None else abs(guadagnata),
    )


def inclinazione(
    allineamento: Allineamento, rollio: np.ndarray, beccheggio: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Per ogni campione, di quanto il sensore è inclinato rispetto al fermo (rad): in avanti (da -π a
    π: un piede in recupero passa i 90°) e di lato (positivo verso destra)."""
    alto = verticale_dagli_angoli(rollio, beccheggio)
    in_avanti = np.arctan2(-(alto @ allineamento.avanti), alto @ allineamento.su)
    return in_avanti, np.arcsin(np.clip(alto @ allineamento.lato, -1.0, 1.0))


def nel_piano(
    allineamento: Allineamento, accelerazione: np.ndarray, rollio: np.ndarray, beccheggio: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """L'accelerazione senza gravità nel piano verticale di corsa (m/s²): in avanti e in alto, per
    ogni campione. «In avanti» è l'orizzontale perpendicolare all'asse di lato: resta definito anche
    con il sensore girato di 90°. Manca (NaN) solo se l'asse di lato si mette quasi in verticale."""
    accelerazione = np.asarray(accelerazione, dtype=np.float64)
    alto = verticale_dagli_angoli(rollio, beccheggio)
    orizzontale = np.cross(allineamento.lato, alto)
    lungo = np.linalg.norm(orizzontale, axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        in_avanti = np.where(lungo >= 0.3, np.sum(accelerazione * orizzontale, axis=1) / lungo, np.nan)
    return in_avanti, np.sum(accelerazione * alto, axis=1) - G


def rotazione(allineamento: Allineamento, giro: np.ndarray) -> np.ndarray:
    """La velocità angolare attorno all'asse di lato (rad/s), senza lo zero: positiva piegandosi in
    avanti. È una misura diretta del giroscopio, nel piano in cui guarda una camera di fianco."""
    return (np.asarray(giro, dtype=np.float64) - allineamento.zero_giro) @ allineamento.lato
