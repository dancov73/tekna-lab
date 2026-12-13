"""Contatti e stacchi dagli IMU sui piedi (sessione 02, §16, livello 1 della fusione).

Sulle prove reali con i WT901BLE67 sulle scarpe (9 ottobre 2026):
- il **contatto** è un picco netto dell'accelerazione (13-27 g contro i 4-8 g del volo), uno per
  passo doppio (0,43-0,55 s tra un impatto e l'altro dello stesso piede);
- lo **stacco** è vicino al picco di rotazione del piede sul suo asse principale (lo sagittale): su
  113 appoggi, dopo l'impatto c'è un picco di un verso a circa 45 ms (+780 °/s in mediana: il piede
  che si appiattisce) e uno del verso opposto, più ampio, a circa 195 ms (-1080 °/s: la spinta). Il
  verso dipende da come è montato il sensore.
Le due regole sono da tarare sul video: il picco d'impatto viene pochi ms dopo il primo contatto, il
picco di rotazione vicino allo stacco. Gli scostamenti misurati si applicano con `anticipo_*`.

I tempi sono quelli del sensore (ricostruiti dalla ricezione): la precisione dipende da loro. Dove il
segnale ha un buco vicino all'evento, l'evento è incerto (il picco vero può essere tra i campioni persi).

Il **ritardo** del sensore sul video si misura sugli eventi segnati a mano (`stima_ritardo_imu`): sulla prova
del 9 ottobre 2026 con contatti e stacchi segnati, gli IMU dei piedi seguivano il video di 44 e 176 ms,
diversi da un sensore all'altro (il Bluetooth li consegna in coda, e la coda non si vede dagli arrivi).
Non si usano i contatti rilevati, che possono essere sbagliati: lo stacco dà una "frustata" di 14-16 g,
forte quanto l'impatto (che a ±16 g di fondo scala è tagliato). Si cerca lo spostamento che mette i
picchi di |a| sugli eventi segnati: impatto sul contatto e frustata sullo stacco. Serve almeno un
appoggio con contatto e stacco segnati: i soli contatti non distinguono l'impatto dalla frustata.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

G = 9.80665


@dataclass(frozen=True)
class AppoggioImu:
    contatto_ns: int
    """Tempo locale (orologio del sensore) del picco d'impatto, meno l'anticipo dichiarato."""
    stacco_ns: int | None
    """Tempo locale del picco di rotazione dopo l'impatto, meno l'anticipo; None se non si trova."""
    picco_g: float
    rotazione_dps: float | None
    """Il picco di velocità angolare usato per lo stacco (°/s, con il suo segno)."""
    incerto: str = ""
    """Perché l'evento è incerto (buchi nel segnale), o vuoto."""


@dataclass(frozen=True)
class ParametriAppoggiImu:
    soglia_impatto_g: float = 8.0
    passo_doppio_minimo_s: float = 0.35
    """Due impatti dello stesso piede più vicini di così: vale il più forte (l'altro non è un appoggio)."""
    stacco_da_s: float = 0.03
    stacco_a_s: float = 0.30
    """Dove cercare lo stacco dopo l'impatto."""
    anticipo_contatto_s: float = 0.0
    anticipo_stacco_s: float = 0.0
    """Di quanto l'evento vero precede il picco: da tarare sul video (0 finché non si è misurato)."""
    buco_s: float = 0.015
    """Un intervallo tra campioni più lungo di così è un buco (3 periodi a 200 Hz)."""
    verso_spinta: int | None = None
    """+1 o -1 se il coach dichiara il verso della rotazione di spinta (dipende dal montaggio);
    None: dai dati."""


RICERCA_RITARDO_S = (-0.15, 0.45)
"""Dove cercare il ritardo del sensore sul video: con Tekna-Cam Lab il segnale arriva dopo (44-176 ms
sulla prova misurata), e prima solo per l'incertezza dello zero del video."""
FINESTRA_PICCO_S = 0.012
"""Un evento segnato "vede" un picco di |a| entro questa distanza (due campioni e mezzo a 200 Hz)."""
RAFFINA_CONTATTO_S = 0.025


@dataclass(frozen=True)
class RitardoImu:
    ritardo_s: float
    """Di quanto il segnale segue il video: positivo, l'IMU è in ritardo (la traccia va anticipata)."""
    scarti_ms: tuple[float, ...]
    """Per ogni contatto segnato con un picco d'impatto vicino: picco meno contatto (ms)."""
    contatti: int
    stacchi: int
    """Contatti e stacchi segnati con un picco di |a| oltre la soglia nel punto atteso."""
    segnati: int
    dagli_appoggi: bool = False
    """Misurato sugli appoggi del sensore allineato (`tva_core.appoggi_quieti`), non sui picchi di |a|."""

    @property
    def affidabile(self) -> bool:
        """Dai picchi: almeno un contatto e uno stacco con il loro picco. Con i soli contatti il picco
        più forte vicino può essere la frustata di uno stacco (anche di tutti, con passi regolari:
        quella del passo prima cade sempre alla stessa distanza dal contatto). Dagli appoggi del sensore
        allineato la frustata non inganna: basta un contatto accoppiato."""
        return bool(self.scarti_ms) and (self.stacchi >= 1 or self.dagli_appoggi)


def stima_ritardo_imu(
    t_s: np.ndarray,
    modulo_g: np.ndarray,
    contatti_s: np.ndarray,
    stacchi_s: np.ndarray,
    parametri: ParametriAppoggiImu | None = None,
) -> RitardoImu | None:
    """Il ritardo dell'IMU di un piede sugli eventi segnati a mano dello stesso piede.

    `t_s` e gli eventi sullo stesso tempo (s della sessione), `modulo_g` il modulo dell'accelerazione in
    g. Si prova ogni spostamento in `RICERCA_RITARDO_S` (passo 1 ms) e si tiene quello che mette più
    picchi di |a| (contati fino al doppio della soglia: un picco enorme non vale due eventi) sui
    contatti e sugli stacchi segnati; a pari merito il più piccolo. Poi lo si rifinisce sui contatti: la
    mediana di picco d'impatto meno contatto, la stessa convenzione del rilevamento. None senza eventi."""
    parametri = parametri or ParametriAppoggiImu()
    t_s, modulo_g = np.asarray(t_s, dtype=float), np.nan_to_num(np.asarray(modulo_g, dtype=float))
    contatti_s, stacchi_s = np.asarray(contatti_s, dtype=float), np.asarray(stacchi_s, dtype=float)
    eventi = np.concatenate([contatti_s, stacchi_s])
    if not len(eventi) or len(t_s) < 2:
        return None
    limitato = np.minimum(modulo_g, 2 * parametri.soglia_impatto_g)

    def massimo(centri: np.ndarray, raggio: float, valori: np.ndarray) -> np.ndarray:
        """Il massimo di `valori` attorno a ogni centro; 0 dove nella finestra non cade nessun campione.
        Tutte le finestre insieme: sono centinaia per ogni evento, e si rifanno a ogni evento segnato."""
        da = np.searchsorted(t_s, centri - raggio)
        a = np.searchsorted(t_s, centri + raggio, side="right")
        # reduceat dà il massimo fra un indice e il successivo: quelli di posto pari sono le finestre
        # [da, a). Un valore in più in fondo, perché una finestra può finire (o cadere) oltre l'ultimo.
        estremi = np.column_stack([da, a]).ravel()
        massimi = np.maximum.reduceat(np.append(valori, -np.inf), estremi)[::2]
        return np.where(a > da, massimi, 0.0)

    spostamenti = np.arange(RICERCA_RITARDO_S[0], RICERCA_RITARDO_S[1] + 1e-9, 0.001)
    punteggi = sum(massimo(e + spostamenti, FINESTRA_PICCO_S, limitato) for e in eventi)
    migliori = np.flatnonzero(punteggi >= punteggi.max() - 1e-9)
    # Il tratto di pari merito più vicino a zero; il suo centro (la finestra rende il massimo un tratto).
    corse = np.split(migliori, np.flatnonzero(np.diff(migliori) > 1) + 1)
    corsa = min(corse, key=lambda c: abs(spostamenti[c]).min())
    ritardo = float(spostamenti[corsa].mean())

    def trovati(istanti: np.ndarray) -> int:
        if not len(istanti):
            return 0
        return int(
            (massimo(istanti + ritardo, FINESTRA_PICCO_S, modulo_g) >= parametri.soglia_impatto_g).sum()
        )

    contatti, stacchi = trovati(contatti_s), trovati(stacchi_s)
    scarti = []
    for contatto in contatti_s:
        dentro = np.flatnonzero(np.abs(t_s - (contatto + ritardo)) <= RAFFINA_CONTATTO_S)
        if len(dentro) and modulo_g[dentro].max() >= parametri.soglia_impatto_g:
            scarti.append((t_s[dentro[np.argmax(modulo_g[dentro])]] - contatto) * 1000)
    if scarti:
        ritardo = float(np.median(scarti)) / 1000
    return RitardoImu(ritardo, tuple(scarti), contatti, stacchi, len(eventi))


VOLO_DEL_BACINO_G = 1.0
"""In volo il bacino è quasi in caduta libera: |a| sotto 1 g (0,2-0,8 g sulle prove del 9 ottobre)."""
CONTATTO_DEL_BACINO_G = 1.3
VOLO_MINIMO_S = 0.03
"""Un contatto nel bacino è la fine di un volo di almeno 30 ms: |a| risale oltre 1,3 g. Il primo
appoggio dalla partenza non ha volo prima, e non si trova (sulla prova del 9 ottobre lì la regola
sbagliava di 59 ms)."""
DOPO_L_IMPATTO_G = 5.0
"""Dopo un impatto il piede è a terra: |a| tra 15 e 65 ms dopo il picco resta sotto 5 g (2,4-3,7 g sulle
prove del 9 ottobre); dopo la frustata dello stacco il piede è in volo e resta alto (8-11 g)."""
SCARTO_MASSIMO_S = 0.24
"""Un impatto si accoppia al contatto del bacino dello stesso piede più vicino entro 240 ms: meno di mezzo
passo doppio. Con i contatti di tutti e due i piedi, un piede in ritardo di più di mezzo passo (125 ms) si
accoppierebbe a quello dell'altro: sulla prova del 9 ottobre il destro era in ritardo di 176 ms."""


def contatti_dal_bacino(t_s: np.ndarray, modulo_g: np.ndarray, periodo_s: float) -> np.ndarray:
    """Gli istanti in cui il bacino torna a terra: la fine di ogni volo (|a| sotto 1 g per almeno 30 ms,
    senza buchi), dove |a| riattraversa 1 g salendo oltre 1,3 g, interpolato tra i due campioni.

    Sulla prova del 9 ottobre (sacro a 200 Hz) cade a −3,8 e −1,3 ms dai contatti segnati sul video; a 50
    Hz (campioni ogni 20 ms, con il filtro dell'IMU) ci si aspetta circa ±10 ms, da verificare."""
    t_s, modulo_g = np.asarray(t_s, dtype=float), np.nan_to_num(np.asarray(modulo_g, dtype=float))
    # Un buco interrompe il volo: un gruppo perso (40 ms a 200 Hz), non il salto tra due tratti (10-20 ms).
    buco = max(1.5 * periodo_s, 0.025)
    contatti = []
    for i in (
        np.flatnonzero(
            (modulo_g[1:] >= CONTATTO_DEL_BACINO_G)
            & (modulo_g[:-1] < VOLO_DEL_BACINO_G)
            & (np.diff(t_s) < buco)
        )
        + 1
    ):
        j = i - 1
        while j > 0 and modulo_g[j - 1] < VOLO_DEL_BACINO_G and t_s[j] - t_s[j - 1] < buco:
            j -= 1
        if t_s[i - 1] - t_s[j] >= VOLO_MINIMO_S:
            frazione = (VOLO_DEL_BACINO_G - modulo_g[i - 1]) / (modulo_g[i] - modulo_g[i - 1])
            contatti.append(t_s[i - 1] + frazione * (t_s[i] - t_s[i - 1]))
    return np.array(contatti)


def impatti_del_piede(t_s: np.ndarray, modulo_g: np.ndarray, soglia_g: float = 8.0) -> np.ndarray:
    """Gli indici dei picchi d'impatto di un piede: picchi di |a| oltre la soglia seguiti dall'appoggio
    (|a| bassa subito dopo), non dalla frustata dello stacco. Uno per impatto: entro 60 ms il più forte
    (un impatto ha a volte due o tre massimi locali di fila)."""
    t_s, modulo_g = np.asarray(t_s, dtype=float), np.nan_to_num(np.asarray(modulo_g, dtype=float))
    impatti = []
    for i in np.flatnonzero(modulo_g > soglia_g):
        if i == 0 or i == len(modulo_g) - 1 or modulo_g[i] < modulo_g[i - 1] or modulo_g[i] < modulo_g[i + 1]:
            continue
        dopo = modulo_g[(t_s > t_s[i] + 0.015) & (t_s <= t_s[i] + 0.065)]
        if len(dopo) >= 3 and np.median(dopo) < DOPO_L_IMPATTO_G:
            if impatti and t_s[i] - t_s[impatti[-1]] <= 0.06:
                if modulo_g[i] > modulo_g[impatti[-1]]:
                    impatti[-1] = i
                continue
            impatti.append(i)
    return np.array(impatti, dtype=np.int64)


def correzioni_dei_tratti(
    t_s: np.ndarray, inizi_tratti: np.ndarray, impatti: np.ndarray, contatti_s: np.ndarray
) -> tuple[list[tuple[int, float]], int]:
    """Di quanto spostare ogni tratto continuo dell'orologio di un piede perché i suoi impatti cadano sui
    contatti del bacino **dello stesso piede**. Dentro un tratto i campioni restano a passo esatto: si
    sposta il tratto intero.

    Ogni impatto (vedi `impatti_del_piede`: le frustate dello stacco sono già escluse) si accoppia al
    contatto più vicino entro 240 ms, meno di mezzo passo doppio.
    Un tratto si sposta della mediana dei suoi scarti; senza impatti, come il tratto più vicino che ne ha.
    Ritorna (primo campione del tratto, spostamento in s) per ogni tratto, e gli impatti usati."""
    t_s = np.asarray(t_s, dtype=float)
    inizi = np.asarray(inizi_tratti, dtype=np.int64)
    contatti_s = np.asarray(contatti_s, dtype=float)
    if not len(contatti_s) or not len(impatti):
        return [], 0
    scarti: dict[int, list[float]] = {}
    usati = 0
    for i in impatti:
        k = int(np.argmin(np.abs(contatti_s - t_s[i])))
        if abs(contatti_s[k] - t_s[i]) <= SCARTO_MASSIMO_S:
            tratto = int(np.searchsorted(inizi, i, side="right") - 1)
            scarti.setdefault(tratto, []).append(float(contatti_s[k] - t_s[i]))
            usati += 1
    if not scarti:
        return [], 0
    propri = {k: float(np.median(v)) for k, v in scarti.items()}
    con_impatti = np.array(sorted(propri))
    correzioni = []
    for k, inizio in enumerate(inizi):
        vicino = k if k in propri else int(con_impatti[np.argmin(np.abs(con_impatti - k))])
        correzioni.append((int(inizio), propri[vicino]))
    return correzioni, usati


def asse_sagittale(giro: np.ndarray) -> int:
    """L'asse del giroscopio su cui il piede ruota di più: quello sagittale."""
    finiti = np.where(np.isfinite(giro), giro, 0.0)
    return int(np.argmax(finiti.std(axis=0)))


def _impatti(t: np.ndarray, modulo_g: np.ndarray, parametri: ParametriAppoggiImu) -> list[int]:
    """Massimi locali sopra soglia, uno per passo doppio: vince il più forte."""
    candidati = [
        i for i in np.flatnonzero(modulo_g > parametri.soglia_impatto_g)
        if modulo_g[i] >= modulo_g[max(i - 1, 0)] and modulo_g[i] >= modulo_g[min(i + 1, len(t) - 1)]
    ]  # fmt: skip
    scelti: list[int] = []
    for i in sorted(candidati, key=lambda k: -modulo_g[k]):
        if all(abs(t[i] - t[j]) >= parametri.passo_doppio_minimo_s for j in scelti):
            scelti.append(i)
    return sorted(scelti)


def _buco_vicino(t: np.ndarray, da: float, a: float, buco_s: float) -> bool:
    dentro = np.flatnonzero((t >= da) & (t <= a))
    if len(dentro) < 2:
        return True
    estesi = np.arange(max(dentro[0] - 1, 0), min(dentro[-1] + 2, len(t)))
    return bool(np.any(np.diff(t[estesi]) > buco_s))


def rileva_appoggi(
    tempi_ns: np.ndarray,
    accelerazione: np.ndarray,
    giroscopio: np.ndarray | None,
    parametri: ParametriAppoggiImu | None = None,
) -> list[AppoggioImu]:
    """Gli appoggi di un piede: `accelerazione` N×3 in m/s², `giroscopio` N×3 in rad/s (o None: solo
    i contatti)."""
    parametri = parametri or ParametriAppoggiImu()
    tempi_ns = np.asarray(tempi_ns, dtype=np.int64)
    t = (tempi_ns - tempi_ns[0]) / 1e9
    modulo = np.linalg.norm(np.nan_to_num(accelerazione), axis=1) / G
    impatti = _impatti(t, modulo, parametri)

    rotazione = None
    segno = 1.0
    if giroscopio is not None:
        rotazione = np.degrees(np.nan_to_num(giroscopio[:, asse_sagittale(giroscopio)]))
        # Il verso della spinta dipende dal montaggio. Dopo l'impatto ci sono due picchi di verso
        # opposto: il piede che si appiattisce (circa 45 ms, +780 °/s in mediana sulle prove reali) e
        # la spinta (circa 195 ms, -1080 °/s), più ampia. Si sceglie il verso dei picchi più ampi in
        # mediana su tutti i passi, a meno che il verso non sia dichiarato.
        if parametri.verso_spinta is not None:
            segno = 1.0 if parametri.verso_spinta > 0 else -1.0
        else:
            positivi, negativi = [], []
            for i in impatti:
                finestra = np.flatnonzero(
                    (t > t[i] + parametri.stacco_da_s) & (t <= t[i] + parametri.stacco_a_s)
                )
                if len(finestra):
                    positivi.append(rotazione[finestra].max())
                    negativi.append(-rotazione[finestra].min())
            if positivi:
                segno = 1.0 if np.median(positivi) >= np.median(negativi) else -1.0

    appoggi = []
    for i in impatti:
        incerto = []
        if _buco_vicino(t, t[i] - 0.02, t[i] + 0.02, parametri.buco_s):
            incerto.append("buco vicino all'impatto")
        stacco, picco_rotazione = None, None
        if rotazione is not None:
            finestra = np.flatnonzero((t > t[i] + parametri.stacco_da_s) & (t <= t[i] + parametri.stacco_a_s))
            if len(finestra):
                k = finestra[np.argmax(segno * rotazione[finestra])]
                if segno * rotazione[k] > 0:
                    stacco = int(tempi_ns[k] - round(parametri.anticipo_stacco_s * 1e9))
                    picco_rotazione = float(rotazione[k])
                    if _buco_vicino(t, t[k] - 0.02, t[k] + 0.02, parametri.buco_s):
                        incerto.append("buco vicino allo stacco")
        appoggi.append(
            AppoggioImu(
                int(tempi_ns[i] - round(parametri.anticipo_contatto_s * 1e9)), stacco, float(modulo[i]),
                picco_rotazione, "; ".join(incerto),
            )
        )  # fmt: skip
    return appoggi
