"""Registrazioni dell'app Tekna-Cam Lab: video ad alta frequenza e IMU WitMotion sullo stesso orologio.

Per ogni prova l'app salva il video (.mp4), un .json con i tempi della camera e dei sensori, e un
CSV per ogni IMU (`<prova>_imu_<posizione>.csv`, colonne t_ns, ax_g…gz_dps, roll_deg…yaw_deg).
I tempi dei campioni sono quelli di **ricezione** sul telefono, sull'orologio dei timestamp dei
frame (`elapsedRealtimeNanos`): il video e i sensori si allineano senza eventi comuni.

Verificato sulle prove del 9 ottobre 2026 (app 0.2.0-lab, 480 fps in modalità MTK_SMVR, quattro
WT901BLE67 a 200 Hz):
- **lo zero del video è la prima richiesta della camera** (`first_request_sensor_timestamp_ns`),
  non il "primo frame" del .json: la richiesta che l'app conta come persa all'inizio è nel file.
  Dove i tempi del file e della camera tornano, coincidono entro 0,1 ms; altrimenti lo scarto
  (fino a 16 ms nelle prove) diventa incertezza, con un avviso;
- **i campioni arrivano a gruppi di 8**, con lo stesso tempo di ricezione e ritardi variabili di
  decine di ms. I tempi veri si ricostruiscono con l'orologio del sensore (`tva_core.orologio_imu`):
  gli angoli dicono quali campioni sono contigui, gli arrivi danno il periodo e la collocazione;
- **resta un ritardo**, diverso da sensore a sensore (misurato su contatti e stacchi segnati nel video,
  con l'orologio corretto il 13 ottobre: 44 ms il piede sinistro, 176 ms il destro che perdeva il 44%
  dei campioni e aveva la coda del Bluetooth piena). Si toglie allineando ogni sensore sul video;
- con tre sensori sullo stesso telefono se ne perdono molti (frequenza effettiva 110-199 Hz,
  buchi fino a 1,3 s);
- un sensore che non trasmette lascia nel CSV i dati di una connessione vecchia: si riconosce
  perché i tempi sono lontani dal video, e si scarta;
- i nomi dei file nel .json possono non coincidere con quelli veri (file rinominati): i CSV si
  cercano accanto al .json, dalla prova e dalla posizione.

Dalla versione del 13 ottobre 2026 (codice dell'app, specifica `docs/sequenza-via.md` v0.5 del Lab):
- `start`: il via dato dall'app, con l'istante in cui il suono esce davvero (`t0_ns`, timestamp di
  AudioTrack sull'orologio dei frame; la latenza dell'altoparlante USB non è ancora tarata) e le fasi;
- `trial`: configurazione (D via dall'app, E registrazione libera), prova annullata, layout delle
  fotocellule scelto (distanze; `connected: false`: i passaggi non si registrano ancora);
- per ogni IMU, `delay_calibration`: il ritardo misurato battendo il sensore contro il telefono (arrivo
  del colpo meno il timestamp dell'accelerometro del telefono), in mediana su più colpi;
- sacro e dorso a 50 Hz, i piedi a 200 Hz;
- «primo frame» e «prima richiesta» coincidono: lo zero del video è quello di sempre.

Dalla versione del 15 ottobre 2026:
- `delay_calibration.rebuilt_median_ms`: gli stessi colpi misurati sull'orologio ricostruito dall'app con lo
  stesso algoritmo di `tva_core.orologio_imu` (porta in Kotlin, stessi numeri su un file vero): il ritardo
  che resta sui tempi ricostruiti, da usare così com'è (prima andava corretto con arrivo meno ricostruito,
  che varia da prova a prova). `median_ms` resta quello sugli arrivi;
- `format: "k3iron.tekna.prova"`, `files[]` (ruolo e nome), `trial.setup` (la configurazione dell'app:
  camera, IMU, fotocellule, via) e `gates` (passaggi delle fotocellule collegate all'app): non ancora letti;
- prove senza video (solo IMU o fotocellule): stesso .json senza i campi della camera, non ancora lette.

Tekna Dok (fork di Tekna-Cam Lab per altri allenatori, dal 15 ottobre 2026): stesso file della prova
con `"app": "Tekna Dok"` e `format: "k3iron.tekna.prova"`; si riconosce come quelle del Lab. Ogni flusso
dichiara anche `driver`, `placement`, `clock` e `channels` (grandezza, unità, asse): per ora si leggono i
CSV dei WitMotion come sempre (stesse colonne), i canali serviranno per gli altri sensori.
"""

from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass, field, replace
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np

from tva_core import Canale, OrigineTimestamp, Provenienza, Sorgente, TracciaSegnale, Valore
from tva_core.orologio_imu import OrologioImu, ricostruisci_orologio
from tva_io.impronta import calcola_impronta
from tva_io.segnali import G0, RisultatoSegnale

IMPORTATORE_LAB = "tekna-cam-lab"
NOME_APP = "Tekna-Cam Lab"
APP_RICONOSCIUTE = (NOME_APP, "Tekna Dok")
"""Le app che scrivono il file della prova: Tekna-Cam Lab e il suo fork Tekna Dok."""
FORMATO_PROVA = "k3iron.tekna.prova"
COLONNE = ("t_ns", "ax_g", "ay_g", "az_g", "gx_dps", "gy_dps", "gz_dps", "roll_deg", "pitch_deg", "yaw_deg")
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
_FATTORI = np.array([G0] * 3 + [math.pi / 180] * 6)
RITARDO_RICEZIONE_NS = 200_000_000
"""Incertezza dichiarata dell'allineamento dallo stesso orologio. Il segnale compare in ritardo: sulla
prova del 9 ottobre 2026 con contatti e stacchi segnati sul video, gli IMU dei piedi seguivano il video
di 44 ms (sinistro) e 176 ms (destro, che perdeva il 44% dei campioni). Dagli arrivi non si vede: con la
coda del Bluetooth piena anche i campioni arrivati prima hanno quel ritardo. Ogni sensore va allineato
su eventi visti nel video (appoggi dagli IMU, o a mano)."""
LONTANO_DAL_VIDEO_S = 10.0
"""Un flusso senza campioni entro 10 s dal video non trasmetteva durante la prova."""
SCARTO_TOLLERATO_NS = 1_000_000


@dataclass(frozen=True)
class RitardoCalibrato:
    """Il ritardo di un IMU misurato dall'app battendolo contro il telefono: arrivo del colpo meno il
    timestamp dell'accelerometro del telefono (che non passa dal Bluetooth)."""

    mediana_ms: float
    dispersione_ms: float | None
    """Massimo meno minimo sui colpi; None con un colpo solo."""
    colpi: int
    data: str
    ricostruito_ms: float | None = None
    """Gli stessi colpi sull'orologio ricostruito (app dal 15 ottobre 2026): il ritardo dei tempi ricostruiti,
    senza correzioni. None nelle calibrazioni precedenti."""
    dispersione_ricostruito_ms: float | None = None


@dataclass(frozen=True)
class FlussoLab:
    chiave: str
    nome: str
    posizione: str
    file: Path
    nominale_hz: float
    metadati: dict[str, Any] = field(default_factory=dict)
    stato: str = ""
    ritardo_calibrato: RitardoCalibrato | None = None


@dataclass(frozen=True)
class ViaLab:
    """Il via dato dall'app: l'istante del suono sull'orologio dei frame, e le fasi prima."""

    t0_ns: int
    fonte: str
    incertezza: str
    fasi: tuple[tuple[str, int | None], ...]
    """(fase, istante in cui il suono è uscito, ns sull'orologio dei frame)."""
    pausa_ms: float | None


@dataclass(frozen=True)
class PorteLab:
    """Il layout delle fotocellule scelto nell'app: dove stanno, non i passaggi."""

    nome: str
    distanze_m: tuple[float, ...]
    modo: str
    collegate: bool


@dataclass(frozen=True)
class RegistrazioneLab:
    percorso: Path
    video: Path
    t0_video_ns: int
    """Tempo, sull'orologio dei sensori, del primo frame del file video."""
    sigma_video_ns: float
    """Quanto è incerto t0_video_ns: dai tempi del file e della camera che non tornano."""
    durata_video_s: float
    flussi: tuple[FlussoLab, ...]
    avvisi: tuple[str, ...]
    versione_app: str = ""
    via: ViaLab | None = None
    configurazione: str = ""
    """Spec. §0 del Lab: D via dall'app, E registrazione libera (A, B, C con le fotocellule)."""
    annullata: bool = False
    porte: PorteLab | None = None
    app: str = NOME_APP
    """L'app che ha scritto la prova (Tekna-Cam Lab o Tekna Dok)."""


def e_registrazione_lab(percorso: Path) -> bool:
    """Un .json di Tekna-Cam Lab o Tekna Dok (non un file di sessione .tva.json)."""
    percorso = Path(percorso)
    if percorso.suffix.lower() != ".json" or percorso.name.endswith(".tva.json") or not percorso.is_file():
        return False
    try:
        dati = json.loads(percorso.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return (
        isinstance(dati, dict)
        and (dati.get("app") in APP_RICONOSCIUTE or dati.get("format") == FORMATO_PROVA)
        and "timing" in dati
    )


def registrazione_accanto(video: Path) -> Path | None:
    """Il .json di Tekna-Cam Lab accanto al video, se c'è."""
    candidato = Path(video).with_suffix(".json")
    return candidato if e_registrazione_lab(candidato) else None


def _posizione(file: str) -> str:
    return Path(file).stem.split("_imu_")[-1]


def _cerca_csv(json_path: Path, file: str) -> Path:
    """Accanto al .json, dalla prova e dalla posizione; altrimenti il nome scritto nel .json."""
    vicino = json_path.with_name(f"{json_path.stem}_imu_{_posizione(file)}.csv")
    return vicino if vicino.is_file() else json_path.with_name(Path(file).name)


def _zero_del_video(dati: dict, video: Path) -> tuple[int, float, list[str]]:
    """Il tempo del primo frame del file sull'orologio dei sensori, la sua incertezza e gli avvisi."""
    from tva_io.video import leggi_tabella_pts

    tempi = dati["timing"]
    prima = int(tempi.get("first_request_sensor_timestamp_ns") or tempi["first_frame_sensor_timestamp_ns"])
    avvisi = []
    if "first_request_sensor_timestamp_ns" in tempi and tempi.get("first_frame_sensor_timestamp_ns"):
        anticipo = (int(tempi["first_frame_sensor_timestamp_ns"]) - prima) / 1e6
        if abs(anticipo) > 0.5:
            avvisi.append(
                f"lo zero del video è la prima richiesta della camera, {anticipo:.1f} ms prima del "
                "«primo frame» del .json: quella richiesta è nel file"
            )
    ultima = tempi.get("last_request_sensor_timestamp_ns")
    per_richiesta = int(dati.get("capture_mode", {}).get("frames_per_request") or 1)
    sigma = 0.1e6
    if ultima and video.is_file():
        tabella = leggi_tabella_pts(video)
        pts = tabella.pts.astype(np.int64)
        tempi_file = pts * tabella.time_base.numerator * 10**9 // tabella.time_base.denominator
        if len(tempi_file) > 1:
            periodo = (tempi_file[-1] - tempi_file[0]) / (len(tempi_file) - 1)
            richieste = (int(ultima) - prima) / (per_richiesta * periodo)
            scarto = abs(richieste - round(richieste)) * per_richiesta * periodo
            if scarto > SCARTO_TOLLERATO_NS:
                sigma = scarto
                avvisi.append(
                    "i tempi del file video e l'orologio della camera non tornano: fino a "
                    f"{scarto / 1e6:.0f} ms di scarto nell'allineamento dei sensori. Verificalo con un "
                    "evento (impatto, appoggio)"
                )
    return prima, sigma, avvisi


def leggi_registrazione_lab(percorso: Path) -> RegistrazioneLab:
    percorso = Path(percorso).expanduser().resolve()
    if not e_registrazione_lab(percorso):
        raise ValueError(f"{percorso.name} non è una registrazione di {NOME_APP}")
    dati = json.loads(percorso.read_text(encoding="utf-8"))
    if not dati.get("video_file"):
        raise ValueError(f"{percorso.name} è una prova senza video: Tekna Lab non le legge ancora")
    video = percorso.with_suffix(".mp4")
    if not video.is_file():
        video = percorso.with_name(Path(dati.get("video_file", "")).name)
    if not video.is_file():
        raise ValueError(f"video della registrazione non trovato accanto a {percorso.name}")
    t0, sigma, avvisi = _zero_del_video(dati, video)
    flussi = []
    for flusso in (dati.get("sensors") or {}).get("streams", []):
        metadati = flusso.get("metadata", {})
        flussi.append(
            FlussoLab(
                flusso.get("key", ""), flusso.get("name", _posizione(flusso["file"])),
                _posizione(flusso["file"]),
                _cerca_csv(percorso, flusso["file"]),
                float(flusso.get("nominal_hz") or metadati.get("target_hz") or 0), metadati,
                flusso.get("status_at_end", ""), _ritardo_calibrato(flusso.get("delay_calibration")),
            )
        )  # fmt: skip
    durata = float((dati.get("file_analysis") or {}).get("span_s") or 0.0)
    prova = dati.get("trial") or {}
    return RegistrazioneLab(
        percorso, video, t0, sigma, durata, tuple(flussi), tuple(avvisi), str(dati.get("app_version", "")),
        _via(dati.get("start")), str(prova.get("configuration") or ""), bool(prova.get("aborted")),
        _porte(prova.get("gate_layout")), str(dati.get("app") or NOME_APP),
    )  # fmt: skip


def _ritardo_calibrato(dati: dict | None) -> RitardoCalibrato | None:
    if not dati or dati.get("median_ms") is None:
        return None
    dispersione = dati.get("spread_ms")
    ricostruito, dispersione_ricostruito = dati.get("rebuilt_median_ms"), dati.get("rebuilt_spread_ms")
    return RitardoCalibrato(
        float(dati["median_ms"]), None if dispersione is None else float(dispersione),
        int(dati.get("knocks") or 0), str(dati.get("date") or ""),
        None if ricostruito is None else float(ricostruito),
        None if dispersione_ricostruito is None else float(dispersione_ricostruito),
    )  # fmt: skip


def _via(dati: dict | None) -> ViaLab | None:
    """Il via dell'app, se c'è stato: una prova annullata prima del via non ha `t0_ns`."""
    if not dati or dati.get("t0_ns") is None:
        return None
    fasi = tuple(
        (str(f.get("phase", "")), None if f.get("presented_ns") is None else int(f["presented_ns"]))
        for f in dati.get("phases", [])
    )
    pausa = dati.get("pause_ms")
    return ViaLab(
        int(dati["t0_ns"]), str(dati.get("t0_source") or ""), str(dati.get("t0_uncertainty") or ""), fasi,
        None if pausa is None else float(pausa),
    )  # fmt: skip


def _porte(dati: dict | None) -> PorteLab | None:
    if not dati or not dati.get("distances_m"):
        return None
    distanze = tuple(float(d) for d in dati["distances_m"])
    return PorteLab(
        str(dati.get("name") or ""), distanze, str(dati.get("mode") or ""), bool(dati.get("connected"))
    )


# --------------------------------------------------------------------------- flussi IMU


def _leggi_csv(file: Path) -> tuple[np.ndarray, np.ndarray]:
    with Path(file).open(encoding="utf-8", newline="") as aperto:
        lettore = csv.reader(aperto)
        intestazione = [c.strip() for c in next(lettore)]
        if tuple(intestazione[: len(COLONNE)]) != COLONNE:
            raise ValueError(f"colonne inattese in {Path(file).name}: {', '.join(intestazione)}")
        righe = [r for r in lettore if r]
    if not righe:
        raise ValueError(f"{Path(file).name} è vuoto")
    tempi = np.array([int(r[0]) for r in righe], dtype=np.int64)
    valori = np.array([[float(x) for x in r[1 : len(COLONNE)]] for r in righe], dtype=np.float64)
    return tempi, valori


def tempi_dei_campioni(arrivi_ns: np.ndarray, periodo_ns: float) -> np.ndarray:
    """I campioni arrivati insieme (stesso tempo di ricezione) si distribuiscono al periodo nominale,
    l'ultimo all'arrivo. Se un gruppo arriva quasi insieme al successivo (due notifiche nello stesso
    evento di connessione), è più vecchio: finisce un periodo prima del successivo. Si procede a
    ritroso, così i tempi crescono sempre. Il ritardo di ricezione resta: più di così i tempi di
    arrivo non dicono."""
    tempi = arrivi_ns.astype(np.int64).copy()
    inizi = np.concatenate([[0], np.flatnonzero(np.diff(arrivi_ns) != 0) + 1, [len(arrivi_ns)]])
    primo_dopo: float | None = None
    for inizio, fine in reversed(list(pairwise(inizi))):
        ultimo = float(arrivi_ns[inizio])
        if primo_dopo is not None:
            ultimo = min(ultimo, primo_dopo - periodo_ns)
        dietro = np.arange(fine - inizio - 1, -1, -1)
        tempi[inizio:fine] = np.rint(ultimo - dietro * periodo_ns).astype(np.int64)
        primo_dopo = float(tempi[inizio])
    return tempi


def _letti(
    file: Path, periodo_ns: float, periodo_di_riserva_ns: float | None = None
) -> tuple[np.ndarray, OrologioImu, np.ndarray]:
    """Arrivi, orologio del sensore ricostruito (dagli angoli e dagli arrivi) e valori nel SI."""
    arrivi, grezzi = _leggi_csv(file)
    orologio = ricostruisci_orologio(
        arrivi, grezzi[:, 6:9], grezzi[:, 3:6], periodo_ns, periodo_di_riserva_ns
    )
    return arrivi, orologio, grezzi * _FATTORI


def fattore_orologio_della_registrazione(registrazione: RegistrazioneLab) -> float | None:
    """Di quanto il periodo vero degli IMU supera il nominale, in mediana su quelli della prova che
    permettono di misurarlo: è lo stesso modello di sensore, con lo stesso oscillatore (sulle prove del
    9 ottobre 5,04-5,06 ms contro 5,00, 1,008-1,012). Vale anche tra frequenze diverse (piedi a 200 Hz,
    sacro e dorso a 50 Hz): per chi ha tratti troppo corti per misurare il proprio, il periodo di riserva
    è il suo nominale per questo fattore."""
    misurati = []
    for flusso in registrazione.flussi:
        if not flusso.file.is_file() or not flusso.nominale_hz:
            continue
        try:
            _, orologio, _ = _letti(flusso.file, 1e9 / flusso.nominale_hz)
        except (ValueError, OSError):
            continue
        dal_video = (orologio.tempi_ns[-1] - registrazione.t0_video_ns) / 1e9
        if orologio.periodo_misurato and dal_video > -LONTANO_DAL_VIDEO_S:
            misurati.append(orologio.periodo_ns * flusso.nominale_hz / 1e9)
    return float(np.median(misurati)) if misurati else None


def periodo_di_riserva(flusso: FlussoLab, fattore: float | None) -> float | None:
    """Il periodo da usare se il flusso non permette di misurare il proprio: il nominale per il fattore
    dell'orologio della prova."""
    return 1e9 / flusso.nominale_hz * fattore if fattore and flusso.nominale_hz else None


def applica_correzioni(
    tempi_ns: np.ndarray, inizi_tratti: np.ndarray, correzioni: list | None, periodo_ns: float
) -> np.ndarray:
    """I tratti continui spostati di quanto dicono le correzioni ([primo campione, ns], per esempio
    dall'allineamento sul bacino). I tempi restano crescenti: un tratto che finirebbe sopra il precedente
    si ferma un periodo dopo di lui."""
    if not correzioni:
        return tempi_ns
    tempi = tempi_ns.astype(np.float64)
    inizi = np.asarray(inizi_tratti, dtype=np.int64)
    fini = np.concatenate([inizi[1:], [len(tempi)]])
    per_inizio = {int(inizio): float(delta) for inizio, delta in correzioni}
    for inizio, fine in zip(inizi, fini, strict=True):
        tempi[inizio:fine] += per_inizio.get(int(inizio), 0.0)
    for inizio, fine in zip(inizi[1:], fini[1:], strict=True):
        minimo = tempi[inizio - 1] + periodo_ns
        if tempi[inizio] < minimo:
            tempi[inizio:fine] += minimo - tempi[inizio]
    return np.rint(tempi).astype(np.int64)


def importa_flusso_lab(
    registrazione: RegistrazioneLab,
    flusso: FlussoLab,
    id_sorgente: str = "imu",
    periodo_di_riserva_ns: float | None = None,
) -> RisultatoSegnale:
    """Un IMU della registrazione come segnale; ValueError se durante la prova non trasmetteva.

    `periodo_di_riserva_ns` (vedi `periodo_di_riserva`) vale se il flusso non permette di misurare il
    proprio."""
    if not flusso.file.is_file():
        raise ValueError(f"file non trovato: {flusso.file.name}")
    periodo = 1e9 / flusso.nominale_hz if flusso.nominale_hz else 0.0
    arrivi, orologio, valori = _letti(flusso.file, periodo, periodo_di_riserva_ns)
    tempi = orologio.tempi_ns
    dal_video = (arrivi - registrazione.t0_video_ns) / 1e9
    fine_video = registrazione.durata_video_s
    if dal_video[-1] < -LONTANO_DAL_VIDEO_S or dal_video[0] > fine_video + LONTANO_DAL_VIDEO_S:
        minuti = abs(dal_video[0]) / 60
        raise ValueError(
            f"non trasmetteva durante la prova (stato: {flusso.stato or 'sconosciuto'}): il file contiene "
            f"dati di circa {minuti:.0f} minuti {'prima' if dal_video[0] < 0 else 'dopo'}"
        )
    traccia = TracciaSegnale(
        "segnale", tempi, valori, CANALI, OrigineTimestamp.RICEZIONE, flusso.nominale_hz or None
    )
    avvisi = _avvisi(arrivi, valori, flusso, dal_video, fine_video)
    origine = (
        "dagli arrivi"
        if orologio.periodo_misurato
        else "dagli altri sensori della prova: tratti troppo corti per misurarlo"
        if periodo_di_riserva_ns
        else "nominale: tratti troppo corti per misurarlo"
    )
    avvisi.append(
        f"orologio del sensore ricostruito: periodo {orologio.periodo_ns / 1e6:.3f} ms ({origine}), "
        f"{orologio.tratti} tratti continui (il più lungo {orologio.tratto_piu_lungo_s:.1f} s); il ritardo "
        "minimo di ricezione resta nell'allineamento"
    )
    metadati: dict[str, Valore] = {
        # Quanto l'arrivo segue il tempo ricostruito, in mediana: serve a usare il ritardo calibrato
        # dall'app, che è misurato sugli arrivi (sulle prove del 9 ottobre 35-82 ms, mai negativo).
        "arrivo_meno_ricostruito_ms": Valore(
            float(np.median(arrivi - tempi)) / 1e6, Provenienza.MISURATO_AUTOMATICO, "mediana sui campioni"
        )
    }
    if (calibrato := flusso.ritardo_calibrato) is not None:
        metadati["ritardo_calibrato_ms"] = Valore(
            calibrato.mediana_ms, Provenienza.DICHIARATO,
            f"{registrazione.app}: sensore battuto contro il telefono, {calibrato.colpi} colpi"
            + (f", il {calibrato.data}" if calibrato.data else ""),
        )  # fmt: skip
        if calibrato.ricostruito_ms is not None:
            metadati["ritardo_calibrato_ricostruito_ms"] = Valore(
                calibrato.ricostruito_ms,
                Provenienza.DICHIARATO,
                f"{registrazione.app}: gli stessi colpi sull'orologio ricostruito come qui",
            )
    if (frequenza := traccia.frequenza_misurata_hz) is not None:
        metadati["frequenza_misurata_hz"] = Valore(
            frequenza, Provenienza.MISURATO_AUTOMATICO, "retta indice-tempo, senza i buchi"
        )
    for chiave in ("battery_percent", "reconnects", "acc_range_g", "gyro_range_dps"):
        if chiave in flusso.metadati:
            metadati[chiave] = Valore(
                flusso.metadati[chiave], Provenienza.DICHIARATO, f"{registrazione.app}, .json"
            )
    modello = flusso.metadati.get("ble_name", "WitMotion")
    indirizzo = flusso.metadati.get("address", "")
    sorgente = Sorgente(
        id_sorgente, flusso.file.resolve(), "segnale", calcola_impronta(flusso.file),
        "orologio del sensore ricostruito: campioni contigui riconosciuti dagli angoli, a passo costante "
        f"({orologio.periodo_ns / 1e6:.3f} ms), collocati sui tempi di ricezione del telefono "
        "(elapsedRealtime, lo stesso dei frame del video) con il gruppo arrivato prima",
        (traccia,),
        dispositivo=Valore(
            f"{flusso.nome} ({modello}{', ' + indirizzo if indirizzo else ''})", Provenienza.DICHIARATO,
            f"{registrazione.app}, .json",
        ),
        metadati=metadati,
        importazione={
            "importatore": IMPORTATORE_LAB, "periodo_ns": periodo, "posizione": flusso.posizione,
            "periodo_di_riserva_ns": periodo_di_riserva_ns,
        },
    )  # fmt: skip
    return RisultatoSegnale(sorgente, tuple(avvisi))


def tratti_del_flusso(sorgente: Sorgente, percorso: Path | None = None) -> np.ndarray:
    """Il primo campione di ogni tratto continuo dell'orologio ricostruito (per correggerli)."""
    _, orologio, _ = _letti(
        Path(percorso or sorgente.percorso), float(sorgente.importazione["periodo_ns"]),
        sorgente.importazione.get("periodo_di_riserva_ns"),
    )  # fmt: skip
    return orologio.inizi_tratti


def correggi_tratti(sorgente: Sorgente, correzioni: list[tuple[int, int]]) -> Sorgente:
    """La stessa sorgente con i tratti continui spostati ([primo campione, ns], in totale rispetto
    all'orologio ricostruito): le correzioni restano nell'importazione e si riapplicano alla riapertura."""
    importazione = {**sorgente.importazione, "correzioni_tratti": [[int(i), int(d)] for i, d in correzioni]}
    nuova = replace(sorgente, importazione=importazione)
    tempi, valori = rileggi_flusso_lab(nuova)
    vecchia = next(t for t in sorgente.tracce if isinstance(t, TracciaSegnale))
    traccia = TracciaSegnale(
        vecchia.nome, tempi, valori, vecchia.canali, vecchia.origine_timestamp, vecchia.frequenza_nominale_hz
    )
    return replace(nuova, tracce=(traccia,))


def _avvisi(
    arrivi: np.ndarray, valori: np.ndarray, flusso: FlussoLab, dal_video: np.ndarray, fine_video: float
) -> list[str]:
    avvisi = []
    durata = (arrivi[-1] - arrivi[0]) / 1e9
    if flusso.nominale_hz and durata > 0:
        # Tra il primo e l'ultimo arrivo sono arrivati tutti i campioni tranne l'ultimo gruppo.
        ultimo_gruppo = len(arrivi) - int(np.flatnonzero(arrivi == arrivi[-1])[0])
        effettiva = (len(arrivi) - ultimo_gruppo) / durata
        persi = max(0.0, 1 - effettiva / flusso.nominale_hz)
        if persi > 0.02:
            avvisi.append(
                f"{effettiva:.0f} campioni al secondo invece di {flusso.nominale_hz:.0f}: "
                f"circa il {persi * 100:.0f}% perso nella trasmissione"
            )
    inizi = np.flatnonzero(np.diff(arrivi) != 0)
    tra_gruppi = np.diff(arrivi[np.concatenate([[0], inizi + 1])]) / 1e6
    if len(tra_gruppi):
        lunghi = tra_gruppi[tra_gruppi > 3 * max(np.percentile(tra_gruppi, 90), 1)]
        if len(lunghi):
            avvisi.append(f"{len(lunghi)} buchi, il più lungo di {lunghi.max():.0f} ms")
        per_gruppo = len(arrivi) / (len(tra_gruppi) + 1)
        avvisi.append(f"campioni a gruppi di {per_gruppo:.0f} con lo stesso tempo di ricezione")
    saturi = int(np.sum(np.abs(valori[:, :3]) >= 15.99 * G0))
    if saturi:
        avvisi.append(f"{saturi} valori di accelerazione a fondo scala (±16 g)")
    fuori = (dal_video[0] > 0.5, dal_video[-1] < fine_video - 0.5)
    if fuori[0] or fuori[1]:
        avvisi.append("il segnale non copre tutto il video")
    return avvisi


def rileggi_flusso_lab(sorgente: Sorgente, percorso: Path | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Tempi e valori dal CSV, per riaprire la sessione (con le correzioni dei tratti, se ci sono)."""
    periodo = float(sorgente.importazione["periodo_ns"])
    _, orologio, valori = _letti(
        Path(percorso or sorgente.percorso), periodo, sorgente.importazione.get("periodo_di_riserva_ns")
    )
    tempi = applica_correzioni(
        orologio.tempi_ns,
        orologio.inizi_tratti,
        sorgente.importazione.get("correzioni_tratti"),
        orologio.periodo_ns,
    )
    return tempi, valori
