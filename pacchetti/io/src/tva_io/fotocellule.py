"""Fotocellule: l'esportazione Excel dei tempi parziali, una riga per prova.

Verificato su un'esportazione del 10 ottobre 2026 (8 prove del 9 ottobre su 20 m, porte a 3, 5, 10 e
20 m, partenza da segnale):
- un foglio, una riga per prova: data e ora al minuto (prima colonna, senza intestazione), nome,
  esercizio, tempo totale (s), distanza totale (m), velocità media e massima (m/s), poi un gruppo di
  tre colonne «T», «L», «V» per ogni tratto: tempo (s), lunghezza (m), velocità (m/s);
- i tratti sommano al tempo e alla distanza totali (al millesimo); le velocità sono lunghezza diviso
  tempo;
- il tempo parte dal segnale di partenza: lo 0 non è un passaggio dell'atleta.

Nella sessione la prova è un segnale con un campione per porta (alla fine di ogni tratto) più il via a
0 s: tempo dal via sull'orologio delle fotocellule, canali distanza e velocità del tratto. L'ora della
riga, al minuto, serve solo a riconoscere la prova accanto al video; per sincronizzare serve un'ancora
vista nel video, il passaggio a una porta. Il nome dell'atleta non entra nella sessione.
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree

import numpy as np

from tva_core import Canale, OrigineTimestamp, Provenienza, Sorgente, TracciaSegnale, Valore
from tva_io.impronta import calcola_impronta
from tva_io.segnali import RisultatoSegnale

IMPORTATORE_FOTOCELLULE = "fotocellule"
CANALI_FOTOCELLULE = (
    Canale("distanza", "distanza", "m"),
    Canale("velocità del tratto", "velocità", "m/s"),
)
TOLLERANZA_SOMME_S = 0.002
"""I tratti devono sommare al tempo totale entro questo (i tempi sono al millesimo)."""
_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
_NS_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_FORMATI_ORA = ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S")


@dataclass(frozen=True)
class ProvaFotocellule:
    riga: int
    """La riga del foglio (1 è l'intestazione)."""
    quando: datetime | None
    """Ora locale della prova, al minuto."""
    nome: str
    tempo_totale_s: float
    distanza_m: float
    tratti: tuple[tuple[float, float, float | None], ...]
    """Tempo (s), lunghezza (m) e velocità (m/s) di ogni tratto, in ordine."""

    def porte(self) -> list[tuple[float, float, float, float | None]]:
        """Distanza (m), tempo dal via (s), tempo del tratto (s) e velocità del tratto di ogni porta."""
        porte, distanza, tempo = [], 0.0, 0.0
        for parziale, lunghezza, velocita in self.tratti:
            distanza, tempo = distanza + lunghezza, tempo + parziale
            porte.append((distanza, tempo, parziale, velocita))
        return porte

    def avvisi(self) -> list[str]:
        somma = sum(t for t, _, _ in self.tratti)
        avvisi = []
        if abs(somma - self.tempo_totale_s) > TOLLERANZA_SOMME_S:
            avvisi.append(
                f"i tratti sommano a {somma:.3f} s invece dei {self.tempo_totale_s:.3f} s del totale"
            )
        if abs(sum(lunghezza for _, lunghezza, _ in self.tratti) - self.distanza_m) > 1e-6:
            avvisi.append("i tratti non sommano alla distanza totale")
        return avvisi


def _testo_cella(cella: ElementTree.Element, condivise: list[str]) -> str | float | None:
    tipo, valore = cella.get("t"), cella.find("m:v", _NS)
    if tipo == "s" and valore is not None:
        return condivise[int(valore.text)]
    if tipo == "inlineStr":
        return "".join(t.text or "" for t in cella.iter(f"{{{_NS['m']}}}t"))
    if valore is None or valore.text is None:
        return None
    if tipo in ("str", "e"):
        return valore.text
    try:
        return float(valore.text)
    except ValueError:
        return valore.text


def _colonna(riferimento: str) -> int:
    """«C7» → 2."""
    lettere = re.match(r"[A-Z]+", riferimento).group()
    numero = 0
    for lettera in lettere:
        numero = numero * 26 + ord(lettera) - ord("A") + 1
    return numero - 1


def _righe(percorso: Path) -> list[tuple[int, dict[int, str | float]]]:
    """Le righe del primo foglio: (numero, {colonna: valore})."""
    with zipfile.ZipFile(percorso) as archivio:
        nomi = set(archivio.namelist())
        condivise = []
        if "xl/sharedStrings.xml" in nomi:
            for voce in ElementTree.fromstring(archivio.read("xl/sharedStrings.xml")).findall("m:si", _NS):
                condivise.append("".join(t.text or "" for t in voce.iter(f"{{{_NS['m']}}}t")))
        foglio = "xl/worksheets/sheet1.xml"
        libro = ElementTree.fromstring(archivio.read("xl/workbook.xml"))
        primo = libro.find("m:sheets/m:sheet", _NS)
        if primo is not None and "xl/_rels/workbook.xml.rels" in nomi:
            legami = ElementTree.fromstring(archivio.read("xl/_rels/workbook.xml.rels"))
            for legame in legami:
                if legame.get("Id") == primo.get(_NS_REL):
                    destinazione = legame.get("Target", "").lstrip("/")
                    foglio = destinazione if destinazione.startswith("xl/") else f"xl/{destinazione}"
        dati = ElementTree.fromstring(archivio.read(foglio)).find("m:sheetData", _NS)
    righe = []
    for riga in dati if dati is not None else []:
        celle = {_colonna(c.get("r")): _testo_cella(c, condivise) for c in riga if c.get("r")}
        righe.append((int(riga.get("r")), {k: v for k, v in celle.items() if v not in (None, "")}))
    return righe


def _ora(valore: str | float | None) -> datetime | None:
    if isinstance(valore, float):  # data di Excel: giorni dal 30 dicembre 1899
        return datetime(1899, 12, 30) + timedelta(days=valore)
    for formato in _FORMATI_ORA:
        try:
            return datetime.strptime(str(valore).strip(), formato)
        except ValueError:
            continue
    return None


def _numero(valore: str | float | None) -> float | None:
    if isinstance(valore, float):
        return valore
    try:
        return float(str(valore).replace(",", "."))
    except ValueError:
        return None


def leggi_fotocellule(percorso: Path) -> list[ProvaFotocellule]:
    """Le prove del file, nell'ordine delle righe."""
    percorso = Path(percorso).expanduser()
    try:
        righe = _righe(percorso)
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as errore:
        raise ValueError(f"{percorso.name} non è un'esportazione Excel leggibile: {errore}") from errore
    if not righe:
        raise ValueError(f"{percorso.name}: foglio vuoto")
    _, intestazione = righe[0]
    nomi = {k: str(v).strip().lower() for k, v in intestazione.items()}

    def cerca(prefisso: str) -> int | None:
        return next((k for k, v in sorted(nomi.items()) if v.startswith(prefisso)), None)

    totale, distanza, nome = cerca("tempo totale"), cerca("distanza totale"), cerca("nome")
    tempi = [k for k, v in sorted(nomi.items()) if v == "t"]
    if totale is None or distanza is None or not tempi:
        raise ValueError(
            f"{percorso.name}: non riconosco le colonne (servono «Tempo totale», «Distanza totale» e i "
            "tratti «T», «L», «V»)"
        )
    # L'ora: la colonna «data» o «ora», altrimenti la prima colonna se non ha intestazione.
    ora = next((k for k in (cerca("data"), cerca("ora")) if k is not None), None)
    if ora is None and 0 not in nomi:
        ora = 0
    prove = []
    for numero, celle in righe[1:]:
        tempo_totale = _numero(celle.get(totale))
        if tempo_totale is None:
            continue
        tratti = []
        for colonna in tempi:
            parziale, lunghezza = _numero(celle.get(colonna)), _numero(celle.get(colonna + 1))
            if parziale is None or lunghezza is None:
                break
            tratti.append((parziale, lunghezza, _numero(celle.get(colonna + 2))))
        if not tratti:
            continue
        prove.append(
            ProvaFotocellule(
                numero, _ora(celle.get(ora)) if ora is not None else None,
                str(celle.get(nome, "")) if nome is not None else "", tempo_totale,
                _numero(celle.get(distanza)) or sum(t[1] for t in tratti), tuple(tratti),
            )
        )  # fmt: skip
    if not prove:
        raise ValueError(f"{percorso.name}: nessuna prova con i tempi dei tratti")
    return prove


def prova_piu_vicina(prove: list[ProvaFotocellule], quando: datetime | None) -> ProvaFotocellule | None:
    """La prova con l'ora più vicina (ore locali): per proporla accanto al video."""
    con_ora = [p for p in prove if p.quando is not None]
    if quando is None or not con_ora:
        return None
    return min(con_ora, key=lambda p: abs((p.quando - quando).total_seconds()))


def _tempi_e_valori(prova: ProvaFotocellule) -> tuple[np.ndarray, np.ndarray]:
    porte = prova.porte()
    tempi = np.array([0, *(round(t * 1e9) for _, t, _, _ in porte)], dtype=np.int64)
    valori = np.array(
        [[0.0, np.nan], *([d, np.nan if v is None else v] for d, _, _, v in porte)], dtype=np.float64
    )
    return tempi, valori


def _prova_della_riga(percorso: Path, riga: int) -> ProvaFotocellule:
    prova = next((p for p in leggi_fotocellule(percorso) if p.riga == riga), None)
    if prova is None:
        raise ValueError(f"{Path(percorso).name}: nessuna prova alla riga {riga}")
    return prova


def importa_fotocellule(percorso: Path, riga: int, id_sorgente: str = "fotocellule") -> RisultatoSegnale:
    """La prova della riga come sorgente: il via a 0 s e un campione per porta."""
    percorso = Path(percorso).expanduser().resolve()
    prova = _prova_della_riga(percorso, riga)
    tempi, valori = _tempi_e_valori(prova)
    traccia = TracciaSegnale("fotocellule", tempi, valori, CANALI_FOTOCELLULE, OrigineTimestamp.DISPOSITIVO)
    metadati = {
        "tempo_totale_s": Valore(
            prova.tempo_totale_s, Provenienza.DICHIARATO, "esportazione delle fotocellule"
        ),
        "distanza_m": Valore(prova.distanza_m, Provenienza.DICHIARATO, "esportazione delle fotocellule"),
    }
    if prova.quando is not None:
        metadati["ora"] = Valore(
            prova.quando.isoformat(), Provenienza.DICHIARATO, "ora della riga, al minuto"
        )
    sorgente = Sorgente(
        id_sorgente, percorso, "segnale", calcola_impronta(percorso),
        "fotocellule: tempo dal segnale di partenza, al millesimo", (traccia,),
        metadati=metadati, importazione={"importatore": IMPORTATORE_FOTOCELLULE, "riga": riga},
    )  # fmt: skip
    return RisultatoSegnale(sorgente, tuple(prova.avvisi()))


def rileggi_fotocellule(sorgente: Sorgente, percorso: Path | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Tempi e valori della prova, dal file e dalla riga (per riaprire la sessione)."""
    return _tempi_e_valori(_prova_della_riga(percorso or sorgente.percorso, sorgente.importazione["riga"]))
