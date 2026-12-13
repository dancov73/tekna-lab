"""Come farla nella sessione (decisione del 02/12/2026, `tekna-lab-tipi-di-analisi.md` §4.8): la copia della
scena di com'è stata, su cui si prepara la prossima ripresa.

La copia sta nella scena della sessione, alla voce «come_farla», solo quando il coach ha cambiato qualcosa:
così si salva con la prova, Ctrl+Z vale anche lì e la scena di com'è stata non cambia. Finché non c'è, la
copia è com'è stata la ripresa: la camera della prospettiva, con l'ottica del profilo ottico della prova o,
senza, quella che si ricava da quanto la camera vede dell'asse; le paline del piano della corsa; i segni a
terra; la pista. I conti sono in `tva_core.come_farla`; il disegno è lo stesso della pianta.

Nella sessione la camera e le paline della copia stanno nei metri della calibrazione, non in quelli della
pianta: la pianta li conta dalla linea, dalla partenza o dallo zero, nel verso di corsa, e quando la linea si
mette, lo zero dalla partenza si scrive o il verso cambia, le cose della copia restano dove sono in pista. Le
paline si riconoscono dalla palina della prova da cui vengono (la sua x della calibrazione): una palina tolta
nella prova sparisce anche dalla copia, una nuova ci entra dove sta.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from tva_app.controllo import SCENA, Analisi
from tva_app.oggetti import _scrivi_scena
from tva_app.piani import riferimenti
from tva_app.pianta import (
    CameraNellaPianta,
    CosaNellaPianta,
    Pianta,
    _metri,
    campo,
    contrassegni,
    pianta,
    riferimento_della_pianta,
    segni,
)
from tva_core import LINEA, Piano
from tva_core.come_farla import (
    CameraDaFare,
    Controllo,
    CosaDaVedere,
    Ottica,
    RipresaDaFare,
    cosa_cambia,
    dove_sta_la_camera,
    girata_dalla_ripresa,
    ottica_dalla_ripresa,
    quello_che_vedrai,
)
from tva_io.dispositivi import elenca_dispositivi

COME_FARLA = "come_farla"
"""La voce della scena della sessione con la copia su cui si prepara la ripresa."""
DA_VEDERE = frozenset({LINEA, "blocco", "ostacolo", "asse", "palina", "fotocellula", "contrassegno"})
"""Le cose della pianta che si controllano nell'inquadratura (i segni del terreno della calibrazione no)."""
DALLA_PROVA = "dalla ripresa di questa prova"
PROFILO_DELLA_PROVA = "profilo ottico della prova"
FUORI_DALLA_PISTA_M = 1.0
"""Senza una camera nella prova, la copia la mette appena fuori dalla pista, dalla parte destra dell'atleta:
un punto da cui partire, da spostare."""


def ottica_della_prova(analisi: Analisi, fatta: Pianta) -> tuple[Ottica | None, float]:
    """L'ottica della camera della prova e quanto è girata: dal profilo ottico, se c'è; senza, da quanto vede
    dell'asse. La girata si ricava sempre da quello che vede (zero se non si sa)."""
    video, cam = analisi.video, fatta.camera
    visto = cam.visto if cam is not None else None
    profilo = analisi.profilo_ottico
    if profilo is not None:
        ottica = Ottica.dal_profilo(profilo, video.larghezza, PROFILO_DELLA_PROVA)
        girata = girata_dalla_ripresa(ottica, cam.x, cam.z, visto) if visto is not None else 0.0
        return ottica, round(girata, 1)
    dalla = ottica_dalla_ripresa(cam.x, cam.z, visto, video.larghezza) if visto is not None else None
    if dalla is None:
        return None, 0.0
    return dalla[0], round(dalla[1], 1)


def copia_dalla_prova(analisi: Analisi) -> RipresaDaFare:
    """La copia com'è all'inizio: com'è stata la ripresa."""
    fatta = pianta(analisi)
    ottica, girata = ottica_della_prova(analisi, fatta)
    cam = fatta.camera
    if cam is not None:  # avanti e di traverso come sono: girano fra pianta e calibrazione senza arrotondare
        camera = CameraDaFare(cam.x, cam.z, round(cam.alta_m, 2), girata, ottica)
    else:
        ripresa, bordi = analisi.ripresa(), fatta.pista.bordi()
        distanza, altezza = ripresa.get("distanza_m"), ripresa.get("altezza_m")
        if not isinstance(distanza, int | float):
            distanza = round(float(bordi[-1]) + FUORI_DALLA_PISTA_M, 1)
        altezza = float(altezza) if isinstance(altezza, int | float) else 1.0
        mezzo = round((fatta.da_m + fatta.a_m) / 2, 1)
        camera = CameraDaFare(mezzo, float(distanza), altezza, girata, ottica)
    x0, verso, _origine = riferimento_della_pianta(analisi)
    paline = tuple((da, verso * (da - x0)) for da in _paline_della_prova(analisi))
    return RipresaDaFare(camera, paline, tuple(segni(analisi)), fatta.pista)


def _paline_della_prova(analisi: Analisi) -> list[float]:
    """Le paline del piano della corsa della prova: la x della calibrazione di ciascuna, in ordine."""
    return sorted({round(r.x, 2) for r in riferimenti(analisi, Piano.MOTO)})


def _nella_calibrazione(da_fare: RipresaDaFare, x0: float, verso: int) -> dict:
    """La copia come sta nella sessione: la camera e le paline nei metri della calibrazione. Una x della
    pianta è verso × (x − zero), una z verso × z, una girata verso × girata: qui si torna indietro."""
    camera = da_fare.camera
    voci = da_fare.in_dict()
    voci["camera"] = replace(
        camera, x_m=round(x0 + verso * camera.x_m, 9), z_m=round(verso * camera.z_m, 9),
        girata_gradi=verso * camera.girata_gradi,
    ).in_dict()  # fmt: skip
    voci["paline"] = [{"da": da, "x": round(x0 + verso * x, 9)} for da, x in da_fare.paline]
    return voci


def _dalla_calibrazione(analisi: Analisi, voci: object) -> RipresaDaFare | None:
    letta = RipresaDaFare.da_dict(voci)
    if letta is None:
        return None
    x0, verso, _origine = riferimento_della_pianta(analisi)
    camera = letta.camera
    camera = replace(
        camera, x_m=round(verso * (camera.x_m - x0), 9), z_m=round(verso * camera.z_m, 9),
        girata_gradi=verso * camera.girata_gradi,
    )  # fmt: skip
    spostate = {round(da, 2): x for da, x in letta.paline}
    paline = tuple((da, round(verso * (spostate.get(da, da) - x0), 9)) for da in _paline_della_prova(analisi))
    return replace(letta, camera=camera, paline=paline)


SCARTI = {"x": 0.005, "alta": 0.005, "girata": 0.05}
"""Quanto possono differire dalla prova i numeri di una copia che è com'era: meno di quello che la scheda
mostra (i metri al centimetro, la girata al decimo di grado)."""


def come_la_prova(da_fare: RipresaDaFare, prova: RipresaDaFare) -> bool:
    """La copia è com'è stata la ripresa, a meno di quello che la scheda non mostra: un metro riscritto
    uguale, o lo stesso punto contato da uno zero che non sta sul centimetro."""
    a, b = da_fare.camera, prova.camera
    if (a.ottica, da_fare.segni, da_fare.pista) != (b.ottica, prova.segni, prova.pista):
        return False
    if abs(a.x_m - b.x_m) > SCARTI["x"] or abs(a.z_m - b.z_m) > SCARTI["x"]:
        return False
    if abs(a.alta_m - b.alta_m) > SCARTI["alta"] or abs(a.girata_gradi - b.girata_gradi) > SCARTI["girata"]:
        return False
    if [da for da, _x in da_fare.paline] != [da for da, _x in prova.paline]:
        return False
    return all(
        abs(x - y) <= SCARTI["x"] for (_d, x), (_e, y) in zip(da_fare.paline, prova.paline, strict=True)
    )


def copia(analisi: Analisi) -> RipresaDaFare:
    """La copia su cui si prepara la ripresa: quella scritta nella sessione, o com'è stata."""
    scritta = _dalla_calibrazione(analisi, analisi.sessione.impostazioni.get(SCENA, {}).get(COME_FARLA))
    return scritta if scritta is not None else copia_dalla_prova(analisi)


def copia_scritta(analisi: Analisi) -> bool:
    """Il coach ha cambiato qualcosa nella copia (altrimenti è com'è stata)."""
    return bool(analisi.sessione.impostazioni.get(SCENA, {}).get(COME_FARLA))


def scrivi_copia(analisi: Analisi, nuova: RipresaDaFare | None) -> None:
    """La copia nella sessione; None, o una copia uguale a com'è stata, la toglie. Se non cambia niente la
    sessione non si tocca."""
    if nuova is not None and come_la_prova(nuova, copia_dalla_prova(analisi)):
        nuova = None
    x0, verso, _origine = riferimento_della_pianta(analisi)
    voci = None if nuova is None else _nella_calibrazione(nuova, x0, verso)
    if voci != analisi.sessione.impostazioni.get(SCENA, {}).get(COME_FARLA):
        _scrivi_scena(analisi, COME_FARLA, voci)


# --------------------------------------------------------------------------- la pianta della ripresa da fare


def camera_da_fare_nella_pianta(camera: CameraDaFare) -> CameraNellaPianta:
    nome = camera.ottica.nome if camera.ottica is not None else "senza ottica"
    return CameraNellaPianta(
        camera.x_m, camera.z_m, camera.alta_m, nome, "", camera.tratto(), camera.mm_per_pixel()
    )


def pianta_da_fare(analisi: Analisi) -> Pianta:
    """La pianta della ripresa da fare: le cose della prova che restano dove sono (la linea, gli ostacoli,
    l'asse di battuta, i blocchi, le fotocellule), le paline e i segni della copia, la camera della copia e,
    tratteggiata, quella di com'è stata."""
    return analisi._ricorda(("pianta da fare",), lambda: _fai_la_pianta_da_fare(analisi))


def _fai_la_pianta_da_fare(analisi: Analisi) -> Pianta:
    fatta, da_fare = pianta(analisi), copia(analisi)
    restano = [
        replace(cosa, stato="come nella prova") if cosa.sulla_pianta else cosa
        for cosa in fatta.cose
        if cosa.tipo not in ("palina", "contrassegno")
    ]
    paline = [
        CosaNellaPianta(
            f"palina da fare {numero}", "palina", "Palina", x, 0.0, f"x {_metri(x)} m", "da mettere in pista"
        )
        for numero, (_da, x) in enumerate(da_fare.paline)
    ]
    cose = [*restano, *paline, *contrassegni(da_fare.segni, fatta.origine)]
    camera_ = camera_da_fare_nella_pianta(da_fare.camera)
    da, a = campo(da_fare.pista, cose, camera_, fatta.camera)
    avvisi = list(da_fare.pista.avvisi())
    if da_fare.camera.ottica is None:
        avvisi.append("senza un'ottica non si sa quanto vede la camera: scegline una nella riga «Ottica»")
    elif camera_.visto is None:
        avvisi.append("la camera è sull'asse o guarda troppo di lato: non si sa fin dove vede")
    return Pianta(
        da_fare.pista, True, fatta.origine, da, a, tuple(cose), camera_, fatta.calibrata, tuple(avvisi),
        camera_prima=fatta.camera,
    )  # fmt: skip


def controlli(analisi: Analisi) -> list[Controllo]:
    """Quello che vedrai: dove sta la camera, che cosa entra nell'inquadratura e che cosa resta fuori, fin
    dove si vede e quanto vale un pixel, con com'è stata accanto."""
    fatta, da_fare = pianta_da_fare(analisi), copia(analisi)
    cose = [CosaDaVedere(c.tipo, c.nome, c.x) for c in fatta.cose if c.sulla_pianta and c.tipo in DA_VEDERE]
    prima = fatta.camera_prima
    confronto = None if prima is None else (prima.visto, prima.mm_per_pixel)
    vedrai = quello_che_vedrai(fatta.camera.visto, cose, fatta.camera.mm_per_pixel, confronto)
    return [dove_sta_la_camera(da_fare.camera, da_fare.pista), *vedrai]


def che_cosa_cambia(analisi: Analisi) -> list[str]:
    return cosa_cambia(copia_dalla_prova(analisi), copia(analisi))


def ottiche_della_libreria(cartella: Path | None = None) -> list[Ottica]:
    """Le ottiche dei dispositivi della libreria che hanno il profilo ottico: fra queste si sceglie la camera
    da usare."""
    return [
        Ottica.dal_profilo(d.profilo_ottico, d.larghezza, d.nome, d.id)
        for d in elenca_dispositivi(cartella)
        if d.profilo_ottico is not None
    ]
