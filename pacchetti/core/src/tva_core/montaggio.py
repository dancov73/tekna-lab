"""Montaggio sul tempo della sessione: i tratti da esportare, con la loro velocità e i fermi immagine.

Dopo la sincronizzazione video, sensori e fotocellule stanno sullo stesso orologio, il tempo della
sessione (secondi dal primo fotogramma della camera di riferimento). Un pezzo è un tratto di quel
tempo, da `inizio_s` a `fine_s`, mostrato a una velocità (1 il tempo vero, 0,25 un quarto); un fermo
immagine tiene un istante per qualche secondo. Tagliare un pezzo taglia insieme tutto quello che sta
su quel tempo: le camere, i sensori, gli eventi. I pezzi stanno in ordine di tempo, senza
sovrapporsi; togliere un pezzo chiude il buco.

Ogni pezzo dice cosa mostrare (`Vista`): in automatico le camere che riprendono quell'istante, una
sola delle camere in fila lungo la pista e tutte quelle che riprendono la stessa scena da un altro
angolo (vedi `composizione`). I cambi di camera scelti a mano stanno in `cambi`.

Il montaggio è presentazione: il video originale non si tocca, misure ed eventi restano sul tempo
vero.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Any

VELOCITA = (1.0, 0.5, 0.25, 0.125)
"""Le velocità proposte: tempo vero, metà, un quarto, un ottavo."""
FERMO_PREDEFINITO_S = 2.0
PEZZO_MINIMO_S = 1e-3


class Disposizione(StrEnum):
    AUTOMATICA = "automatica"
    UNA = "una camera"
    AFFIANCATE = "affiancate"
    RIQUADRO = "una grande e una piccola"
    GRIGLIA = "griglia"


@dataclass(frozen=True)
class Vista:
    disposizione: Disposizione = Disposizione.AUTOMATICA
    camere: tuple[str, ...] = ()
    """Per «una camera» quella da mostrare; per «una grande e una piccola» la grande, poi le altre."""

    def in_dict(self) -> dict[str, Any]:
        return {"disposizione": str(self.disposizione), "camere": list(self.camere)}

    @classmethod
    def da_dict(cls, dati: dict[str, Any]) -> Vista:
        return cls(
            Disposizione(dati.get("disposizione", Disposizione.AUTOMATICA)), tuple(dati.get("camere", ()))
        )


@dataclass(frozen=True)
class Pezzo:
    inizio_s: float
    fine_s: float
    """Tempo della sessione: il pezzo mostra da `inizio_s` a `fine_s`."""
    velocita: float = 1.0
    fermo_s: float | None = None
    """Fermo immagine: l'istante `inizio_s` (uguale a `fine_s`) per tanti secondi."""
    vista: Vista = field(default_factory=Vista)

    def __post_init__(self) -> None:
        if self.velocita <= 0:
            raise ValueError("la velocità dev'essere positiva")
        if self.fermo_s is not None:
            if self.fermo_s <= 0 or self.fine_s != self.inizio_s:
                raise ValueError("un fermo immagine è un istante, per un tempo positivo")
        elif self.fine_s - self.inizio_s < PEZZO_MINIMO_S:
            raise ValueError(f"pezzo non valido: da {self.inizio_s} a {self.fine_s} s")

    @property
    def fermo(self) -> bool:
        return self.fermo_s is not None

    @property
    def durata_s(self) -> float:
        """Quanto dura nel video esportato."""
        if self.fermo_s is not None:
            return self.fermo_s
        return (self.fine_s - self.inizio_s) / self.velocita

    def tempo_al(self, locale: float) -> float:
        """Il tempo della sessione che si vede `locale` secondi dopo l'inizio del pezzo."""
        if self.fermo_s is not None:
            return self.inizio_s
        return min(self.inizio_s + max(locale, 0.0) * self.velocita, self.fine_s)

    def contiene(self, t: float) -> bool:
        return self.inizio_s <= t <= self.fine_s if self.fermo_s is None else math.isclose(t, self.inizio_s)

    def in_dict(self) -> dict[str, Any]:
        dati: dict[str, Any] = {"inizio_s": self.inizio_s, "fine_s": self.fine_s}
        if self.velocita != 1.0:
            dati["velocita"] = self.velocita
        if self.fermo_s is not None:
            dati["fermo_s"] = self.fermo_s
        if self.vista != Vista():
            dati["vista"] = self.vista.in_dict()
        return dati

    @classmethod
    def da_dict(cls, dati: dict[str, Any]) -> Pezzo:
        fermo = dati.get("fermo_s")
        return cls(
            float(dati["inizio_s"]),
            float(dati["fine_s"]),
            float(dati.get("velocita", 1.0)),
            None if fermo is None else float(fermo),
            Vista.da_dict(dati["vista"]) if "vista" in dati else Vista(),
        )


@dataclass(frozen=True)
class Montaggio:
    pezzi: tuple[Pezzo, ...]
    cambi: tuple[tuple[str, float], ...] = ()
    """Cambi di camera scelti a mano: da quando (s della sessione) si vede la camera in fila."""

    def __post_init__(self) -> None:
        if not self.pezzi:
            raise ValueError("un montaggio ha almeno un pezzo")
        for prima, dopo in zip(self.pezzi, self.pezzi[1:], strict=False):
            if dopo.inizio_s < prima.fine_s - 1e-9:
                raise ValueError("i pezzi stanno in ordine di tempo, senza sovrapporsi")

    @classmethod
    def intero(cls, inizio_s: float, fine_s: float) -> Montaggio:
        """Tutta la sessione, al tempo vero: il montaggio di partenza."""
        return cls((Pezzo(inizio_s, max(fine_s, inizio_s + PEZZO_MINIMO_S)),))

    @property
    def durate(self) -> list[float]:
        return [p.durata_s for p in self.pezzi]

    @property
    def durata_s(self) -> float:
        return sum(self.durate)

    @property
    def inizi(self) -> list[float]:
        """Quando comincia ogni pezzo, nel tempo del video esportato."""
        inizi, trascorso = [], 0.0
        for durata in self.durate:
            inizi.append(trascorso)
            trascorso += durata
        return inizi

    @property
    def cambi_a_mano(self) -> dict[str, float]:
        return dict(self.cambi)

    def dove(self, t: float) -> tuple[int, float]:
        """Il pezzo che si vede al tempo `t` del video esportato e il tempo dentro il pezzo."""
        trascorso = 0.0
        for indice, durata in enumerate(self.durate):
            if t < trascorso + durata or indice == len(self.pezzi) - 1:
                return indice, min(max(t - trascorso, 0.0), durata)
            trascorso += durata
        raise AssertionError("non raggiunto")

    def tempo_sessione_al(self, t: float) -> tuple[int, float]:
        """Al tempo `t` del video esportato: il pezzo e il tempo della sessione che si vede."""
        indice, locale = self.dove(t)
        return indice, self.pezzi[indice].tempo_al(locale)

    def pezzo_con(self, t_sessione: float) -> int | None:
        """Il pezzo (non fermo) che contiene l'istante della sessione; None se è tolto."""
        return next((i for i, p in enumerate(self.pezzi) if not p.fermo and p.contiene(t_sessione)), None)

    def tempo_montaggio(self, t_sessione: float) -> float | None:
        """Quando si vede, nel video esportato, l'istante della sessione; None se è tolto."""
        indice = self.pezzo_con(t_sessione)
        if indice is None:
            return None
        pezzo = self.pezzi[indice]
        return self.inizi[indice] + (t_sessione - pezzo.inizio_s) / pezzo.velocita

    def tolti(self, inizio_s: float, fine_s: float) -> list[tuple[float, float]]:
        """I tratti della sessione che non entrano nel montaggio, fra `inizio_s` e `fine_s`."""
        tenuti = sorted((p.inizio_s, p.fine_s) for p in self.pezzi if not p.fermo)
        tolti, cursore = [], inizio_s
        for a, b in tenuti:
            if a > cursore + 1e-9:
                tolti.append((cursore, min(a, fine_s)))
            cursore = max(cursore, b)
        if cursore < fine_s - 1e-9:
            tolti.append((cursore, fine_s))
        return [(a, b) for a, b in tolti if b > a]

    # ----------------------------------------------------------------------- modifiche

    def _con(self, pezzi: list[Pezzo]) -> Montaggio:
        return replace(self, pezzi=tuple(pezzi))

    def taglia(self, indice: int, t: float) -> Montaggio:
        """Divide il pezzo nell'istante `t`: due pezzi con la stessa velocità e la stessa vista."""
        pezzo = self.pezzi[indice]
        if pezzo.fermo or not pezzo.inizio_s + PEZZO_MINIMO_S <= t <= pezzo.fine_s - PEZZO_MINIMO_S:
            return self
        pezzi = list(self.pezzi)
        pezzi[indice : indice + 1] = [replace(pezzo, fine_s=t), replace(pezzo, inizio_s=t)]
        return self._con(pezzi)

    def fermo(self, indice: int, t: float, durata_s: float = FERMO_PREDEFINITO_S) -> Montaggio:
        """Un fermo immagine nell'istante `t`, dentro il pezzo: il pezzo si divide lì."""
        pezzo = self.pezzi[indice]
        if pezzo.fermo or not pezzo.inizio_s <= t <= pezzo.fine_s:
            return self
        fermo = Pezzo(t, t, 1.0, durata_s, pezzo.vista)
        prima = [replace(pezzo, fine_s=t)] if t - pezzo.inizio_s >= PEZZO_MINIMO_S else []
        dopo = [replace(pezzo, inizio_s=t)] if pezzo.fine_s - t >= PEZZO_MINIMO_S else []
        pezzi = list(self.pezzi)
        pezzi[indice : indice + 1] = [*prima, fermo, *dopo]
        return self._con(pezzi)

    def togli(self, indice: int) -> Montaggio:
        """Toglie il pezzo; quelli dopo vengono avanti. L'ultimo pezzo di video non si toglie: un
        montaggio di soli fermi immagine non è un video."""
        restano = [p for i, p in enumerate(self.pezzi) if i != indice]
        if all(p.fermo for p in restano):
            return self
        return self._con(restano)

    def solo(self, indice: int) -> Montaggio:
        """Tiene solo questo pezzo: tutto il resto esce dal video. Un fermo immagine da solo no."""
        if self.pezzi[indice].fermo:
            return self
        return self._con([self.pezzi[indice]])

    def rimetti(self, inizio_s: float, fine_s: float) -> Montaggio:
        """Rimette un tratto tolto, come pezzo al tempo vero, al suo posto nell'ordine. Il tratto è
        uno di quelli di `tolti`: non tocca i pezzi che ci sono."""
        if fine_s - inizio_s < PEZZO_MINIMO_S:
            return self
        posto = next((i for i, p in enumerate(self.pezzi) if p.inizio_s >= fine_s - 1e-9), len(self.pezzi))
        pezzi = list(self.pezzi)
        pezzi.insert(posto, Pezzo(inizio_s, fine_s))
        return self._con(pezzi)

    def cambia(self, indice: int, **modifiche: Any) -> Montaggio:
        """Velocità, durata del fermo, vista o estremi di un pezzo (gli estremi restano fra i vicini)."""
        pezzo = replace(self.pezzi[indice], **modifiche)
        pezzi = list(self.pezzi)
        pezzi[indice] = pezzo
        return self._con(pezzi)

    def tutti_a(self, velocita: float) -> Montaggio:
        """La stessa velocità a tutti i pezzi; i fermi immagine restano com'erano."""
        return self._con([p if p.fermo else replace(p, velocita=velocita) for p in self.pezzi])

    def rallentato(self, velocita: float) -> Montaggio:
        """Tutto il video a una velocità: quella di ogni pezzo si moltiplica (un pezzo a ¼×, con tutto a ½×,
        va a ⅛×). I fermi immagine durano quanto prima."""
        return self._con([p if p.fermo else replace(p, velocita=p.velocita * velocita) for p in self.pezzi])

    def limiti(self, indice: int, inizio_s: float, fine_s: float) -> tuple[float, float]:
        """Gli estremi più larghi possibili per il pezzo: non entra nei vicini, non esce dalla sessione."""
        sinistra = self.pezzi[indice - 1].fine_s if indice > 0 else inizio_s
        destra = self.pezzi[indice + 1].inizio_s if indice + 1 < len(self.pezzi) else fine_s
        return sinistra, destra

    def sul_tratto(self, inizio_s: float, fine_s: float, spostamento_s: float = 0.0) -> Montaggio | None:
        """Il montaggio dopo un ritaglio delle tracce: i tempi spostati di `spostamento_s` (è cambiato
        l'istante zero della sessione) e i pezzi tenuti dentro il tratto che resta. None se non resta
        nessun pezzo: allora vale tutta la sessione."""
        pezzi = []
        for pezzo in self.pezzi:
            a, b = pezzo.inizio_s + spostamento_s, pezzo.fine_s + spostamento_s
            if pezzo.fermo:
                if inizio_s <= a <= fine_s:
                    pezzi.append(replace(pezzo, inizio_s=a, fine_s=a))
                continue
            a, b = max(a, inizio_s), min(b, fine_s)
            if b - a >= PEZZO_MINIMO_S:
                pezzi.append(replace(pezzo, inizio_s=a, fine_s=b))
        if all(p.fermo for p in pezzi):
            return None
        return Montaggio(tuple(pezzi), tuple((camera, t + spostamento_s) for camera, t in self.cambi))

    def con_cambio(self, camera: str, t: float | None) -> Montaggio:
        """Da quando si vede la camera in fila (None: torna al cambio automatico)."""
        cambi = {k: v for k, v in self.cambi if k != camera}
        if t is not None:
            cambi[camera] = float(t)
        return replace(self, cambi=tuple(sorted(cambi.items())))

    def in_dict(self) -> dict[str, Any]:
        dati: dict[str, Any] = {"pezzi": [p.in_dict() for p in self.pezzi]}
        if self.cambi:
            dati["cambi"] = [{"camera": c, "da_s": t} for c, t in self.cambi]
        return dati

    @classmethod
    def da_dict(cls, dati: dict[str, Any]) -> Montaggio:
        cambi = tuple((str(c["camera"]), float(c["da_s"])) for c in dati.get("cambi", []))
        return cls(tuple(Pezzo.da_dict(p) for p in dati["pezzi"]), cambi)


def formato_vecchio(dati: dict[str, Any]) -> bool:
    """Il montaggio del formato 0.12, a fotogrammi di una camera: va convertito sul tempo della sessione."""
    return any("video" in p for p in dati.get("pezzi", []))


def istanti_in_uscita(montaggio: Montaggio, fps: float) -> list[tuple[int, float]]:
    """Per ogni fotogramma del video esportato, a frequenza fissa: il pezzo e il tempo della sessione.

    Le camere mostrano in ogni istante il loro fotogramma di quel momento: nel ralenti lo stesso
    fotogramma si ripete finché non arriva il successivo, niente fotogrammi inventati."""
    uscita, trascorso = [], 0.0
    for indice, pezzo in enumerate(montaggio.pezzi):
        primo = math.ceil(trascorso * fps - 1e-9)
        ultimo = math.ceil((trascorso + pezzo.durata_s) * fps - 1e-9)
        uscita.extend((indice, pezzo.tempo_al(k / fps - trascorso)) for k in range(primo, ultimo))
        trascorso += pezzo.durata_s
    return uscita
