"""Segnali da file di testo (CSV, TXT): IMU e ogni altro sensore, con una mappa (sessione 02, §16).

Un importatore generico invece di uno per produttore: il file si descrive con una mappa
(colonna del tempo e suo formato, colonne dei canali e loro unità, origine dei timestamp) che
si salva come profilo e si riusa per lo stesso dispositivo. La mappa proposta in automatico
dall'intestazione è solo un punto di partenza: la conferma il coach.

Contratto dell'importatore (§9 della sessione 01): unità nel Sistema Internazionale, origine dei
timestamp dichiarata, file referenziato e mai modificato. Le celle vuote restano NaN.
"""

from __future__ import annotations

import contextlib
import csv
import json
import math
import re
from dataclasses import dataclass, field, fields, replace
from enum import StrEnum
from pathlib import Path
from typing import Any

import numpy as np
import platformdirs

from tva_core import Canale, OrigineTimestamp, Provenienza, Sorgente, TracciaSegnale, Valore
from tva_io.impronta import calcola_impronta

IMPORTATORE = "csv"
SEPARATORI = {",": "virgola", ";": "punto e virgola", "\t": "tabulazione"}


class FormatoTempo(StrEnum):
    SECONDI = "secondi"
    MILLISECONDI = "millisecondi"
    MICROSECONDI = "microsecondi"
    NANOSECONDI = "nanosecondi"
    ORA = "ora del giorno (hh:mm:ss.fff)"
    DATA_ORA = "data e ora (aaaa-mm-gg hh:mm:ss.fff)"
    NESSUNO = "nessuna colonna: frequenza nominale"


_NS_PER_UNITA = {
    FormatoTempo.SECONDI: 10**9,
    FormatoTempo.MILLISECONDI: 10**6,
    FormatoTempo.MICROSECONDI: 10**3,
    FormatoTempo.NANOSECONDI: 1,
}

G0 = 9.80665
UNITA: dict[str, tuple[str, str, float]] = {
    # unità nel file: (grandezza, unità SI, fattore di conversione)
    "m/s²": ("accelerazione", "m/s²", 1.0),
    "g": ("accelerazione", "m/s²", G0),
    "mg": ("accelerazione", "m/s²", G0 / 1000),
    "rad/s": ("velocità angolare", "rad/s", 1.0),
    "°/s": ("velocità angolare", "rad/s", math.pi / 180),
    "rad": ("angolo", "rad", 1.0),
    "°": ("angolo", "rad", math.pi / 180),
    "T": ("campo magnetico", "T", 1.0),
    "µT": ("campo magnetico", "T", 1e-6),
    "mG": ("campo magnetico", "T", 1e-7),
    "m": ("posizione", "m", 1.0),
    "cm": ("posizione", "m", 0.01),
    "mm": ("posizione", "m", 0.001),
    "m/s": ("velocità", "m/s", 1.0),
    "km/h": ("velocità", "m/s", 1 / 3.6),
    "N": ("forza", "N", 1.0),
    "kN": ("forza", "N", 1000.0),
    "kgf": ("forza", "N", G0),
    "°C": ("temperatura", "°C", 1.0),
    "V": ("tensione", "V", 1.0),
    "mV": ("tensione", "V", 1e-3),
    "%": ("percentuale", "%", 1.0),
    "": ("adimensionale", "", 1.0),
}
"""Le unità accettate. Temperatura in °C (più leggibile dei kelvin); tutto il resto nel SI."""

_SINONIMI_UNITA = {
    "m/s2": "m/s²", "m/s^2": "m/s²", "ms2": "m/s²", "deg/s": "°/s", "dps": "°/s", "degree/s": "°/s",
    "deg": "°", "degree": "°", "ut": "µT", "uT": "µT", "microtesla": "µT", "mgauss": "mG", "c": "°C",
    "degc": "°C", "℃": "°C", "kmh": "km/h", "kg": "kgf",
}  # fmt: skip


def unita_nota(testo: str) -> str | None:
    """L'unità di UNITA scritta in un'intestazione, se si riconosce."""
    testo = testo.strip()
    if testo in UNITA:
        return testo
    return _SINONIMI_UNITA.get(testo, _SINONIMI_UNITA.get(testo.lower()))


def unita_per_grandezza() -> dict[str, list[str]]:
    gruppi: dict[str, list[str]] = {}
    for unita, (grandezza, _, _) in UNITA.items():
        gruppi.setdefault(grandezza, []).append(unita)
    return gruppi


@dataclass(frozen=True)
class ColonnaSegnale:
    colonna: str
    """Nome della colonna nell'intestazione del file."""
    nome: str
    """Nome del canale nella sessione."""
    unita_file: str
    """Unità dei valori nel file (una chiave di UNITA): si convertono nel SI."""
    asse: str | None = None


@dataclass(frozen=True)
class MappaCSV:
    canali: tuple[ColonnaSegnale, ...]
    colonna_tempo: str | None
    formato_tempo: FormatoTempo
    origine_timestamp: OrigineTimestamp
    frequenza_hz: float | None = None
    """Frequenza nominale: obbligatoria senza colonna del tempo, altrimenti solo per confronto."""
    separatore: str = ","
    decimale: str = "."
    riga_intestazione: int = 0
    """Indice (da 0) della riga con i nomi delle colonne: prima possono esserci righe di preambolo."""
    codifica: str = "utf-8"
    dispositivo: str | None = None

    def in_dict(self) -> dict[str, Any]:
        dati = {f.name: getattr(self, f.name) for f in fields(self)}
        dati["canali"] = [{f.name: getattr(c, f.name) for f in fields(c)} for c in self.canali]
        dati["formato_tempo"], dati["origine_timestamp"] = (
            str(self.formato_tempo),
            str(self.origine_timestamp),
        )
        return dati

    @classmethod
    def da_dict(cls, dati: dict[str, Any]) -> MappaCSV:
        noti = {f.name for f in fields(cls)}
        valori = {k: v for k, v in dati.items() if k in noti}
        valori["canali"] = tuple(ColonnaSegnale(**c) for c in dati["canali"])
        valori["formato_tempo"] = FormatoTempo(dati["formato_tempo"])
        valori["origine_timestamp"] = OrigineTimestamp(dati["origine_timestamp"])
        return cls(**valori)


# --------------------------------------------------------------------------- lettura del testo


def _codifica(dati: bytes) -> str:
    if dati.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    if dati.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    try:
        dati.decode("utf-8")
    except UnicodeDecodeError:
        return "latin-1"
    return "utf-8"


def _righe(percorso: Path, codifica: str) -> list[str]:
    return Path(percorso).read_text(encoding=codifica).splitlines()


def _dividi(righe: list[str], separatore: str) -> list[list[str]]:
    return [[campo.strip() for campo in r] for r in csv.reader(righe, delimiter=separatore)]


_NUMERO = re.compile(r"^[+-]?(\d+([.,]\d*)?|[.,]\d+)([eE][+-]?\d+)?$")
_TEMPO_TESTO = re.compile(r"^(\d{4}[-/]\d{1,2}[-/]\d{1,2}[ T])?\d{1,2}:\d{2}:\d{2}([.,]\d+)?$")


def _sembra_dato(campo: str) -> bool:
    return bool(_NUMERO.match(campo) or _TEMPO_TESTO.match(campo))


@dataclass(frozen=True)
class Anteprima:
    codifica: str
    separatore: str
    decimale: str
    riga_intestazione: int
    colonne: list[str]
    esempi: list[list[str]]
    """Le prime righe di dati, divise in campi."""
    preambolo: list[str] = field(default_factory=list)


def leggi_anteprima(
    percorso: Path, separatore: str | None = None, riga_intestazione: int | None = None
) -> Anteprima:
    """Riconosce codifica, separatore, riga d'intestazione e separatore decimale."""
    codifica = _codifica(Path(percorso).read_bytes()[:4096])
    righe = _righe(percorso, codifica)[:200]
    if separatore is None:
        separatore = _scegli_separatore(righe)
    divise = _dividi(righe, separatore)
    if riga_intestazione is None:
        riga_intestazione = _trova_intestazione(divise)
    colonne = divise[riga_intestazione] if riga_intestazione < len(divise) else []
    esempi = [r for r in divise[riga_intestazione + 1 :] if any(r)][:20]
    decimale = (
        "," if separatore != "," and any("," in c for r in esempi for c in r if _NUMERO.match(c)) else "."
    )
    return Anteprima(
        codifica, separatore, decimale, riga_intestazione, colonne, esempi, righe[:riga_intestazione]
    )


def _scegli_separatore(righe: list[str]) -> str:
    migliore, punti = ",", -1
    for candidato in SEPARATORI:
        conteggi = [len(r) for r in _dividi(righe[-50:], candidato) if any(r)]
        if not conteggi or max(conteggi) < 2:
            continue
        frequente = max(set(conteggi), key=conteggi.count)
        punteggio = conteggi.count(frequente) * frequente
        if punteggio > punti:
            migliore, punti = candidato, punteggio
    return migliore


def _trova_intestazione(divise: list[list[str]]) -> int:
    """La prima riga di testo seguita da righe di dati con lo stesso numero di campi."""
    for i, riga in enumerate(divise[:-1]):
        dopo = divise[i + 1]
        if len(riga) >= 2 and len(dopo) == len(riga):
            testo = sum(not _sembra_dato(c) for c in riga if c)
            dati = sum(_sembra_dato(c) for c in dopo if c)
            if testo >= len(riga) / 2 and dati >= len(dopo) / 2:
                return i
    return 0


# --------------------------------------------------------------------------- proposta di mappa

_TEMPO_DISPOSITIVO = re.compile(r"chip|device|sensor|dispositivo", re.IGNORECASE)
_TEMPO = re.compile(r"^(t|time|tempo|timestamp|ora|data|date)\b|time|tempo", re.IGNORECASE)
_UNITA_IN_NOME = re.compile(r"^(?P<nome>.*?)\s*[(\[](?P<unita>[^)\]]*)[)\]]\s*$")
_ASSE = re.compile(
    r"(?:^|[^A-Za-z])([xyzXYZ])$|[a-z]([XYZ])(?:[^A-Za-z]|$)|^[A-Z]{1,3}([XYZ])$|^[a-z]{1,3}([xyz])$"
)
"""L'asse alla fine del nome: separato ("acc_x", "Gyro X"), in camelCase ("AccX", "AsZ"), dopo una
sigla in maiuscolo ("HX") o in una sigla corta ("ax", "wz", "accx"). Una parola che finisce per y,
come "Battery", non è un asse."""


def _nome_e_unita(colonna: str) -> tuple[str, str | None]:
    trovato = _UNITA_IN_NOME.match(colonna)
    if trovato:
        return trovato["nome"].strip() or colonna, unita_nota(trovato["unita"])
    return colonna.strip(), None


def _formato_del_tempo(esempio: str, nome: str) -> FormatoTempo:
    if re.match(r"^\d{4}[-/]", esempio):
        return FormatoTempo.DATA_ORA
    if ":" in esempio:
        return FormatoTempo.ORA
    minuscolo = nome.lower()
    sigle = {
        "(ns)": FormatoTempo.NANOSECONDI, "(us)": FormatoTempo.MICROSECONDI,
        "(µs)": FormatoTempo.MICROSECONDI, "(ms)": FormatoTempo.MILLISECONDI,
    }  # fmt: skip
    for sigla, formato in sigle.items():
        if sigla in minuscolo.replace(" ", ""):
            return formato
    return FormatoTempo.SECONDI


def proponi_mappa(anteprima: Anteprima) -> MappaCSV:
    """Una mappa ragionevole dall'intestazione: tempo, canali con unità tra parentesi, assi."""
    colonne = anteprima.colonne
    esempio = anteprima.esempi[0] if anteprima.esempi else [""] * len(colonne)
    candidati_tempo = [c for c in colonne if _TEMPO.search(c)]
    dal_dispositivo = [c for c in candidati_tempo if _TEMPO_DISPOSITIVO.search(c)]
    colonna_tempo = (dal_dispositivo or candidati_tempo or [None])[0]
    if colonna_tempo is not None:
        valore = esempio[colonne.index(colonna_tempo)] if colonne.index(colonna_tempo) < len(esempio) else ""
        formato = _formato_del_tempo(valore, colonna_tempo)
        # Senza indicazioni si assume il caso peggiore: tempo di chi riceve i dati.
        origine = OrigineTimestamp.DISPOSITIVO if dal_dispositivo else OrigineTimestamp.RICEZIONE
    else:
        formato, origine = FormatoTempo.NESSUNO, OrigineTimestamp.RICOSTRUITO
    canali = []
    for i, colonna in enumerate(colonne):
        if colonna == colonna_tempo or not colonna or i >= len(esempio) or not _NUMERO.match(esempio[i]):
            continue
        nome, unita = _nome_e_unita(colonna)
        asse = _ASSE.search(nome)
        canali.append(
            ColonnaSegnale(
                colonna,
                nome,
                unita if unita is not None else "",
                next(g for g in asse.groups() if g).lower() if asse else None,
            )
        )
    return MappaCSV(
        tuple(canali), colonna_tempo, formato, origine,
        separatore=anteprima.separatore, decimale=anteprima.decimale,
        riga_intestazione=anteprima.riga_intestazione, codifica=anteprima.codifica,
    )  # fmt: skip


# --------------------------------------------------------------------------- lettura dei valori


def _numeri(testi: list[str], decimale: str) -> np.ndarray:
    risultato = np.full(len(testi), np.nan)
    for i, testo in enumerate(testi):
        if testo:
            with contextlib.suppress(ValueError):  # una cella non numerica resta mancante
                risultato[i] = float(testo.replace(decimale, ".") if decimale != "." else testo)
    return risultato


def _tempi_testo(testi: list[str], formato: FormatoTempo) -> np.ndarray:
    tempi = np.empty(len(testi), dtype=np.int64)
    giorno = 86_400 * 10**9
    for i, testo in enumerate(testi):
        testo = testo.replace(",", ".")
        if formato is FormatoTempo.DATA_ORA:
            data, _, ora = testo.replace("T", " ").partition(" ")
            valore = np.datetime64(data.replace("/", "-") + "T" + ora, "ns").astype(np.int64)
        else:
            ore, minuti, secondi = testo.split(":")
            intero, _, frazione = secondi.partition(".")
            valore = ((int(ore) * 60 + int(minuti)) * 60 + int(intero)) * 10**9 + int(
                (frazione + "000000000")[:9]
            )
        tempi[i] = valore
    if formato is FormatoTempo.ORA:
        # Passando la mezzanotte l'ora ricomincia da zero: si aggiunge un giorno.
        salti = np.concatenate([[0], np.cumsum(np.diff(tempi) < -giorno // 2)])
        tempi = tempi + salti * giorno
    return tempi


def _tempi_numerici(testi: list[str], formato: FormatoTempo, decimale: str) -> np.ndarray:
    fattore = _NS_PER_UNITA[formato]
    if all(re.fullmatch(r"[+-]?\d+", t) for t in testi):  # interi: niente float, niente perdita di cifre
        return np.array([int(t) * fattore for t in testi], dtype=np.int64)
    return np.rint(_numeri(testi, decimale) * fattore).astype(np.int64)


@dataclass(frozen=True)
class Letti:
    tempi_ns: np.ndarray
    valori: np.ndarray
    righe_scartate: int
    prima_scartata: int | None


def leggi_colonne(percorso: Path, mappa: MappaCSV) -> Letti:
    """Tempi (ns, orologio del file) e valori (SI) secondo la mappa."""
    divise = _dividi(_righe(percorso, mappa.codifica), mappa.separatore)
    if mappa.riga_intestazione >= len(divise):
        raise ValueError("il file è più corto della riga d'intestazione indicata")
    intestazione = divise[mappa.riga_intestazione]
    richieste = [c.colonna for c in mappa.canali] + ([mappa.colonna_tempo] if mappa.colonna_tempo else [])
    mancanti = [c for c in richieste if c not in intestazione]
    if mancanti:
        raise ValueError(f"colonne non trovate nel file: {', '.join(mancanti)}")
    indici = {c: intestazione.index(c) for c in richieste}
    buone, scartate, prima_scartata = [], 0, None
    for numero, riga in enumerate(divise[mappa.riga_intestazione + 1 :], start=mappa.riga_intestazione + 2):
        if not any(riga):
            continue
        tempo = (
            riga[indici[mappa.colonna_tempo]]
            if mappa.colonna_tempo and indici[mappa.colonna_tempo] < len(riga)
            else ""
        )
        if len(riga) < len(intestazione) or (mappa.colonna_tempo and not _sembra_dato(tempo)):
            scartate += 1
            prima_scartata = prima_scartata or numero
            continue
        buone.append(riga)
    if not buone:
        raise ValueError("nessuna riga di dati riconosciuta")
    if mappa.colonna_tempo is None:
        if not mappa.frequenza_hz:
            raise ValueError("senza colonna del tempo serve la frequenza nominale")
        tempi = np.rint(np.arange(len(buone)) * (1e9 / mappa.frequenza_hz)).astype(np.int64)
    else:
        testi = [r[indici[mappa.colonna_tempo]] for r in buone]
        numerico = mappa.formato_tempo in _NS_PER_UNITA
        try:
            tempi = (
                _tempi_numerici(testi, mappa.formato_tempo, mappa.decimale)
                if numerico
                else _tempi_testo(testi, mappa.formato_tempo)
            )
        except ValueError as errore:
            raise ValueError(
                f"tempo non leggibile come {mappa.formato_tempo}: per esempio {testi[0]!r}"
            ) from errore
    valori = np.empty((len(buone), len(mappa.canali)))
    for j, canale in enumerate(mappa.canali):
        if canale.unita_file not in UNITA:
            raise ValueError(f"unità sconosciuta per {canale.colonna}: {canale.unita_file!r}")
        valori[:, j] = (
            _numeri([r[indici[canale.colonna]] for r in buone], mappa.decimale) * UNITA[canale.unita_file][2]
        )
    indietro = np.flatnonzero(np.diff(tempi) < 0)
    if len(indietro):
        raise ValueError(
            f"il tempo torna indietro dopo il campione {indietro[0] + 1} ({testi[indietro[0]]} → "
            f"{testi[indietro[0] + 1]}): il file va controllato"
        )
    return Letti(tempi, valori, scartate, prima_scartata)


# --------------------------------------------------------------------------- import


@dataclass(frozen=True)
class RisultatoSegnale:
    sorgente: Sorgente
    avvisi: tuple[str, ...]


def importa_segnale(percorso: Path, mappa: MappaCSV, id_sorgente: str = "segnale") -> RisultatoSegnale:
    percorso = Path(percorso).expanduser().resolve()
    if not mappa.canali:
        raise ValueError("scegli almeno un canale")
    letti = leggi_colonne(percorso, mappa)
    canali = tuple(
        Canale(c.nome, UNITA[c.unita_file][0], UNITA[c.unita_file][1], c.asse) for c in mappa.canali
    )
    origine = OrigineTimestamp.RICOSTRUITO if mappa.colonna_tempo is None else mappa.origine_timestamp
    traccia = TracciaSegnale("segnale", letti.tempi_ns, letti.valori, canali, origine, mappa.frequenza_hz)
    avvisi = _avvisi(traccia, letti, mappa)
    orologio = (
        f"ricostruito: campione × 1/{mappa.frequenza_hz:g} s"
        if mappa.colonna_tempo is None
        else f"colonna «{mappa.colonna_tempo}», {mappa.formato_tempo}, tempo del {origine}"
    )
    metadati = {}
    if (frequenza := traccia.frequenza_misurata_hz) is not None:
        metadati["frequenza_misurata_hz"] = Valore(
            frequenza, Provenienza.MISURATO_AUTOMATICO, "mediana degli intervalli"
        )
    sorgente = Sorgente(
        id_sorgente, percorso, "segnale", calcola_impronta(percorso), orologio, (traccia,),
        dispositivo=Valore(mappa.dispositivo, Provenienza.DICHIARATO) if mappa.dispositivo else None,
        metadati=metadati, importazione={"importatore": IMPORTATORE, "mappa": mappa.in_dict()},
    )  # fmt: skip
    return RisultatoSegnale(sorgente, tuple(avvisi))


_COLONNE_TXT_WITMOTION = {"AccX(g)", "AccY(g)", "AccZ(g)", "AsX(°/s)", "AsY(°/s)", "AsZ(°/s)", "AngleX(°)"}


def _avvisi(traccia: TracciaSegnale, letti: Letti, mappa: MappaCSV) -> list[str]:
    avvisi = []
    if mappa.colonna_tempo == "time" and _COLONNE_TXT_WITMOTION & {c.colonna for c in mappa.canali}:
        # Verificato su un WT901BLE67: ogni riga ha AccX del pacchetto appena ricevuto e gli altri
        # canali di quello prima; magnetometro e quaternione sono ripetuti fino alla lettura dopo.
        avvisi.append(
            "file .txt dell'app WitMotion: in ogni riga AccX è di un pacchetto più recente degli altri "
            "canali, e magnetometro e quaternione sono ripetuti tra una lettura e l'altra. Importa il "
            ".wplay della stessa cartella"
        )
    if letti.righe_scartate:
        avvisi.append(
            f"{letti.righe_scartate} righe non riconosciute e saltate (la prima è la {letti.prima_scartata})"
        )
    intervalli = np.diff(traccia.tempi_ns)
    doppi = int(np.sum(intervalli == 0))
    if doppi:
        avvisi.append(
            f"{doppi} campioni con lo stesso tempo del precedente"
            + (
                ": tipico del tempo di ricezione, i dati arrivano a gruppi"
                if traccia.origine_timestamp is OrigineTimestamp.RICEZIONE
                else ""
            )
        )
    frequenza = traccia.frequenza_misurata_hz
    if frequenza is not None and len(intervalli):
        buchi = traccia.buchi_ns()
        if len(buchi):
            avvisi.append(
                f"{len(buchi)} buchi nel segnale, il più lungo di {buchi.max() / 1e6:.0f} ms: campioni persi"
            )
        if mappa.frequenza_hz and abs(frequenza / mappa.frequenza_hz - 1) > 0.02:
            avvisi.append(
                f"frequenza misurata {frequenza:.1f} Hz invece dei {mappa.frequenza_hz:g} Hz dichiarati"
            )
    for j, canale in enumerate(traccia.canali):
        mancanti = int(np.isnan(traccia.valori[:, j]).sum())
        if mancanti:
            avvisi.append(f"{canale.nome}: {mancanti} valori mancanti (restano mancanti)")
    return avvisi


def rileggi_segnale(sorgente: Sorgente, percorso: Path | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Tempi e valori di una sorgente importata, dal file e con la sua mappa (per riaprire la sessione)."""
    if sorgente.importazione.get("importatore") != IMPORTATORE:
        raise ValueError(
            f"{sorgente.id}: importatore sconosciuto {sorgente.importazione.get('importatore')!r}"
        )
    letti = leggi_colonne(percorso or sorgente.percorso, MappaCSV.da_dict(sorgente.importazione["mappa"]))
    return letti.tempi_ns, letti.valori


# --------------------------------------------------------------------------- profili


def cartella_profili() -> Path:
    return platformdirs.user_config_path("tva", appauthor=False) / "profili-segnali"


def _file_profilo(nome: str, cartella: Path | None) -> Path:
    semplice = re.sub(r"[^a-z0-9]+", "-", nome.lower()).strip("-")
    if not semplice:
        raise ValueError("serve un nome per il profilo")
    return Path(cartella or cartella_profili()) / f"{semplice}.json"


def salva_profilo(nome: str, mappa: MappaCSV, cartella: Path | None = None) -> Path:
    """Un profilo è la mappa di un dispositivo, da riusare per i suoi file. Niente dati personali."""
    percorso = _file_profilo(nome, cartella)
    percorso.parent.mkdir(parents=True, exist_ok=True)
    percorso.write_text(
        json.dumps({"nome": nome, "mappa": mappa.in_dict()}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return percorso


def elenca_profili(cartella: Path | None = None) -> dict[str, MappaCSV]:
    cartella = Path(cartella or cartella_profili())
    profili = {}
    for percorso in sorted(cartella.glob("*.json")) if cartella.is_dir() else []:
        try:
            dati = json.loads(percorso.read_text(encoding="utf-8"))
            profili[dati["nome"]] = MappaCSV.da_dict(dati["mappa"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return profili


def adatta_profilo(profilo: MappaCSV, anteprima: Anteprima) -> MappaCSV:
    """Il profilo applicato a un file nuovo: formato del testo dal file, colonne dal profilo."""
    return replace(
        profilo, separatore=anteprima.separatore, decimale=anteprima.decimale,
        riga_intestazione=anteprima.riga_intestazione, codifica=anteprima.codifica,
    )  # fmt: skip
