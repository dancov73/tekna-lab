"""Come farla: la ripresa da preparare, vista dall'alto (decisione del 02/12/2026,
`tekna-lab-tipi-di-analisi.md` §4.8, la prima tavola della riga «Come farla»).

È una copia della scena di com'è stata, su cui il coach sposta la camera, le paline e i segni prima di andare
al campo; la prova aperta non cambia. Qui ci sono i numeri e i conti, senza la sessione: quanto vede una
camera (la sua ottica), dove sta, il tratto dell'asse di corsa che entra nell'inquadratura, che cosa resta
dentro e che cosa fuori, e che cosa è cambiato rispetto alla prova.

Le x sono quelle della pianta (metri dall'origine della pianta, nel verso di corsa), le z di traverso, in più
a destra dell'atleta; l'asse di corsa è z = 0. La camera è in bolla: la «girata» è in pianta, in più verso il
verso di corsa, zero quando guarda dritta verso l'asse.

Il conto è quello della camera a foro stenopeico: un punto dell'asse entra nell'immagine se il raggio che lo
unisce alla camera sta fra i due bordi, che dall'asse ottico distano gli angoli atan(cx / fx) e
atan((larghezza − cx) / fx). La distorsione dell'obiettivo non si conta: sposta un po' i bordi, e per questo
si tiene un margine.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from tva_core.calibrazione import ProfiloOttico
from tva_core.pianta import Pista, Segno, segni_da_lista

GIRATA_MASSIMA_GRADI = 80.0
"""Oltre questo angolo un bordo dell'immagine guarda quasi lungo la pista: il tratto non ha più una fine."""
DISTANZA_MINIMA_M = 0.05
"""Una camera così vicina all'asse non lo vede di fianco: il tratto non si calcola."""


def _metri(valore: float, decimali: int = 1) -> str:
    return f"{valore:.{decimali}f}".replace(".", ",").replace("-", "−")


@dataclass(frozen=True)
class Ottica:
    """Quanto vede una camera in orizzontale: la larghezza del fotogramma, in pixel, la focale e il centro
    dell'immagine, in pixel anche loro."""

    larghezza: int
    fx: float
    cx: float
    nome: str
    """Come si dice nel programma: il dispositivo, o «dalla ripresa di questa prova»."""
    id: str | None = None
    """Il profilo della libreria dei dispositivi da cui viene; None se viene dalla prova."""
    profilo: ProfiloOttico | None = None
    """Il profilo ottico intero, quando c'è: va nella scena della libreria."""

    def angoli(self) -> tuple[float, float]:
        """Gli angoli, in radianti, fra l'asse ottico e il bordo sinistro e destro dell'immagine."""
        return math.atan(self.cx / self.fx), math.atan((self.larghezza - self.cx) / self.fx)

    def in_dict(self) -> dict:
        voci: dict = {"larghezza": self.larghezza, "fx": self.fx, "cx": self.cx, "nome": self.nome}
        if self.id is not None:
            voci["id"] = self.id
        if self.profilo is not None:
            voci["profilo"] = self.profilo.in_dict()
        return voci

    @classmethod
    def da_dict(cls, voci: object) -> Ottica | None:
        """None se non si capisce: una focale che non c'è, o un fotogramma senza larghezza."""
        if not isinstance(voci, Mapping):
            return None
        larghezza, fx, cx = voci.get("larghezza"), voci.get("fx"), voci.get("cx")
        if not (_numero(larghezza) and _numero(fx) and _numero(cx)) or larghezza <= 0 or fx <= 0:
            return None
        profilo = None
        if isinstance(voci.get("profilo"), Mapping):
            try:
                profilo = ProfiloOttico.da_dict(dict(voci["profilo"]))
            except (KeyError, TypeError, ValueError):
                profilo = None
        identita = voci.get("id")
        return cls(int(larghezza), float(fx), float(cx), str(voci.get("nome", "")),
                   str(identita) if identita else None, profilo)  # fmt: skip

    @classmethod
    def dal_profilo(cls, profilo: ProfiloOttico, larghezza: int, nome: str, id: str | None = None) -> Ottica:
        """Dal profilo ottico misurato con la scacchiera; la larghezza è quella del fotogramma a cui vale."""
        return cls(
            int(profilo.larghezza or larghezza), float(profilo.fx), float(profilo.cx), nome, id, profilo
        )


def _numero(valore: object) -> bool:
    return isinstance(valore, int | float) and not isinstance(valore, bool) and math.isfinite(valore)


def ottica_dalla_ripresa(
    x: float, z: float, visto: tuple[float, float], larghezza: int
) -> tuple[Ottica, float] | None:
    """L'ottica e la girata di una camera che sta in (x, z) e vede l'asse da visto[0] a visto[1]: quella della
    prova, quando un profilo ottico non c'è. Vale per una camera in bolla, con il centro dell'immagine a metà
    del fotogramma. None se la camera è sull'asse o il tratto non torna."""
    distanza = abs(z)
    if distanza < DISTANZA_MINIMA_M or larghezza <= 0:
        return None
    avanti = math.atan((visto[1] - x) / distanza)  # il bordo che guarda in avanti
    indietro = math.atan((x - visto[0]) / distanza)
    mezzo = (avanti + indietro) / 2
    if mezzo <= 0:
        return None
    ottica = Ottica(
        int(larghezza), (larghezza / 2) / math.tan(mezzo), larghezza / 2, "dalla ripresa di questa prova"
    )
    return ottica, girata_dalla_ripresa(ottica, x, z, visto)


def girata_dalla_ripresa(ottica: Ottica, x: float, z: float, visto: tuple[float, float]) -> float:
    """Quanto è girata, in gradi, una camera con quell'ottica che sta in (x, z) e vede l'asse da visto[0] a
    visto[1]: la media di quello che dicono i due bordi, ciascuno con il suo angolo (il centro dell'immagine
    del profilo ottico può non essere a metà)."""
    distanza = abs(z)
    if distanza < DISTANZA_MINIMA_M:
        return 0.0
    sinistra, destra = ottica.angoli()
    avanti, indietro = (destra, sinistra) if z > 0 else (sinistra, destra)
    dal_bordo_avanti = math.atan((visto[1] - x) / distanza) - avanti
    dal_bordo_indietro = indietro - math.atan((x - visto[0]) / distanza)
    return math.degrees((dal_bordo_avanti + dal_bordo_indietro) / 2)


@dataclass(frozen=True)
class CameraDaFare:
    x_m: float
    """Avanti: dove sta lungo la corsa."""
    z_m: float
    """Di traverso dall'asse: in più a destra dell'atleta."""
    alta_m: float
    girata_gradi: float = 0.0
    ottica: Ottica | None = None

    def _bordi(self) -> tuple[float, float] | None:
        """Gli angoli, dalla perpendicolare all'asse e in più verso il verso di corsa, dei due bordi
        dell'immagine; None se il tratto non ha una fine."""
        if self.ottica is None or abs(self.z_m) < DISTANZA_MINIMA_M:
            return None
        sinistra, destra = self.ottica.angoli()
        girata = math.radians(self.girata_gradi)
        # Da destra dell'atleta (z > 0) la destra dell'immagine guarda in avanti; dall'altra parte, indietro.
        avanti, indietro = (destra, sinistra) if self.z_m > 0 else (sinistra, destra)
        bordi = (girata - indietro, girata + avanti)
        limite = math.radians(GIRATA_MASSIMA_GRADI)
        return bordi if all(abs(b) < limite for b in bordi) else None

    def tratto(self) -> tuple[float, float] | None:
        """Da dove a dove la camera vede l'asse di corsa, in x; None senza ottica, con la camera sull'asse o
        girata tanto che un bordo non arriva all'asse."""
        bordi = self._bordi()
        if bordi is None:
            return None
        distanza = abs(self.z_m)
        return self.x_m + distanza * math.tan(bordi[0]), self.x_m + distanza * math.tan(bordi[1])

    def mm_per_pixel(self) -> float | None:
        """Quanti millimetri vale un pixel sul piano della corsa, a metà del tratto che si vede: come per la
        ripresa fatta (`Calibrazione.mm_per_pixel`, la media della scala lungo la corsa e in verticale),
        perché i due numeri si possano mettere accanto. In un punto dell'asse che dalla camera sta a un angolo
        «alfa» dalla perpendicolare, e «theta» dall'asse ottico, un pixel vale d cos²(theta) / (fx cos²(alfa))
        lungo la corsa e d cos(theta) / (fx cos(alfa)) in verticale."""
        tratto = self.tratto()
        if tratto is None:
            return None
        distanza = abs(self.z_m)
        alfa = math.atan(((tratto[0] + tratto[1]) / 2 - self.x_m) / distanza)
        theta = alfa - math.radians(self.girata_gradi)
        lungo = distanza * math.cos(theta) ** 2 / (self.ottica.fx * math.cos(alfa) ** 2)
        alto = distanza * math.cos(theta) / (self.ottica.fx * math.cos(alfa))
        return (lungo + alto) / 2 * 1000.0

    def in_dict(self) -> dict:
        voci = {"x_m": self.x_m, "z_m": self.z_m, "alta_m": self.alta_m, "girata_gradi": self.girata_gradi}
        if self.ottica is not None:
            voci["ottica"] = self.ottica.in_dict()
        return voci

    @classmethod
    def da_dict(cls, voci: object) -> CameraDaFare | None:
        if not isinstance(voci, Mapping) or not all(_numero(voci.get(k)) for k in ("x_m", "z_m", "alta_m")):
            return None
        girata = voci.get("girata_gradi", 0.0)
        return cls(float(voci["x_m"]), float(voci["z_m"]), float(voci["alta_m"]),
                   float(girata) if _numero(girata) else 0.0, Ottica.da_dict(voci.get("ottica")))  # fmt: skip


@dataclass(frozen=True)
class RipresaDaFare:
    """La copia della scena su cui si prepara la ripresa: la camera, le paline sull'asse, i segni a terra e
    la pista. Ogni palina è (da dove viene, dove va): «da dove viene» è la x della calibrazione della palina
    della prova (i riferimenti del piano della corsa con quella x), che la riconosce anche se nella prova se
    ne aggiunge o se ne toglie una; «dove va» è lungo l'asse."""

    camera: CameraDaFare
    paline: tuple[tuple[float, float], ...] = ()
    segni: tuple[Segno, ...] = ()
    pista: Pista = field(default_factory=Pista)

    def in_dict(self) -> dict:
        voci: dict = {
            "camera": self.camera.in_dict(), "paline": [{"da": da, "x": x} for da, x in self.paline]
        }  # fmt: skip
        if self.segni:
            voci["segni"] = [segno.in_dict() for segno in self.segni]
        if self.pista.in_dict():
            voci["pista"] = self.pista.in_dict()
        return voci

    @classmethod
    def da_dict(cls, voci: object) -> RipresaDaFare | None:
        """None se non si capisce dove sta la camera: senza, la copia non serve."""
        if not isinstance(voci, Mapping):
            return None
        camera = CameraDaFare.da_dict(voci.get("camera"))
        if camera is None:
            return None
        paline = voci.get("paline", [])
        lette = tuple(
            (float(p["da"]), float(p["x"]))
            for p in (paline if isinstance(paline, list) else [])
            if isinstance(p, Mapping) and _numero(p.get("da")) and _numero(p.get("x"))
        )
        return cls(camera, lette, tuple(segni_da_lista(voci.get("segni"))), Pista.da_dict(voci.get("pista")))


# --------------------------------------------------------------------------- quello che vedrai


@dataclass(frozen=True)
class CosaDaVedere:
    """Una cosa sull'asse di corsa (o vicino), da controllare nell'inquadratura."""

    tipo: str
    """«linea», «blocco», «ostacolo», «asse», «palina», «fotocellula», «contrassegno»."""
    nome: str
    x: float


@dataclass(frozen=True)
class Controllo:
    va_bene: bool
    testo: str


_INSIEME = {
    "palina": ("le paline", "la palina"),
    "ostacolo": ("gli ostacoli", "l'ostacolo"),
    "fotocellula": ("le fotocellule", "la fotocellula"),
    "contrassegno": ("i segni", "il segno"),
}


def quello_che_vedrai(
    tratto: tuple[float, float] | None,
    cose: Sequence[CosaDaVedere],
    mm_per_pixel: float | None,
    prima: tuple[tuple[float, float] | None, float | None] | None = None,
    nome_di_prima: str = "com'è stata",
    paline_per_nome: bool = False,
) -> list[Controllo]:
    """Che cosa entra nell'inquadratura e che cosa resta fuori, il tratto dell'asse e quanto vale un pixel;
    `prima` è (tratto, mm per pixel) di com'è stata, per il confronto. Con `paline_per_nome` le paline si
    chiamano con il loro nome (la lettera del foglio per il campo), non con i metri."""
    if tratto is None:
        return []
    da, a = sorted(tratto)
    dentro = [c for c in cose if da <= c.x <= a]
    fuori = [c for c in cose if not da <= c.x <= a]
    controlli = []
    blocchi = [c for c in cose if c.tipo == "blocco"]
    if blocchi:
        if all(c in dentro for c in blocchi):
            margine = min(min(c.x - da, a - c.x) for c in blocchi)
            controlli.append(Controllo(True, f"i blocchi, con {round(margine * 100):d} cm di margine"))
        else:
            controlli.append(Controllo(False, f"i blocchi restano fuori: si vede da {_metri(da)} m"))
    for tipo, uno in (("linea", "la linea di partenza"), ("asse", "l'asse di battuta")):
        for cosa in (c for c in cose if c.tipo == tipo):
            controlli.append(Controllo(cosa in dentro, uno if cosa in dentro else f"{uno} resta fuori"))
    for tipo, (tutti, uno) in _INSIEME.items():
        del_tipo = [c for c in cose if c.tipo == tipo]
        if not del_tipo:
            continue
        restano = [c for c in del_tipo if c in fuori]
        per_nome = paline_per_nome and tipo == "palina"
        if not restano:
            in_ordine = sorted(del_tipo, key=lambda c: c.x)
            if tipo == "contrassegno":
                testo = tutti
            elif per_nome:
                testo = f"{tutti} {_elenco([c.nome for c in in_ordine])}"
            else:
                testo = f"{tutti} a {_elenco([_metri(c.x) for c in in_ordine])} m"
            controlli.append(Controllo(True, testo))
            continue
        for cosa in sorted(restano, key=lambda c: c.x):
            if tipo == "contrassegno":
                chi = f"{uno} «{cosa.nome}»"
            else:
                chi = f"{uno} {cosa.nome}" if per_nome else f"{uno} a {_metri(cosa.x)} m"
            controlli.append(Controllo(False, f"{chi} resta fuori"))
    tratto_prima, mm_prima = prima if prima is not None else (None, None)
    testo = f"sull'asse si vede da {_metri(da)} a {_metri(a)} m"
    if tratto_prima is not None:
        testo += f" ({nome_di_prima}: da {_metri(min(tratto_prima))} a {_metri(max(tratto_prima))} m)"
    controlli.append(Controllo(True, testo))
    if mm_per_pixel is not None:
        testo = f"1 pixel sull'asse = {_metri(mm_per_pixel)} mm"
        if mm_prima is not None:
            testo += f" ({nome_di_prima}: {_metri(mm_prima)} mm)"
        controlli.append(Controllo(True, testo))
    return controlli


def _elenco(parole: list[str]) -> str:
    """«a», «a e b», «a, b e c»."""
    return parole[0] if len(parole) == 1 else ", ".join(parole[:-1]) + " e " + parole[-1]


def dove_sta_la_camera(camera: CameraDaFare, pista: Pista) -> Controllo:
    """Fuori dalla pista, e di quanto; o dentro, in quale corsia."""
    bordi = [float(b) for b in pista.bordi()]
    z = camera.z_m
    if pista.senza_corsie:
        fuori = abs(z) - bordi[-1]
        if fuori >= 0:
            return Controllo(True, f"{_metri(fuori)} m fuori dal campo")
        return Controllo(False, "dentro il campo di corsa")
    if z > bordi[-1] or z < bordi[0]:
        ultima = pista.quante_corsie if z > 0 else 1
        fuori = z - bordi[-1] if z > 0 else bordi[0] - z
        return Controllo(True, f"{_metri(fuori)} m fuori dalla corsia {ultima}")
    corsia = next(n for n in range(1, len(bordi)) if bordi[n - 1] <= z <= bordi[n])
    return Controllo(False, f"in pista, nella corsia {corsia}")


def cosa_cambia(prima: RipresaDaFare, dopo: RipresaDaFare) -> list[str]:
    """Le differenze fra la copia com'era (la prova) e com'è adesso, in parole."""
    cambi = []
    voci = []
    for nome, a, b, decimali, unita in (
        ("avanti", prima.camera.x_m, dopo.camera.x_m, 1, " m"),
        ("dall'asse", abs(prima.camera.z_m), abs(dopo.camera.z_m), 1, " m"),
        ("alta", prima.camera.alta_m, dopo.camera.alta_m, 2, " m"),
        ("girata", prima.camera.girata_gradi, dopo.camera.girata_gradi, 1, "°"),
    ):
        if round(a, decimali) != round(b, decimali):
            voci.append(f"{nome} {_metri(a, decimali)} → {_metri(b, decimali)}{unita}")
    if (prima.camera.z_m > 0) != (dopo.camera.z_m > 0):
        voci.append("dall'altra parte della pista")
    nome_prima = prima.camera.ottica.nome if prima.camera.ottica else "nessuna"
    nome_dopo = dopo.camera.ottica.nome if dopo.camera.ottica else "nessuna"
    if nome_prima != nome_dopo:
        voci.append(f"ottica: {nome_dopo}")
    if voci:
        cambi.append("Camera: " + ", ".join(voci))
    if [round(x, 2) for _da, x in prima.paline] != [round(x, 2) for _da, x in dopo.paline]:
        cambi.append(
            "Paline: " + " · ".join(_metri(x) for _da, x in prima.paline) + " → "
            + " · ".join(_metri(x) for _da, x in dopo.paline) + " m"
        )  # fmt: skip
    per_nome = {segno.nome: segno for segno in prima.segni}
    for segno in dopo.segni:
        vecchio = per_nome.pop(segno.nome, None)
        if vecchio is None:
            cambi.append(f"Segno «{segno.nome}» in più")
        else:
            spostato = [
                f"{nome} {_metri(a, 2)} → {_metri(b, 2)} m"
                for nome, a, b in (
                    ("avanti", vecchio.x_m, segno.x_m),
                    ("di traverso", vecchio.z_m, segno.z_m),
                )
                if round(a, 2) != round(b, 2)
            ]
            if spostato:
                cambi.append(f"Segno «{segno.nome}»: " + ", ".join(spostato))
    cambi += [f"Segno «{nome}» tolto" for nome in per_nome]
    if prima.pista != dopo.pista:
        cambi.append("La pista è un'altra")
    return cambi
