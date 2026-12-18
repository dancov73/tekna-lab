"""La prospettiva fra lato vicino e lato lontano (decisione del 28/11/2026, `tekna-lab-tipi-di-analisi.md`
§4.7).

Con una camera sola tutto si misura sul piano della corsa calibrato (z = 0), il foglio verticale in mezzo
all'atleta. I punti del lato vicino alla camera stanno qualche centimetro più in qua, quelli del lato lontano
più in là: la camera li vede spostati, e sul piano escono sbagliati (il piede vicino più basso, la gamba
vicina più lunga). Se si sa dov'è il centro della camera C, ogni punto torna sul suo piano parallelo, a
profondità z:

    X = X0 + (z / Cz)·(C − X0)        (X0 il punto letto sul piano della corsa)

e per disegnarlo sul video l'inversa X0 = (X − (z/Cz)·C) / (1 − z/Cz).

Lo spazio è quello del piano della corsa: x avanti, y in alto, z = x × y, cioè a destra di chi corre verso +x
(come `tva_core.camera`). Il centro della camera viene, in quest'ordine: dai due piani calibrati, la corsa e
il terreno (la focale si stima se manca il profilo ottico); dal profilo ottico con il piano della corsa; dalla
distanza e dall'altezza della camera dette dal coach nella ripresa. Senza nessuna, niente correzione.

Le profondità dei punti del corpo sono quelle dei marker del modello generico di Pose2Sim in piedi (vista
laterale): non sono misure dell'atleta. Gli oggetti e i riferimenti della scena non si correggono: stanno
davvero sui piani.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from tva_core.calibrazione import Calibrazione, ProfiloOttico, applica_omografia
from tva_core.camera import (
    CameraNelloSpazio,
    _giro,
    _posa,
    _riferimenti,
    camera_nello_spazio,
    posa_dall_omografia,
)
from tva_core.provenienza import Provenienza, Valore

PROFONDITA_DEL_CORPO_M = {
    "anca": 0.105, "ginocchio": 0.084, "caviglia": 0.097,
    "punta": 0.077, "metatarso": 0.120, "tallone": 0.088,
    "spalla": 0.202, "gomito": 0.202, "polso": 0.202, "mano": 0.202,
}  # fmt: skip
"""Distanza dal piano di mezzo del corpo, in metri, dei marker del modello generico di Pose2Sim in piedi
(Halpe26: anche, ginocchia, caviglie, alluce, mignolo, tallone, spalle); gomiti, polsi e mani come le spalle,
perché le braccia corrono accanto al corpo. Vertice, mandibola, orecchie e punti sconosciuti: 0."""
INDIETRO_M = 0.3
"""Se le anche tornano indietro di più, sul piano calibrato l'atleta corre verso le x che calano."""
TIPI_SENZA_PROSPETTIVA = frozenset({"misure_3d", "posturale"})
"""Analisi in cui l'atleta non corre di fianco nel piano (la pedana che gira, le foto della postura): i lati
del corpo non stanno ai due lati del piano calibrato, e la correzione non vale."""
DISTANZA_MINIMA_M = 1.0
"""Una camera più vicina di così al piano della corsa è un conto sbagliato, non una ripresa."""
TOLLERANZA_ZERO_M = 0.05
"""Di quanto il terreno può stare sopra o sotto lo zero delle y del piano della corsa."""
SCARTO_MASSIMO_PX = 4.0
"""Oltre, i riferimenti dei due piani non stanno sulla stessa camera: uno dei due è sbagliato."""
GIRI_LM = 100
FOCALI_DI_PARTENZA = (0.6, 1.0, 1.6, 2.6, 4.2)
"""Focali da cui partire, in larghezze del fotogramma, se il conto chiuso non dà una focale buona."""
SCRIVI_LA_RIPRESA = "scrivi la distanza e l'altezza della camera"
"""L'ultima strada, sempre aperta: la ripresa detta dal coach."""
DA_FARE = f"calibra anche il terreno con due segni di traverso, oppure {SCRIVI_LA_RIPRESA}"


# --------------------------------------------------------------------------- i punti del corpo


def profondita(punto: str, verso: int = 1) -> float:
    """La profondità z di un punto del vocabolario del corpo: «anca dx» a +0,105 m se l'atleta corre verso +x
    (`verso` = +1), a −0,105 m se corre verso −x; i punti di mezzo e quelli sconosciuti a 0."""
    parte, _, lato = punto.rpartition(" ")
    if lato not in ("dx", "sx") or parte not in PROFONDITA_DEL_CORPO_M:
        return 0.0
    return PROFONDITA_DEL_CORPO_M[parte] * (1.0 if lato == "dx" else -1.0) * verso


def verso_di_corsa(x_bacino: np.ndarray) -> int:
    """+1 se l'atleta corre verso le x che crescono sul piano calibrato, −1 se le anche tornano indietro di
    più di INDIETRO_M (la stessa regola con cui il modello decide se girare l'atleta). Fermo: +1."""
    visti = np.asarray(x_bacino, dtype=np.float64)
    visti = visti[np.isfinite(visti)]
    return -1 if len(visti) > 1 and visti[-1] - visti[0] < -INDIETRO_M else 1


# --------------------------------------------------------------------------- la camera dai due piani


@dataclass(frozen=True)
class CameraDaiDuePiani:
    camera: CameraNelloSpazio | None
    motivo: str = ""
    """Perché la camera non c'è; vuoto se c'è."""
    segno_traverso: int = 0
    """+1 se la z scritta nei riferimenti del terreno cresce verso +z (la destra di chi corre verso +x: la
    regola), −1 se il coach l'ha misurata al contrario. Il programma la gira da sé."""
    terreno_y_m: float = float("nan")
    """Dove sta il terreno sul piano della corsa: vicino a 0 se i due piani vanno d'accordo."""
    zero_traverso_z_m: float = float("nan")
    """Dove cade, in z, lo zero delle z del terreno (0: sulla linea di corsa)."""
    zero_avanti_x_m: float = float("nan")
    """Di quanto lo zero delle x del terreno è spostato da quello del piano della corsa."""
    focale_stimata: bool = False


def _k(fx: float, fy: float, cx: float, cy: float) -> np.ndarray:
    return np.array([[fx, 0.0, cx], [0.0, fy, cy], [0.0, 0.0, 1.0]])


def _proietta(fx, fy, cx, cy, rotazione, traslazione, punti):
    nella_camera = punti @ rotazione.T + traslazione
    return nella_camera[:, :2] / nella_camera[:, 2:3] * [fx, fy] + [cx, cy], nella_camera[:, 2]


def _focale_chiusa(omografie: list[np.ndarray], cx: float, cy: float) -> float | None:
    """La focale (fx = fy, centro noto) dal conto chiuso di Zhang sulle omografie piano → pixel, più
    l'ortogonalità fra la y del piano della corsa e la z del terreno. None se non viene."""
    sposta = np.array([[1.0, 0.0, -cx], [0.0, 1.0, -cy], [0.0, 0.0, 1.0]])
    colonne = []
    a, b = [], []
    for h in omografie:
        g = sposta @ h
        g = g / np.linalg.norm(g)
        h1, h2 = g[:, 0], g[:, 1]
        colonne.append((h1, h2))
        a += [h1[0] * h2[0] + h1[1] * h2[1], h1[0] ** 2 + h1[1] ** 2 - h2[0] ** 2 - h2[1] ** 2]
        b += [h1[2] * h2[2], h1[2] ** 2 - h2[2] ** 2]
    if len(colonne) == 2:  # y del piano della corsa ⟂ z del terreno
        (_m1, m2), (_t1, t2) = colonne
        a.append(m2[0] * t2[0] + m2[1] * t2[1])
        b.append(m2[2] * t2[2])
    a_, b_ = np.array(a), np.array(b)
    w = -float(a_ @ b_) / float(a_ @ a_) if float(a_ @ a_) > 0 else -1.0
    return 1.0 / np.sqrt(w) if w > 0 else None


def _lato(omografia: np.ndarray, k: np.ndarray) -> int:
    """Da che parte del piano sta la camera, nella terna del piano (x, y, x × y): +1 o −1. Non dipende dalla
    focale: è l'orientamento del piano sull'immagine."""
    rotazione, traslazione = posa_dall_omografia(omografia, k)
    return 1 if float((-rotazione.T @ traslazione)[2]) > 0 else -1


def _nel_mondo_terreno(piano_t: np.ndarray, segno: int, dx: float, dy: float, dz: float) -> np.ndarray:
    return np.column_stack([piano_t[:, 0] + dx, np.full(len(piano_t), dy), segno * piano_t[:, 1] + dz])


def _lm(
    piano_m, pixel_m, piano_t, pixel_t, segno, rotazione, traslazione, fx, fy, cx, cy, scarti_0, stima_f: bool
):
    """Levenberg-Marquardt con lo smorzamento sulla diagonale (Marquardt 1963) sui numeri della posa, la
    focale (in log) e gli scarti fra gli zeri dei due piani. La y dello zero del terreno resta libera: si
    controlla dopo (tenerla a 0 con i due piani in disaccordo sposterebbe la camera di decine di
    centimetri)."""
    mondo_m = np.column_stack([piano_m, np.zeros(len(piano_m))])
    aspetto = fy / fx

    def residui(rot, tra, f, off):
        dx, dy, dz = off
        sui_m, z_m = _proietta(f, f * aspetto, cx, cy, rot, tra, mondo_m)
        sui_t, z_t = _proietta(
            f, f * aspetto, cx, cy, rot, tra, _nel_mondo_terreno(piano_t, segno, dx, dy, dz)
        )
        r = np.concatenate([(sui_m - pixel_m).ravel(), (sui_t - pixel_t).ravel()])
        return r, bool(np.all(z_m > 0) and np.all(z_t > 0))

    attivi = [0, 1, 2, 3, 4, 5] + ([6] if stima_f else []) + [7, 8, 9]

    def muovi(p):
        return _giro(p[0:3]) @ rotazione, traslazione + p[3:6], fx * np.exp(p[6]), scarti_0 + p[7:10]

    r, _ = residui(rotazione, traslazione, fx, scarti_0)
    costo, smorzo, passo, guadagno = float(r @ r), 1e-3, 1e-6, 0.0
    for _ in range(GIRI_LM):
        jac = np.empty((len(r), len(attivi)))
        for j, i in enumerate(attivi):
            p = np.zeros(10)
            p[i] = passo
            jac[:, j] = (residui(*muovi(p))[0] - r) / passo
        a, g = jac.T @ jac, jac.T @ r
        migliorato = False
        for _tentativo in range(12):
            try:
                delta = np.linalg.solve(a + smorzo * np.diag(np.diag(a) + 1e-12), -g)
            except np.linalg.LinAlgError:
                smorzo *= 10
                continue
            p = np.zeros(10)
            p[attivi] = delta
            nuovi = muovi(p)
            r_nuovo, davanti = residui(*nuovi)
            costo_nuovo = float(r_nuovo @ r_nuovo)
            if davanti and costo_nuovo < costo:
                rotazione, traslazione, fx, scarti_0 = nuovi
                guadagno = costo - costo_nuovo
                r, costo = r_nuovo, costo_nuovo
                smorzo = max(smorzo / 10, 1e-12)
                migliorato = True
                break
            smorzo *= 10
        if not migliorato or guadagno < 1e-14 * max(costo, 1e-30):
            break
    n_punti = len(piano_m) + len(piano_t)
    return rotazione, traslazione, fx, fx * aspetto, scarti_0, float(np.sqrt(costo / n_punti))


def camera_dai_due_piani(
    moto: Calibrazione, terreno: Calibrazione, larghezza: int, altezza: int
) -> CameraDaiDuePiani:
    """Dove sta la camera e com'è girata, dalle calibrazioni del piano della corsa e del terreno insieme.

    Una camera a foro (fx = fy, centro ottico nel mezzo del fotogramma `larghezza` × `altezza`) se la
    calibrazione non porta il profilo ottico: allora la focale si stima; con il profilo vale la sua. Il segno
    della z del terreno si sceglie da sé (la camera sta sopra il terreno). Senza camera, con il motivo, se
    manca un piano, se i conti non tornano o se i due piani non vanno d'accordo sullo zero delle y."""
    piano_m, piano_t = _riferimenti(moto), _riferimenti(terreno)
    if len(piano_m) < 4 or len(piano_t) < 4:
        return CameraDaiDuePiani(None, "servono il piano della corsa e il terreno, con almeno 4 riferimenti")
    pixel_m = applica_omografia(np.linalg.inv(moto.omografia), piano_m)  # i pixel ideali, senza distorsione
    pixel_t = applica_omografia(np.linalg.inv(terreno.omografia), piano_t)
    profilo = moto.profilo
    stima_f = profilo is None
    if profilo is None:
        cx, cy, aspetto = larghezza / 2.0, altezza / 2.0, 1.0
        chiusa = _focale_chiusa([np.linalg.inv(moto.omografia), np.linalg.inv(terreno.omografia)], cx, cy)
        partenze = [chiusa] if chiusa is not None and 0.2 * larghezza < chiusa < 20 * larghezza else []
        partenze += [q * larghezza for q in FOCALI_DI_PARTENZA]
    else:
        cx, cy, aspetto = profilo.cx, profilo.cy, profilo.fy / profilo.fx
        partenze = [profilo.fx]

    migliore = None
    for f0 in partenze:
        k0 = _k(f0, f0 * aspetto, cx, cy)
        try:
            segno = -_lato(terreno.omografia, k0)  # la camera sopra il terreno
            rotazione, traslazione = posa_dall_omografia(moto.omografia, k0)
            _rot_t, tra_t = posa_dall_omografia(terreno.omografia, k0)
            risultato = _lm(
                piano_m, pixel_m, piano_t, pixel_t, segno, rotazione, traslazione, f0, f0 * aspetto, cx, cy,
                rotazione.T @ (tra_t - traslazione), stima_f,
            )  # fmt: skip
        except np.linalg.LinAlgError:
            continue
        if migliore is None or risultato[-1] < migliore[1][-1]:
            migliore = (segno, risultato)
        if migliore[1][-1] <= SCARTO_MASSIMO_PX:
            break  # di solito già dalla focale del conto chiuso
    if migliore is None:
        return CameraDaiDuePiani(None, "i conti non tornano: guarda i riferimenti dei due piani")
    segno, (rotazione, traslazione, fx, fy, (dx, dy, dz), scarto) = migliore
    if profilo is None:
        profilo = ProfiloOttico(
            fx, fy, cx, cy, (0.0, 0.0, 0.0, 0.0, 0.0), Valore(scarto, Provenienza.DEDOTTO, "dai due piani"),
            larghezza, altezza, "camera a foro, focale stimata dai due piani",
        )  # fmt: skip
    camera = CameraNelloSpazio(rotazione, traslazione, profilo, scarto)
    esito = {"segno_traverso": segno, "terreno_y_m": float(dy), "zero_traverso_z_m": float(dz),
             "zero_avanti_x_m": float(dx), "focale_stimata": stima_f}  # fmt: skip
    if not np.isfinite(scarto) or scarto > SCARTO_MASSIMO_PX:
        return CameraDaiDuePiani(
            None, f"i due piani non stanno sulla stessa camera (scarto {scarto:.1f} px)", **esito
        )
    if abs(dy) > TOLLERANZA_ZERO_M:
        motivo = (
            f"i due piani non vanno d'accordo sullo zero delle altezze: il terreno sta a {dy * 100:+.0f} cm"
        )
        return CameraDaiDuePiani(None, motivo, **esito)
    if camera.centro[1] <= 0:
        return CameraDaiDuePiani(None, "la camera verrebbe sotto il terreno", **esito)
    return CameraDaiDuePiani(camera, "", **esito)


# --------------------------------------------------------------------------- dalla ripresa


def _k_di(calibrazione: Calibrazione, larghezza: int, altezza: int) -> np.ndarray:
    """Una matrice K buona per sapere da che parte di un piano sta la camera: quella del profilo ottico, o una
    camera a foro con il centro nel mezzo del fotogramma (la focale non conta)."""
    profilo = calibrazione.profilo
    f = profilo.fx if profilo is not None else float(larghezza)
    cx, cy = (profilo.cx, profilo.cy) if profilo is not None else (larghezza / 2.0, altezza / 2.0)
    return _k(f, f, cx, cy)


def lato_della_camera(moto: Calibrazione, larghezza: int, altezza: int) -> int:
    """Da che parte del piano della corsa sta la camera: +1 a +z, −1 a −z. Dall'orientamento del piano
    sull'immagine, senza bisogno della focale."""
    return _lato(moto.omografia, _k_di(moto, larghezza, altezza))


def segno_del_terreno(terreno: Calibrazione, larghezza: int, altezza: int) -> int:
    """+1 se la z scritta nei riferimenti del terreno cresce verso la destra di chi corre verso +x (la regola,
    come gli assi dell'ISB), −1 se verso la sinistra. Basta il terreno: la camera sta sopra, e
    l'orientamento del terreno sull'immagine dice da che parte va la z. È il `segno_traverso` di
    `camera_dai_due_piani`, senza il piano della corsa."""
    return -_lato(terreno.omografia, _k_di(terreno, larghezza, altezza))


def centro_dalla_ripresa(
    moto: Calibrazione, distanza_m: float, altezza_m: float | None, larghezza: int, altezza: int
) -> np.ndarray:
    """Il centro della camera da quello che il coach ha detto della ripresa, senza la posa: a `distanza_m` dal
    piano della corsa, dalla parte che dice il piano, alta `altezza_m` (se non lo dice: l'altezza del punto
    del piano al centro dell'immagine); in avanti, davanti al centro dell'immagine. Di riserva."""
    profilo = moto.profilo
    centro_px = (profilo.cx, profilo.cy) if profilo is not None else (larghezza / 2.0, altezza / 2.0)
    davanti = applica_omografia(moto.omografia, [centro_px])[0]
    alta = float(altezza_m) if altezza_m else float(davanti[1])
    return np.array(
        [float(davanti[0]), alta, lato_della_camera(moto, larghezza, altezza) * float(distanza_m)]
    )


def centro_dalla_ripresa_con_posa(
    moto: Calibrazione, distanza_m: float, altezza_m: float | None, larghezza: int, altezza: int
) -> np.ndarray | None:
    """Il centro della camera dalla ripresa, tenendo conto di una camera girata: la focale si sceglie perché
    la posa dal piano della corsa stia a `distanza_m`; in avanti (e in alto, se il coach non lo dice) dalla
    posa."""
    profilo = moto.profilo
    cx, cy = (profilo.cx, profilo.cy) if profilo is not None else (larghezza / 2.0, altezza / 2.0)
    f = float(larghezza)
    piano = _riferimenti(moto)
    posa = None
    for _ in range(12):
        prova = ProfiloOttico(f, f, cx, cy, (0.0,) * 5, Valore(0.0, Provenienza.DEDOTTO))
        posa = _posa(moto.omografia, prova, piano)
        if posa is None:
            return None
        lontana = abs(float((-posa[0].T @ posa[1])[2]))
        if lontana <= 0 or abs(lontana - distanza_m) < 1e-4:
            break
        f *= distanza_m / lontana
    if posa is None:
        return None
    centro = -posa[0].T @ posa[1]
    if altezza_m:
        centro[1] = float(altezza_m)
    return centro


# --------------------------------------------------------------------------- la prospettiva di una camera


class FonteDelCentro(StrEnum):
    DUE_PIANI = "dai due piani"
    PROFILO = "dal profilo ottico"
    RIPRESA = "dalla ripresa"


@dataclass(frozen=True)
class Prospettiva:
    """Dove sta la camera rispetto al piano della corsa, e come si riportano i punti sui loro piani."""

    centro: tuple[float, float, float]
    """(Cx, Cy, Cz) in metri, nello spazio del piano della corsa."""
    fonte: FonteDelCentro
    verso: int = 1
    """+1 se l'atleta corre verso le x che crescono sul piano calibrato."""
    avviso: str = ""
    """Perché una fonte migliore è stata scartata (per esempio i due piani in disaccordo)."""

    @property
    def lato_vicino(self) -> str:
        """Il lato dell'atleta verso la camera: la destra di chi corre verso +x sta a +z."""
        return "destro" if self.centro[2] * self.verso > 0 else "sinistro"

    def nello_spazio(self, sul_piano: np.ndarray, z: np.ndarray | float) -> np.ndarray:
        """Dal punto letto sul piano della corsa a dove sta davvero, a profondità z (n × 2)."""
        xy = np.asarray(sul_piano, dtype=np.float64).reshape(-1, 2)
        q = np.broadcast_to(np.asarray(z, dtype=np.float64), (len(xy),))[:, None] / self.centro[2]
        return xy + q * (np.asarray(self.centro[:2]) - xy)

    def sul_piano(self, nello_spazio: np.ndarray, z: np.ndarray | float) -> np.ndarray:
        """L'inverso: dove si vede sul piano della corsa un punto a profondità z (per disegnarlo sul
        video)."""
        xy = np.asarray(nello_spazio, dtype=np.float64).reshape(-1, 2)
        q = np.broadcast_to(np.asarray(z, dtype=np.float64), (len(xy),))[:, None] / self.centro[2]
        return (xy - q * np.asarray(self.centro[:2])) / (1.0 - q)

    def ingrandimento(self, z: float) -> float:
        """Di quanto si allunga, disegnata sul piano della corsa, una lunghezza che sta a profondità z."""
        return 1.0 / (1.0 - z / self.centro[2])

    def descrizione(self) -> str:
        """La riga per il coach: «lato vicino: destro · camera alta 1,15 m, a 5,6 m (dai due piani)»."""
        cy, cz = self.centro[1], abs(self.centro[2])
        return (
            f"lato vicino: {self.lato_vicino} · camera alta {cy:.2f} m, a {cz:.1f} m ({self.fonte})".replace(
                ".", ","
            )
        )


def prospettiva_della_camera(
    moto: Calibrazione | None,
    terreno: Calibrazione | None,
    larghezza: int,
    altezza: int,
    *,
    ripresa: Mapping[str, object] | None = None,
    verso: int = 1,
) -> tuple[Prospettiva | None, str]:
    """La prospettiva di una camera dalla fonte migliore che c'è, e un messaggio: vuoto se c'è e nessuna fonte
    è stata scartata; altrimenti che cosa fare o perché una fonte non vale."""
    if moto is None:
        return None, "serve il piano della corsa calibrato"
    scartate: list[str] = []
    """Perché le fonti migliori non valgono: se una camera non torna si prova la fonte dopo."""

    def buona(centro: np.ndarray | None, fonte: FonteDelCentro) -> Prospettiva | None:
        c = None if centro is None else np.asarray(centro, dtype=np.float64)
        if c is None or not np.all(np.isfinite(c)) or abs(c[2]) < DISTANZA_MINIMA_M:
            scartate.append(f"la camera {fonte} non torna (troppo vicina al piano della corsa)")
            return None
        return Prospettiva((float(c[0]), float(c[1]), float(c[2])), fonte, verso, "; ".join(scartate))

    if terreno is not None:
        due = camera_dai_due_piani(moto, terreno, larghezza, altezza)
        if due.camera is None:
            scartate.append(due.motivo)
        elif (trovata := buona(due.camera.centro, FonteDelCentro.DUE_PIANI)) is not None:
            return trovata, trovata.avviso
    camera = camera_nello_spazio(moto)
    if camera is not None and (trovata := buona(camera.centro, FonteDelCentro.PROFILO)) is not None:
        return trovata, trovata.avviso
    voci = ripresa or {}
    distanza, alta = voci.get("distanza_m"), voci.get("altezza_m")
    if isinstance(distanza, int | float) and distanza > 0:
        alta_m = float(alta) if isinstance(alta, int | float) and alta > 0 else None
        centro = centro_dalla_ripresa_con_posa(moto, float(distanza), alta_m, larghezza, altezza)
        if centro is None:
            centro = centro_dalla_ripresa(moto, float(distanza), alta_m, larghezza, altezza)
        if (trovata := buona(centro, FonteDelCentro.RIPRESA)) is not None:
            return trovata, trovata.avviso
    if not scartate:
        return None, DA_FARE
    perche = "; ".join(scartate)
    return None, f"{perche}; " + (f"altrimenti {SCRIVI_LA_RIPRESA}" if terreno is not None else DA_FARE)
