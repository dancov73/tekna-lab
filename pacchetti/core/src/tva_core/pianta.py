"""La scena vista dall'alto: la pista e il tratto della corsa che la camera vede (decisione del 28/11/2026,
`tekna-lab-tipi-di-analisi.md` §4.8).

La pianta sta nello spazio del piano della corsa (`tva_core.camera`, `tva_core.prospettiva`): x in avanti,
z = x × y, cioè a destra di chi corre verso +x. L'asse di corsa, la riga in mezzo alla corsia dell'atleta, è
z = 0: il piano della corsa calibrato visto dall'alto.

Le misure della pista vengono dalle regole di World Athletics (*Competition and Technical Rules*, edizione
2022): all'aperto (TR14) la corsia è larga 1,22 m ± 0,01 compresa la linea di destra, con linee bianche di
50 mm; indoor il rettilineo segue le regole all'aperto, l'anello ha corsie larghe a scelta fra 0,90 e 1,10 m
compresa la linea di destra (parte V); le posizioni di partenza si numerano da sinistra a destra guardando nel
verso di corsa, quindi la corsia dopo quella dell'atleta sta alla sua destra (z più grande). Su una pista non
standard la larghezza la misura il coach con il metro.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from tva_core.calibrazione import Calibrazione

LARGHEZZA_REGOLAMENTARE_M = 1.22
"""La corsia all'aperto e sul rettilineo indoor, compresa la linea di destra (World Athletics TR14)."""
ANELLO_INDOOR_M = (0.90, 1.10)
"""Fra quanto si sceglie la larghezza delle corsie dell'anello indoor (World Athletics, parte V)."""
LINEA_DELLE_CORSIE_M = 0.05
"""Le linee bianche delle corsie e della partenza: 50 mm."""
LARGHEZZA_DEL_CAMPO_M = 3.0
"""Senza corsie, quanto è largo il campo se il coach non lo dice."""
CERCA_FINO_A_M = 80.0
"""Fin dove si cerca, avanti e indietro, il tratto della corsa che la camera vede."""
PASSO_DELLA_RICERCA_M = 0.01


class FormaPista(StrEnum):
    APERTO = "aperto"
    INDOOR_RETTILINEO = "indoor_rettilineo"
    INDOOR_ANELLO = "indoor_anello"
    SU_MISURA = "su_misura"


NOMI_DELLE_FORME = {
    FormaPista.APERTO: "All'aperto · corsie 1,22 m",
    FormaPista.INDOOR_RETTILINEO: "Indoor, rettilineo · corsie 1,22 m",
    FormaPista.INDOOR_ANELLO: "Indoor, anello · corsie da 0,90 a 1,10 m",
    FormaPista.SU_MISURA: "Su misura",
}
CORSIE_DI_PARTENZA = {
    FormaPista.APERTO: 8,
    FormaPista.INDOOR_RETTILINEO: 8,
    FormaPista.INDOOR_ANELLO: 6,
    FormaPista.SU_MISURA: 8,
}
"""Quante corsie ha la pista finché il coach non lo dice: le piste di gara all'aperto ne hanno di solito otto,
l'anello indoor da quattro a sei."""


@dataclass(frozen=True)
class Pista:
    """Com'è fatto il posto della prova. Quello che il coach non ha detto resta al valore di partenza."""

    forma: FormaPista = FormaPista.APERTO
    corsie: int | None = None
    """Quante corsie; None: quelle solite della forma."""
    larghezza_m: float | None = None
    """La larghezza scritta dal coach (anello indoor, su misura); None: quella della forma."""
    corsia_atleta: int = 4
    senza_corsie: bool = False
    """Un corridoio, un prato, una palestra: niente corsie, solo l'asse e la larghezza del campo."""
    larghezza_campo_m: float | None = None
    campo_da_m: float | None = None
    """Da dove a dove si guarda la scena, in metri lungo la corsa; None: lo decide la scena."""
    campo_a_m: float | None = None

    @property
    def larghezza_della_corsia_m(self) -> float:
        """Quella scritta dove si può scrivere; altrimenti quella della regola. Sull'anello indoor, finché il
        coach non la scrive, una larghezza di mezzo fra 0,90 e 1,10 m (e un avviso)."""
        if self.larghezza_scrivibile and self.larghezza_m is not None:
            return float(self.larghezza_m)
        if self.forma is FormaPista.INDOOR_ANELLO:
            return sum(ANELLO_INDOOR_M) / 2
        return LARGHEZZA_REGOLAMENTARE_M

    @property
    def quante_corsie(self) -> int:
        return max(1, self.corsie if self.corsie is not None else CORSIE_DI_PARTENZA[self.forma])

    @property
    def larghezza_scrivibile(self) -> bool:
        """La larghezza delle corsie si scrive solo dove la regola non la fissa."""
        return self.forma in (FormaPista.INDOOR_ANELLO, FormaPista.SU_MISURA)

    def bordi(self) -> np.ndarray:
        """Le z delle linee fra le corsie (e dei due bordi), dalla prima corsia all'ultima, con l'asse di
        corsa in mezzo alla corsia dell'atleta a z = 0. Senza corsie: i due bordi del campo."""
        if self.senza_corsie:
            mezza = (self.larghezza_campo_m or LARGHEZZA_DEL_CAMPO_M) / 2
            return np.array([-mezza, mezza])
        w = self.larghezza_della_corsia_m
        corsia = min(max(self.corsia_atleta, 1), self.quante_corsie)
        return (np.arange(self.quante_corsie + 1) - (corsia - 1) - 0.5) * w

    def centro_della_corsia(self, corsia: int) -> float:
        """La z della riga in mezzo a una corsia (quella dell'atleta sta a 0)."""
        return (corsia - min(max(self.corsia_atleta, 1), self.quante_corsie)) * self.larghezza_della_corsia_m

    def avvisi(self) -> list[str]:
        """Quello che non torna con le regole o con le altre voci."""
        avvisi = []
        if self.senza_corsie:
            return avvisi
        da, a = ANELLO_INDOOR_M
        if self.forma is FormaPista.INDOOR_ANELLO:
            if self.larghezza_m is None:
                avvisi.append("scrivi quanto sono larghe le corsie del tuo anello (fra 0,90 e 1,10 m)")
            elif not da - 0.005 <= self.larghezza_m <= a + 0.005:
                scritta = f"{self.larghezza_m:.2f}".replace(".", ",")
                avvisi.append(f"sull'anello indoor le corsie sono larghe fra 0,90 e 1,10 m, non {scritta} m")
        if self.corsia_atleta > self.quante_corsie:
            avvisi.append(f"la corsia {self.corsia_atleta} non c'è: la pista ne ha {self.quante_corsie}")
        if self.campo_da_m is not None and self.campo_a_m is not None and self.campo_a_m <= self.campo_da_m:
            avvisi.append("il campo di analisi deve finire dopo dove comincia")
        return avvisi

    def in_dict(self) -> dict:
        """Solo quello che il coach ha detto: una pista mai toccata è un dizionario vuoto."""
        voci: dict = {}
        if self.forma is not FormaPista.APERTO:
            voci["forma"] = self.forma.value
        for chiave in ("corsie", "larghezza_m", "larghezza_campo_m", "campo_da_m", "campo_a_m"):
            if (valore := getattr(self, chiave)) is not None:
                voci[chiave] = valore
        if self.corsia_atleta != 4:
            voci["corsia_atleta"] = self.corsia_atleta
        if self.senza_corsie:
            voci["senza_corsie"] = True
        return voci

    @classmethod
    def da_dict(cls, voci: Mapping | None) -> Pista:
        """Da quello che sta nella sessione; una voce che non si capisce si lascia al valore di partenza."""
        voci = voci or {}

        def numero(chiave: str, tipo=float):
            valore = voci.get(chiave)
            if isinstance(valore, bool) or not isinstance(valore, int | float):
                return None
            return tipo(valore)

        try:
            forma = FormaPista(voci.get("forma", FormaPista.APERTO))
        except ValueError:
            forma = FormaPista.APERTO
        corsie = numero("corsie", int)
        return cls(
            forma=forma,
            corsie=corsie if corsie is None or corsie >= 1 else None,
            larghezza_m=numero("larghezza_m"),
            corsia_atleta=max(1, numero("corsia_atleta", int) or 4),
            senza_corsie=voci.get("senza_corsie") is True,
            larghezza_campo_m=numero("larghezza_campo_m"),
            campo_da_m=numero("campo_da_m"),
            campo_a_m=numero("campo_a_m"),
        )


DA_DOVE = {
    "linea": "dalla linea di partenza",
    "partenza": "dalla partenza",
    "zero": "dallo zero della calibrazione",
}
"""Da dove si contano i metri in avanti: la chiave che si salva e come la pianta lo dice."""


@dataclass(frozen=True)
class Segno:
    """Un segno a terra messo dal coach (un nastro, un cono): dove sta, in metri. In avanti da dove la pianta
    conta i metri (`da`, una chiave di DA_DOVE), di traverso dall'asse di corsa: in più a destra di chi
    corre, in meno a sinistra."""

    nome: str
    x_m: float
    z_m: float = 0.0
    da: str = "linea"

    def in_dict(self) -> dict:
        return {"nome": self.nome, "x_m": self.x_m, "z_m": self.z_m, "da": self.da}

    @classmethod
    def da_dict(cls, voci: Mapping) -> Segno | None:
        """None se le voci non si capiscono: un segno rotto si salta, non ferma la pianta."""
        try:
            x, z = voci["x_m"], voci.get("z_m", 0.0)
            if isinstance(x, bool) or not isinstance(x, int | float) or not isinstance(z, int | float):
                return None
            da = voci.get("da", "linea")
            return cls(str(voci.get("nome") or "segno"), float(x), float(z), da if da in DA_DOVE else "linea")
        except (KeyError, TypeError, AttributeError):
            return None


def segni_da_lista(voci: object) -> list[Segno]:
    if not isinstance(voci, list | tuple):
        return []
    return [segno for v in voci if isinstance(v, Mapping) and (segno := Segno.da_dict(v)) is not None]


def tratto_visto(
    calibrazione: Calibrazione, larghezza: int, altezza: int, *, y_m: float = 0.0
) -> tuple[float, float] | None:
    """Il tratto della corsa, in x sul piano calibrato, che la camera vede da un bordo all'altro
    dell'immagine, all'altezza `y_m` (0: a terra, sotto l'asse di corsa). Basta la calibrazione del piano
    della corsa: i punti dietro la camera non contano. None se la camera non vede la corsa. Un estremo che non
    finisce entro CERCA_FINO_A_M dai riferimenti (una camera molto di sbieco) resta lì."""
    riferimenti = [r.reale for r in calibrazione.ricetta.riferimenti]
    if not riferimenti:
        return None
    # Si cerca intorno ai riferimenti: con i metri dalla partenza la camera può stare a 90 m dallo zero.
    mezzo = float(np.median([x for x, _y in riferimenti]))
    xs = mezzo + np.arange(-CERCA_FINO_A_M, CERCA_FINO_A_M + PASSO_DELLA_RICERCA_M / 2, PASSO_DELLA_RICERCA_M)
    piano = np.column_stack([xs, np.full(len(xs), y_m)])
    inversa = np.linalg.inv(calibrazione.omografia)  # dal piano ai pixel ideali
    w = (inversa @ np.column_stack([piano, np.ones(len(xs))]).T)[2]
    davanti_segno = np.sign((inversa @ np.array([*riferimenti[0], 1.0]))[2])
    with np.errstate(all="ignore"):
        pixel = calibrazione.in_pixel(piano)
    dentro = (
        (w * davanti_segno > 0)
        & np.isfinite(pixel).all(axis=1)
        & (pixel[:, 0] >= 0)
        & (pixel[:, 0] <= larghezza - 1)
    )
    if not dentro.any():
        return None
    # Il pezzo contiguo che passa per i riferimenti; se nessuno ci passa, il più lungo.
    bordi = np.flatnonzero(np.diff(np.concatenate([[0], dentro.astype(np.int8), [0]])))
    pezzi = list(zip(bordi[::2], bordi[1::2] - 1, strict=True))
    scelto = next(
        ((a, b) for a, b in pezzi if xs[a] <= mezzo <= xs[b]),
        max(pezzi, key=lambda pezzo: pezzo[1] - pezzo[0]),
    )
    return float(xs[scelto[0]]), float(xs[scelto[1]])
