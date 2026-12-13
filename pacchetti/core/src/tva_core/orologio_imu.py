"""L'orologio di un IMU ricostruito dai suoi stessi dati, quando i tempi sono quelli di ricezione.

Via Bluetooth i campioni arrivano a gruppi (8 per notifica nei WT901BLE67) con ritardi che variano di
decine di ms, e alcuni gruppi si perdono. Il sensore però campiona a passo costante e manda, insieme
alla velocità angolare, gli angoli che integra a bordo: tra due campioni consecutivi la variazione di
un angolo divisa per la sua velocità dà il tempo trascorso davvero.

Sulle prove reali del 9 ottobre 2026 (sessione 02, §16): dentro i gruppi il tempo dagli angoli vale
5,00-5,03 ms; tra un gruppo e il successivo quasi sempre 5 ms anche con arrivi distanti da 1 a 135 ms:
i campioni sono contigui, quei salti sono solo ritardo di ricezione. Le perdite vere danno salti molto
più lunghi.

Ricostruzione:
1. due gruppi consecutivi si uniscono se, al confine, il tempo dagli angoli è un periodo: si formano
   tratti continui con i campioni a passo esatto. Gli angoli dicono quanti campioni ci sono, non
   quanto durano: il filtro a bordo integra con il passo nominale (5 ms), e da loro esce sempre quello;
2. un tratto si spezza anche dove il ritardo minimo di arrivo fa uno scalino duraturo di oltre 25 ms:
   un gruppo perso che gli angoli non hanno visto (succede se il piede inverte la rotazione nel buco);
3. il periodo vero viene dagli arrivi: la pendenza dell'inviluppo inferiore lungo i tratti lunghi e
   regolari. Sulle prove reali 5,04-5,05 ms (circa 198 Hz) per tutti e tre i sensori;
4. ogni tratto si colloca sui tempi di arrivo con il gruppo arrivato con meno ritardo (l'inviluppo
   inferiore): resta un ritardo minimo, quasi costante, che la sincronizzazione toglie;
5. così ogni tempo è il **più tardo possibile**: un campione non arriva prima di essere misurato. Se un
   tratto si sovrappone al successivo, è lui a essere collocato tardi (pochi gruppi, tutti arrivati con
   la coda del Bluetooth piena): si tira indietro, dall'ultimo tratto al primo. Spingere avanti il
   successivo, come si faceva fino al 13 ottobre 2026, metteva i campioni dopo il loro arrivo (nel
   39-93% dei gruppi delle prove del 9 ottobre) e lo spostamento, fino a 150-180 ms, si propagava ai
   tratti dopo finché un buco grande non lo interrompeva: tracce sfasate in modo diverso lungo la corsa.
Dove il sensore è fermo il confine non si misura e il tratto si interrompe: lì i tempi sono quelli
dell'inviluppo, meno precisi, ma senza movimento conta poco.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

ROTAZIONE_MINIMA_DPS = 10.0
"""Sotto questa velocità angolare il tempo dagli angoli è troppo incerto. Sulle prove reali, dentro i
gruppi (dove il passo vero è noto) già tra 5 e 20 °/s il 95-97% dei tempi cade entro il 35%."""
TOLLERANZA_PERIODO = 0.35
"""Un confine vale come contiguo se il tempo dagli angoli è un periodo, entro il 35%."""


@dataclass(frozen=True)
class OrologioImu:
    tempi_ns: np.ndarray
    periodo_ns: float
    """Periodo del sensore stimato dagli arrivi (o quello nominale se non si è potuto misurare)."""
    periodo_misurato: bool
    tratti: int
    """Tratti continui: tra un tratto e l'altro il confine non si è potuto misurare o ci sono perdite."""
    tratto_piu_lungo_s: float
    campioni_persi: int
    """Stimati dai salti tra i tratti, sull'orologio ricostruito."""
    ritardo_mediano_ms: float
    inizi_tratti: np.ndarray = field(default_factory=lambda: np.zeros(1, dtype=np.int64))
    """Il primo campione di ogni tratto continuo: tra un tratto e l'altro la collocazione è incerta."""
    """Arrivo meno tempo ricostruito, alla chiusura dei gruppi (mai negativo): quanto dopo il tempo più
    tardo possibile arrivano i gruppi."""


def tassi_degli_angoli(angoli_deg: np.ndarray, giro_dps: np.ndarray) -> np.ndarray:
    """Derivate (°/s) di rollio, beccheggio e imbardata dalla velocità angolare del corpo (angoli ZYX)."""
    rollio, beccheggio = np.radians(angoli_deg[:, 0]), np.radians(angoli_deg[:, 1])
    gx, gy, gz = giro_dps[:, 0], giro_dps[:, 1], giro_dps[:, 2]
    coseno = np.where(np.abs(np.cos(beccheggio)) < 1e-3, 1e-3, np.cos(beccheggio))
    return np.column_stack([
        gx + np.sin(rollio) * np.tan(beccheggio) * gy + np.cos(rollio) * np.tan(beccheggio) * gz,
        np.cos(rollio) * gy - np.sin(rollio) * gz,
        (np.sin(rollio) * gy + np.cos(rollio) * gz) / coseno,
    ])  # fmt: skip


def _tempi_dagli_angoli(angoli_deg: np.ndarray, giro_dps: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Tempo (ns) tra ogni campione e il successivo, dall'angolo che cambia più in fretta (NaN dove
    il sensore ruota troppo piano per dirlo), e la velocità di quell'angolo (°/s)."""
    tassi = tassi_degli_angoli(angoli_deg, giro_dps)
    media = (tassi[1:] + tassi[:-1]) / 2
    variazione = (np.diff(angoli_deg, axis=0) + 180) % 360 - 180  # gli angoli girano a ±180°
    asse = np.argmax(np.abs(media), axis=1)
    righe = np.arange(len(media))
    velocita, delta = media[righe, asse], variazione[righe, asse]
    # Lo stesso verso di rotazione all'inizio e alla fine: dentro l'intervallo non si è invertita.
    concordi = np.sign(tassi[:-1][righe, asse]) == np.sign(tassi[1:][righe, asse])
    affidabile = (np.abs(velocita) > ROTAZIONE_MINIMA_DPS) & concordi
    tempi = np.full(len(media), np.nan)
    tempi[affidabile] = delta[affidabile] / velocita[affidabile] * 1e9
    return tempi, np.abs(velocita)


SCALINO_NS = 25_000_000
"""Un aumento duraturo del ritardo minimo di oltre 25 ms dentro un tratto è un gruppo perso (40 ms) che
gli angoli non hanno visto: lì il tratto si spezza."""
FINESTRA_GRUPPI = 15
GRUPPI_MINIMI_DOPO = 8
"""Gruppi prima e dopo su cui si guarda il ritardo minimo, per riconoscere lo scalino."""
DISPERSIONE_MASSIMA_NS = 8_000_000
"""Un tratto serve a stimare il periodo solo se il suo inviluppo è regolare entro 8 ms."""


def _scalini(differenze: np.ndarray) -> list[int]:
    """Dove il ritardo minimo sale e resta su (indici delle chiusure da cui inizia il nuovo tratto)."""
    tagli: list[int] = []
    g = FINESTRA_GRUPPI
    # Almeno 8 gruppi dopo: con pochi gruppi il minimo è alto per caso.
    while g <= len(differenze) - GRUPPI_MINIMI_DOPO:
        prima = differenze[max(g - FINESTRA_GRUPPI, tagli[-1] if tagli else 0) : g].min()
        dopo = differenze[g : g + FINESTRA_GRUPPI].min()
        if dopo - prima > SCALINO_NS:
            # Il gruppo perso è prima del primo gruppo che non arriva più "presto".
            k = g
            while k > 1 and differenze[k - 1] - prima > SCALINO_NS:
                k -= 1
            tagli.append(k)
            g = k + FINESTRA_GRUPPI
        else:
            g += 1
    return tagli


def _tratti(
    contigui: np.ndarray, chiusure_tutte: np.ndarray, arrivi_ns: np.ndarray, periodo: float
) -> tuple[np.ndarray, np.ndarray]:
    """Inizi e fini dei tratti: dove gli angoli non dicono "contiguo", e dove l'inviluppo fa uno scalino."""
    n = len(arrivi_ns)
    inizi = list(np.concatenate([[0], np.flatnonzero(~contigui) + 1]))
    risultato = []
    for inizio, fine in zip(inizi, [*inizi[1:], n], strict=True):
        chiusure = chiusure_tutte[(chiusure_tutte >= inizio) & (chiusure_tutte < fine)]
        differenze = arrivi_ns[chiusure] - (chiusure - inizio) * periodo
        sotto = [inizio]
        for k in _scalini(differenze):
            sotto.append(int(chiusure[k - 1]) + 1)  # dopo l'ultimo campione del gruppo precedente
        risultato += sotto
    inizi_finali = np.array(sorted(set(risultato)), dtype=np.int64)
    return inizi_finali, np.concatenate([inizi_finali[1:], [n]])


def _periodo_dagli_arrivi(
    inizi: np.ndarray, fini: np.ndarray, chiusure_tutte: np.ndarray, arrivi_ns: np.ndarray, nominale: float
) -> float | None:
    """Pendenza dell'inviluppo inferiore degli arrivi lungo i tratti lunghi e regolari (almeno 1,5 s):
    il minimo ritardo in finestre di 60 campioni, poi una retta. Mediana sui tratti, pesata dalla durata."""
    stime, pesi = [], []
    for inizio, fine in zip(inizi, fini, strict=True):
        if (fine - inizio) * nominale < 1.5e9:
            continue
        chiusure = chiusure_tutte[(chiusure_tutte >= inizio) & (chiusure_tutte < fine)]
        j = (chiusure - inizio).astype(np.float64)
        resto = arrivi_ns[chiusure] - j * nominale
        punti_j, punti_r = [], []
        for w in np.arange(0, j[-1] + 1, 60):
            dentro = (j >= w) & (j < w + 60)
            if dentro.sum() >= 3:
                k = int(np.argmin(resto[dentro]))
                punti_j.append(j[dentro][k])
                punti_r.append(resto[dentro][k])
        if len(punti_j) < 5:
            continue
        coefficienti = np.polyfit(punti_j, punti_r, 1)
        if np.std(np.array(punti_r) - np.polyval(coefficienti, punti_j)) <= DISPERSIONE_MASSIMA_NS:
            stime.append(nominale + coefficienti[0])
            pesi.append(fine - inizio)
    if not stime:
        return None
    ordine = np.argsort(stime)
    cumulati = np.cumsum(np.array(pesi)[ordine])
    return float(np.array(stime)[ordine][np.searchsorted(cumulati, cumulati[-1] / 2)])


def ricostruisci_orologio(
    arrivi_ns: np.ndarray,
    angoli_deg: np.ndarray,
    giro_dps: np.ndarray,
    periodo_nominale_ns: float,
    periodo_di_riserva_ns: float | None = None,
) -> OrologioImu:
    """Tempi dei campioni sull'orologio del sensore, collocati sui tempi di arrivo (vedi sopra).

    `periodo_di_riserva_ns`: il periodo da usare se questo flusso non ha tratti abbastanza lunghi e
    regolari per misurarlo (per esempio quello misurato su altri sensori dello stesso modello)."""
    arrivi_ns = np.asarray(arrivi_ns, dtype=np.int64)
    n = len(arrivi_ns)
    dagli_angoli, _ = _tempi_dagli_angoli(np.asarray(angoli_deg, float), np.asarray(giro_dps, float))
    stesso_gruppo = arrivi_ns[1:] == arrivi_ns[:-1]
    chiusure_tutte = np.concatenate([np.flatnonzero(~stesso_gruppo), [n - 1]])
    nominale = float(periodo_nominale_ns)

    # Gli angoli dicono quali campioni sono contigui (il filtro a bordo integra con il passo nominale:
    # da loro viene sempre il periodo nominale, non quello vero). Dentro un gruppo sempre contigui.
    contigui = stesso_gruppo | (np.abs(dagli_angoli - nominale) < TOLLERANZA_PERIODO * nominale)
    # Due passate: gli scalini si cercano togliendo la deriva del periodo, che prima va stimato.
    riserva = float(periodo_di_riserva_ns) if periodo_di_riserva_ns else nominale
    periodo, misurato = riserva, False
    for _ in range(2):
        inizi, fini = _tratti(contigui, chiusure_tutte, arrivi_ns, periodo)
        # Il periodo vero dagli arrivi, lungo i tratti lunghi e regolari; altrimenti quello di riserva.
        stimato = _periodo_dagli_arrivi(inizi, fini, chiusure_tutte, arrivi_ns, nominale)
        misurato = stimato is not None and 0.97 * nominale <= stimato <= 1.03 * nominale
        periodo = float(stimato) if misurato else riserva

    tempi = np.empty(n, dtype=np.float64)
    for inizio, fine in zip(inizi, fini, strict=True):
        relativi = np.arange(fine - inizio) * periodo
        # I campioni che chiudono un gruppo: lì il tempo di arrivo è "dopo" il campione.
        chiusure = chiusure_tutte[(chiusure_tutte >= inizio) & (chiusure_tutte < fine)]
        tempi[inizio:fine] = float((arrivi_ns[chiusure] - relativi[chiusure - inizio]).min()) + relativi

    # Ogni tratto è al suo tempo più tardo possibile: se sovrappone il successivo, è collocato tardi e si
    # tira indietro (dall'ultimo al primo), mai il successivo avanti oltre i suoi arrivi.
    for k in range(len(inizi) - 1, 0, -1):
        eccesso = tempi[fini[k - 1] - 1] - (tempi[inizi[k]] - periodo)
        if eccesso > 0:
            tempi[inizi[k - 1] : fini[k - 1]] -= eccesso
    persi = sum(max(0, round((tempi[i] - tempi[i - 1]) / periodo) - 1) for i in inizi[1:])
    ritardi = arrivi_ns[chiusure_tutte] - tempi[chiusure_tutte]
    durate = [(fine - inizio - 1) * periodo / 1e9 for inizio, fine in zip(inizi, fini, strict=True)]
    return OrologioImu(
        np.rint(tempi).astype(np.int64), periodo, misurato, len(inizi), max(durate), persi,
        float(np.median(ritardi)) / 1e6 if len(ritardi) else 0.0, np.asarray(inizi, dtype=np.int64),
    )  # fmt: skip
