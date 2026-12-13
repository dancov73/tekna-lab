"""Quello che Tekna Lab e il motore si scambiano: due file `.npz`, di soli numeri e nomi.

**La richiesta**: i punti del corpo visti di fianco, fotogramma per fotogramma, in metri sul piano della
corsa (x in avanti, y in alto), con i nomi dei marker dello schema Halpe26 come li chiama Pose2Sim, i
tempi e la massa dell'atleta. Un punto che in un fotogramma manca è NaN; un marker che non c'è mai si può
anche non mettere.

**La risposta**: di quanto ogni segmento del modello è stato scalato, gli angoli e la posizione del
modello nel tempo, la lunghezza di ogni muscolo nel tempo e nell'atleta in piedi, quanto il modello
combacia con i punti, e che cosa il motore ha dovuto sistemare.

**La scena**, in un terzo file: quello che serve a disegnare il modello in 3D, fotogramma per
fotogramma. Dove sta ogni osso, quali forme porta, il percorso di ogni muscolo. Pesa più della risposta e
serve solo a chi guarda il 3D: per questo sta a parte.

Questo modulo usa solo NumPy: lo leggono sia Tekna Lab sia il motore, che gira con un altro Python.
I file si leggono senza `pickle`: dentro ci sono solo numeri e testi.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

VERSIONE = 1
"""Cambia quando cambia quello che il motore calcola: i risultati già fatti vanno rifatti."""

MARKER = (
    "Nose", "Head", "Neck", "LShoulder", "RShoulder", "LElbow", "RElbow", "LWrist", "RWrist", "Hip",
    "LHip", "RHip", "LKnee", "RKnee", "LAnkle", "RAnkle", "LBigToe", "LSmallToe", "LHeel", "RBigToe",
    "RSmallToe", "RHeel",
)  # fmt: skip
"""I marker che il modello conosce (`Markers_Halpe26.xml` di Pose2Sim). L e R sono quelle dell'atleta."""


class ErroreScambio(ValueError):
    pass


def _testi(valori: tuple[str, ...]) -> np.ndarray:
    return np.array(valori, dtype=np.str_)


@dataclass(frozen=True)
class Richiesta:
    tempi_s: np.ndarray
    """Il tempo di ogni fotogramma (n), in secondi, crescente."""
    marker: tuple[str, ...]
    punti_m: np.ndarray
    """Fotogrammi × marker × 2: avanti e alto, in metri. NaN dove il punto manca."""
    massa_kg: float

    def __post_init__(self) -> None:
        if self.punti_m.shape != (len(self.tempi_s), len(self.marker), 2):
            raise ErroreScambio(
                f"i punti sono {self.punti_m.shape}, attesi {(len(self.tempi_s), len(self.marker), 2)}"
            )
        sconosciuti = [nome for nome in self.marker if nome not in MARKER]
        if sconosciuti:
            raise ErroreScambio(f"marker che il modello non conosce: {', '.join(sconosciuti)}")
        if len(set(self.marker)) != len(self.marker):
            raise ErroreScambio("un marker è scritto due volte")
        if len(self.tempi_s) > 1 and np.any(np.diff(self.tempi_s) <= 0):
            raise ErroreScambio("i tempi devono crescere")

    def impronta(self) -> str:
        """Cambia se cambia qualcosa di quello che il motore riceve, o il motore: dice se un risultato
        già calcolato vale ancora."""
        somma = hashlib.sha256(f"{VERSIONE}|{'|'.join(self.marker)}|{self.massa_kg:.3f}".encode())
        somma.update(np.ascontiguousarray(self.tempi_s, dtype=np.float64).tobytes())
        somma.update(np.ascontiguousarray(np.nan_to_num(self.punti_m, nan=-1e9), dtype=np.float64).tobytes())
        return somma.hexdigest()[:24]

    def scrivi(self, file: Path) -> None:
        np.savez_compressed(
            file,
            versione=VERSIONE,
            tempi_s=np.asarray(self.tempi_s, dtype=np.float64),
            marker=_testi(self.marker),
            punti_m=np.asarray(self.punti_m, dtype=np.float64),
            massa_kg=float(self.massa_kg),
        )

    @classmethod
    def leggi(cls, file: Path) -> Richiesta:
        with np.load(file, allow_pickle=False) as dati:
            _controlla_versione(dati, file)
            return cls(
                dati["tempi_s"],
                tuple(str(n) for n in dati["marker"]),
                dati["punti_m"],
                float(dati["massa_kg"]),
            )


@dataclass(frozen=True)
class Risposta:
    fotogrammi: np.ndarray
    """Quali fotogrammi della richiesta sono stati risolti (k): un tratto continuo."""
    tempi_s: np.ndarray
    fattori: dict[str, float]
    """Per segmento (thigh, shank, foot, torso, arm, forearm, head, pelvis), di quanto è stato scalato."""
    coordinate: tuple[str, ...]
    valori: np.ndarray
    """Fotogrammi × coordinate: radianti per gli angoli, metri per le traslazioni."""
    angoli: np.ndarray
    """Per coordinata: è un angolo (vero) o una traslazione (falso)."""
    muscoli: tuple[str, ...]
    lunghezze_m: np.ndarray
    """Fotogrammi × muscoli: dal capo all'altro, tendini compresi."""
    in_piedi_m: np.ndarray
    """Per muscolo, la lunghezza con l'atleta in piedi e le braccia lungo il corpo."""
    errore_m: np.ndarray
    """Per fotogramma, quanto i marker del modello distano in media dai punti, nel piano della corsa."""
    note: tuple[str, ...] = field(default=())
    """Che cosa il motore ha dovuto sistemare: punti ricostruiti, marker lasciati fuori."""
    motore: str = ""
    impronta: str = ""
    """L'impronta della richiesta da cui è nata: se quella di oggi è diversa, il risultato è da rifare."""
    quando: str = ""
    """Quando è stata calcolata: data e ora del PC, come le scrive `datetime.isoformat`."""
    durata_s: float = 0.0
    """Quanto è durato il calcolo."""

    def __post_init__(self) -> None:
        k = len(self.fotogrammi)
        attese = {
            "tempi_s": (k,), "valori": (k, len(self.coordinate)), "angoli": (len(self.coordinate),),
            "lunghezze_m": (k, len(self.muscoli)), "in_piedi_m": (len(self.muscoli),), "errore_m": (k,),
        }  # fmt: skip
        for nome, forma in attese.items():
            if getattr(self, nome).shape != forma:
                raise ErroreScambio(f"{nome} è {getattr(self, nome).shape}, atteso {forma}")

    def allungamento(self, muscolo: str) -> np.ndarray:
        """La lunghezza di un muscolo nel tempo, in percento di quella in piedi: 100 è il muscolo a riposo."""
        i = self.muscoli.index(muscolo)
        return self.lunghezze_m[:, i] / self.in_piedi_m[i] * 100.0

    def coordinata(self, nome: str) -> np.ndarray:
        return self.valori[:, self.coordinate.index(nome)]

    def scrivi(self, file: Path) -> None:
        np.savez_compressed(
            file,
            versione=VERSIONE,
            fotogrammi=np.asarray(self.fotogrammi, dtype=np.int64),
            tempi_s=np.asarray(self.tempi_s, dtype=np.float64),
            coordinate=_testi(self.coordinate),
            valori=np.asarray(self.valori, dtype=np.float64),
            angoli=np.asarray(self.angoli, dtype=np.bool_),
            muscoli=_testi(self.muscoli),
            lunghezze_m=np.asarray(self.lunghezze_m, dtype=np.float32),
            in_piedi_m=np.asarray(self.in_piedi_m, dtype=np.float64),
            errore_m=np.asarray(self.errore_m, dtype=np.float64),
            altro=np.str_(
                json.dumps(
                    {
                        "fattori": self.fattori,
                        "note": list(self.note),
                        "motore": self.motore,
                        "impronta": self.impronta,
                        "quando": self.quando,
                        "durata_s": self.durata_s,
                    }
                )
            ),
        )

    @classmethod
    def leggi(cls, file: Path) -> Risposta:
        with np.load(file, allow_pickle=False) as dati:
            _controlla_versione(dati, file)
            altro = json.loads(str(dati["altro"]))
            return cls(
                dati["fotogrammi"],
                dati["tempi_s"],
                {str(k): float(v) for k, v in altro["fattori"].items()},
                tuple(str(n) for n in dati["coordinate"]),
                dati["valori"],
                dati["angoli"],
                tuple(str(n) for n in dati["muscoli"]),
                dati["lunghezze_m"].astype(np.float64),
                dati["in_piedi_m"],
                dati["errore_m"],
                tuple(str(n) for n in altro["note"]),
                str(altro["motore"]),
                str(altro.get("impronta", "")),
                str(altro.get("quando", "")),
                float(altro.get("durata_s", 0.0)),
            )


@dataclass(frozen=True)
class Forma:
    """Una forma da disegnare (un osso, o un suo pezzo), attaccata a un corpo del modello."""

    file: str
    """Il nome del file nella cartella `Geometry` del modello, come lo scrive il modello (`.vtp`)."""
    corpo: int
    """A quale corpo è attaccata: il suo posto in `Scena.corpi`."""
    scala: tuple[float, float, float]
    """Di quanto è allargata lungo i suoi tre assi: il modello è adattato all'atleta."""
    posto: np.ndarray
    """Dove sta rispetto al corpo: 3×4, la rotazione e accanto lo spostamento in metri."""


@dataclass(frozen=True)
class Scena:
    """Il modello nello spazio, fotogramma per fotogramma: x in avanti, y in alto, z verso la destra
    dell'atleta, in metri. Da una camera di fianco è misurato solo il piano x-y."""

    fotogrammi: np.ndarray
    """Quali fotogrammi della richiesta (k): gli stessi della risposta."""
    tempi_s: np.ndarray
    corpi: tuple[str, ...]
    posizioni: np.ndarray
    """Fotogrammi × corpi × 3: dove sta l'origine di ogni corpo."""
    rotazioni: np.ndarray
    """Fotogrammi × corpi × 3 × 3: come è girato ogni corpo (le colonne sono i suoi assi)."""
    forme: tuple[Forma, ...]
    muscoli: tuple[str, ...]
    inizi: np.ndarray
    """Per muscolo, dove comincia il suo percorso in `percorsi`; uno in più, che è la fine dell'ultimo."""
    percorsi: np.ndarray
    """Fotogrammi × punti × 3: i punti per cui passa ogni muscolo, da un capo all'altro. Ogni muscolo ha
    sempre lo stesso numero di punti: dove in un fotogramma ne ha meno, l'ultimo è ripetuto."""
    impronta: str = ""
    """L'impronta della richiesta da cui è nata: la stessa della risposta con cui va."""

    def __post_init__(self) -> None:
        k, corpi, punti = len(self.fotogrammi), len(self.corpi), int(self.inizi[-1]) if len(self.inizi) else 0
        attese = {
            "tempi_s": (k,), "posizioni": (k, corpi, 3), "rotazioni": (k, corpi, 3, 3),
            "inizi": (len(self.muscoli) + 1,), "percorsi": (k, punti, 3),
        }  # fmt: skip
        for nome, forma in attese.items():
            if getattr(self, nome).shape != forma:
                raise ErroreScambio(f"{nome} è {getattr(self, nome).shape}, atteso {forma}")
        if any(not 0 <= forma.corpo < corpi or forma.posto.shape != (3, 4) for forma in self.forme):
            raise ErroreScambio("una forma è attaccata a un corpo che non c'è, o non ha il suo posto")

    def percorso(self, muscolo: int, posto: int) -> np.ndarray:
        """I punti di un muscolo in un fotogramma (il suo posto fra quelli risolti)."""
        return self.percorsi[posto, int(self.inizi[muscolo]) : int(self.inizi[muscolo + 1])]

    def scrivi(self, file: Path) -> None:
        """I percorsi dei muscoli pesano: si scrivono rispetto al primo corpo (il bacino), con numeri
        corti. Si perde meno di un millimetro."""
        origine = self.posizioni[:, :1] if len(self.corpi) else 0.0
        np.savez_compressed(
            file,
            versione=VERSIONE,
            fotogrammi=np.asarray(self.fotogrammi, dtype=np.int64),
            tempi_s=np.asarray(self.tempi_s, dtype=np.float64),
            corpi=_testi(self.corpi),
            posizioni=np.asarray(self.posizioni, dtype=np.float32),
            rotazioni=np.asarray(self.rotazioni, dtype=np.float32),
            muscoli=_testi(self.muscoli),
            inizi=np.asarray(self.inizi, dtype=np.int64),
            percorsi=np.asarray(self.percorsi - origine, dtype=np.float16),
            altro=np.str_(
                json.dumps(
                    {
                        "impronta": self.impronta,
                        "forme": [
                            {
                                "file": forma.file,
                                "corpo": forma.corpo,
                                "scala": list(forma.scala),
                                "posto": np.asarray(forma.posto, dtype=float).tolist(),
                            }
                            for forma in self.forme
                        ],
                    }
                )
            ),
        )

    @classmethod
    def leggi(cls, file: Path) -> Scena:
        with np.load(file, allow_pickle=False) as dati:
            _controlla_versione(dati, file)
            altro = json.loads(str(dati["altro"]))
            posizioni = dati["posizioni"].astype(np.float32)
            origine = posizioni[:, :1] if posizioni.shape[1] else 0.0
            return cls(
                dati["fotogrammi"],
                dati["tempi_s"],
                tuple(str(n) for n in dati["corpi"]),
                posizioni,
                dati["rotazioni"].astype(np.float32),
                tuple(
                    Forma(
                        str(forma["file"]),
                        int(forma["corpo"]),
                        tuple(float(v) for v in forma["scala"]),
                        np.array(forma["posto"], dtype=np.float32),
                    )
                    for forma in altro["forme"]
                ),
                tuple(str(n) for n in dati["muscoli"]),
                dati["inizi"],
                dati["percorsi"].astype(np.float32) + origine,
                str(altro.get("impronta", "")),
            )


def accanto_alla_sessione(sessione: Path, che_cosa: str = "modello") -> Path:
    """Dove sta il risultato del modello di una sessione salvata: accanto al suo file, con lo stesso
    nome (`prova.tva.json` → `prova.tva.modello.npz`; la scena per il 3D, `che_cosa` «scena», in
    `prova.tva.scena.npz`). Viaggia con la sessione, e si legge anche su un PC dove il motore non c'è."""
    sessione = Path(sessione)
    return sessione.with_name(sessione.name.removesuffix(".json") + f".{che_cosa}.npz")


def _controlla_versione(dati, file: Path) -> None:
    versione = int(dati["versione"]) if "versione" in dati else None
    if versione != VERSIONE:
        raise ErroreScambio(f"{Path(file).name} è della versione {versione}, serve la {VERSIONE}")
