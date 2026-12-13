"""La scena vista dall'alto, nel passo Scena: la scheda «Dall'alto» con la pista, la pianta in metri e
l'elenco degli oggetti (decisione del 28/11/2026, `tekna-lab-tipi-di-analisi.md` §4.8, primo passo: com'è
stata la ripresa). Qui ci sono i dati; il disegno, la pianta grande e la scheda sono in `tva_app.dall_alto`.

La pianta è disegnata nel verso di corsa, da sinistra a destra, con la destra dell'atleta in basso: x dalla
linea di partenza (o dalla partenza, o dallo zero della calibrazione), z di traverso, con l'asse di corsa a z
= 0 in mezzo alla corsia dell'atleta. La pista sta nella sessione, nella scena
(`impostazioni["scena"]["pista"]`): solo quello che il coach ha detto. Il disegno non sa niente dell'analisi:
riceve una `Pianta`, così la stessa servirà grande al posto del video e senza video, per preparare la ripresa.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass

import numpy as np
from PySide6.QtGui import QColor

from tva_app.controllo import SCENA, Analisi
from tva_app.oggetti import _scrivi_scena, camera, nel_video, nome_di, zero_dalla_partenza
from tva_app.piani import riferimenti
from tva_app.tema import ARANCIONE, ARANCIONE_CHIARO, NERO, TESTO, TESTO_TENUE
from tva_core import LINEA, Piano
from tva_core.oggetti import ALTEZZA
from tva_core.pianta import (
    DA_DOVE,
    Pista,
    Segno,
    segni_da_lista,
    tratto_visto,
)
from tva_core.prospettiva import FonteDelCentro, camera_dai_due_piani

PISTA = "pista"
"""La voce della scena con la pista."""
SEGNI = "segni"
"""La voce della scena con i segni a terra messi dal coach."""
PASSO_DEL_TRASCINARE_M = 0.05
"""Un segno trascinato sulla pianta si ferma ogni 5 cm."""
X_DEL_SEGNO_M = (-200.0, 500.0)
"""Fin dove può stare un segno lungo la corsa, in metri."""
Z_DEL_SEGNO_M = 30.0
"""Fin dove può stare un segno di traverso, a destra e a sinistra dell'asse."""
Z_DELLA_CAMERA_M = 100.0
"""Fin dove può stare, di traverso, la camera da piazzare in «Come farla» (anche in tribuna)."""
CAMPO_DI_PARTENZA_M = (-2.0, 12.0)
"""Il campo che si guarda quando la scena non dice niente."""
MARGINE_M = 1.0
"""Intorno a quello che c'è, quanto campo in più si mostra."""
ALTEZZA_DEL_PASSO_M = 1.0
"""A che altezza sul piano della corsa si legge quanto vale un pixel: a metà del corpo, circa."""

VERDE = "#7FD39A"
COLORE_PISTA = QColor(107, 58, 46, 140)
COLORE_CAMPO = QColor(70, 70, 70, 90)
COLORE_LINEE = QColor(232, 226, 214, 170)
COLORE_FONDO = QColor(20, 20, 20)
COLORE_CONO = QColor(255, 153, 0, 34)
COLORE_PEDANE = QColor(168, 168, 168)


@dataclass(frozen=True)
class Colori:
    """I colori del disegno della pianta: sullo schermo scuro, o sulla carta del foglio per il campo."""

    fondo: QColor
    pista: QColor
    campo: QColor
    linee: QColor
    cono: QColor
    bordo_del_cono: QColor
    pedane: QColor
    linea_di_partenza: QColor
    asse_di_battuta: QColor
    testo: str
    tenue: str
    arancione: str
    chiaro: str
    """L'arancione chiaro dei segni e delle cose scelte: sulla carta un arancione più scuro."""
    contorno: QColor
    """Il bordo delle paline messe sul video."""


SCHERMO = Colori(
    COLORE_FONDO, COLORE_PISTA, COLORE_CAMPO, COLORE_LINEE, COLORE_CONO, QColor(255, 153, 0, 150),
    COLORE_PEDANE, QColor(242, 242, 242), QColor(232, 226, 214, 120), TESTO, TESTO_TENUE, ARANCIONE,
    ARANCIONE_CHIARO, QColor(23, 23, 23),
)  # fmt: skip
CARTA = Colori(
    QColor(255, 255, 255), QColor(226, 150, 120, 110), QColor(200, 200, 200, 90), QColor(120, 120, 120),
    QColor(255, 153, 0, 40), QColor(204, 112, 0), QColor(150, 150, 150), QColor(23, 23, 23),
    QColor(200, 190, 170, 160), NERO, "#5C5C5C", ARANCIONE, "#C26A00", QColor(23, 23, 23),
)  # fmt: skip
"""Per la stampa: il fondo bianco, la pista rosa mattone, le righe grigie, il testo nero."""


def _maiuscola(testo: str) -> str:
    return testo[:1].upper() + testo[1:]


def _metri(valore: float, decimali: int = 2) -> str:
    return f"{valore:.{decimali}f}".replace(".", ",").replace("-", "−")


# --------------------------------------------------------------------------- la pista nella sessione


def pista(analisi: Analisi) -> Pista:
    return Pista.da_dict(analisi.sessione.impostazioni.get(SCENA, {}).get(PISTA))


def pista_detta(analisi: Analisi) -> bool:
    """Il coach ha detto qualcosa della pista (altrimenti vale quella di partenza)."""
    return bool(analisi.sessione.impostazioni.get(SCENA, {}).get(PISTA))


def segni(analisi: Analisi) -> list[Segno]:
    return segni_da_lista(analisi.sessione.impostazioni.get(SCENA, {}).get(SEGNI))


def scrivi_segni(analisi: Analisi, nuovi: list[Segno]) -> None:
    """I segni nella sessione, con la scena; nessun segno non lascia la voce. Se non cambia niente la sessione
    non si tocca (non diventa da salvare)."""
    if nuovi != segni(analisi):
        _scrivi_scena(analisi, SEGNI, [segno.in_dict() for segno in nuovi] or None)


def da_dove(origine: str) -> str:
    """La chiave (DA_DOVE) di come la pianta conta i metri: «linea», «partenza» o «zero»."""
    return next((chiave for chiave, detto in DA_DOVE.items() if detto == origine), "zero")


def scrivi_pista(analisi: Analisi, nuova: Pista) -> None:
    """La pista nella sessione; quella di partenza non lascia niente nel file."""
    if nuova != pista(analisi):
        _scrivi_scena(analisi, PISTA, nuova.in_dict() or None)


# --------------------------------------------------------------------------- che cosa c'è nella pianta


@dataclass(frozen=True)
class CosaNellaPianta:
    """Un oggetto della pianta, in metri: x lungo la corsa dall'origine, z di traverso (a destra
    dell'atleta)."""

    chiave: str
    tipo: str
    """«linea», «blocco», «ostacolo», «asse» (le forme degli oggetti), «palina», «segno», «fotocellula»."""
    nome: str
    x: float
    z: float = 0.0
    misure: str = ""
    stato: str = ""
    sul_video: bool = True
    """È messo sul video (un clic, o un riferimento della calibrazione); altrimenti si sa solo in metri."""
    sulla_pianta: bool = True
    """Si sa dove sta sulla pianta. Un oggetto di cui si sa solo la distanza dalla linea (o dalla partenza),
    quando la linea (o la partenza) qui non c'è, sta solo nell'elenco."""


@dataclass(frozen=True)
class CameraNellaPianta:
    x: float
    z: float
    alta_m: float
    fonte: str
    nota: str = ""
    """Quello che dice la ripresa, se la camera non viene da lì."""
    visto: tuple[float, float] | None = None
    """Da dove a dove la camera vede l'asse di corsa, in x della pianta."""
    mm_per_pixel: float | None = None


@dataclass(frozen=True)
class Pianta:
    pista: Pista
    detta: bool
    origine: str
    """Da dove si contano i metri: «dalla linea di partenza», «dalla partenza», «dallo zero della
    calibrazione»."""
    da_m: float
    a_m: float
    cose: tuple[CosaNellaPianta, ...] = ()
    camera: CameraNellaPianta | None = None
    calibrata: bool = False
    avvisi: tuple[str, ...] = ()
    camera_prima: CameraNellaPianta | None = None
    """In «Come farla»: la camera di com'è stata, che si disegna tratteggiata."""


def pianta_in_dict(fatta: Pianta) -> dict:
    """La pianta come numeri e parole, per tenerla in una scena della libreria e vederla senza il video."""
    voci = asdict(fatta)
    voci["pista"] = fatta.pista.in_dict()
    return voci


def pianta_da_dict(voci: Mapping | None) -> Pianta | None:
    """L'inverso; None se non c'è o non si capisce (una scena salvata da una versione diversa)."""
    if not voci:
        return None
    try:
        camera_, prima = voci.get("camera"), voci.get("camera_prima")
        return Pianta(
            pista=Pista.da_dict(voci.get("pista")),
            detta=bool(voci.get("detta", False)),
            origine=str(voci.get("origine", "")),
            da_m=float(voci["da_m"]),
            a_m=float(voci["a_m"]),
            cose=tuple(CosaNellaPianta(**cosa) for cosa in voci.get("cose", ())),
            camera=_camera_da_dict(camera_),
            calibrata=bool(voci.get("calibrata", False)),
            avvisi=tuple(voci.get("avvisi", ())),
            camera_prima=_camera_da_dict(prima),
        )  # fmt: skip
    except (KeyError, TypeError, ValueError):
        return None


def _camera_da_dict(voci: Mapping | None) -> CameraNellaPianta | None:
    if not voci:
        return None
    return CameraNellaPianta(**{**voci, "visto": tuple(voci["visto"]) if voci.get("visto") else None})


def _origine(analisi: Analisi) -> tuple[float, str]:
    """La x della calibrazione da cui si contano i metri della pianta, e come si dice."""
    linea = next((o for o in nel_video(analisi) if o.chiave == LINEA), None)
    if linea is not None and linea.nel_piano is not None:
        return float(linea.nel_piano[0]), "dalla linea di partenza"
    zero = zero_dalla_partenza(analisi)
    if zero is not None:
        return -float(zero), "dalla partenza"
    return 0.0, "dallo zero della calibrazione"


def _oggetti(analisi: Analisi, nella: Callable[[float], float], origine: str) -> list[CosaNellaPianta]:
    cose = []
    for risolto in nel_video(analisi):
        nome, sul_video = _maiuscola(nome_di(risolto)), risolto.posto is not None and not risolto.dal_numero
        altezza = [f"alto {_metri(risolto.dimensioni[ALTEZZA])} m"] if ALTEZZA in risolto.dimensioni else []
        if risolto.nel_piano is not None:
            x = nella(risolto.nel_piano[0])
            stato = "✓ sul video" if sul_video else "solo in metri"
            cose.append(
                CosaNellaPianta(risolto.chiave, risolto.oggetto.forma, nome, x, 0.0,
                                " · ".join([f"x {_metri(x)} m", *altezza]), stato, sul_video)
            )  # fmt: skip
            continue
        if risolto.x_m is None:
            continue
        # Si sa solo la distanza scritta: dalla partenza per un ostacolo, dalla linea per gli altri. Va sulla
        # pianta solo se lei conta i metri proprio da lì.
        dalla_partenza = risolto.oggetto.forma == "ostacolo"
        da_dove = "dalla partenza" if dalla_partenza else "dalla linea"
        distanza = float(risolto.x_m) if dalla_partenza else float(risolto.dalla_linea_m)
        if dalla_partenza and origine == "dalla partenza":
            x = float(risolto.x_m)
            cose.append(
                CosaNellaPianta(risolto.chiave, risolto.oggetto.forma, nome, x, 0.0,
                                " · ".join([f"x {_metri(x)} m", *altezza]), "solo in metri", False)
            )  # fmt: skip
            continue
        manca = "la partenza non è detta" if dalla_partenza else "la linea non è sul video"
        cose.append(
            CosaNellaPianta(
                risolto.chiave, risolto.oggetto.forma, nome, float(risolto.x_m), 0.0,
                " · ".join([f"{_metri(distanza)} m {da_dove}", *altezza]), f"fuori pianta: {manca}", False,
                sulla_pianta=False,
            )
        )  # fmt: skip
    return cose


def _paline(analisi: Analisi, nella: Callable[[float], float]) -> list[CosaNellaPianta]:
    """I riferimenti del piano della corsa, raccolti per palina (stessa x): stanno sull'asse di corsa."""
    per_x: dict[float, list] = {}
    for riferimento in riferimenti(analisi, Piano.MOTO):
        per_x.setdefault(round(riferimento.x, 2), []).append(riferimento)
    cose = []
    for x, segni in sorted(per_x.items()):
        altezze = ", ".join(_metri(r.y, 1) for r in sorted(segni, key=lambda r: r.y))
        messi = all(r.posto is not None for r in segni)
        cose.append(
            CosaNellaPianta(
                f"palina {x}", "palina", "Palina", nella(x), 0.0,
                f"x {_metri(nella(x))} m · segni a {altezze} m",
                "✓ sul video" if messi else "da mettere sul video", messi,
            )
        )  # fmt: skip
    return cose


def _fotocellule(analisi: Analisi, origine: str) -> list[CosaNellaPianta]:
    """Le porte delle fotocellule importate nella prova: i loro metri sono dalla partenza, quindi vanno sulla
    pianta quando lei conta da lì (o dalla linea di partenza). Il via non è una porta: non si disegna."""
    da_qui = origine in ("dalla linea di partenza", "dalla partenza")
    cose = []
    for id_sorgente in analisi.fotocellule():
        for porta in analisi.porte(id_sorgente):
            if porta.nome == "via":
                continue
            x = float(porta.distanza_m)
            cose.append(
                CosaNellaPianta(
                    f"fotocellula {id_sorgente} {porta.nome}", "fotocellula", f"Fotocellula a {porta.nome}",
                    x, 0.0, f"{_metri(x)} m dalla partenza",
                    "dalle fotocellule" if da_qui else "fuori pianta: la partenza non è detta", False,
                    sulla_pianta=da_qui,
                )
            )  # fmt: skip
    return cose


def contrassegni(lista: list[Segno] | tuple[Segno, ...], origine: str) -> list[CosaNellaPianta]:
    """I segni a terra del coach: sulla pianta se i loro metri si contano da dove li conta lei."""
    cose = []
    for numero, segno in enumerate(lista):
        sulla = DA_DOVE[segno.da] == origine
        if abs(segno.z_m) < 0.005:
            traverso = "sull'asse"
        else:
            traverso = f"{_metri(abs(segno.z_m))} m a {'destra' if segno.z_m > 0 else 'sinistra'}"
        stato = "solo in metri" if sulla else f"fuori pianta: contato {DA_DOVE[segno.da]}"
        cose.append(
            CosaNellaPianta(
                f"contrassegno {numero}", "contrassegno", segno.nome, segno.x_m, segno.z_m,
                f"x {_metri(segno.x_m)} m · {traverso}", stato, False, sulla_pianta=sulla,
            )
        )  # fmt: skip
    return cose


def _segni_del_terreno(
    analisi: Analisi, nella: Callable[[float], float], verso: int
) -> list[CosaNellaPianta]:
    """I segni del terreno: dove stanno di traverso lo si sa solo se la camera viene dai due piani."""
    moto, terreno = analisi.calibrazione(Piano.MOTO), analisi.calibrazione(Piano.TERRENO)
    if moto is None or terreno is None:
        return []
    video = analisi.video
    due = analisi._ricorda(
        ("due piani per la pianta",),
        lambda: camera_dai_due_piani(moto, terreno, video.larghezza, video.altezza),
    )
    if due.camera is None:
        return []
    cose = []
    for riferimento in riferimenti(analisi, Piano.TERRENO):
        x = nella(riferimento.x + due.zero_avanti_x_m)
        z = verso * (due.segno_traverso * riferimento.y + due.zero_traverso_z_m)
        cose.append(
            CosaNellaPianta(
                f"segno {riferimento.nome}", "segno", f"Segno {riferimento.nome}", x, z,
                f"x {_metri(x)} m · di traverso {_metri(riferimento.y)} m",
                "✓ sul video" if riferimento.posto is not None else "da mettere sul video",
                riferimento.posto is not None,
            )
        )  # fmt: skip
    return cose


def _camera(analisi: Analisi, nella: Callable[[float], float], verso: int) -> CameraNellaPianta | None:
    prospettiva = analisi.prospettiva()
    if prospettiva is not None:
        centro, fonte = prospettiva.centro, prospettiva.fonte
    elif (nello_spazio := camera(analisi)) is not None:
        centro, fonte = tuple(float(v) for v in nello_spazio.centro), FonteDelCentro.PROFILO
    else:
        return None
    ripresa = analisi.ripresa()
    detto = [
        f"{nome} {_metri(float(ripresa[voce]), 1)} m"
        for voce, nome in (("distanza_m", "a"), ("altezza_m", "alta"))
        if isinstance(ripresa.get(voce), int | float)
    ]
    nota = f"la ripresa dice: {', '.join(detto)}" if detto and fonte is not FonteDelCentro.RIPRESA else ""
    calibrazione, video = analisi.calibrazione(Piano.MOTO), analisi.video
    visto, mm = None, None
    if calibrazione is not None:
        tratto = analisi._ricorda(
            ("tratto visto",), lambda: tratto_visto(calibrazione, video.larghezza, video.altezza)
        )
        if tratto is not None:
            visto = tuple(sorted((nella(tratto[0]), nella(tratto[1]))))
            mezzo = (tratto[0] + tratto[1]) / 2
            pixel = calibrazione.in_pixel(np.array([[mezzo, ALTEZZA_DEL_PASSO_M]]))[0]
            mm = calibrazione.mm_per_pixel((float(pixel[0]), float(pixel[1])))
    return CameraNellaPianta(
        nella(centro[0]), verso * float(centro[2]), float(centro[1]), str(fonte), nota, visto, mm
    )


def campo(
    scelta: Pista, cose: list[CosaNellaPianta], *camere: CameraNellaPianta | None
) -> tuple[float, float]:
    """Da dove a dove mostrare la pianta: quello che c'è, le camere e quello che vedono, con un po' di
    margine; il campo di analisi detto dal coach vale sopra tutto."""
    xs = [c.x for c in cose if c.sulla_pianta]
    for camera_ in camere:
        if camera_ is None:
            continue
        xs.append(camera_.x)
        if camera_.visto is not None:
            xs.extend(camera_.visto)
    if xs:
        da, a = min(xs) - MARGINE_M, max(xs) + MARGINE_M
        if a - da < 6.0:
            mezzo = (a + da) / 2
            da, a = mezzo - 3.0, mezzo + 3.0
    else:
        da, a = CAMPO_DI_PARTENZA_M
    da = scelta.campo_da_m if scelta.campo_da_m is not None else da
    a = scelta.campo_a_m if scelta.campo_a_m is not None else a
    return (da, a) if a > da else (da, da + 1.0)


def pianta(analisi: Analisi) -> Pianta:
    """La scena della camera su cui si lavora, vista dall'alto: com'è stata la ripresa."""
    return analisi._ricorda(("pianta",), lambda: _fai_la_pianta(analisi))


def riferimento_della_pianta(analisi: Analisi) -> tuple[float, int, str]:
    """Da dove si contano i metri della pianta: la x della calibrazione che è lo zero, il verso di corsa (+1
    se si corre verso le x della calibrazione che crescono) e come si dice. Una x della calibrazione va nella
    pianta come verso × (x − zero), e torna come zero + verso × x."""
    prospettiva = analisi.prospettiva()
    x0, origine = _origine(analisi)
    return x0, prospettiva.verso if prospettiva is not None else 1, origine


def _fai_la_pianta(analisi: Analisi) -> Pianta:
    scelta = pista(analisi)
    x0, verso, origine = riferimento_della_pianta(analisi)

    def nella(x: float) -> float:
        return verso * (float(x) - x0)

    cose = [*_oggetti(analisi, nella, origine), *_paline(analisi, nella), *_fotocellule(analisi, origine)]
    cose += _segni_del_terreno(analisi, nella, verso)
    cose += contrassegni(segni(analisi), origine)
    camera_ = _camera(analisi, nella, verso)
    calibrata = analisi.calibrazione(Piano.MOTO) is not None
    avvisi = list(scelta.avvisi())
    if not calibrata:
        avvisi.append("calibra il piano della corsa: la pianta parte dai suoi metri")
    elif camera_ is None:
        avvisi.append("dove sta la camera non si sa: vedi la riga «Prospettiva» in «Camera e piani»")
    da, a = campo(scelta, cose, camera_)
    return Pianta(
        scelta, pista_detta(analisi), origine, da, a, tuple(cose), camera_, calibrata, tuple(avvisi)
    )
