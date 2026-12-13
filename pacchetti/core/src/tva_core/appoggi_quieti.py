"""Contatti e stacchi di un piede dal suo sensore allineato: l'appoggio è il tratto quieto.

Visto dal sensore sulla scarpa, un passo doppio di corsa ha due lunghe gobbe di accelerazione forte,
tutte e due **in aria**: la gamba che frena la sua corsa in avanti prima dell'appoggio, e la frustata
dopo lo stacco. In mezzo, col piede a terra, il sensore è **quieto**: poca accelerazione mentre il
piede ruota in avanti. L'impatto è una punta breve all'inizio del tratto quieto.

Sulle prove di campo del 14 ottobre 2026 (12 corse dai blocchi, WT901BLE67 a 200 Hz sulle scarpe, 123
passi doppi interi): le gobbe arrivano a 10-13 g, il tratto quieto sta a 1,5-2,5 g per 80-100 ms, con
il piede che ruota in avanti da 150 a 600 °/s; l'impatto viene 25 ms prima (da 15 a 30) e arriva a
17-18 g. La regola di `tva_core.appoggi_imu.rileva_appoggi` (il picco più forte di ogni passo doppio)
prende spesso una delle due gobbe: il 30-38% dei passi risulta irregolare.

Qui, con il sensore allineato (`tva_core.allineamento`: servono l'asse di lato e il suo verso):

1. **i passi doppi** si contano sulla rotazione del piede attorno all'asse di lato, che è molto
   regolare: ogni passo comincia al picco di rotazione all'indietro, quando la gamba si distende in
   avanti prima dell'appoggio;
2. **l'appoggio** è, dentro il passo, la finestra di 40 ms con l'accelerazione più bassa (in mediana:
   una punta isolata non la rompe) mentre il piede ruota in avanti, allargata finché resta bassa;
3. **il contatto** è la punta dell'impatto nei 40 ms prima del tratto quieto; **lo stacco** è la fine
   del tratto quieto, più una correzione che viene dalla taratura sugli appoggi segnati a mano
   (`tva_core.taratura_appoggi`): senza, il tempo di contatto risulta probabilmente corto;
4. **la frenata** è la velocità in avanti che il piede ha ancora quando tocca terra: nel tratto
   quieto il piede è fermo, quindi sommando all'indietro la sua accelerazione orizzontale fino
   all'impatto si ha la velocità che aveva lì. Più è alta, più l'appoggio frena prima di spingere.
   Sulle prove di campo sta fra −0,7 e +0,6 m/s. Non è un numero assoluto: il sensore sulla scarpa
   non è davvero fermo nell'appoggio (gira attorno alla punta: 0,3-0,4 m/s) e l'orientamento
   nell'impatto è incerto. Vale per confrontare appoggi e prove;
5. dove l'appoggio non si misura (campioni persi, sensore che vibra) si **stima** dal ritmo degli
   altri passi della stessa corsa, e si dice.

Sulle stesse prove: appoggio misurato nell'85% dei passi del piede destro e nel 75% del sinistro (che
perde il 5-15% dei campioni), gli altri stimati; mai due nello stesso passo; passi irregolari scesi dal
35-39% al 12-14%; durata vista dal sensore 109-111 ms in mediana. Dove cadono di preciso contatto e
stacco veri non è ancora stato confrontato con un video.

`impatti_del_piede` di `tva_core.appoggi_imu`, che ha una copia in Tekna Dok, non cambia.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from itertools import pairwise

import numpy as np

from tva_core.allineamento import Allineamento, nel_piano, rotazione
from tva_core.appoggi_imu import RICERCA_RITARDO_S, G, RitardoImu

ANTICIPO_IMPATTO_S = 0.025
"""Dove un buco nei campioni nasconde l'impatto, il contatto si mette così prima del tratto quieto: è
la mediana sulle prove di campo."""
ACCOPPIAMENTO_S = 0.05
"""Un appoggio del sensore e un evento segnato a mano sono lo stesso se, tolto il ritardo, distano
meno di così."""
APPOGGIO_MASSIMO_S = 0.4
"""Uno stacco segnato più tardi di così dal suo contatto non è dello stesso appoggio."""


@dataclass(frozen=True)
class ParametriQuieti:
    nucleo_s: float = 0.04
    """La finestra in cui si cerca il cuore dell'appoggio."""
    nucleo_g: float = 3.5
    """Nel cuore dell'appoggio la mediana di |a| sta sotto (1,5-2,5 g sulle prove di campo)…"""
    bordo_g: float = 4.5
    """…e l'appoggio si allarga finché |a| resta sotto questa: in avanti la mediana di tre campioni,
    all'indietro ogni campione, perché lì c'è l'impatto e può durare un campione solo."""
    punta_g: float = 7.0
    """Nel cuore dell'appoggio nessun campione passa questa: una finestra a cavallo dell'impatto non
    è l'appoggio, anche se in mediana è quieta."""
    in_avanti: float = math.radians(30.0)
    """Nell'appoggio il piede ruota in avanti almeno così (rad/s): in volo, a metà strada, |a| scende
    quasi altrettanto, ma lì il piede gira all'indietro."""
    all_indietro: float = math.radians(300.0)
    """Un passo doppio comincia a un picco di rotazione all'indietro almeno così forte (rad/s)."""
    passo_minimo_s: float = 0.3
    passo_massimo_s: float = 0.8
    """Fra due picchi all'indietro più vicini vale il più forte; più lontani non è un passo di corsa."""
    impatto_s: float = 0.04
    """L'impatto si cerca in questo tempo prima del tratto quieto."""
    correzione_stacco_s: float = 0.0
    """Di quanto lo stacco vero viene dopo la fine del tratto quieto: dalla taratura."""
    passi_minimi: int = 3
    """Con meno passi doppi non è una corsa: non si propone niente."""


@dataclass(frozen=True)
class AppoggioQuieto:
    contatto_ns: int
    """Tempo locale (orologio del sensore) della punta dell'impatto."""
    stacco_ns: int
    """La fine del tratto quieto, più la correzione della taratura."""
    quieto_ns: tuple[int, int]
    """Il tratto quieto misurato; per un appoggio stimato, contatto e stacco senza correzione."""
    picco_g: float | None
    frenata: float | None
    """La velocità in avanti del piede all'impatto (m/s): positiva, il piede arriva ancora in avanti e
    frena; negativa, sta già andando indietro."""
    decelerazione_g: float | None
    """L'accelerazione orizzontale più bassa nell'impatto (g): negativa, frena."""
    stimato: bool = False
    """Non misurato per intero: messo dove cadono gli altri appoggi della stessa corsa, oppure con il
    contatto misurato e la fine lunga come gli altri."""
    incerto: str = ""

    @property
    def durata_sensore_s(self) -> float:
        """La durata vista dal sensore, senza la correzione della taratura."""
        return (self.quieto_ns[1] - self.contatto_ns) / 1e9


def _periodo(t: np.ndarray) -> float:
    intervalli = np.diff(t)
    positivi = intervalli[intervalli > 0]
    return float(np.median(positivi)) if len(positivi) else 0.005


def passi_doppi(
    t: np.ndarray, attorno: np.ndarray, da: int = 0, parametri: ParametriQuieti | None = None
) -> list[int]:
    """Gli indici dei picchi di rotazione all'indietro del piede dal campione `da`: uno per passo
    doppio. `t` in secondi, `attorno` la velocità angolare attorno all'asse di lato (rad/s, positiva
    in avanti), lisciata qui su 25 ms."""
    parametri = parametri or ParametriQuieti()
    if len(t) - da < 20:
        return []
    larga = max(round(0.025 / _periodo(t)) | 1, 3)
    liscia = np.convolve(np.nan_to_num(attorno), np.ones(larga) / larga, mode="same")
    soglia = min(0.5 * float(np.percentile(liscia[da:], 2)), -parametri.all_indietro)
    picchi: list[int] = []
    for i in np.flatnonzero(liscia < soglia):
        if i < max(da, 1) or i >= len(t) - 1 or liscia[i] > liscia[i - 1] or liscia[i] > liscia[i + 1]:
            continue
        if picchi and t[i] - t[picchi[-1]] < parametri.passo_minimo_s:
            if liscia[i] < liscia[picchi[-1]]:
                picchi[-1] = int(i)
            continue
        picchi.append(int(i))
    return picchi


def _tratto_quieto(
    t: np.ndarray, modulo: np.ndarray, attorno: np.ndarray, inizio: int, fine: int, parametri: ParametriQuieti
) -> tuple[int, int, bool] | str:
    """Dentro un passo doppio [inizio, fine): il primo e l'ultimo campione del tratto quieto, e se la
    fine è tronca (lì mancano campioni, o finisce il passo); oppure perché il tratto quieto non c'è."""
    buco = 2.5 * _periodo(t)
    migliore, dove = np.inf, None
    ultimi = np.searchsorted(t, t[inizio:fine] + parametri.nucleo_s)
    for k, ultimo in zip(range(inizio, fine), ultimi, strict=True):
        if ultimo >= fine or ultimo - k < 6 or np.max(np.diff(t[k : ultimo + 1])) > buco:
            continue
        if np.median(attorno[k:ultimo]) < parametri.in_avanti:
            continue
        if np.max(modulo[k:ultimo]) > parametri.punta_g:
            continue  # a cavallo di un impatto: non è l'appoggio
        mediana = float(np.median(modulo[k:ultimo]))
        if mediana < migliore:
            migliore, dove = mediana, (k, int(ultimo) - 1)
    if dove is None or migliore > parametri.nucleo_g:
        bucato = fine - inizio < 2 or float(np.max(np.diff(t[inizio:fine]))) > buco
        return "mancano campioni nell'appoggio" if bucato else "il sensore non sta mai quieto"
    primo, ultimo = dove
    # All'indietro ci si ferma al primo campione forte: l'impatto può durare un campione solo.
    while (
        primo - 1 > inizio
        and t[primo] - t[primo - 1] < buco
        and modulo[primo - 1] < parametri.bordo_g
        and attorno[primo - 1] > -parametri.all_indietro
    ):
        primo -= 1

    def di_tre(i: int) -> float:
        return float(np.median(modulo[max(i - 1, 0) : i + 2]))

    while ultimo + 1 < fine and t[ultimo + 1] - t[ultimo] < buco and di_tre(ultimo + 1) < parametri.bordo_g:
        ultimo += 1
    tronco = ultimo + 1 >= fine or t[ultimo + 1] - t[ultimo] >= buco
    return primo, ultimo, tronco


def rileva_appoggi_quieti(
    tempi_ns: np.ndarray,
    accelerazione: np.ndarray,
    giro: np.ndarray,
    rollio: np.ndarray,
    beccheggio: np.ndarray,
    allineamento: Allineamento,
    parametri: ParametriQuieti | None = None,
) -> list[AppoggioQuieto]:
    """Gli appoggi di un piede in corsa dal suo sensore allineato (vedi sopra). `accelerazione` in
    m/s², `giro` in rad/s, gli angoli in rad. Si guarda da dopo il fermo; vuoto se non si corre."""
    parametri = parametri or ParametriQuieti()
    tempi_ns = np.asarray(tempi_ns, dtype=np.int64)
    if len(tempi_ns) < 40:
        return []
    t = (tempi_ns - tempi_ns[0]) / 1e9
    modulo = np.linalg.norm(np.nan_to_num(accelerazione), axis=1) / G
    attorno = np.nan_to_num(rotazione(allineamento, giro))
    in_avanti, _ = nel_piano(allineamento, accelerazione, rollio, beccheggio)
    picchi = passi_doppi(t, attorno, allineamento.fermo[1], parametri)
    if len(picchi) < parametri.passi_minimi + 1:
        return []
    buco = 2.5 * _periodo(t)
    # Ogni passo doppio fra due picchi; dopo l'ultimo picco c'è ancora un appoggio.
    coda = min(int(np.searchsorted(t, t[picchi[-1]] + parametri.passo_massimo_s)), len(t))
    passi = [*pairwise(picchi), (picchi[-1], coda)]
    correzione_ns = round(parametri.correzione_stacco_s * 1e9)

    # Per ogni passo: l'appoggio misurato, oppure il motivo per cui va stimato ("" se non c'è niente
    # da stimare: una pausa, o la registrazione che finisce).
    trovati: list[AppoggioQuieto | str] = []
    for numero, (inizio, fine) in enumerate(passi):
        ultimo_passo = numero == len(passi) - 1
        if not ultimo_passo and t[fine] - t[inizio] > parametri.passo_massimo_s:
            trovati.append("")
            continue
        tratto = _tratto_quieto(t, modulo, attorno, inizio, fine, parametri)
        if isinstance(tratto, str):
            trovati.append("" if ultimo_passo else tratto)
            continue
        primo, ultimo, tronco = tratto
        if tronco and ultimo_passo:
            trovati.append("")
            continue
        prima = np.flatnonzero((t >= t[primo] - parametri.impatto_s) & (t <= t[primo]))
        picco = frenata = decelerazione = None
        incerto = "mancano campioni alla fine dell'appoggio" if tronco else ""
        if len(prima) >= 4 and np.max(np.diff(t[prima])) <= buco:
            impatto = int(prima[np.argmax(modulo[prima])])
            picco = float(modulo[impatto])
            contatto_ns = int(tempi_ns[impatto])
            avanti = in_avanti[impatto : primo + 1]
            if len(avanti) >= 2 and np.all(np.isfinite(avanti)):
                passi_di_tempo = np.diff(t[impatto : primo + 1])
                frenata = float(-np.sum(0.5 * (avanti[1:] + avanti[:-1]) * passi_di_tempo))
            if np.all(np.isfinite(in_avanti[prima])):
                decelerazione = float(np.min(in_avanti[prima])) / G
        else:
            contatto_ns = int(tempi_ns[primo]) - round(ANTICIPO_IMPATTO_S * 1e9)
            incerto = incerto or "mancano campioni all'impatto"
        quieto = (int(tempi_ns[primo]), int(tempi_ns[ultimo]))
        trovati.append(
            AppoggioQuieto(
                contatto_ns, quieto[1] + correzione_ns, quieto, picco, frenata, decelerazione, tronco, incerto
            )
        )

    interi = [(n, a) for n, a in enumerate(trovati) if isinstance(a, AppoggioQuieto) and not a.stimato]
    if len(interi) < parametri.passi_minimi:
        return []

    # Dove l'appoggio non si è misurato: allo stesso punto del passo doppio degli altri, e lungo uguale.
    def durata(n: int) -> float:
        return float(t[passi[n][1]] - t[passi[n][0]])

    fasi = [
        (a.contatto_ns - tempi_ns[passi[n][0]]) / 1e9 / durata(n) for n, a in interi if n < len(passi) - 1
    ]
    fase = float(np.median(fasi or [0.3]))
    lungo_ns = int(np.median([a.quieto_ns[1] - a.contatto_ns for _, a in interi]))
    appoggi = []
    for numero, trovato in enumerate(trovati):
        if isinstance(trovato, str):
            if not trovato:
                continue
            contatto_ns = int(tempi_ns[passi[numero][0]] + round(fase * durata(numero) * 1e9))
            quieto = (contatto_ns, contatto_ns + lungo_ns)
            trovato = AppoggioQuieto(
                contatto_ns, quieto[1] + correzione_ns, quieto, None, None, None, True, trovato
            )
        elif trovato.stimato:  # il contatto c'è, la fine no: lungo come gli altri
            quieto = (trovato.quieto_ns[0], trovato.contatto_ns + lungo_ns)
            trovato = replace(trovato, quieto_ns=quieto, stacco_ns=quieto[1] + correzione_ns)
        appoggi.append(trovato)
    return appoggi


def ritardo_dagli_appoggi(
    contatti_imu_s: np.ndarray, stacchi_imu_s: np.ndarray, contatti_s: np.ndarray, stacchi_s: np.ndarray
) -> RitardoImu | None:
    """Di quanto il sensore di un piede segue il video, dai suoi appoggi e dagli eventi segnati a mano
    dello stesso piede (tutti in s della sessione). Si prova ogni spostamento in `RICERCA_RITARDO_S` e
    si tiene quello che avvicina di più contatti a contatti e stacchi a stacchi (a pari merito il più
    piccolo); poi si rifinisce sui contatti, che per convenzione coincidono: quello che resta sugli
    stacchi è la differenza di durata, materia della taratura. None senza eventi o senza appoggi."""
    contatti_imu_s, stacchi_imu_s = np.asarray(contatti_imu_s, float), np.asarray(stacchi_imu_s, float)
    contatti_s, stacchi_s = np.asarray(contatti_s, float), np.asarray(stacchi_s, float)
    segnati = len(contatti_s) + len(stacchi_s)
    if not segnati or not len(contatti_imu_s):
        return None
    spostamenti = np.arange(RICERCA_RITARDO_S[0], RICERCA_RITARDO_S[1] + 1e-9, 0.001)

    def lontananza(del_sensore: np.ndarray, eventi: np.ndarray) -> np.ndarray:
        if not len(eventi) or not len(del_sensore):
            return np.zeros(len(spostamenti))
        distanze = np.abs(eventi[None, :, None] + spostamenti[:, None, None] - del_sensore[None, None, :])
        return np.minimum(distanze.min(axis=2), ACCOPPIAMENTO_S).sum(axis=1)

    totale = lontananza(contatti_imu_s, contatti_s) + lontananza(stacchi_imu_s, stacchi_s)
    migliori = np.flatnonzero(totale <= totale.min() + 1e-9)
    corse = np.split(migliori, np.flatnonzero(np.diff(migliori) > 1) + 1)
    corsa = min(corse, key=lambda c: abs(spostamenti[c]).min())
    ritardo = float(spostamenti[corsa].mean())

    def scarti(del_sensore: np.ndarray, eventi: np.ndarray) -> list[float]:
        trovati = []
        for evento in eventi:
            if len(del_sensore):
                vicino = del_sensore[np.argmin(np.abs(del_sensore - evento - ritardo))]
                if abs(vicino - evento - ritardo) <= ACCOPPIAMENTO_S:
                    trovati.append(float(vicino - evento))
        return trovati

    dei_contatti, degli_stacchi = scarti(contatti_imu_s, contatti_s), scarti(stacchi_imu_s, stacchi_s)
    if dei_contatti:
        ritardo = float(np.median(dei_contatti))
    elif degli_stacchi:
        ritardo = float(np.median(degli_stacchi))
    return RitardoImu(
        ritardo, tuple(1000 * s for s in dei_contatti), len(dei_contatti), len(degli_stacchi), segnati, True
    )


def appoggi_segnati(contatti_s: np.ndarray, stacchi_s: np.ndarray) -> list[tuple[float, float]]:
    """Gli appoggi segnati a mano per intero: ogni contatto con lo stacco che lo segue, prima del
    contatto successivo e non oltre 0,4 s."""
    contatti, stacchi = np.sort(np.asarray(contatti_s, float)), np.sort(np.asarray(stacchi_s, float))
    interi = []
    for numero, contatto in enumerate(contatti):
        limite = contatti[numero + 1] if numero + 1 < len(contatti) else np.inf
        dopo = stacchi[(stacchi > contatto) & (stacchi < min(limite, contatto + APPOGGIO_MASSIMO_S))]
        if len(dopo):
            interi.append((float(contatto), float(dopo[0])))
    return interi
