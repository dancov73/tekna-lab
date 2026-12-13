"""I punti del corpo riconosciuti in automatico da una rete: a quali punti del vocabolario
corrispondono, come si segue l'atleta da un fotogramma al successivo, dove il risultato è da controllare.

La rete (RTMPose, schema Halpe26) dà 26 punti per fotogramma, ognuno con un voto di fiducia da 0 a 1.
Sono centri articolari stimati a vista, non i reperi del vocabolario: valgono come proposte. Le
corrispondenze dichiarate, dove il punto della rete non è proprio quello del vocabolario:

- anca: il centro dell'articolazione, non il grande trocantere;
- punta: l'alluce, non la punta della scarpa;
- metatarso: il mignolo, qualche centimetro più avanti della testa del quinto metatarso;
- vertice: il punto «testa» della rete.

Mandibola e mano non ci sono: il modello di de Leva resta incompleto, quello di Dempster no.

I dubbi si cercano con due regole, tutte e due sul moto previsto a velocità costante:

- **scambio**: per una coppia destra-sinistra (ginocchia, caviglie…), se scambiando i due punti il
  moto torna regolare molto meglio che lasciandoli come sono (due volte meglio, e di più del
  tremolio solito della rete), lì i lati forse si scambiano. Il
  confronto si fa a uno, due, quattro… fotogrammi di distanza, fino a 35 millesimi: uno scambio fatto mentre
  i due punti coincidono (le ginocchia che si incrociano) non fa saltare niente, si vede solo dopo, e
  allora il fotogramma dello scambio è quello in cui i punti erano più vicini. A distanza il sospetto
  deve durare qualche fotogramma, perché due punti che si incrociano davvero per un attimo sembrano
  scambiati. Gli scambi dividono il video in pezzi a lati alterni; quale dei due gruppi sia quello
  sbagliato il moto non lo dice: si segnala il più corto, perché la rete sbaglia per un tratto, non
  per quasi tutto il video. Le coppie dello stesso arto scambiate insieme fanno un dubbio solo;
- **salto**: un punto che si allontana da dove era atteso molto più del suo solito.

Sono regole semplici, tarate su dati finti: dicono dove guardare, non che cosa è sbagliato. Punti
che restano sovrapposti (le due spalle viste di lato) non si possono distinguere, e non si segnalano.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

DA_HALPE26 = {
    3: "orecchio sx", 4: "orecchio dx", 5: "spalla sx", 6: "spalla dx", 7: "gomito sx", 8: "gomito dx",
    9: "polso sx", 10: "polso dx", 11: "anca sx", 12: "anca dx", 13: "ginocchio sx", 14: "ginocchio dx",
    15: "caviglia sx", 16: "caviglia dx", 17: "vertice", 20: "punta sx", 21: "punta dx",
    22: "metatarso sx", 23: "metatarso dx", 24: "tallone sx", 25: "tallone dx",
}  # fmt: skip
"""Posto del punto fra i 26 della rete → punto del vocabolario manuale. Naso, occhi, collo e centro
del bacino non hanno un punto nel vocabolario."""

COPPIE = (
    "orecchio",
    "spalla",
    "gomito",
    "polso",
    "anca",
    "ginocchio",
    "caviglia",
    "tallone",
    "metatarso",
    "punta",
)
"""I punti che esistono a destra e a sinistra: quelli che la rete può scambiare."""
ARTI = {
    "gamba": ("ginocchio", "caviglia", "tallone", "metatarso", "punta"),
    "braccio": ("gomito", "polso"),
    "tronco": ("orecchio", "spalla", "anca"),
}
"""Le coppie che di solito si scambiano insieme: un dubbio le raccoglie in un tratto solo."""
SCHELETRO = (
    ("vertice", "orecchio"), ("orecchio", "spalla"), ("spalla", "gomito"), ("gomito", "polso"),
    ("spalla", "anca"), ("anca", "ginocchio"), ("ginocchio", "caviglia"), ("caviglia", "tallone"),
    ("caviglia", "metatarso"), ("metatarso", "punta"),
)  # fmt: skip
"""I segmenti da disegnare fra i punti, per lato (il vertice è uno solo)."""

FIDUCIA_SICURA = 0.5
"""Dal voto della rete in su il punto è misurato; sotto è stimato (coperto o incerto)."""
FIDUCIA_MINIMA = 0.1
"""Sotto questo voto il punto non si tiene: la rete non l'ha trovato."""
FIDUCIA_PERSA = 0.3
"""Voto medio dei punti sotto il quale l'atleta è perso e va cercato di nuovo nel fotogramma."""
MARGINE_RIQUADRO = 0.10
"""Di quanto si allarga, per lato, il riquadro dei punti per il fotogramma dopo."""
CONFRONTABILE = 0.35
"""Nella scelta dell'atleta un'altra persona conta se è grande almeno questa frazione della più grande
(il lato più lungo del riquadro): chi passa lontano sullo sfondo no. Un atleta raccolto sui blocchi è
circa la metà di una persona in piedi accanto a lui."""
RIPROVA_FRAME = 30
"""Perso l'atleta, per tanti fotogrammi lo si riprova a trovare dove dovrebbe essere, prima di cercare
le persone nel fotogramma: di solito è ancora lì, coperto o in una posa difficile."""
VICINO = 1.0
"""Una persona trovata nel fotogramma è l'atleta perso solo se sta entro tante sue taglie da dove lo si
aspettava: mai un'altra figura, per quanto grande."""
MEMORIA_MOTO = 8
"""Su quanti degli ultimi fotogrammi buoni si misura come si muoveva l'atleta, per prevedere dov'è."""
SCAMBIO_RAPPORTO = 0.5
"""Lo scambio è sospetto se, scambiando, lo scarto dal moto previsto scende sotto questa frazione…"""
SCAMBIO_MINIMO = 0.04
"""…se scende almeno di questa frazione della taglia dell'atleta (la sua altezza in pixel): due punti
quasi sovrapposti non dicono niente…"""
SCAMBIO_VOLTE = 2.0
"""…e di almeno tante volte lo scarto solito (mediano) di quella coppia: il tremolio della rete, da
solo, non deve bastare. Su corse finte con un tremolio fino all'1% della taglia, da 60 a 465
fotogrammi al secondo: con 1,5 resta qualche dubbio falso, con 3 gli scambi fatti all'incrocio
delle gambe non si vedono più."""
ORIZZONTI = (1, 2, 4, 8, 16)
"""A quanti fotogrammi di distanza si confronta il moto previsto con quello trovato…"""
ORIZZONTE_MASSIMO_S = 0.035
"""…finché la distanza resta sotto questo tempo: più in là una gamba che corre non va più a velocità
costante. A 240 fotogrammi al secondo sono otto fotogrammi, a 30 uno solo."""
SALTO_MINIMO = 0.06
"""Un salto è sospetto oltre questa frazione della taglia…"""
SALTO_VOLTE = 8.0
"""…e oltre tante volte lo scarto tipico (mediano) di quel punto."""
UNISCI_ENTRO = 5
"""Due dubbi dello stesso arto a meno di tanti fotogrammi sono un tratto solo."""


@dataclass(frozen=True)
class Dubbio:
    """Un tratto in cui i punti riconosciuti sono da controllare."""

    primo: int
    ultimo: int
    """Primo e ultimo fotogramma del tratto."""
    punti: tuple[str, ...]
    """I punti coinvolti; per uno scambio i nomi senza lato ("ginocchio"), altrimenti con il lato."""
    motivo: str
    """ "scambio" (forse destra e sinistra scambiate) oppure "salto" (il punto salta)."""
    ampiezza_px: float
    """Di quanto il punto si scosta da dove era atteso, nel caso peggiore."""

    def in_dict(self) -> dict:
        return {
            "da": self.primo, "a": self.ultimo, "punti": list(self.punti), "motivo": self.motivo,
            "ampiezza_px": round(self.ampiezza_px, 1),
        }  # fmt: skip

    @classmethod
    def da_dict(cls, dati: dict) -> Dubbio:
        return cls(
            int(dati["da"]),
            int(dati["a"]),
            tuple(dati["punti"]),
            dati["motivo"],
            float(dati.get("ampiezza_px", 0.0)),
        )


def riquadro_dei_punti(xy: np.ndarray, fiducia: np.ndarray) -> np.ndarray | None:
    """Dove cercare l'atleta nel fotogramma dopo: il riquadro dei punti trovati, un po' allargato.
    None se l'atleta è perso (voto medio troppo basso, o meno di quattro punti trovati)."""
    buoni = fiducia >= FIDUCIA_PERSA
    if float(np.mean(fiducia)) < FIDUCIA_PERSA or int(buoni.sum()) < 4:
        return None
    minimo, massimo = xy[buoni].min(axis=0), xy[buoni].max(axis=0)
    margine = (massimo - minimo) * MARGINE_RIQUADRO
    return np.concatenate([minimo - margine, massimo + margine])


def scegli_persona(riquadri: np.ndarray, semi: np.ndarray | None = None) -> np.ndarray | None:
    """Fra le persone trovate (righe x1, y1, x2, y2, voto) quella da seguire: chi contiene più punti
    segnati dal coach in quel fotogramma (`semi`, n × 2); senza, la più grande."""
    if not len(riquadri):
        return None
    if semi is not None and len(semi):
        dentro = [
            int(
                np.sum(
                    (semi[:, 0] >= r[0]) & (semi[:, 0] <= r[2]) & (semi[:, 1] >= r[1]) & (semi[:, 1] <= r[3])
                )
            )
            for r in riquadri
        ]
        if max(dentro) > 0:
            return riquadri[int(np.argmax(dentro)), :4]
    aree = (riquadri[:, 2] - riquadri[:, 0]) * (riquadri[:, 3] - riquadri[:, 1])
    return riquadri[int(np.argmax(aree)), :4]


def _taglie(riquadri: np.ndarray) -> np.ndarray:
    """Il lato più lungo di ogni riquadro."""
    return np.maximum(riquadri[:, 2] - riquadri[:, 0], riquadri[:, 3] - riquadri[:, 1])


def da_chiedere(riquadri: np.ndarray, semi: np.ndarray | None = None) -> bool:
    """Vero se fra le persone trovate (righe x1, y1, x2, y2, voto) non si sa chi è l'atleta: nessun
    punto segnato dal coach lo dice, e ce n'è più di una di taglia confrontabile. Allora si chiede."""
    if len(riquadri) < 2:
        return False
    if semi is not None and len(semi):
        x, y = semi[:, 0][:, None], semi[:, 1][:, None]
        dentro = (x >= riquadri[:, 0]) & (x <= riquadri[:, 2]) & (y >= riquadri[:, 1]) & (y <= riquadri[:, 3])
        if dentro.any():
            return False
    taglie = np.sort(_taglie(riquadri))[::-1]
    return bool(taglie[1] >= CONFRONTABILE * taglie[0])


def riquadro_previsto(ultimi: list[tuple[int, np.ndarray]], indice: int) -> np.ndarray:
    """Dove dovrebbe essere l'atleta nel fotogramma `indice`, dagli ultimi riquadri buoni (fotogramma,
    riquadro): l'ultimo, spostato come si stava muovendo. Oltre RIPROVA_FRAME fotogrammi di distanza il
    moto non si prolunga più: più in là non dice niente."""
    ultimo_indice, ultimo = ultimi[-1]
    primo_indice, primo = ultimi[0]
    if ultimo_indice == primo_indice:
        return ultimo
    centro = lambda r: np.array([(r[0] + r[2]) / 2, (r[1] + r[3]) / 2])  # noqa: E731
    velocita = (centro(ultimo) - centro(primo)) / (ultimo_indice - primo_indice)
    passi = float(np.clip(indice - ultimo_indice, -RIPROVA_FRAME, RIPROVA_FRAME))
    return ultimo + np.tile(velocita * passi, 2)


def persona_vicina(riquadri: np.ndarray, previsto: np.ndarray) -> np.ndarray | None:
    """Fra le persone trovate, l'atleta perso: quella più vicina a dove lo si aspettava (`previsto`,
    x1, y1, x2, y2), se sta entro VICINO volte la sua taglia. Altrimenti None: meglio un fotogramma
    vuoto che i punti di un'altra persona."""
    if not len(riquadri):
        return None
    atteso = np.array([(previsto[0] + previsto[2]) / 2, (previsto[1] + previsto[3]) / 2])
    taglia = max(previsto[2] - previsto[0], previsto[3] - previsto[1])
    centri = np.column_stack([(riquadri[:, 0] + riquadri[:, 2]) / 2, (riquadri[:, 1] + riquadri[:, 3]) / 2])
    distanze = np.hypot(*(centri - atteso).T)
    vicina = int(np.argmin(distanze))
    return riquadri[vicina, :4] if distanze[vicina] <= VICINO * taglia else None


def _scarto(valori: np.ndarray) -> np.ndarray:
    """La lunghezza di ogni vettore (n × 2 → n); NaN dove manca."""
    return np.hypot(valori[..., 0], valori[..., 1])


def _scarti(a: np.ndarray, b: np.ndarray, centri: np.ndarray, h: int) -> tuple[np.ndarray, np.ndarray]:
    """Per ogni centro c: di quanto i punti al fotogramma c+h si scostano da dove il moto dei
    fotogrammi c−h e c li faceva attendere, lasciandoli come sono e scambiandoli. Sommati sulle coppie."""
    attesi_a, attesi_b = 2 * a[centri] - a[centri - h], 2 * b[centri] - b[centri - h]
    cosi = _scarto(a[centri + h] - attesi_a) + _scarto(b[centri + h] - attesi_b)
    scambiando = _scarto(b[centri + h] - attesi_a) + _scarto(a[centri + h] - attesi_b)
    validi = np.isfinite(cosi + scambiando)
    return np.where(validi, cosi, 0.0).sum(axis=1), np.where(validi, scambiando, 0.0).sum(axis=1)


def _passaggi(
    sinistri: np.ndarray, destri: np.ndarray, soglie: np.ndarray, orizzonti: tuple[int, ...]
) -> list[tuple[int, float]]:
    """Dove destra e sinistra si scambiano, in un tratto di fotogrammi consecutivi: (fotogramma,
    ampiezza). `sinistri` e `destri`: le posizioni dei punti da guardare insieme (n × punti × 2, NaN
    dove mancano); di solito una coppia sola."""
    a, b = sinistri.copy(), destri.copy()
    n = len(a)
    # Quanto sbaglia di solito il moto previsto, a ogni distanza: è la misura del tremolio della rete.
    solito = {}
    for h in orizzonti:
        scarti = _scarti(a, b, np.arange(h, n - h), h)[0]
        solito[h] = float(np.median(scarti[scarti > 0])) if np.any(scarti > 0) else 0.0
    passaggi: list[tuple[int, float]] = []
    da = 1
    while da < n:
        trovato: tuple[int, int, int, float] | None = (
            None  # (fine della finestra, orizzonte, centro, ampiezza)
        )
        for h in orizzonti:
            centri = np.arange(max(h, da - 1), n - h)
            if not len(centri):
                continue
            # Dal fotogramma c−h e dal c si prevede il c+h: lo scambio, se c'è, sta fra c e c+h.
            cosi, scambiando = _scarti(a, b, centri, h)
            guadagno = np.maximum(soglie[centri + h], SCAMBIO_VOLTE * solito[h])
            sospetti = (scambiando < SCAMBIO_RAPPORTO * cosi) & (cosi - scambiando > guadagno)
            # A distanza il moto previsto sbaglia di più, e due punti che si stanno incrociando
            # sembrano scambiati per qualche fotogramma: il sospetto deve durare metà dell'orizzonte.
            durata = max(1, h // 2)
            if durata > 1:
                sospetti = np.convolve(sospetti, np.ones(durata), "valid") == durata
            if not sospetti.any():
                continue
            primo = int(np.argmax(sospetti))
            c = int(centri[primo])
            if trovato is None or c + h < trovato[0]:
                trovato = (c + h, h, c, float(cosi[primo]) / (2 * a.shape[1]))
        if trovato is None:
            break
        _, h, c, ampiezza = trovato
        # Nella finestra, lo scambio è dove i punti di destra e di sinistra erano più vicini.
        finestra = np.arange(c + 1, c + h + 1)
        distanze = np.nansum(_scarto(a[finestra] - b[finestra]), axis=1)
        t = int(finestra[int(np.argmin(distanze))])
        passaggi.append((t, ampiezza))
        a[t:], b[t:] = b[t:].copy(), a[t:].copy()  # da qui i punti si leggono scambiati
        da = t + 1
    return passaggi


def _scambi(
    sinistri: np.ndarray,
    destri: np.ndarray,
    vicini: np.ndarray,
    taglia: np.ndarray,
    orizzonti: tuple[int, ...] = (1,),
) -> list[tuple[int, int, float]]:
    """I tratti (primo, ultimo posto, ampiezza) in cui destra e sinistra sono forse scambiate. Ogni
    tratto di fotogrammi consecutivi si guarda per conto suo: dopo un buco non si sa più da che parte
    stanno."""
    soglie = SCAMBIO_MINIMO * taglia
    inizi = np.flatnonzero(~vicini)
    tratti: list[tuple[int, int, float]] = []
    for inizio, fine in zip(inizi, [*inizi[1:], len(vicini)], strict=True):
        passaggi = _passaggi(sinistri[inizio:fine], destri[inizio:fine], soglie[inizio:fine], orizzonti)
        if not passaggi:
            continue
        # I passaggi dividono il tratto in pezzi a lati alterni: si segnala il gruppo più corto.
        confini = [0, *(t for t, _ in passaggi), fine - inizio]
        pezzi = [(confini[k], confini[k + 1] - 1, k % 2) for k in range(len(confini) - 1)]
        durata = [sum(u - p + 1 for p, u, gruppo in pezzi if gruppo == g) for g in (0, 1)]
        sbagliato = 1 if durata[1] <= durata[0] else 0
        ampiezza = dict(passaggi)
        tratti += [
            (inizio + p, inizio + u, max(ampiezza.get(p, 0.0), ampiezza.get(u + 1, 0.0)))
            for p, u, gruppo in pezzi
            if gruppo == sbagliato
        ]
    return tratti


def _salti(p: np.ndarray, vicini: np.ndarray, taglia: np.ndarray) -> list[tuple[int, int, float]]:
    """I tratti (primo, ultimo posto, ampiezza) in cui un punto salta via da dove era atteso."""
    n = len(p)
    scarti = np.full(n, np.nan)
    if n > 2:
        attesi = 2 * p[1:-1] - p[:-2]
        scarti[2:] = _scarto(p[2:] - attesi)
        scarti[2:][~(vicini[2:] & vicini[1:-1])] = np.nan
    validi = scarti[np.isfinite(scarti)]
    if not len(validi):
        return []
    soglia = np.maximum(SALTO_MINIMO * taglia, SALTO_VOLTE * float(np.median(validi)))
    posti = np.flatnonzero(np.nan_to_num(scarti, nan=0.0) > soglia)
    tratti: list[tuple[int, int, float]] = []
    for posto in posti.tolist():
        # Un salto lascia il segno anche nei due fotogrammi dopo (il moto previsto parte da lui).
        if tratti and posto - tratti[-1][1] <= 2 + UNISCI_ENTRO:
            primo, _ultimo, ampiezza = tratti[-1]
            tratti[-1] = (primo, posto, max(ampiezza, float(scarti[posto])))
        else:
            tratti.append((posto, posto, float(scarti[posto])))
    # Il tratto finisce dove il punto è tornato: gli ultimi due scarti sono l'eco del rientro.
    return [(primo, max(primo, ultimo - 2), ampiezza) for primo, ultimo, ampiezza in tratti]


def trova_dubbi(
    indici: np.ndarray, tracce: dict[str, np.ndarray], taglia: np.ndarray, periodo_s: float | None = None
) -> list[Dubbio]:
    """I tratti da controllare. `indici`: i fotogrammi riconosciuti, crescenti; `tracce`: per ogni punto
    del vocabolario le posizioni in quei fotogrammi (n × 2, NaN dove manca); `taglia`: l'altezza
    dell'atleta in pixel in ogni fotogramma; `periodo_s`: il tempo fra un fotogramma e il successivo
    (senza, il moto si confronta solo da un fotogramma all'altro)."""
    orizzonti = tuple(
        h for h in ORIZZONTI if h == 1 or (periodo_s is not None and h * periodo_s <= ORIZZONTE_MASSIMO_S)
    )
    indici = np.asarray(indici, dtype=np.int64)
    if len(indici) < 3:
        return []
    vicini = np.concatenate([[False], np.diff(indici) == 1])
    grezzi: list[
        tuple[str, int, int, tuple[str, ...], float]
    ] = []  # (motivo e arto, primo, ultimo, punti, ampiezza)
    scambiati: dict[str, list[tuple[int, int]]] = {}
    for arto, coppie in ARTI.items():
        for coppia in coppie:
            a, b = tracce.get(f"{coppia} sx"), tracce.get(f"{coppia} dx")
            if a is None or b is None:
                continue
            for primo, ultimo, ampiezza in _scambi(a[:, None], b[:, None], vicini, taglia, orizzonti):
                grezzi.append((f"scambio {arto}", primo, ultimo, (coppia,), ampiezza))
                scambiati.setdefault(coppia, []).append((primo, ultimo))
    for nome, posizioni in tracce.items():
        coppia = nome.rsplit(" ", 1)[0]
        for primo, ultimo, ampiezza in _salti(posizioni, vicini, taglia):
            # Dentro uno scambio, e dove comincia o finisce, il punto salta per forza: è lo stesso dubbio.
            if any(i - 2 <= primo <= j + 3 for i, j in scambiati.get(coppia, [])):
                continue
            grezzi.append((f"salto {nome}", primo, ultimo, (nome,), ampiezza))
    grezzi.sort(key=lambda g: (g[0], g[1]))
    uniti: list[list] = []
    for chiave, primo, ultimo, punti, ampiezza in grezzi:
        if uniti and uniti[-1][0] == chiave and primo - uniti[-1][2] <= UNISCI_ENTRO:
            ultima = uniti[-1]
            ultima[2] = max(ultima[2], ultimo)
            ultima[3] = tuple(dict.fromkeys([*ultima[3], *punti]))
            ultima[4] = max(ultima[4], ampiezza)
        else:
            uniti.append([chiave, primo, ultimo, punti, ampiezza])
    dubbi = [
        Dubbio(int(indici[primo]), int(indici[ultimo]), punti, chiave.split(" ", 1)[0], ampiezza)
        for chiave, primo, ultimo, punti, ampiezza in uniti
    ]
    return sorted(dubbi, key=lambda d: (d.primo, d.ultimo, d.punti))


# --------------------------------------------------------------------------- sensori sul corpo

SEGMENTO_MINIMO = 0.03
"""Un segmento più corto di questa frazione della taglia (le due anche viste di lato) non dice da che
parte è girato: un sensore non ci si lega con un clic."""


@dataclass(frozen=True)
class Ancora:
    """Dove sta un sensore rispetto a un segmento del corpo, così lo segue in ogni fotogramma: lungo
    il segmento da `a` a `b`, e di lato, in lunghezze del segmento."""

    a: str
    b: str
    lungo: float = 0.5
    """0 sul punto `a`, 1 sul punto `b`."""
    fuori: float = 0.0
    """Lo scostamento di lato (a sinistra andando da `a` a `b`, con le y verso il basso), in lunghezze
    del segmento: il sensore sul dorso del piede sta un po' fuori dalla linea caviglia-metatarso."""

    def posizione(self, pa: np.ndarray, pb: np.ndarray) -> np.ndarray:
        """Il sensore dati i due punti (anche tanti fotogrammi insieme: n × 2)."""
        pa, pb = np.asarray(pa, dtype=np.float64), np.asarray(pb, dtype=np.float64)
        lungo_il_segmento = pb - pa
        di_lato = np.stack([lungo_il_segmento[..., 1], -lungo_il_segmento[..., 0]], axis=-1)
        return pa + self.lungo * lungo_il_segmento + self.fuori * di_lato

    def descrizione(self) -> str:
        """ "fra caviglia dx e metatarso dx", "fra le due anche"."""
        base_a, base_b = self.a.rsplit(" ", 1)[0], self.b.rsplit(" ", 1)[0]
        if base_a == base_b and self.a != self.b:
            plurale = {"anca": "anche", "spalla": "spalle", "orecchio": "orecchie"}.get(base_a)
            return f"fra le due {plurale}" if plurale else f"fra {self.a} e {self.b}"
        if self.a[-3:] == self.b[-3:] and self.a[-3:] in (" dx", " sx"):
            return f"fra {base_a} e {self.b}"
        return f"fra {self.a} e {self.b}"

    def in_dict(self) -> dict:
        return {"a": self.a, "b": self.b, "lungo": round(self.lungo, 3), "fuori": round(self.fuori, 3)}

    @classmethod
    def da_dict(cls, dati: dict) -> Ancora:
        return cls(dati["a"], dati["b"], float(dati.get("lungo", 0.5)), float(dati.get("fuori", 0.0)))


def segmenti_del_corpo() -> list[tuple[str, str]]:
    """I segmenti a cui si può legare un sensore: quelli dello scheletro, per lato, e i due che vanno
    da un lato all'altro (anche e spalle)."""
    segmenti = [
        (a if a == "vertice" else f"{a} {lato}", f"{b} {lato}") for lato in ("dx", "sx") for a, b in SCHELETRO
    ]
    return [*segmenti, ("anca sx", "anca dx"), ("spalla sx", "spalla dx")]


def ancora_piu_vicina(xy: tuple[float, float], punti: dict[str, tuple[float, float]]) -> Ancora | None:
    """Il segmento del corpo più vicino a un clic, e dove il clic cade rispetto a lui. `punti`: i punti
    presenti nel fotogramma. None se non c'è nessun segmento abbastanza lungo da dire dov'è girato."""
    dove = np.asarray(xy, dtype=np.float64)
    presenti = [(a, b) for a, b in segmenti_del_corpo() if a in punti and b in punti]
    if not presenti:
        return None
    tutti = np.array([punti[n] for coppia in presenti for n in coppia])
    taglia = float(np.max(np.ptp(tutti, axis=0)))
    migliore: tuple[float, Ancora] | None = None
    for a, b in presenti:
        pa, pb = np.asarray(punti[a], dtype=np.float64), np.asarray(punti[b], dtype=np.float64)
        segmento = pb - pa
        quadrato = float(segmento @ segmento)
        if quadrato <= max((SEGMENTO_MINIMO * taglia) ** 2, 1e-12):
            continue
        lungo = float((dove - pa) @ segmento) / quadrato
        fuori = float((dove - pa) @ np.array([segmento[1], -segmento[0]])) / quadrato
        # Oltre i due capi conta la distanza dal capo: un clic sotto il piede non va alla coscia.
        vicino = pa + min(max(lungo, 0.0), 1.0) * segmento
        distanza = float(np.hypot(*(dove - vicino)))
        if migliore is None or distanza < migliore[0]:
            migliore = (distanza, Ancora(a, b, lungo, fuori))
    return None if migliore is None else migliore[1]


def ancora_predefinita(posizione: str) -> Ancora | None:
    """Dove sta di solito un sensore, dal nome della sua posizione: sul piede fra caviglia e metatarso,
    sul sacro fra le due anche, sul dorso fra le due spalle. None se il nome non dice niente."""
    nome = posizione.lower()
    # «piede dx», «piedeSX», «piede sinistro»: il lato sta in fondo a una parola.
    trovato = re.search(r"(sx|dx|sinistr|destr)", nome)
    lato = None if trovato is None else "sx" if trovato.group(1) in ("sx", "sinistr") else "dx"
    if "pied" in nome and lato:
        return Ancora(f"caviglia {lato}", f"metatarso {lato}")
    if any(parola in nome for parola in ("sacro", "bacino", "pelvi")):
        return Ancora("anca sx", "anca dx")
    if any(parola in nome for parola in ("dorso", "schiena", "torace")):
        return Ancora("spalla sx", "spalla dx")
    return None
