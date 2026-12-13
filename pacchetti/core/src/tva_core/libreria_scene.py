"""La libreria delle scene: una scena con un nome, da riusare per il ragazzo dopo (decisione del 28/11/2026,
`tekna-lab-tipi-di-analisi.md` §4.8).

Una scena tiene quello che resta uguale fra un atleta e l'altro: il tipo di analisi, la pista, gli oggetti
della scena, e per ogni camera, nell'ordine delle camere, la risoluzione, il profilo ottico, il verso di
corsa, la ripresa e la calibrazione dei due piani con i clic dei riferimenti (la camera sul treppiede non si
muove). Le camere si ricordano per posizione, mai per nome: il nome del file del video può avere il nome
dell'atleta. Per lo stesso motivo non entra la nota della ripresa; non entrano neanche i blocchi, che sono
dell'atleta («Come l'ultima volta» li ricorda per lui). Qui c'è solo la forma dei dati; scriverla su disco è
di `tva_io.scene`, prenderla da una sessione e metterla in un'altra è del programma.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from tva_core.calibrazione import Piano, ProfiloOttico
from tva_core.oggetti import OggettoMesso

FORMATO = "k3iron.tva.scena"
VERSIONE = (1, 0)
OGGETTI_DELL_ATLETA = frozenset({"blocco_davanti", "blocco_dietro"})
"""Gli oggetti che cambiano con chi corre: non entrano nella scena."""
VOCI_DELLA_RIPRESA = ("altezza_m", "distanza_m", "allineata_su")
"""Le voci della ripresa che la scena tiene: la nota no, è testo libero."""


@dataclass(frozen=True)
class RiferimentoSalvato:
    """Un riferimento della calibrazione: il nome, dove sta in metri e, se c'era, il clic sul video."""

    nome: str
    reale: tuple[float, float]
    controllo: bool = False
    clic: tuple[float, float] | None = None
    """Pixel del fotogramma codificato; None se il riferimento non era stato messo sul video."""


@dataclass(frozen=True)
class CameraDellaScena:
    larghezza: int
    altezza: int
    rotazione_gradi: int = 0
    profilo: ProfiloOttico | None = None
    verso: str | None = None
    """«destra» o «sinistra», come lo dice il coach; None se non l'ha detto."""
    verticale_gradi: float = 0.0
    ripresa: Mapping[str, float | str] = field(default_factory=dict)
    piani: Mapping[Piano, tuple[RiferimentoSalvato, ...]] = field(default_factory=dict)
    piazzata: Mapping[str, float | str] = field(default_factory=dict)
    """Per una scena da fare («Come farla», `tva_core.come_farla`): dove piazzare la camera lungo la corsa
    («avanti_m», metri della pianta contati da dove dice «da»: «linea», «partenza» o «zero», come i segni),
    come girarla («girata_gradi») e come è stata preparata («preparata»: «senza video» in «Prepara la
    ripresa», o «da una prova»). La distanza dall'asse e l'altezza sono nella ripresa."""
    paline_da_fare: tuple[tuple[float, tuple[float, ...]], ...] = ()
    """Per una scena da fare: le paline da mettere in pista, nell'ordine in cui il coach le ha messe, con dove
    stanno lungo la corsa (metri della pianta, contati come «avanti_m») e le altezze dei loro segni."""

    @property
    def con_i_clic(self) -> bool:
        """La calibrazione del piano della corsa c'è con tutti i suoi clic."""
        moto = self.piani.get(Piano.MOTO, ())
        return bool(moto) and all(r.clic is not None for r in moto)

    def stessa_ripresa(self, larghezza: int, altezza: int, rotazione_gradi: int) -> bool:
        """I clic valgono solo per un video della stessa grandezza, girato allo stesso modo."""
        return (self.larghezza, self.altezza, self.rotazione_gradi) == (larghezza, altezza, rotazione_gradi)


@dataclass(frozen=True)
class ScenaDellaLibreria:
    id: str
    nome: str
    tipo: str
    salvata: str
    """Quando è stata salvata (ISO 8601)."""
    camere: tuple[CameraDellaScena, ...] = ()
    pista: Mapping[str, Any] = field(default_factory=dict)
    oggetti: Mapping[str, OggettoMesso] = field(default_factory=dict)
    """Gli oggetti della scena, con i clic per camera: le chiavi di `posti` sono i numeri delle camere, «0»,
    «1»… nell'ordine."""
    gara: str | None = None
    zero_dalla_partenza_m: float | None = None
    usata: int = 0
    usata_il: str | None = None
    """L'ultima volta che è servita per una prova (ISO 8601)."""
    anteprima: Mapping[str, Any] = field(default_factory=dict)
    """La pianta della prima camera com'era quando si è salvata, per vederla nella libreria."""
    segni: tuple[Mapping[str, Any], ...] = ()
    """I segni a terra del coach (`tva_core.pianta.Segno`), come stanno nella scena della sessione."""
    campi_sconosciuti: Mapping[str, Any] = field(default_factory=dict)

    @property
    def con_i_clic(self) -> bool:
        return bool(self.camere) and all(c.con_i_clic for c in self.camere)

    @property
    def preparata_senza_video(self) -> bool:
        """Preparata in «Prepara la ripresa»: si riapre lì con «Modifica…»."""
        return any(c.piazzata.get("preparata") == "senza video" for c in self.camere)

    @property
    def da_fare(self) -> bool:
        """Preparata senza video («Come farla»): nessun clic, la camera da piazzare."""
        return any(c.piazzata for c in self.camere) and not any(
            r.clic is not None for c in self.camere for riferimenti in c.piani.values() for r in riferimenti
        )

    def usata_adesso(self, quando: str) -> ScenaDellaLibreria:
        return replace(self, usata=self.usata + 1, usata_il=quando)


def oggetti_della_scena(oggetti: Mapping[str, OggettoMesso], camere: list[str]) -> dict[str, OggettoMesso]:
    """Gli oggetti di una sessione come li tiene la scena: senza quelli dell'atleta, con i clic per numero di
    camera invece che per video."""
    numero = {id_video: str(n) for n, id_video in enumerate(camere)}
    return {
        chiave: replace(messo, posti={numero[c]: xy for c, xy in messo.posti.items() if c in numero})
        for chiave, messo in oggetti.items()
        if chiave not in OGGETTI_DELL_ATLETA
    }


def oggetti_per_la_sessione(
    oggetti: Mapping[str, OggettoMesso], camere: list[str], con_i_clic: list[bool]
) -> dict[str, OggettoMesso]:
    """L'inverso: i clic tornano sui video della sessione, nell'ordine; quelli di una camera senza clic validi
    (un video di un'altra grandezza) o che la sessione non ha si lasciano."""

    def per_video(posti: Mapping[str, tuple[float, float]]) -> dict[str, tuple[float, float]]:
        nuovi = {}
        for numero, xy in posti.items():
            if numero.isdigit() and int(numero) < len(camere) and con_i_clic[int(numero)]:
                nuovi[camere[int(numero)]] = xy
        return nuovi

    return {chiave: replace(messo, posti=per_video(messo.posti)) for chiave, messo in oggetti.items()}


# --------------------------------------------------------------------------- nel file


def scena_in_dict(scena: ScenaDellaLibreria) -> dict:
    voci: dict[str, Any] = {
        **scena.campi_sconosciuti,
        "formato": FORMATO,
        "versione": f"{VERSIONE[0]}.{VERSIONE[1]}",
        "id": scena.id,
        "nome": scena.nome,
        "tipo": scena.tipo,
        "salvata": scena.salvata,
        "usata": scena.usata,
        "camere": [_camera_in_dict(c) for c in scena.camere],
    }
    if scena.usata_il:
        voci["usata_il"] = scena.usata_il
    if scena.pista:
        voci["pista"] = dict(scena.pista)
    oggetti = {chiave: m.in_dict() for chiave, m in scena.oggetti.items() if not m.vuoto}
    if oggetti:
        voci["oggetti"] = oggetti
    if scena.gara:
        voci["gara"] = scena.gara
    if scena.zero_dalla_partenza_m is not None:
        voci["zero_dalla_partenza_m"] = scena.zero_dalla_partenza_m
    if scena.anteprima:
        voci["anteprima"] = dict(scena.anteprima)
    if scena.segni:
        voci["segni"] = [dict(segno) for segno in scena.segni]
    return voci


def _camera_in_dict(camera: CameraDellaScena) -> dict:
    voci: dict[str, Any] = {
        "larghezza": camera.larghezza,
        "altezza": camera.altezza,
        "rotazione_gradi": camera.rotazione_gradi,
    }
    if camera.profilo is not None:
        voci["profilo"] = camera.profilo.in_dict()
    if camera.verso is not None:
        voci["verso"] = camera.verso
        voci["verticale_gradi"] = camera.verticale_gradi
    ripresa = {v: camera.ripresa[v] for v in VOCI_DELLA_RIPRESA if v in camera.ripresa}
    if ripresa:
        voci["ripresa"] = ripresa
    if camera.piazzata:
        voci["piazzata"] = dict(camera.piazzata)
    if camera.paline_da_fare:
        voci["paline_da_fare"] = [{"x": x, "altezze": list(altezze)} for x, altezze in camera.paline_da_fare]
    voci["piani"] = {
        piano.value: [
            {"nome": r.nome, "reale": list(r.reale), "controllo": r.controllo,
             **({"clic": list(r.clic)} if r.clic is not None else {})}
            for r in riferimenti
        ]
        for piano, riferimenti in camera.piani.items()
    }  # fmt: skip
    return voci


def scena_da_dict(voci: Mapping) -> ScenaDellaLibreria:
    """Da un file della libreria; ValueError se non è una scena o è di una versione che non si capisce."""
    if voci.get("formato") != FORMATO:
        raise ValueError("non è una scena della libreria")
    maggiore = int(str(voci.get("versione", "1.0")).split(".")[0])
    if maggiore != VERSIONE[0]:
        raise ValueError(f"scena di una versione che questo programma non capisce ({voci.get('versione')})")
    note = {
        "formato", "versione", "id", "nome", "tipo", "salvata", "usata", "usata_il", "camere", "pista",
        "oggetti", "gara", "zero_dalla_partenza_m", "anteprima", "segni",
    }  # fmt: skip
    zero = voci.get("zero_dalla_partenza_m")
    return ScenaDellaLibreria(
        id=str(voci["id"]),
        nome=str(voci["nome"]),
        tipo=str(voci.get("tipo", "libera")),
        salvata=str(voci.get("salvata", "")),
        camere=tuple(_camera_da_dict(c) for c in voci.get("camere", [])),
        pista=dict(voci.get("pista", {})),
        oggetti={chiave: OggettoMesso.da_dict(m) for chiave, m in voci.get("oggetti", {}).items()},
        gara=voci.get("gara") or None,
        zero_dalla_partenza_m=float(zero) if isinstance(zero, int | float) else None,
        usata=int(voci.get("usata", 0)),
        usata_il=voci.get("usata_il") or None,
        anteprima=dict(voci.get("anteprima", {})),
        segni=tuple(dict(s) for s in voci.get("segni", []) if isinstance(s, Mapping)),
        campi_sconosciuti={k: v for k, v in voci.items() if k not in note},
    )


def _camera_da_dict(voci: Mapping) -> CameraDellaScena:
    profilo = voci.get("profilo")
    piani = {}
    for piano, riferimenti in voci.get("piani", {}).items():
        piani[Piano(piano)] = tuple(
            RiferimentoSalvato(
                str(r["nome"]), (float(r["reale"][0]), float(r["reale"][1])), bool(r.get("controllo", False)),
                (float(r["clic"][0]), float(r["clic"][1])) if r.get("clic") is not None else None,
            )
            for r in riferimenti
        )  # fmt: skip
    verso = voci.get("verso")
    return CameraDellaScena(
        larghezza=int(voci["larghezza"]),
        altezza=int(voci["altezza"]),
        rotazione_gradi=int(voci.get("rotazione_gradi", 0)),
        profilo=ProfiloOttico.da_dict(profilo) if profilo else None,
        verso=str(verso) if verso in ("destra", "sinistra") else None,
        verticale_gradi=float(voci.get("verticale_gradi", 0.0)),
        ripresa={v: voci.get("ripresa", {})[v] for v in VOCI_DELLA_RIPRESA if v in voci.get("ripresa", {})},
        piani=piani,
        piazzata=_piazzata(voci.get("piazzata")),
        paline_da_fare=_paline_da_fare(voci.get("paline_da_fare")),
    )


def _paline_da_fare(voci: object) -> tuple[tuple[float, tuple[float, ...]], ...]:
    if not isinstance(voci, list):
        return ()
    paline = []
    for voce in voci:
        if not isinstance(voce, Mapping) or not isinstance(voce.get("x"), int | float):
            continue
        altezze = voce.get("altezze", [])
        numeri = altezze if isinstance(altezze, list) else []
        paline.append((float(voce["x"]), tuple(float(h) for h in numeri if isinstance(h, int | float))))
    return tuple(paline)


def _piazzata(voci: object) -> dict[str, float | str]:
    """Dove piazzare la camera di una scena da fare: solo quello che si capisce."""
    if not isinstance(voci, Mapping):
        return {}
    piazzata: dict[str, float | str] = {
        chiave: float(valore)
        for chiave, valore in voci.items()
        if chiave in ("avanti_m", "girata_gradi") and isinstance(valore, int | float)
    }
    if voci.get("da") in ("linea", "partenza", "zero"):
        piazzata["da"] = str(voci["da"])
    if voci.get("preparata") in ("senza video", "da una prova"):
        piazzata["preparata"] = str(voci["preparata"])
    return piazzata
