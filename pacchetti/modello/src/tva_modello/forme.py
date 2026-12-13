"""Le forme delle ossa del modello: i file che arrivano con lui, nella cartella `Geometry`.

Il modello nomina ogni forma con un file `.vtp`; accanto a ognuno Pose2Sim mette lo stesso osso in `.stl`,
che è il formato più semplice da leggere: un elenco di triangoli. Qui si legge quello, senza altre
librerie. Le misure sono in metri, nel quadro della forma (per quasi tutte, quello del suo osso).

Le braccia di MoBL-ARMS arrivano solo in `.vtp`: quando si costruisce il modello completo
(`tva_modello.completo`) si leggono con `leggi_vtp` e si scrive il loro gemello `.stl` (`scrivi_stl`).
"""

from __future__ import annotations

import base64
import math
import re
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

import numpy as np

CARTELLA_FORME = "Geometry"
_VERTICE = re.compile(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)")
_BINARIO = np.dtype([("normale", "<f4", 3), ("vertici", "<f4", (3, 3)), ("altro", "<u2")])
_TESTATA = 84
_TIPI_VTK = {
    "Int8": "i1",
    "UInt8": "u1",
    "Int16": "i2",
    "UInt16": "u2",
    "Int32": "i4",
    "UInt32": "u4",
    "Int64": "i8",
    "UInt64": "u8",
    "Float32": "f4",
    "Float64": "f8",
}


def file_della_forma(cartella_modello: Path, nome: str) -> Path | None:
    """Il file da leggere per una forma che il modello chiama `nome` (un `.vtp`): il suo gemello `.stl`
    nella cartella delle forme. None se non c'è."""
    file = Path(cartella_modello) / CARTELLA_FORME / Path(nome).with_suffix(".stl").name
    return file if file.is_file() else None


def leggi_forma(file: Path) -> np.ndarray:
    """I triangoli di una forma: triangoli × 3 vertici × 3 coordinate, in metri. Legge i file `.stl`
    scritti a parole e quelli a numeri."""
    dati = Path(file).read_bytes()
    quanti = int.from_bytes(dati[80:_TESTATA], "little") if len(dati) >= _TESTATA else -1
    if len(dati) == _TESTATA + _BINARIO.itemsize * quanti:  # a numeri: la lunghezza torna esatta
        return np.frombuffer(dati, dtype=_BINARIO, offset=_TESTATA)["vertici"].astype(np.float32)
    vertici = np.array(_VERTICE.findall(dati), dtype=np.float32)
    if len(vertici) % 3:
        raise ValueError(f"{Path(file).name}: i vertici non fanno triangoli interi")
    return vertici.reshape(-1, 3, 3)


def scrivi_stl(file: Path, triangoli: np.ndarray) -> None:
    """Scrive i triangoli in un `.stl` a numeri, con la direzione in cui guarda ognuno."""
    triangoli = np.asarray(triangoli, dtype=np.float32).reshape(-1, 3, 3)
    righe = np.zeros(len(triangoli), dtype=_BINARIO)
    righe["normale"], righe["vertici"] = normali(triangoli), triangoli
    Path(file).write_bytes(b"\0" * 80 + np.uint32(len(triangoli)).tobytes() + righe.tobytes())


def scrivi_vtp(file: Path, triangoli: np.ndarray) -> None:
    """Scrive i triangoli in un `.vtp` a parole: quello che OpenSim legge per disegnare un osso."""
    triangoli = np.asarray(triangoli, dtype=np.float64).reshape(-1, 3, 3)
    punti, legami = np.unique(triangoli.reshape(-1, 3), axis=0, return_inverse=True)
    legami = legami.reshape(-1)
    fini = np.arange(3, 3 * len(triangoli) + 1, 3)

    def numeri(valori: np.ndarray, formato: str) -> str:
        return " ".join(formato % v for v in np.asarray(valori).reshape(-1))

    Path(file).write_text(
        '<?xml version="1.0"?>\n'
        '<VTKFile type="PolyData" version="0.1" byte_order="LittleEndian">\n<PolyData>\n'
        f'<Piece NumberOfPoints="{len(punti)}" NumberOfVerts="0" NumberOfLines="0" NumberOfStrips="0" '
        f'NumberOfPolys="{len(triangoli)}">\n'
        '<Points>\n<DataArray type="Float32" NumberOfComponents="3" format="ascii">\n'
        f"{numeri(punti, '%.7g')}\n</DataArray>\n</Points>\n"
        '<Polys>\n<DataArray type="Int32" Name="connectivity" format="ascii">\n'
        f"{numeri(legami, '%d')}\n</DataArray>\n"
        '<DataArray type="Int32" Name="offsets" format="ascii">\n'
        f"{numeri(fini, '%d')}\n</DataArray>\n</Polys>\n"
        "</Piece>\n</PolyData>\n</VTKFile>\n",
        encoding="utf-8",
    )


def leggi_vtp(file: Path) -> np.ndarray:
    """I triangoli di un `.vtp` (VTK, PolyData): triangoli × 3 vertici × 3 coordinate. Legge i dati a
    parole, in base64 o in coda al file (grezzi o in base64), compressi con zlib o no, e trasforma in
    triangoli i poligoni e le strisce."""
    dati = Path(file).read_bytes()
    coda, codifica = b"", "raw"
    inizio = dati.find(b"<AppendedData")
    if inizio >= 0:  # i dati in coda possono essere byte qualsiasi: si tolgono prima di leggere l'XML
        apertura = dati.index(b">", inizio) + 1
        trovata = re.search(rb'encoding="(\w+)"', dati[inizio:apertura])
        codifica = trovata.group(1).decode() if trovata else "raw"
        fine = dati.rfind(b"</AppendedData>")
        coda = dati[dati.index(b"_", apertura) + 1 : fine]
        dati = dati[:apertura] + dati[fine:]
    try:
        vtk = ET.fromstring(dati)
        pezzo = vtk.find("PolyData/Piece")
        if pezzo is None:
            raise ValueError("non è un PolyData")
        ordine = ">" if vtk.get("byte_order") == "BigEndian" else "<"
        lettore = _LettoreVtk(ordine, vtk.get("header_type", "UInt32"), vtk.get("compressor") is not None)
        punti = lettore.leggi(pezzo.find("Points/DataArray"), coda, codifica).reshape(-1, 3)
        triangoli = []
        for nome, strisce in (("Polys", False), ("Strips", True)):
            gruppo = pezzo.find(nome)
            if gruppo is None:
                continue
            array = {a.get("Name"): a for a in gruppo.findall("DataArray")}
            if "connectivity" not in array or "offsets" not in array:
                continue
            legami = lettore.leggi(array["connectivity"], coda, codifica).astype(np.int64)
            fini = lettore.leggi(array["offsets"], coda, codifica).astype(np.int64)
            triangoli += _triangoli(legami, fini, strisce)
    except (ET.ParseError, KeyError, IndexError, zlib.error, ValueError, TypeError) as errore:
        raise ValueError(f"{Path(file).name}: non si legge ({errore})") from errore
    if not triangoli:
        return np.zeros((0, 3, 3), dtype=np.float32)
    return punti[np.array(triangoli)].astype(np.float32)


def _triangoli(legami: np.ndarray, fini: np.ndarray, strisce: bool) -> list[list[int]]:
    """Dai poligoni (a ventaglio) o dalle strisce, i triangoli: tre indici di punti ciascuno."""
    uscita, inizio = [], 0
    for fine in fini:
        giro = legami[inizio:fine]
        inizio = int(fine)
        if strisce:
            for k in range(len(giro) - 2):
                a, b, c = giro[k : k + 3]
                uscita.append([a, b, c] if k % 2 == 0 else [b, a, c])
        else:
            uscita += [[giro[0], giro[k], giro[k + 1]] for k in range(1, len(giro) - 1)]
    return uscita


class _LettoreVtk:
    """Legge un DataArray di un file VTK: a parole, in base64 (dentro il tag o in coda) o grezzo in coda."""

    def __init__(self, ordine: str, testata: str, compresso: bool):
        self.ordine = ordine
        self.testata = np.dtype(ordine + _TIPI_VTK[testata])
        self.compresso = compresso

    def leggi(self, array: ET.Element | None, coda: bytes, codifica: str) -> np.ndarray:
        if array is None:
            raise ValueError("manca un DataArray")
        tipo = np.dtype(self.ordine + _TIPI_VTK[array.get("type", "Float32")])
        formato = array.get("format", "ascii")
        if formato == "ascii":
            return np.array((array.text or "").split(), dtype=tipo)
        if formato == "binary":
            grezzi = self._da_base64(re.sub(rb"\s", b"", (array.text or "").encode()))
        elif formato == "appended":
            posto = int(array.get("offset", "0"))
            grezzi = self._da_base64(coda[posto:]) if codifica == "base64" else self._grezzi(coda[posto:])
        else:
            raise ValueError(f"formato «{formato}»")
        return np.frombuffer(grezzi, dtype=tipo)

    def _blocchi(self, testata: np.ndarray, corpo: bytes) -> bytes:
        misure, uscita, posto = testata[3:], [], 0
        for misura in misure:
            uscita.append(zlib.decompress(corpo[posto : posto + int(misura)]))
            posto += int(misura)
        return b"".join(uscita)

    def _grezzi(self, dati: bytes) -> bytes:
        passo = self.testata.itemsize
        if self.compresso:
            quanti = int(np.frombuffer(dati[:passo], self.testata)[0])
            testata = np.frombuffer(dati[: (3 + quanti) * passo], self.testata)
            return self._blocchi(testata, dati[(3 + quanti) * passo :])
        lunghezza = int(np.frombuffer(dati[:passo], self.testata)[0])
        return dati[passo : passo + lunghezza]

    def _da_base64(self, testo: bytes) -> bytes:
        passo = self.testata.itemsize

        def caratteri(byte: int) -> int:
            return 4 * math.ceil(byte / 3)

        if self.compresso:  # la testata e i blocchi sono codificati ognuno per conto suo
            quanti = int(
                np.frombuffer(base64.b64decode(testo[: caratteri(3 * passo)])[:passo], self.testata)[0]
            )
            lunga = caratteri((3 + quanti) * passo)
            testata = np.frombuffer(base64.b64decode(testo[:lunga])[: (3 + quanti) * passo], self.testata)
            corpo = base64.b64decode(testo[lunga : lunga + caratteri(int(testata[3:].sum()))])
            return self._blocchi(testata, corpo)
        lunghezza = int(np.frombuffer(base64.b64decode(testo[: caratteri(passo)])[:passo], self.testata)[0])
        return base64.b64decode(testo[: caratteri(passo + lunghezza)])[passo : passo + lunghezza]


def triangoli_dei_corpi(forme, cartella_modello: Path | None) -> dict[int, np.ndarray]:
    """Per ogni corpo della scena che porta delle forme, i loro triangoli nel quadro del corpo, già
    allargati come il modello adattato all'atleta e messi al loro posto. `forme`: quelle della scena
    (`tva_modello.Forma`). Una forma che non si trova o non si legge si salta; senza la cartella, niente."""
    per_corpo: dict[int, list[np.ndarray]] = {}
    for forma in forme if cartella_modello is not None else ():
        file = file_della_forma(cartella_modello, forma.file)
        if file is None:
            continue
        try:
            triangoli = leggi_forma(file)
        except (OSError, ValueError):
            continue
        triangoli = triangoli * np.asarray(forma.scala, dtype=np.float32)
        triangoli = triangoli @ forma.posto[:, :3].T + forma.posto[:, 3]
        per_corpo.setdefault(forma.corpo, []).append(triangoli.astype(np.float32))
    return {corpo: np.concatenate(pezzi) for corpo, pezzi in per_corpo.items()}


def normali(triangoli: np.ndarray) -> np.ndarray:
    """Per ogni triangolo, la direzione in cui guarda (lunga uno): serve a dargli luce."""
    lati = np.cross(triangoli[:, 1] - triangoli[:, 0], triangoli[:, 2] - triangoli[:, 0])
    lunghezze = np.linalg.norm(lati, axis=1, keepdims=True)
    return (lati / np.where(lunghezze > 0, lunghezze, 1.0)).astype(np.float32)
