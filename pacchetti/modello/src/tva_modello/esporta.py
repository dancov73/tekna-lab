"""Esportare la scena per i programmi 3D (Blender e simili): un file glTF 2.0 binario, `.glb`.

glTF è un formato aperto del consorzio Khronos, e Blender lo apre da solo, con il movimento. Dentro al
file vanno:

- **le ossa**: per ogni corpo del modello un oggetto con le sue forme, che si sposta e gira fotogramma per
  fotogramma;
- **i muscoli** che si chiedono: ogni tratto del loro percorso è un cilindretto sottile, che si sposta,
  gira e si allunga con il muscolo. Ognuno ha il suo colore;
- **gli oggetti della scena** che si passano (la linea, i blocchi): ognuno un oggetto fermo, con la sua
  forma e il suo colore;
- **un'animazione** sola, con il tempo vero in secondi dal primo fotogramma.

Tutto è figlio di un oggetto, «atleta», che gira gli assi come li vuole glTF: nel modello l'atleta va
verso le x e la sua destra sono le z; in glTF il davanti guarda verso le z e la destra sono le x che
calano. Le misure restano in metri.

Come è fatto il file segue le specifiche (Khronos, glTF 2.0, lette il 17/11/2026): sistema destrorso con
la y in alto; rotazioni come quaternioni x, y, z, w lunghi uno; tempi dell'animazione in secondi, che
crescono sempre, con minimo e massimo dichiarati, come per le posizioni dei vertici; contenitore `.glb`
con la testata `glTF`, versione 2, un pezzo JSON riempito di spazi e un pezzo binario, a multipli di
quattro byte, scritti dal byte meno significativo.

Qui non c'è niente di Blender: solo NumPy e la libreria standard. Da una camera di fianco il movimento è
misurato solo nel piano della corsa, e così resta anche nel file.
"""

from __future__ import annotations

import json
import struct
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

import numpy as np

from tva_modello.forme import normali, triangoli_dei_corpi
from tva_modello.scambio import Scena

FLOAT, VETTORI_DI_VERTICI = 5126, 34962
"""I codici di glTF per i numeri con la virgola a 32 bit e per i dati dei vertici."""
MAGIA, VERSIONE_GLB, PEZZO_JSON, PEZZO_BINARIO = 0x46546C67, 2, 0x4E4F534A, 0x004E4942
VERSO_GLTF = (0.0, -0.7071067811865476, 0.0, 0.7071067811865476)
"""Il quarto di giro attorno alla verticale che porta gli assi del modello (x avanti, z a destra) su
quelli di glTF (z avanti, x a sinistra): quaternione x, y, z, w."""
COLORE_OSSA = (0.86, 0.83, 0.77)
LATI_DEL_CILINDRO = 8
LUNGHEZZA_MINIMA_M = 1e-6
"""Un tratto di muscolo più corto di così non ha una direzione: resta dov'è, schiacciato."""


@dataclass(frozen=True)
class MuscoloDaEsportare:
    nome: str
    fasci: tuple[int, ...]
    """I posti dei suoi fasci fra i muscoli della scena."""
    colore: tuple[float, float, float]
    """Rosso, verde e blu, da 0 a 1."""
    raggio_m: float = 0.005


@dataclass(frozen=True)
class OggettoDaEsportare:
    """Una cosa ferma della scena: la linea di partenza, un blocco."""

    nome: str
    triangoli: np.ndarray
    """Le sue facce nello spazio del modello, in metri: n × 3 vertici × 3."""
    colore: tuple[float, float, float]


@dataclass(frozen=True)
class Esportato:
    """Che cosa è finito nel file."""

    ossa: int
    """Gli oggetti con le forme delle ossa."""
    muscoli: int
    """I fasci di muscolo esportati."""
    tratti: int
    """I cilindretti di cui sono fatti."""
    fotogrammi: int
    durata_s: float
    byte: int
    oggetti: int = 0
    """Gli oggetti fermi della scena."""


def quaternioni(rotazioni: np.ndarray) -> np.ndarray:
    """Da matrici di rotazione (… × 3 × 3) a quaternioni x, y, z, w lunghi uno (… × 4)."""
    m = np.asarray(rotazioni, dtype=np.float64)
    xx, yy, zz = m[..., 0, 0], m[..., 1, 1], m[..., 2, 2]
    xy, yx, xz, zx, yz, zy = (
        m[..., 0, 1],
        m[..., 1, 0],
        m[..., 0, 2],
        m[..., 2, 0],
        m[..., 1, 2],
        m[..., 2, 1],
    )
    traccia = xx + yy + zz
    # Quattro modi di ricavarlo, uno per ogni componente presa come la più grande: si usa il più saldo.
    possibili = np.stack(
        [
            np.stack([zy - yz, xz - zx, yx - xy, 1 + traccia], -1),
            np.stack([1 + xx - yy - zz, xy + yx, xz + zx, zy - yz], -1),
            np.stack([xy + yx, 1 - xx + yy - zz, yz + zy, xz - zx], -1),
            np.stack([xz + zx, yz + zy, 1 - xx - yy + zz, yx - xy], -1),
        ],
        axis=-2,
    )
    quale = np.stack([traccia, m[..., 0, 0], m[..., 1, 1], m[..., 2, 2]], -1).argmax(-1)
    scelti = np.take_along_axis(possibili, quale[..., None, None], axis=-2)[..., 0, :]
    return scelti / np.linalg.norm(scelti, axis=-1, keepdims=True)


def senza_salti(nel_tempo: np.ndarray) -> np.ndarray:
    """Un quaternione e il suo opposto sono la stessa rotazione: lungo il tempo (il primo asse) si
    tiene sempre quello più vicino al precedente, così chi legge il file non fa giri a vuoto."""
    risultato = np.array(nel_tempo, dtype=np.float64)
    for n in range(1, len(risultato)):
        contro = np.sum(risultato[n] * risultato[n - 1], axis=-1, keepdims=True) < 0
        risultato[n] = np.where(contro, -risultato[n], risultato[n])
    return risultato


def dalla_verticale(direzioni: np.ndarray) -> np.ndarray:
    """Il quaternione che porta l'asse y su ogni direzione (… × 3, lunghe uno)."""
    d = np.asarray(direzioni, dtype=np.float64)
    q = np.stack([d[..., 2], np.zeros_like(d[..., 0]), -d[..., 0], 1 + d[..., 1]], axis=-1)
    lunghezza = np.linalg.norm(q, axis=-1, keepdims=True)
    capovolto = np.broadcast_to([1.0, 0.0, 0.0, 0.0], q.shape)  # all'ingiù: mezzo giro attorno a x
    return np.where(lunghezza > 1e-9, q / np.where(lunghezza > 1e-9, lunghezza, 1.0), capovolto)


def _cilindro() -> tuple[np.ndarray, np.ndarray]:
    """Un tubo lungo uno e di raggio uno, in piedi sull'origine lungo y: vertici e normali dei suoi
    triangoli. Ogni tratto di muscolo è questo tubo, allungato e girato."""
    angoli = np.linspace(0.0, 2 * np.pi, LATI_DEL_CILINDRO + 1)
    attorno = np.stack([np.cos(angoli), np.zeros_like(angoli), np.sin(angoli)], axis=1)
    vertici, direzioni = [], []
    for a, b in pairwise(attorno):
        in_alto = np.array([0.0, 1.0, 0.0])
        vertici += [a, a + in_alto, b, b, a + in_alto, b + in_alto]
        direzioni += [a, a, b, b, a, b]
    return np.array(vertici, dtype=np.float32), np.array(direzioni, dtype=np.float32)


class _Scrittore:
    """Mette insieme il pezzo binario e l'elenco di quello che contiene."""

    def __init__(self) -> None:
        self.binario = bytearray()
        self.viste: list[dict] = []
        self.accessi: list[dict] = []

    def aggiungi(self, dati: np.ndarray, tipo: str, dei_vertici: bool = False, estremi: bool = False) -> int:
        """Una tabella di numeri nel pezzo binario; restituisce il posto del suo accesso."""
        dati = np.ascontiguousarray(dati, dtype="<f4")
        self.binario += b"\0" * (-len(self.binario) % 4)
        vista = {"buffer": 0, "byteOffset": len(self.binario), "byteLength": dati.nbytes}
        if dei_vertici:
            vista["target"] = VETTORI_DI_VERTICI
        self.binario += dati.tobytes()
        self.viste.append(vista)
        accesso = {
            "bufferView": len(self.viste) - 1,
            "componentType": FLOAT,
            "count": len(dati),
            "type": tipo,
        }
        if estremi:
            righe = dati.reshape(len(dati), -1)
            accesso["min"] = [float(v) for v in righe.min(axis=0)]
            accesso["max"] = [float(v) for v in righe.max(axis=0)]
        self.accessi.append(accesso)
        return len(self.accessi) - 1


def scrivi_glb(
    scena: Scena,
    file: Path,
    cartella_modello: Path | None,
    muscoli: Sequence[MuscoloDaEsportare] = (),
    ossa: bool = True,
    nome: str = "atleta",
    oggetti: Sequence[OggettoDaEsportare] = (),
) -> Esportato:
    """Scrive la scena in un file glTF binario. Le ossa hanno le forme della cartella del modello: senza
    quella (o con `ossa` falso) nel file ci sono solo i muscoli. Gli `oggetti` della scena stanno fermi
    accanto all'atleta. Se dell'atleta non resta niente da scrivere, o i tempi non crescono, dice perché."""
    quanti = len(scena.fotogrammi)
    tempi = np.asarray(scena.tempi_s, dtype=np.float64) - float(scena.tempi_s[0]) if quanti else np.zeros(0)
    if quanti < 2 or np.any(np.diff(tempi.astype(np.float32)) <= 0):
        raise ValueError("per esportare il movimento servono almeno due fotogrammi, con i tempi che crescono")
    forme = triangoli_dei_corpi(scena.forme, cartella_modello) if ossa else {}
    if not forme and not muscoli:
        raise ValueError(
            "non c'è niente da esportare: mancano le forme delle ossa, e nessun muscolo è scelto"
        )

    scrittore = _Scrittore()
    nodi: list[dict] = [{"name": nome, "rotation": list(VERSO_GLTF), "children": []}]
    reti: list[dict] = []
    materiali: list[dict] = []
    canali: list[dict] = []
    campioni: list[dict] = []
    quando = scrittore.aggiungi(tempi, "SCALAR", estremi=True)

    def materiale(
        nome_del_materiale: str, colore: tuple[float, float, float], due_facce: bool = False
    ) -> int:
        materiali.append(
            {
                "name": nome_del_materiale,
                "pbrMetallicRoughness": {
                    "baseColorFactor": [float(c) for c in colore] + [1.0],
                    "metallicFactor": 0.0,
                    "roughnessFactor": 0.8,
                },
                "doubleSided": due_facce,
            }
        )
        return len(materiali) - 1

    def anima(nodo: int, che_cosa: str, valori: np.ndarray, tipo: str) -> None:
        campioni.append(
            {"input": quando, "interpolation": "LINEAR", "output": scrittore.aggiungi(valori, tipo)}
        )
        canali.append({"sampler": len(campioni) - 1, "target": {"node": nodo, "path": che_cosa}})

    def nodo(dati: dict) -> int:
        nodi.append(dati)
        nodi[0]["children"].append(len(nodi) - 1)
        return len(nodi) - 1

    # ---- le ossa: un oggetto per corpo, con le sue forme
    if forme:
        delle_ossa = materiale("ossa", COLORE_OSSA, due_facce=True)
    for corpo in sorted(forme):
        triangoli = forme[corpo]
        posizioni = scrittore.aggiungi(triangoli.reshape(-1, 3), "VEC3", dei_vertici=True, estremi=True)
        direzioni = scrittore.aggiungi(np.repeat(normali(triangoli), 3, axis=0), "VEC3", dei_vertici=True)
        reti.append(
            {
                "name": scena.corpi[corpo],
                "primitives": [
                    {"attributes": {"POSITION": posizioni, "NORMAL": direzioni}, "material": delle_ossa}
                ],
            }
        )
        dove = scena.posizioni[:, corpo].astype(np.float64)
        come = senza_salti(quaternioni(scena.rotazioni[:, corpo]))
        indice = nodo(
            {
                "name": scena.corpi[corpo],
                "mesh": len(reti) - 1,
                "translation": [float(v) for v in dove[0]],
                "rotation": [float(v) for v in come[0]],
            }
        )
        anima(indice, "translation", dove, "VEC3")
        anima(indice, "rotation", come, "VEC4")

    # ---- i muscoli: ogni tratto del percorso è un tubo che si sposta, gira e si allunga
    tratti = fasci = 0
    if muscoli:
        tubo, attorno = _cilindro()
        vertici = scrittore.aggiungi(tubo, "VEC3", dei_vertici=True, estremi=True)
        direzioni = scrittore.aggiungi(attorno, "VEC3", dei_vertici=True)
    for muscolo in muscoli:
        colore = materiale(muscolo.nome, muscolo.colore, due_facce=True)
        reti.append(
            {
                "name": muscolo.nome,
                "primitives": [
                    {"attributes": {"POSITION": vertici, "NORMAL": direzioni}, "material": colore}
                ],
            }
        )
        rete = len(reti) - 1
        for fascio in muscolo.fasci:
            punti = scena.percorsi[:, int(scena.inizi[fascio]) : int(scena.inizi[fascio + 1])].astype(
                np.float64
            )
            fasci += 1
            for tratto in range(punti.shape[1] - 1):
                da, a = punti[:, tratto], punti[:, tratto + 1]
                lunghezze = np.linalg.norm(a - da, axis=1)
                c_e = lunghezze > LUNGHEZZA_MINIMA_M
                direzione = np.where(
                    c_e[:, None], (a - da) / np.where(c_e, lunghezze, 1.0)[:, None], [0.0, 1.0, 0.0]
                )
                come = senza_salti(dalla_verticale(direzione))
                quanto = np.stack(
                    [
                        np.full(quanti, muscolo.raggio_m),
                        np.maximum(lunghezze, LUNGHEZZA_MINIMA_M),
                        np.full(quanti, muscolo.raggio_m),
                    ],
                    axis=1,
                )
                indice = nodo(
                    {
                        "name": f"{scena.muscoli[fascio]} · {tratto + 1}",
                        "mesh": rete,
                        "translation": [float(v) for v in da[0]],
                        "rotation": [float(v) for v in come[0]],
                        "scale": [float(v) for v in quanto[0]],
                    }
                )
                anima(indice, "translation", da, "VEC3")
                anima(indice, "rotation", come, "VEC4")
                anima(indice, "scale", quanto, "VEC3")
                tratti += 1

    # ---- gli oggetti della scena: fermi, ognuno con la sua forma
    for oggetto in oggetti:
        triangoli = np.asarray(oggetto.triangoli, dtype=np.float32).reshape(-1, 3, 3)
        posizioni = scrittore.aggiungi(triangoli.reshape(-1, 3), "VEC3", dei_vertici=True, estremi=True)
        direzioni = scrittore.aggiungi(np.repeat(normali(triangoli), 3, axis=0), "VEC3", dei_vertici=True)
        facce = {"POSITION": posizioni, "NORMAL": direzioni}
        colore = materiale(oggetto.nome, oggetto.colore, due_facce=True)
        reti.append({"name": oggetto.nome, "primitives": [{"attributes": facce, "material": colore}]})
        nodo({"name": oggetto.nome, "mesh": len(reti) - 1})

    documento = {
        "asset": {"version": "2.0", "generator": "Tekna Lab"},
        "scene": 0,
        "scenes": [
            {
                "name": nome,
                "nodes": [0],
                "extras": {
                    "nota": "Da una camera di fianco il movimento è misurato solo nel piano della corsa: "
                    "fuori da quel piano è il modello, non una misura."
                },
            }
        ],
        "nodes": nodi,
        "meshes": reti,
        "materials": materiali,
        "animations": [{"name": "movimento", "channels": canali, "samplers": campioni}],
        "accessors": scrittore.accessi,
        "bufferViews": scrittore.viste,
        "buffers": [{"byteLength": len(scrittore.binario)}],
    }
    testo = json.dumps(documento, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    testo += b" " * (-len(testo) % 4)
    binario = bytes(scrittore.binario) + b"\0" * (-len(scrittore.binario) % 4)
    in_tutto = 12 + 8 + len(testo) + 8 + len(binario)
    with open(file, "wb") as uscita:
        uscita.write(struct.pack("<III", MAGIA, VERSIONE_GLB, in_tutto))
        uscita.write(struct.pack("<II", len(testo), PEZZO_JSON) + testo)
        uscita.write(struct.pack("<II", len(binario), PEZZO_BINARIO) + binario)
    return Esportato(len(forme), fasci, tratti, quanti, float(tempi[-1]), in_tutto, len(oggetti))
