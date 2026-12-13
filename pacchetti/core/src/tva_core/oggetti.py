"""Gli oggetti della scena: cose ferme con un nome, una forma e delle dimensioni
(`tekna-lab-tipi-di-analisi.md` §4.1): la linea di partenza, un blocco, poi un ostacolo, un'asse di battuta.

Quali oggetti servono lo dice il tipo di analisi (`tva_core.tipi`). Di ognuno il coach dice:

- **dove sta**: con un clic sul video, sul suo punto di riferimento, in ogni camera; oppure scrivendo a
  quanti metri dalla linea sta, lungo la corsa;
- **com'è fatto**: scrivendo le sue dimensioni (l'inclinazione di un blocco, l'altezza di un ostacolo).
  Cambiano con l'attrezzo, la categoria e la gara: non sono mai sottintese. Finché una dimensione non è
  detta l'oggetto si disegna con un valore qualunque, e fra le misure quella dimensione non c'è. Una
  dimensione si può anche **misurare sul video**, portando la maniglia della sagoma sull'oggetto vero:
  vale dove il coach non ne ha detta una, e più di quella della gara, che parla di tutti gli ostacoli.

Un numero scritto vale più del clic: con il piano della corsa calibrato e la linea messa, l'oggetto sta
dove dice il numero, e sul video si vede se cade al posto giusto. Senza numero, la distanza si misura sul
video dal clic, con la calibrazione.

La linea è l'origine: le distanze lungo la corsa si contano da lei, positive nel verso di corsa. Tutto sta
nel piano della corsa (x in avanti, y in alto): di un oggetto largo si vede la sezione in quel piano.

Di alcuni oggetti ce ne possono essere quanti si vuole (gli ostacoli): il tipo dice com'è fatto uno, e
nella scena ognuno ha la chiave del tipo con un numero (`ostacolo_1`, `ostacolo_2`). Le loro dimensioni
possono venire dalla gara (`tva_core.gare`): valgono finché il coach non ne scrive una sua.

Le chiavi degli oggetti, delle forme e delle dimensioni finiscono nei file di sessione: una volta usate
non si cambiano.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from itertools import pairwise

import numpy as np

from tva_core.calibrazione import Calibrazione
from tva_core.gare import ALTEZZE_DI_GARA
from tva_core.tipi import OggettoDelTipo, TipoAnalisi

LINEA = "linea"
"""La chiave dell'oggetto da cui si contano le distanze lungo la corsa."""

ALTEZZA_DELLA_LINEA_M = 1.5
"""Sul video la linea è la verticale sopra di lei, alta così: è un disegno, non una misura."""
LUNGHEZZA_DELLA_PEDANA_M = 0.2
"""Quanto è lunga, nel disegno, la pedana di un blocco: è un disegno, non una misura."""
LARGHEZZA_DELLA_PEDANA_M = 0.12
"""Quanto è larga la pedana di un blocco nello spazio: è un disegno, non una misura."""
LARGHEZZA_DELLA_LINEA_M, LUNGHEZZA_DELLA_LINEA_M = 0.05, 1.22
"""Nello spazio la linea è una striscia a terra: larga 5 cm, lunga quanto una corsia. È un disegno."""
LARGHEZZA_DELL_OSTACOLO_M, BASE_DELL_OSTACOLO_M = 1.20, 0.70
"""Quanto è largo un ostacolo, da un montante all'altro, e quanto sono lunghi i suoi piedi, che guardano
verso chi arriva. Sono misure di disegno: l'altezza, invece, si dice."""
SBARRA_DELL_OSTACOLO_M, SEZIONE_DELL_OSTACOLO_M = 0.07, 0.03
"""Quanto è alta la sbarra in cima, e quanto sono grossi montanti e piedi: un disegno."""
LARGHEZZA_DELL_ASSE_M, LUNGHEZZA_DELL_ASSE_M, SEGNO_DELLA_LINEA_M = 0.20, 1.22, 0.30
"""L'asse di battuta: quanto è larga lungo la corsa, quanto è lunga di traverso, e quanto è alto il
segno che sul video sta sopra la linea di stacco. Misure di disegno."""


@dataclass(frozen=True)
class Dimensione:
    """Una dimensione di una forma, che il coach può dire."""

    chiave: str
    nome: str
    unita: str
    minimo: float
    massimo: float
    passo: float
    per_disegnare: float
    """Il valore con cui l'oggetto si disegna finché la dimensione non è detta: non è una misura."""
    scelte: tuple[float, ...] = ()
    """I valori da offrire con un tocco: quelli delle gare."""


@dataclass(frozen=True)
class Forma:
    chiave: str
    dimensioni: tuple[Dimensione, ...] = ()

    def dimensione(self, chiave: str) -> Dimensione | None:
        return next((d for d in self.dimensioni if d.chiave == chiave), None)


INCLINAZIONE, ALTEZZA = "inclinazione_gradi", "altezza_m"

FORME: dict[str, Forma] = {
    "linea": Forma("linea"),
    "blocco": Forma("blocco", (Dimensione(INCLINAZIONE, "inclinazione", "°", 10.0, 90.0, 1.0, 45.0),)),
    "ostacolo": Forma(
        "ostacolo", (Dimensione(ALTEZZA, "altezza", "m", 0.20, 1.30, 0.01, 0.84, ALTEZZE_DI_GARA),)
    ),
    "asse": Forma("asse"),
}
"""Le forme che il programma sa disegnare. Di un blocco si dice l'inclinazione della pedana da terra, di
un ostacolo l'altezza. La linea e l'asse di battuta non hanno dimensioni da dire."""


@dataclass(frozen=True)
class OggettoMesso:
    """Quello che il coach ha detto di un oggetto. Sta nella sessione, fra le impostazioni («scena»)."""

    posti: Mapping[str, tuple[float, float]] = field(default_factory=dict)
    """Per ogni camera, il clic sul suo punto di riferimento, nel fotogramma codificato."""
    x_m: float | None = None
    """Metri dalla linea lungo la corsa, scritti dal coach: positivi nel verso di corsa. None: non detti."""
    dimensioni: Mapping[str, float] = field(default_factory=dict)
    """Le dimensioni dette, per chiave (vedi `Forma.dimensioni`)."""
    numero: int | None = None
    """Di un oggetto che in gara si ripete (un ostacolo): quale è, contando da 1 dalla partenza."""
    dal_video: Mapping[str, float] = field(default_factory=dict)
    """Le dimensioni misurate sul video con la maniglia della sagoma, per chiave: valgono dove il coach
    non ne ha detta una."""

    @property
    def vuoto(self) -> bool:
        detto = self.posti or self.dimensioni or self.dal_video
        return not detto and self.x_m is None and self.numero is None

    def in_dict(self) -> dict:
        dati: dict = {}
        if self.posti:
            dati["posti"] = {camera: [float(x), float(y)] for camera, (x, y) in self.posti.items()}
        if self.x_m is not None:
            dati["x_m"] = float(self.x_m)
        if self.dimensioni:
            dati["dimensioni"] = {chiave: float(valore) for chiave, valore in self.dimensioni.items()}
        if self.numero is not None:
            dati["numero"] = int(self.numero)
        if self.dal_video:
            dati["dal_video"] = {chiave: float(valore) for chiave, valore in self.dal_video.items()}
        return dati

    @classmethod
    def da_dict(cls, dati: Mapping) -> OggettoMesso:
        posti = {str(c): (float(p[0]), float(p[1])) for c, p in dict(dati.get("posti") or {}).items()}
        x, numero = dati.get("x_m"), dati.get("numero")
        dimensioni = {str(k): float(v) for k, v in dict(dati.get("dimensioni") or {}).items()}
        dal_video = {str(k): float(v) for k, v in dict(dati.get("dal_video") or {}).items()}
        return cls(
            posti,
            None if x is None else float(x),
            dimensioni,
            None if numero is None else int(numero),
            dal_video,
        )


def chiave_del_ripetuto(ripetuto: OggettoDelTipo, quale: int) -> str:
    """La chiave di uno degli oggetti che si ripetono: quella del tipo con il suo numero d'ordine."""
    return f"{ripetuto.chiave}_{quale}"


def quale_ripetuto(ripetuto: OggettoDelTipo | None, chiave: str) -> int | None:
    """Il numero d'ordine dentro la chiave di un oggetto che si ripete; None se la chiave non è sua."""
    if ripetuto is None:
        return None
    inizio, _, numero = chiave.rpartition("_")
    return int(numero) if inizio == ripetuto.chiave and numero.isdigit() and int(numero) > 0 else None


def uno_dei_ripetuti(ripetuto: OggettoDelTipo, quale: int) -> OggettoDelTipo:
    """Uno degli oggetti che si ripetono, com'è fatto quello del tipo: «ostacolo 2»."""
    return OggettoDelTipo(
        chiave_del_ripetuto(ripetuto, quale), f"{ripetuto.nome} {quale}", ripetuto.forma, ripetuto.dove,
        ripetuto.prima_della_linea,
    )  # fmt: skip


def oggetti_della_scena(
    tipo: TipoAnalisi | None, messi: Mapping[str, OggettoMesso]
) -> tuple[OggettoDelTipo, ...]:
    """Gli oggetti di una sessione: quelli fissi del tipo, nell'ordine in cui si mettono, e poi quelli
    che si ripetono di cui il coach ha detto qualcosa, in ordine di numero."""
    if tipo is None:
        return ()
    ripetuti = sorted(n for chiave in messi if (n := quale_ripetuto(tipo.ripetuto, chiave)) is not None)
    return (*tipo.oggetti, *(uno_dei_ripetuti(tipo.ripetuto, n) for n in ripetuti))


@dataclass(frozen=True)
class OggettoNelVideo:
    """Un oggetto come sta in una camera: dove si disegna e a quanti metri dalla linea."""

    oggetto: OggettoDelTipo
    posto: tuple[float, float] | None
    """Il suo punto di riferimento nel fotogramma codificato; None: in questa camera non si disegna."""
    dal_numero: bool
    """Il posto viene dalla distanza scritta, non dal clic."""
    nel_piano: tuple[float, float] | None
    """Il punto di riferimento sul piano della corsa, in metri: c'è con la calibrazione."""
    x_m: float | None
    """Metri dalla linea lungo la corsa, positivi nel verso di corsa; None se non si sa."""
    scritta: bool
    """La distanza l'ha scritta il coach (Dichiarato); altrimenti è misurata sul video."""
    dimensioni: Mapping[str, float]
    """Le dimensioni che valgono: quelle scritte dal coach; dove non ne ha scritte, quelle misurate sul
    video; dove non c'è nemmeno quella, quelle della gara."""
    dal_clic_m: float | None = None
    """Metri dalla linea misurati sul video dal clic, anche quando vale il numero scritto: messi accanto,
    dicono se il numero e il video vanno d'accordo."""
    della_gara: frozenset[str] = frozenset()
    """Le dimensioni che vengono dalla gara, non scritte dal coach."""
    numero: int | None = None
    """Di un oggetto che in gara si ripete: quale è, contando da 1 dalla partenza."""
    dal_video: frozenset[str] = frozenset()
    """Le dimensioni che vengono dalla misura sul video, non scritte dal coach."""

    @property
    def chiave(self) -> str:
        return self.oggetto.chiave

    @property
    def messo(self) -> bool:
        """Di lui si sa dove sta: c'è un clic in questa camera, o la distanza scritta."""
        return self.posto is not None or self.x_m is not None

    @property
    def dalla_linea_m(self) -> float | None:
        """La distanza dalla linea come la si dice: positiva dalla parte in cui l'oggetto deve stare
        (all'indietro per i blocchi)."""
        if self.x_m is None:
            return None
        return (-self.x_m if self.oggetto.prima_della_linea else self.x_m) + 0.0  # mai «-0.00»


def nel_video(
    oggetti: Iterable[OggettoDelTipo],
    messi: Mapping[str, OggettoMesso],
    id_video: str,
    calibrazione: Calibrazione | None,
    di_gara: Mapping[str, Mapping[str, float]] | None = None,
    origine: tuple[float, float] | None = None,
) -> list[OggettoNelVideo]:
    """Gli oggetti di un tipo come stanno in una camera. `calibrazione`: quella del piano della corsa di
    quella camera, se c'è. `di_gara`: per forma, le dimensioni che dà la gara scelta; valgono dove il
    coach non ne ha scritta una sua. `origine`: dove sta sul piano della corsa il punto da cui si contano
    le distanze, quando non è una linea messa sul video ma si sa dai numeri (la partenza di una gara, se
    la calibrazione conta i metri da lei)."""
    di_gara = di_gara or {}

    def sul_piano(posto: tuple[float, float] | None) -> tuple[float, float] | None:
        if calibrazione is None or posto is None:
            return None
        x, y = calibrazione.in_metri([posto])[0]
        return float(x), float(y)

    linea = sul_piano(messi.get(LINEA, OggettoMesso()).posti.get(id_video))
    if origine is not None and calibrazione is not None:
        linea = (float(origine[0]), float(origine[1]))
    risolti = []
    for oggetto in oggetti:
        messo = messi.get(oggetto.chiave, OggettoMesso())
        clic = messo.posti.get(id_video)
        sue = {d.chiave for d in FORME[oggetto.forma].dimensioni}
        misurate = {k: v for k, v in messo.dal_video.items() if k in sue and k not in messo.dimensioni}
        della_gara = {
            k: v
            for k, v in di_gara.get(oggetto.forma, {}).items()
            if k not in messo.dimensioni and k not in misurate
        }
        scritta = messo.x_m is not None and oggetto.chiave != LINEA
        del_clic = sul_piano(clic)
        dal_clic = None if del_clic is None or linea is None else del_clic[0] - linea[0]
        if scritta and linea is not None:  # il numero vale più del clic
            nel_piano = (linea[0] + messo.x_m, linea[1])
            x_px, y_px = calibrazione.in_pixel([nel_piano])[0]
            posto, dal_numero = (float(x_px), float(y_px)), True
        else:
            nel_piano, posto, dal_numero = del_clic, clic, False
        if oggetto.chiave == LINEA:  # la linea è l'origine: sta a zero, se c'è
            x, dal_clic = (None if clic is None else 0.0), None
        else:
            x = messo.x_m if scritta else dal_clic
        risolti.append(
            OggettoNelVideo(
                oggetto, posto, dal_numero, nel_piano, x, scritta,
                {**della_gara, **misurate, **messo.dimensioni},
                dal_clic, frozenset(della_gara), messo.numero, frozenset(misurate),
            )
        )  # fmt: skip
    return risolti


def contorno(forma: str, dimensioni: Mapping[str, float]) -> np.ndarray:
    """La linea che disegna un oggetto sul piano della corsa, in metri, a partire dal suo punto di
    riferimento (x in avanti, y in alto); è chiusa se torna al primo punto. Una dimensione non detta vale
    quella per disegnare.

    La linea: la verticale sopra di lei. Il blocco: la pedana, che da dove tocca terra (dalla parte della
    linea) sale all'indietro con la sua inclinazione, e il suo sostegno. L'ostacolo, visto di fianco: il
    piede, che va all'indietro verso chi arriva, e il montante fino alla cima. L'asse di battuta: l'asse
    a terra, che finisce sulla linea di stacco, e un segno sopra la linea."""
    if forma == "blocco":
        gradi = dimensioni.get(INCLINAZIONE, FORME["blocco"].dimensione(INCLINAZIONE).per_disegnare)
        indietro = -LUNGHEZZA_DELLA_PEDANA_M * math.cos(math.radians(gradi))
        in_alto = LUNGHEZZA_DELLA_PEDANA_M * math.sin(math.radians(gradi))
        return np.array([(0.0, 0.0), (indietro, in_alto), (indietro, 0.0), (0.0, 0.0)])
    if forma == "ostacolo":
        alto = altezza_dell_ostacolo(dimensioni)
        return np.array([(-BASE_DELL_OSTACOLO_M, 0.0), (0.0, 0.0), (0.0, alto)])
    if forma == "asse":
        return np.array([(-LARGHEZZA_DELL_ASSE_M, 0.0), (0.0, 0.0), (0.0, SEGNO_DELLA_LINEA_M)])
    return np.array([(0.0, 0.0), (0.0, ALTEZZA_DELLA_LINEA_M)])


def altezza_dell_ostacolo(dimensioni: Mapping[str, float]) -> float:
    """L'altezza con cui un ostacolo si disegna: quella detta, o quella per disegnare."""
    return dimensioni.get(ALTEZZA, FORME["ostacolo"].dimensione(ALTEZZA).per_disegnare)


def maniglia(forma: str, dimensioni: Mapping[str, float]) -> tuple[str, tuple[float, float]] | None:
    """La maniglia con cui sul video si regola la dimensione di una forma: quale dimensione è, e dove
    sta sul piano della corsa a partire dal punto di riferimento, in metri. In cima all'ostacolo, per
    l'altezza; in cima alla pedana del blocco, per l'inclinazione. None se la forma non ha dimensioni."""
    if forma == "ostacolo":
        return ALTEZZA, (0.0, altezza_dell_ostacolo(dimensioni))
    if forma == "blocco":
        indietro, in_alto = contorno(forma, dimensioni)[1]
        return INCLINAZIONE, (float(indietro), float(in_alto))
    return None


def dimensione_dalla_maniglia(forma: str, dx: float, dy: float) -> tuple[str, float] | None:
    """La dimensione che una forma ha quando la sua maniglia sta a (dx, dy) metri dal punto di
    riferimento, sul piano della corsa: l'altezza dell'ostacolo è quanto sta in alto; l'inclinazione del
    blocco è l'angolo da terra della pedana, che sale all'indietro. Il valore sta nei limiti della
    dimensione e ha il suo passo (un centimetro, un grado). None se la forma non ha dimensioni."""
    if forma == "ostacolo":
        chiave, valore = ALTEZZA, dy
    elif forma == "blocco":
        chiave, valore = INCLINAZIONE, math.degrees(math.atan2(dy, -dx))
    else:
        return None
    definita = FORME[forma].dimensione(chiave)
    valore = min(max(valore, definita.minimo), definita.massimo)
    return chiave, round(round(valore / definita.passo) * definita.passo, 6) + 0.0


def contorno_sul_video(oggetto: OggettoNelVideo, calibrazione: Calibrazione | None) -> np.ndarray | None:
    """Il contorno di un oggetto nel fotogramma codificato, con la prospettiva e la distorsione della
    calibrazione. None senza calibrazione, o se l'oggetto non è messo: lì di lui si sa al massimo il punto."""
    if calibrazione is None or oggetto.nel_piano is None:
        return None
    linea = contorno(oggetto.oggetto.forma, oggetto.dimensioni)
    # Si segmenta: con la prospettiva una linea resta dritta, con la distorsione dell'obiettivo no.
    tratti = [np.linspace(a, b, 8, endpoint=False) for a, b in pairwise(linea)]
    fitta = np.vstack([*tratti, linea[-1]])
    return calibrazione.in_pixel(fitta + oggetto.nel_piano)


@dataclass(frozen=True)
class Solido:
    """La forma di un oggetto nello spazio, attorno al suo punto di riferimento, in metri: x in avanti,
    y in alto, z verso la destra di chi corre."""

    triangoli: np.ndarray
    """Le sue facce: n × 3 vertici × 3."""
    spigoli: np.ndarray
    """I suoi bordi: m × 2 capi × 3."""


def _prisma(profilo: np.ndarray, mezza_larghezza: float) -> Solido:
    """Un profilo chiuso e convesso del piano della corsa (k × 2, senza ripetere il primo punto), largo
    da una parte e dall'altra del piano."""
    k = len(profilo)
    davanti = np.column_stack([profilo, np.full(k, mezza_larghezza)])
    dietro = np.column_stack([profilo, np.full(k, -mezza_larghezza)])
    triangoli, spigoli = [], []
    for i in range(1, k - 1):  # i due fianchi, a ventaglio dal primo punto
        triangoli += [(davanti[0], davanti[i], davanti[i + 1]), (dietro[0], dietro[i + 1], dietro[i])]
    for i in range(k):  # le facce fra un fianco e l'altro
        j = (i + 1) % k
        triangoli += [(dietro[i], dietro[j], davanti[j]), (dietro[i], davanti[j], davanti[i])]
        spigoli += [(davanti[i], davanti[j]), (dietro[i], dietro[j]), (dietro[i], davanti[i])]
    return Solido(np.array(triangoli), np.array(spigoli))


def _scatola(da: tuple[float, float, float], a: tuple[float, float, float]) -> np.ndarray:
    """Le dodici facce di una scatola dritta, da un angolo a quello opposto."""
    (x0, y0, z0), (x1, y1, z1) = da, a
    sezione = np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    scatola = _prisma(sezione, (z1 - z0) / 2)
    return np.add(scatola.triangoli, [0.0, 0.0, (z0 + z1) / 2])


def _ostacolo(alto: float) -> Solido:
    """Due piedi a terra che guardano all'indietro, due montanti e la sbarra in cima, da un bordo
    all'altro della corsia. I bordi sono quelli che servono a riconoscerlo: piedi, montanti, sbarra."""
    mezzo, grosso = LARGHEZZA_DELL_OSTACOLO_M / 2, SEZIONE_DELL_OSTACOLO_M
    sotto = alto - SBARRA_DELL_OSTACOLO_M
    facce, bordi = [], []
    for lato in (-1.0, 1.0):
        z0, z1 = sorted((lato * mezzo, lato * (mezzo - grosso)))
        facce.append(_scatola((-BASE_DELL_OSTACOLO_M, 0.0, z0), (0.0, grosso, z1)))  # il piede
        facce.append(_scatola((-grosso, 0.0, z0), (0.0, sotto, z1)))  # il montante
        z = lato * mezzo
        bordi += [((-BASE_DELL_OSTACOLO_M, 0.0, z), (0.0, 0.0, z)), ((0.0, 0.0, z), (0.0, alto, z))]
        bordi.append(((0.0, sotto, z), (0.0, alto, z)))
    facce.append(_scatola((-grosso, sotto, -mezzo), (0.0, alto, mezzo)))  # la sbarra
    bordi += [((0.0, alto, -mezzo), (0.0, alto, mezzo)), ((0.0, sotto, -mezzo), (0.0, sotto, mezzo))]
    return Solido(np.concatenate(facce), np.array(bordi))


def solido(forma: str, dimensioni: Mapping[str, float]) -> Solido:
    """La forma di un oggetto nello spazio, per la vista 3D, per i programmi 3D e per disegnarlo sul video
    con la sua larghezza: il suo contorno sul piano della corsa, largo quanto serve a disegnarlo. La
    linea: una striscia a terra, da un bordo all'altro della corsia, che dal punto di riferimento va in
    avanti. L'ostacolo: piedi, montanti e sbarra, largo quanto la corsia."""
    if forma == "blocco":
        return _prisma(contorno(forma, dimensioni)[:-1], LARGHEZZA_DELLA_PEDANA_M / 2)
    if forma == "ostacolo":
        return _ostacolo(altezza_dell_ostacolo(dimensioni))
    if forma == "asse":
        mezza = LUNGHEZZA_DELL_ASSE_M / 2
        sopra = SEZIONE_DELL_OSTACOLO_M / 2  # appena sopra la pista, per vederla
        angoli = [
            (-LARGHEZZA_DELL_ASSE_M, -mezza),
            (0.0, -mezza),
            (0.0, mezza),
            (-LARGHEZZA_DELL_ASSE_M, mezza),
        ]
        bordi = [((x0, sopra, z0), (x1, sopra, z1)) for (x0, z0), (x1, z1) in pairwise([*angoli, angoli[0]])]
        return Solido(_scatola((-LARGHEZZA_DELL_ASSE_M, 0.0, -mezza), (0.0, sopra, mezza)), np.array(bordi))
    mezza, larga = LUNGHEZZA_DELLA_LINEA_M / 2, LARGHEZZA_DELLA_LINEA_M
    angoli = np.array([(0.0, 0.0, -mezza), (larga, 0.0, -mezza), (larga, 0.0, mezza), (0.0, 0.0, mezza)])
    triangoli = np.array([(angoli[0], angoli[1], angoli[2]), (angoli[0], angoli[2], angoli[3])])
    return Solido(triangoli, np.array([(angoli[i], angoli[(i + 1) % 4]) for i in range(4)]))
