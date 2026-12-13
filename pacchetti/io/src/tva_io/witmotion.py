"""Registrazioni dell'app WitMotion (.wplay) dei sensori BLE 5.0, come il WT901BLE67 (sessione 02, §16).

L'app salva in WitMotionRecord/<data>/<ora>/ due file: un .txt con una riga per pacchetto di dati
e il .wplay, la registrazione grezza di quello che è passato via Bluetooth. Il .wplay è migliore:
- i valori sono gli interi del sensore, senza gli arrotondamenti del .txt (0,001 g invece di
  0,0005 g, 0,01° invece di 0,005°);
- ogni pacchetto ha il suo tempo di ricezione, anche le letture dei registri. Nel .txt
  magnetometro, quaternione e temperatura, che l'app legge circa due volte al secondo, sono
  ripetuti in ogni riga fino alla lettura successiva: sembrano misurati a ogni campione e non lo sono.

Struttura, verificata su un WT901BLE67 con firmware 10080.1.22:
- un'intestazione di testo ("ADDR:…,VersionNumber:…"), poi "\\r\\n$\\r\\n";
- i record: "$", tempo di ricezione (uint64, ms dal 1970 UTC, little endian), verso (1 ricevuto,
  2 inviato), lunghezza (uint32), i byte, "$\\r\\n". All'ultimo può mancare la chiusura, se la
  registrazione si è interrotta;
- un record ricevuto può contenere più pacchetti da 20 byte arrivati insieme (per esempio una
  risposta di registro e un pacchetto di dati): hanno lo stesso tempo di ricezione;
- ricevuti 0x55 0x61: accelerazione, velocità angolare e angoli, 9 int16 (±16 g, ±2000 °/s, ±180°).
  Con un'altra uscita impostata nel sensore i primi sei campi sono altro: in una registrazione vera
  l'app li ha scritti come spostamento e velocità ("Trajectory", "Speed"), con accelerazione e
  velocità angolare a zero. Il pacchetto non dice quale uscita porta: lo si riconosce dal modulo
  dell'accelerazione, che nella mediana di una registrazione sta vicino a 1 g;
- ricevuti 0x55 0x71: risposta alla lettura di un registro, 8 int16 dal registro indicato;
- inviati FF AA 27 rr 00: lettura del registro rr (0x3A magnetometro, 0x51 quaternione, 0x40
  temperatura, 0x64 batteria).
Altri modelli WitMotion (protocollo seriale a pacchetti 0x51-0x59) non sono ancora verificati:
i loro pacchetti si contano come non riconosciuti.
"""

from __future__ import annotations

import math
import re
import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from tva_core import Canale, OrigineTimestamp, Provenienza, Sorgente, TracciaSegnale, Valore
from tva_io.impronta import calcola_impronta
from tva_io.segnali import G0, RisultatoSegnale

IMPORTATORE_WITMOTION = "witmotion-wplay"
FREQUENZA_MINIMA_PASSI_HZ = 100.0
"""Sotto questa frequenza contatti e stacchi (80-120 ms di appoggio) non si vedono nel segnale."""

_CHIUSURA_INTESTAZIONE = b"\r\n$\r\n"
_TESTA_RECORD = struct.Struct("<QBI")
_DATI = b"\x55\x61"
_REGISTRO = b"\x55\x71"
REGISTRO_TEMPERATURA = 0x40
MODULO_PLAUSIBILE_G = (0.5, 3.0)
"""Mediana del modulo dell'accelerazione in una registrazione (a riposo 1 g, in corsa poco di più).
Fuori da qui i pacchetti non portano accelerazioni: il sensore è impostato su un'altra uscita."""

CANALI = (
    Canale("acc x", "accelerazione", "m/s²", "x"),
    Canale("acc y", "accelerazione", "m/s²", "y"),
    Canale("acc z", "accelerazione", "m/s²", "z"),
    Canale("giro x", "velocità angolare", "rad/s", "x"),
    Canale("giro y", "velocità angolare", "rad/s", "y"),
    Canale("giro z", "velocità angolare", "rad/s", "z"),
    Canale("angolo x", "angolo", "rad", "x"),
    Canale("angolo y", "angolo", "rad", "y"),
    Canale("angolo z", "angolo", "rad", "z"),
)
_FATTORI = np.array([16 * G0 / 32768] * 3 + [2000 * math.pi / 180 / 32768] * 3 + [math.pi / 32768] * 3)
"""Dagli interi del pacchetto 0x61 al Sistema Internazionale."""
_NOMI_REGISTRI = {0x3A: "magnetometro", 0x51: "quaternione", 0x40: "temperatura", 0x64: "batteria"}


@dataclass(frozen=True)
class RecordWplay:
    tempo_ms: int
    ricevuto: bool
    dati: bytes


@dataclass(frozen=True)
class RegistrazioneWplay:
    intestazione: str
    record: tuple[RecordWplay, ...]
    chiusura_mancante: bool
    """L'ultimo record è completo ma senza "$\\r\\n": registrazione interrotta."""
    byte_scartati: int
    """Byte finali che non formano un record completo."""

    @property
    def firmware(self) -> str | None:
        trovato = re.search(r"VersionNumber:([\w.]+)", self.intestazione)
        return trovato[1] if trovato else None


def leggi_wplay(percorso: Path) -> RegistrazioneWplay:
    dati = Path(percorso).read_bytes()
    intestazione, trovata, resto = dati.partition(_CHIUSURA_INTESTAZIONE)
    if not trovata or not resto.startswith(b"$"):
        raise ValueError("non è una registrazione .wplay dell'app WitMotion")
    record, i, chiusura_mancante = [], 0, False
    while i + 1 + _TESTA_RECORD.size <= len(resto) and resto[i : i + 1] == b"$":
        tempo_ms, verso, lunghezza = _TESTA_RECORD.unpack_from(resto, i + 1)
        inizio = i + 1 + _TESTA_RECORD.size
        fine = inizio + lunghezza
        if fine > len(resto) or verso not in (1, 2):
            break
        chiusura = resto[fine : fine + 3]
        if chiusura != b"$\r\n":
            if fine != len(resto):
                break  # un record rovinato: da qui in poi non ci si fida
            chiusura_mancante = True
        record.append(RecordWplay(tempo_ms, verso == 1, resto[inizio:fine]))
        i = fine + len(chiusura)
    if not record:
        raise ValueError("nessun pacchetto nella registrazione")
    return RegistrazioneWplay(
        intestazione.decode("latin-1").strip(), tuple(record), chiusura_mancante, len(resto) - i
    )


@dataclass(frozen=True)
class DatiWitMotion:
    tempi_ns: np.ndarray
    valori: np.ndarray
    """Campioni × 9 canali (CANALI), nel Sistema Internazionale."""
    registri: dict[int, list[tuple[int, tuple[int, ...]]]]
    """Letture dei registri: primo registro → (tempo ms, 8 interi) di ogni risposta."""
    non_riconosciuti: int


LUNGHEZZA_PACCHETTO = 20


def dati_witmotion(registrazione: RegistrazioneWplay) -> DatiWitMotion:
    tempi, grezzi, registri, non_riconosciuti = [], [], {}, 0
    for record in registrazione.record:
        if not record.ricevuto:
            continue
        for inizio in range(0, len(record.dati), LUNGHEZZA_PACCHETTO):
            pacchetto = record.dati[inizio : inizio + LUNGHEZZA_PACCHETTO]
            if len(pacchetto) == LUNGHEZZA_PACCHETTO and pacchetto[:2] == _DATI:
                tempi.append(record.tempo_ms)
                grezzi.append(struct.unpack_from("<9h", pacchetto, 2))
            elif len(pacchetto) == LUNGHEZZA_PACCHETTO and pacchetto[:2] == _REGISTRO:
                valori = struct.unpack_from("<8h", pacchetto, 4)
                registri.setdefault(pacchetto[2], []).append((record.tempo_ms, valori))
            else:
                non_riconosciuti += 1
                break  # fuori passo: il resto del record non si sa dividere
    tempi_ns = np.array(tempi, dtype=np.int64) * 1_000_000
    valori = np.array(grezzi, dtype=np.float64).reshape(-1, 9) * _FATTORI
    return DatiWitMotion(tempi_ns, valori, registri, non_riconosciuti)


def _dispositivo(percorso: Path) -> str:
    """Dal nome del file, per esempio "WT901BLE67(AA_BB_CC_DD_EE_01).wplay"."""
    trovato = re.fullmatch(r"(?P<modello>[^(]+)\((?P<indirizzo>[0-9A-Fa-f_]+)\)", percorso.stem)
    if trovato is None:
        return "WitMotion"
    return f"WitMotion {trovato['modello']} ({trovato['indirizzo'].replace('_', ':')})"


def _avvisi(registrazione: RegistrazioneWplay, dati: DatiWitMotion, traccia: TracciaSegnale) -> list[str]:
    avvisi = []
    frequenza = traccia.frequenza_misurata_hz
    intervalli = np.diff(dati.tempi_ns) / 1e6
    if frequenza is not None and frequenza < FREQUENZA_MINIMA_PASSI_HZ:
        avvisi.append(
            f"frequenza {frequenza:.0f} Hz: non basta per contatti e stacchi (servono almeno "
            f"{FREQUENZA_MINIMA_PASSI_HZ:.0f} Hz, meglio 200). Alzala nell'app WitMotion prima di registrare"
        )
    if len(intervalli) >= 10 and frequenza:
        basso, alto = np.percentile(intervalli, [10, 90])
        periodo = 1000 / frequenza
        if alto - basso > 0.5 * periodo:
            avvisi.append(
                f"pacchetti ricevuti a gruppi: intervalli tra {basso:.0f} e {alto:.0f} ms (10°-90° "
                f"percentile) per un periodo di {periodo:.0f} ms. Il tempo è quello di ricezione del telefono"
            )
    buchi = traccia.buchi_ns() / 1e6
    if len(buchi) and frequenza:
        persi = round(float(np.sum(buchi)) * frequenza / 1000 - len(buchi))
        avvisi.append(
            f"{len(buchi)} buchi, il più lungo di {buchi.max():.0f} ms: circa {persi} pacchetti persi"
        )
    doppi = int(np.sum(intervalli == 0))
    if doppi:
        avvisi.append(f"{doppi} pacchetti con lo stesso tempo di ricezione del precedente")
    letture = [
        f"{_NOMI_REGISTRI.get(r, f'registro 0x{r:02X}')} ({len(v)})" for r, v in sorted(dati.registri.items())
    ]
    if letture:
        avvisi.append("registri letti a parte dall'app, non importati come segnale: " + ", ".join(letture))
    if registrazione.chiusura_mancante:
        avvisi.append("l'ultimo pacchetto non ha la chiusura (registrazione interrotta): letto lo stesso")
    if registrazione.byte_scartati:
        avvisi.append(f"{registrazione.byte_scartati} byte finali non leggibili, scartati")
    if dati.non_riconosciuti:
        avvisi.append(f"{dati.non_riconosciuti} pacchetti non riconosciuti (modello non ancora verificato?)")
    return avvisi


def _leggi(percorso: Path) -> tuple[RegistrazioneWplay, DatiWitMotion, TracciaSegnale]:
    registrazione = leggi_wplay(percorso)
    dati = dati_witmotion(registrazione)
    if not len(dati.tempi_ns):
        raise ValueError("nessun pacchetto di accelerazione e velocità angolare (0x55 0x61)")
    modulo_g = float(np.median(np.linalg.norm(dati.valori[:, :3], axis=1))) / G0
    if not MODULO_PLAUSIBILE_G[0] <= modulo_g <= MODULO_PLAUSIBILE_G[1]:
        raise ValueError(
            f"i pacchetti non contengono accelerazioni: il loro modulo mediano sarebbe {modulo_g:.1f} g, "
            "mentre a riposo o in corsa sta vicino a 1 g. Il sensore è impostato su un'altra uscita (per "
            "esempio spostamento e velocità, «Trajectory» e «Speed» nel .txt): rimettila su accelerazione, "
            "velocità angolare e angoli"
        )
    if np.any(np.diff(dati.tempi_ns) < 0):
        raise ValueError("il tempo di ricezione torna indietro: il file va controllato")
    traccia = TracciaSegnale("segnale", dati.tempi_ns, dati.valori, CANALI, OrigineTimestamp.RICEZIONE)
    return registrazione, dati, traccia


def importa_wplay(percorso: Path, id_sorgente: str = "segnale") -> RisultatoSegnale:
    percorso = Path(percorso).expanduser().resolve()
    registrazione, dati, traccia = _leggi(percorso)
    metadati: dict[str, Valore] = {}
    if (frequenza := traccia.frequenza_misurata_hz) is not None:
        metadati["frequenza_misurata_hz"] = Valore(
            frequenza, Provenienza.MISURATO_AUTOMATICO, "mediana degli intervalli di ricezione"
        )
    if registrazione.firmware:
        metadati["firmware"] = Valore(
            registrazione.firmware, Provenienza.DICHIARATO, "intestazione del .wplay"
        )
    # La temperatura arriva con ogni lettura che comprende il registro 0x40 (anche quella del
    # magnetometro, da 0x3A a 0x41): vale l'ultima.
    letture = [
        (tempo, valori[REGISTRO_TEMPERATURA - primo])
        for primo, risposte in dati.registri.items()
        if primo <= REGISTRO_TEMPERATURA < primo + 8
        for tempo, valori in risposte
    ]
    if letture:
        metadati["temperatura_c"] = Valore(
            max(letture)[1] / 100, Provenienza.MISURATO_AUTOMATICO, "registro 0x40, ultima lettura"
        )
    sorgente = Sorgente(
        id_sorgente, percorso, "segnale", calcola_impronta(percorso),
        "tempo di ricezione del telefono per ogni pacchetto (ms, UTC)", (traccia,),
        dispositivo=Valore(_dispositivo(percorso), Provenienza.DICHIARATO, "nome del file"),
        metadati=metadati, importazione={"importatore": IMPORTATORE_WITMOTION},
    )  # fmt: skip
    return RisultatoSegnale(sorgente, tuple(_avvisi(registrazione, dati, traccia)))


def rileggi_wplay(sorgente: Sorgente, percorso: Path | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Tempi e valori dal file, per riaprire la sessione."""
    _, _, traccia = _leggi(Path(percorso or sorgente.percorso))
    return traccia.tempi_ns, traccia.valori
