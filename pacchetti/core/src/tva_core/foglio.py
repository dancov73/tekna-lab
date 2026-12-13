"""Il foglio per il campo: le misure per mettere in pista la scena da fare (decisione del 02/12/2026,
`tekna-lab-tipi-di-analisi.md` §4.8, «Il foglio per il campo»: la prima tavola con le misure della terza).

Ogni cosa si mette con due misure che partono da righe che in pista ci sono: lungo la corsa dalla linea di
partenza (o, se la scena non ce l'ha, da dove la pianta conta i metri), di traverso dalla riga della corsia
più vicina (fuori dalla pista, dalla riga esterna, o interna, dell'ultima corsia). Per la camera c'è anche la
diagonale, da terra sotto l'obiettivo fino a ogni palina: si misura in un colpo e dice se la camera è al posto
giusto, anche se una delle due misure era un po' storta.

Le x sono quelle della pianta (metri nel verso di corsa), le z di traverso, in più a destra di chi corre, con
l'asse di corsa a z = 0 in mezzo alla corsia dell'atleta (`tva_core.pianta`). Le righe delle corsie stanno
alle z di `Pista.bordi()`, larghe 50 mm, con il bordo in mezzo: di traverso si misura dal bordo della riga
dalla parte della cosa da mettere, dove si aggancia il metro. Così la corsia resta larga 1,22 m (World
Athletics, TR14) e l'asse di corsa sta proprio a metà dello spazio fra le due righe.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from tva_core.come_farla import DISTANZA_MINIMA_M, GIRATA_MASSIMA_GRADI, CameraDaFare
from tva_core.pianta import LINEA_DELLE_CORSIE_M, Pista

SCARTO_M = 0.005
"""Sotto il mezzo centimetro una cosa è «sulla linea», «sull'asse», «a metà della corsia»."""
DRITTA_GRADI = 0.05
"""Sotto questa girata la camera è dritta: è la girata che la scheda mostra al decimo di grado."""

DA_DOVE_SUL_FOGLIO = {
    "linea": ("la linea", "sulla linea"),
    "partenza": ("la partenza", "alla partenza"),
    "zero": ("lo zero", "sullo zero"),
}
"""Per ogni chiave di `tva_core.pianta.DA_DOVE`: come si chiama lo zero dei metri e come si dice una cosa che
sta proprio lì."""


def _metri(valore: float) -> str:
    """Al centimetro, con la virgola: le misure del foglio si prendono con il metro. Il mezzo centimetro va
    in su (0,585 → 0,59), qualunque sia il resto della virgola mobile."""
    return f"{abs(valore) + 1e-9:.2f}".replace(".", ",")


def lungo_la_corsa(x: float, da: str = "linea") -> str:
    """Dove sta una cosa lungo la corsa: «4,00 m dopo la linea», «1,20 m prima della linea», «sulla
    linea»."""
    nome, sopra = DA_DOVE_SUL_FOGLIO.get(da, DA_DOVE_SUL_FOGLIO["linea"])
    if abs(x) < SCARTO_M:
        return sopra
    davanti = "dopo" if x > 0 else "prima"
    articolo = {"la linea": "della linea", "la partenza": "della partenza", "lo zero": "dello zero"}[nome]
    return f"{_metri(x)} m {davanti} {nome}" if x > 0 else f"{_metri(x)} m {davanti} {articolo}"


def nome_della_riga(k: int, corsie: int) -> str:
    """La riga numero k delle corsie, da sinistra di chi corre: la 0 è la riga interna della corsia 1,
    l'ultima la riga esterna dell'ultima corsia, le altre stanno fra due corsie."""
    if k <= 0:
        return "riga interna della corsia 1"
    if k >= corsie:
        return f"riga esterna della corsia {corsie}"
    return f"riga fra corsia {k} e {k + 1}"


def di_traverso(z: float, pista: Pista) -> str:
    """Dove sta una cosa di traverso, misurato dal bordo della riga più vicina: «a metà della corsia 4: 0,59 m
    dalla riga fra corsia 3 e 4», «nella corsia 5, 0,30 m dalla riga fra corsia 4 e 5», «sulla riga fra corsia
    4 e 5», «1,51 m fuori dalla riga esterna della corsia 8». Senza corsie si misura dall'asse di corsa."""
    if pista.senza_corsie:
        if abs(z) < SCARTO_M:
            return "sull'asse di corsa"
        return f"{_metri(z)} m a {'destra' if z > 0 else 'sinistra'} dell'asse di corsa"
    bordi = [float(b) for b in pista.bordi()]
    corsie = len(bordi) - 1
    mezza = LINEA_DELLE_CORSIE_M / 2
    for k, bordo in enumerate(bordi):
        if abs(z - bordo) <= mezza + SCARTO_M:
            return f"sulla {nome_della_riga(k, corsie)}"
    if z > bordi[-1]:
        return f"{_metri(z - bordi[-1] - mezza)} m fuori dalla {nome_della_riga(corsie, corsie)}"
    if z < bordi[0]:
        return f"{_metri(bordi[0] - mezza - z)} m fuori dalla {nome_della_riga(0, corsie)}"
    corsia = next(n for n in range(1, corsie + 1) if bordi[n - 1] < z < bordi[n])
    da_sinistra = z - bordi[corsia - 1] - mezza
    da_destra = bordi[corsia] - mezza - z
    k, distanza = (corsia - 1, da_sinistra) if da_sinistra <= da_destra + 1e-9 else (corsia, da_destra)
    misura = f"{_metri(distanza)} m dalla {nome_della_riga(k, corsie)}"
    if abs(z - (bordi[corsia - 1] + bordi[corsia]) / 2) < SCARTO_M:
        return f"a metà della corsia {corsia}: {misura}"
    return f"nella corsia {corsia}, {misura}"


def lettera(numero: int) -> str:
    """Il nome di una palina sul foglio: A, B, C… dalla linea in avanti; dopo la Z, P27, P28…"""
    return chr(ord("A") + numero) if 0 <= numero < 26 else f"P{numero + 1}"


def diagonale(camera: CameraDaFare, x: float, z: float = 0.0) -> float:
    """Da terra sotto l'obiettivo fino a una cosa a terra, in metri: si misura con la rotella."""
    return math.hypot(x - camera.x_m, z - camera.z_m)


def al_centro(camera: CameraDaFare) -> float | None:
    """Il punto dell'asse di corsa, in x, che si vede al centro dello schermo: dove lo incontra l'asse
    ottico, spostato di quanto il centro dell'immagine dell'ottica è fuori dal mezzo del fotogramma. Da
    destra dell'atleta (z > 0) la destra dell'immagine guarda in avanti, dall'altra parte indietro. None con
    la camera sull'asse, o girata tanto da non vederlo."""
    if abs(camera.z_m) < DISTANZA_MINIMA_M:
        return None
    angolo = math.radians(camera.girata_gradi)
    ottica = camera.ottica
    if ottica is not None:
        verso = 1.0 if camera.z_m > 0 else -1.0
        angolo += verso * math.atan((ottica.larghezza / 2 - ottica.cx) / ottica.fx)
    if abs(angolo) >= math.radians(GIRATA_MASSIMA_GRADI):
        return None
    return camera.x_m + abs(camera.z_m) * math.tan(angolo)


def ai_lati(z: float, pista: Pista) -> str:
    """Dove vanno i due pali di una fotocellula: uno per parte, appena fuori dalle righe della corsia in cui
    passa la porta (senza corsie, ai lati dell'asse di corsa)."""
    if pista.senza_corsie:
        return "un palo per parte, ai lati dell'asse di corsa"
    bordi = [float(b) for b in pista.bordi()]
    corsia = next((n for n in range(1, len(bordi)) if bordi[n - 1] <= z <= bordi[n]), None)
    if corsia is None:
        return "un palo per parte, ai lati della corsia dell'atleta"
    return f"un palo per parte, appena fuori dalle righe della corsia {corsia}"


def girata_a_parole(girata_gradi: float) -> str:
    """Come va girata la camera, per chi la monta."""
    if abs(girata_gradi) < DRITTA_GRADI:
        return "dritta verso la pista: lo schermo parallelo alle righe"
    gradi = f"{abs(girata_gradi):.1f}".replace(".", ",")
    if girata_gradi > 0:
        return f"girata di {gradi}° in avanti, verso dove corre l'atleta"
    return f"girata di {gradi}° indietro, verso da dove arriva l'atleta"


@dataclass(frozen=True)
class PalinaDelFoglio:
    x: float
    altezze: tuple[float, ...] = ()
    """Le altezze dei suoi segni, da terra; vuota se non si sanno."""


def _altezze(altezze: Sequence[float]) -> str:
    numeri = [f"{h:.2f}".rstrip("0").rstrip(".").replace(".", ",") for h in sorted(altezze)]
    return "segni a " + " · ".join(numeri) + " m" if numeri else ""


def paline_con_le_lettere(paline: Sequence[PalinaDelFoglio]) -> list[tuple[str, PalinaDelFoglio]]:
    """Le paline in ordine dalla linea in avanti, ciascuna con la sua lettera."""
    return [(lettera(n), p) for n, p in enumerate(sorted(paline, key=lambda p: p.x))]


def nota_della_palina(palina: PalinaDelFoglio) -> str:
    return _altezze(palina.altezze)


def controlli_della_camera(
    camera: CameraDaFare, paline: Sequence[PalinaDelFoglio], da: str = "linea"
) -> list[str]:
    """Le misure per controllare la camera montata: la diagonale fino a ogni palina (o, senza paline, fino
    a dove la linea incrocia l'asse di corsa) e che cosa si vede al centro dello schermo."""
    controlli = []
    con_le_lettere = paline_con_le_lettere(paline)
    if con_le_lettere:
        misure = [f"alla palina {nome} {_metri(diagonale(camera, p.x))} m" for nome, p in con_le_lettere]
        controlli.append("Con la rotella, da terra sotto l'obiettivo: " + ", ".join(misure))
    elif da == "linea":
        controlli.append(
            "Con la rotella, da terra sotto l'obiettivo: alla linea, sull'asse di corsa, "
            f"{_metri(diagonale(camera, 0.0))} m"
        )
    centro = al_centro(camera)
    if centro is not None:
        controlli.append(f"Al centro dello schermo: l'asse di corsa {lungo_la_corsa(centro, da)}")
    return controlli
