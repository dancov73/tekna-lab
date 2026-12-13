"""Video sintetici con timestamp noti (§13 della sessione 01), per i test e le prove.

- MJPEG in MOV: ogni frame è un keyframe e il time base resta 1/90000, come nei telefoni.
- MPEG-4 in MP4: ha keyframe distanziati (GOP), come i file reali, ma l'encoder accetta al
  massimo un time base di 1/65535: i PTS devono essere multipli di 3 tick a 1/90000.

Ogni frame è diverso dagli altri (un quadrato che si sposta), così si possono confrontare.
"""

from __future__ import annotations

from collections.abc import Callable
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

TB = Fraction(1, 90000)


def immagine_di_prova(indice: int, larghezza: int, altezza: int) -> np.ndarray:
    """Sfondo a gradiente e un quadrato chiaro la cui posizione dipende dall'indice."""
    x = np.linspace(40, 160, larghezza, dtype=np.float32)
    y = np.linspace(0, 60, altezza, dtype=np.float32)[:, None]
    immagine = np.repeat((x + y)[:, :, None], 3, axis=2)
    lato = max(4, altezza // 6)
    x0 = (indice * max(1, larghezza // 40)) % (larghezza - lato)
    y0 = (indice * 3) % (altezza - lato)
    immagine[y0 : y0 + lato, x0 : x0 + lato] = (235, 220, 90)
    return immagine.astype(np.uint8)


def genera_video(
    percorso: Path,
    pts: list[int],
    *,
    codec: str = "mjpeg",
    larghezza: int = 64,
    altezza: int = 48,
    gop: int = 10,
    metadati: dict[str, str] | None = None,
    audio: bool = False,
    rotazione: int | None = None,
    immagini: Callable[[int, int, int], np.ndarray] = immagine_di_prova,
    bit_rate: int | None = None,
) -> Path:
    """`immagini(indice, larghezza, altezza)` dà il frame RGB: per default il quadrato che si sposta."""
    percorso = Path(percorso)
    with av.open(str(percorso), "w", options={"movflags": "use_metadata_tags"}) as contenitore:
        for chiave, valore in (metadati or {}).items():
            contenitore.metadata[chiave] = valore
        video = contenitore.add_stream(codec)
        video.width, video.height = larghezza, altezza
        video.time_base = TB
        if codec == "mjpeg":
            video.pix_fmt = "yuvj420p"
            video.codec_context.time_base = TB
        else:
            if any(p % 3 for p in pts):
                raise ValueError("con MPEG-4 i PTS devono essere multipli di 3 tick")
            video.pix_fmt = "yuv420p"
            video.codec_context.time_base = Fraction(1, 30000)
            video.codec_context.gop_size = gop
            if bit_rate is not None:
                video.codec_context.bit_rate = bit_rate
        if rotazione is not None:
            video.set_display_rotation(rotazione)
        # Tutti gli stream vanno creati prima di scrivere il primo pacchetto.
        suono = contenitore.add_stream("aac", rate=48000, layout="mono") if audio else None

        for indice, p in enumerate(pts):
            frame = av.VideoFrame.from_ndarray(immagini(indice, larghezza, altezza), format="rgb24")
            frame = frame.reformat(format=video.pix_fmt)
            frame.pts, frame.time_base = p, TB
            for pacchetto in video.encode(frame):
                contenitore.mux(pacchetto)
        for pacchetto in video.encode():
            contenitore.mux(pacchetto)

        if suono is not None:
            silenzio = np.zeros((1, 1024), dtype=np.float32)
            for i in range(int(48000 * (pts[-1] - pts[0]) * TB) // 1024 + 1):
                blocco = av.AudioFrame.from_ndarray(silenzio, format="fltp", layout="mono")
                blocco.sample_rate, blocco.pts = 48000, i * 1024
                for pacchetto in suono.encode(blocco):
                    contenitore.mux(pacchetto)
            for pacchetto in suono.encode():
                contenitore.mux(pacchetto)
    return percorso


def genera_wplay(
    percorso: Path,
    tempi_ms: list[int],
    interi: np.ndarray,
    *,
    registri: list[tuple[int, int, tuple[int, ...]]] = (),
    firmware: str = "10080.1.22",
    chiusura_finale: bool = True,
    coda: bytes = b"",
) -> Path:
    """Una registrazione .wplay dell'app WitMotion con la struttura verificata sul WT901BLE67.

    `interi`: N × 9 int16 dei pacchetti 0x55 0x61 (accelerazione, velocità angolare, angoli);
    `registri`: (tempo ms, primo registro, 8 int16) delle risposte 0x55 0x71, ognuna preceduta dal
    comando di lettura FF AA 27 rr 00; `coda`: byte in più alla fine (un record troncato).
    """
    import struct

    record = []
    for tempo, valori in zip(tempi_ms, np.asarray(interi, dtype=np.int16), strict=True):
        record.append((tempo, 1, b"\x55\x61" + struct.pack("<9h", *valori.tolist())))
    for tempo, registro, valori in registri:
        record.append((tempo - 1, 2, bytes([0xFF, 0xAA, 0x27, registro, 0x00])))
        record.append((tempo, 1, bytes([0x55, 0x71, registro, 0x00]) + struct.pack("<8h", *valori)))
    record.sort(key=lambda r: r[0])
    dati = bytearray(f"ADDR:,00:0,VersionNumber:{firmware}\r\n$\r\n".encode())
    for n, (tempo, verso, carico) in enumerate(record):
        dati += b"$" + struct.pack("<QBI", tempo, verso, len(carico)) + carico
        if chiusura_finale or n < len(record) - 1:
            dati += b"$\r\n"
    Path(percorso).write_bytes(bytes(dati) + coda)
    return Path(percorso)


def genera_registrazione_lab(
    cartella: Path,
    nome: str = "Prova_Main720-480_20261009_181319",
    *,
    richieste: int = 20,
    impatto_s: float = 0.8,
    perdite: dict[str, int] | None = None,
    prefisso_nel_json: str | None = None,
    hz: dict[str, float] | None = None,
    coda_ms: dict[str, float] | None = None,
    calibrazione: bool = False,
    calibrazione_ricostruita: bool = False,
    via_s: float | None = None,
    porte_m: list[float] | None = None,
    passi: list[tuple[str, float]] | None = None,
    ritardo_extra: dict[str, tuple[float, float, float]] | None = None,
    app: str = "Tekna-Cam Lab",
) -> Path:
    """Una prova di Tekna-Cam Lab con la struttura verificata sui file veri: video a 240 fps in
    richieste da 16 frame, .json con i tempi della camera, CSV degli IMU a 200 Hz in gruppi di 8
    campioni con lo stesso tempo di arrivo (ritardi di 12-35 ms), un impatto a `impatto_s` dallo
    zero del video. `perdite`: per posizione, uno ogni quanti gruppi si perde. Il dorso non
    trasmette: il suo CSV ha dati di due ore prima. Con `prefisso_nel_json` il .json nomina file
    con un altro prefisso, come dopo averli rinominati. Ritorna il percorso del .json.

    Come la versione del 13 ottobre 2026: `hz` per posizione (sacro e dorso a 50 Hz); `coda_ms` un
    ritardo costante in più sugli arrivi (la coda del Bluetooth); `calibrazione` il ritardo che l'app
    misurerebbe battendo il sensore (la mediana di arrivo meno tempo vero); `via_s` il via dall'app a
    quei secondi dallo zero del video; `porte_m` il layout delle fotocellule scelto (non collegate).
    Con `calibrazione_ricostruita` (versione del 15 ottobre) anche il ritardo dei colpi sull'orologio
    ricostruito: qui quello dell'impatto, ricostruendo l'orologio di questo CSV come fa l'app. `app`: chi ha
    scritto la prova ("Tekna-Cam Lab" o il fork "Tekna Dok").

    Con `passi` (lato, istante del contatto in s dallo zero del video) una corsa: c'è anche il piede
    destro; ogni piede ha l'impatto (12 g) al suo contatto, l'appoggio fino a 0,15 s dopo, la frustata
    dello stacco e il volo (6 g); il bacino è a 2,5 g negli appoggi e a 0,4 g nei voli (prima del primo
    contatto a 2 g, la partenza). `ritardo_extra`: per posizione (da s, a s, ms) un ritardo in più sugli
    arrivi dei gruppi in quella finestra (la coda del Bluetooth che cresce)."""
    import json

    cartella = Path(cartella)
    per_richiesta, tick = 16, 375  # 375/90000 s: 240 fps
    n_frame = richieste * per_richiesta
    genera_video(cartella / f"{nome}.mp4", [i * tick for i in range(n_frame)], larghezza=64, altezza=48)
    periodo_ns = tick * 10**9 // 90000
    t0 = 5_000_000_000_000
    perdite = {"sacro": 5} if perdite is None else perdite
    hz, coda_ms, ritardo_extra = hz or {}, coda_ms or {}, ritardo_extra or {}
    nel_json = nome if prefisso_nel_json is None else f"{prefisso_nel_json}_{nome.split('_', 1)[1]}"
    flussi = []
    posizioni = [("piedeSX", "Piede SX"), ("sacro", "Sacro"), ("dorso", "Dorso")]
    if passi:
        posizioni.insert(1, ("piedeDX", "Piede DX"))
    for posizione, nome_flusso in posizioni:
        inizio = t0 - 500_000_000 if posizione != "dorso" else t0 - 7200 * 10**9
        frequenza = hz.get(posizione, 200)
        passo = round(1e9 / frequenza)
        tempi_veri = inizio + np.arange(0, 8 * ((n_frame * periodo_ns + 800_000_000) // (8 * passo))) * passo
        valori = np.zeros((len(tempi_veri), 9))
        valori[:, 2] = 1.0
        valori[np.argmin(np.abs(tempi_veri - (t0 + impatto_s * 1e9))), 2] = 8.0
        if passi:
            _corsa(valori, (tempi_veri - t0) / 1e9, posizione, passi)
        righe = ["t_ns,ax_g,ay_g,az_g,gx_dps,gy_dps,gz_dps,roll_deg,pitch_deg,yaw_deg"]
        ogni = perdite.get(posizione, 0)
        ritardi = []
        for gruppo in range(len(tempi_veri) // 8):
            if ogni and gruppo % ogni == ogni - 1:
                continue
            ritardo = ((12, 20, 35, 15)[gruppo % 4] + coda_ms.get(posizione, 0.0)) * 1_000_000
            if posizione in ritardo_extra:
                da, a, extra = ritardo_extra[posizione]
                if da <= (tempi_veri[8 * gruppo] - t0) / 1e9 < a:
                    ritardo += extra * 1_000_000
            arrivo = int(tempi_veri[8 * gruppo + 7] + ritardo)
            for k in range(8 * gruppo, 8 * gruppo + 8):
                righe.append(f"{arrivo}," + ",".join(f"{v:.5f}" for v in valori[k]))
                ritardi.append((arrivo - tempi_veri[k]) / 1e6)
        (cartella / f"{nome}_imu_{posizione}.csv").write_text("\n".join(righe) + "\n", encoding="utf-8")
        ricostruito_ms = None
        if calibrazione_ricostruita:
            from tva_core.orologio_imu import ricostruisci_orologio

            dati = np.array([[float(x) for x in r.split(",")] for r in righe[1:]])
            orologio = ricostruisci_orologio(dati[:, 0].astype(np.int64), dati[:, 7:10], dati[:, 4:7], passo)
            vero = tempi_veri[np.argmin(np.abs(tempi_veri - (t0 + impatto_s * 1e9)))]
            ricostruito_ms = (orologio.tempi_ns[int(np.argmax(dati[:, 3]))] - vero) / 1e6  # l'impatto
        flusso = {
            "key": f"wit:{posizione}", "name": f"{nome_flusso} · WT901BLE67",
            "kind": "witmotion_wt9011dcl_bt50",
            "file": f"Documents/Tekna-Cam-Lab/{nel_json}_imu_{posizione}.csv",
            "timestamp_kind": "arrival", "nominal_hz": frequenza,
            "status_at_end": "in streaming" if posizione != "dorso" else "connessione…",
            "metadata": {"ble_name": "WT901BLE67", "address": "00:00:00:00:00:00", "target_hz": frequenza,
                         "reconnects": 1, "battery_percent": 80, "acc_range_g": 16, "gyro_range_dps": 2000},
        }  # fmt: skip
        if calibrazione and posizione != "dorso":  # i colpi cadono a caso dentro i gruppi di 8
            mediana = float(np.median(ritardi))
            flusso["delay_calibration"] = {
                "median_ms": round(mediana, 1), "spread_ms": 6.0, "knocks": 5,
                "delays_ms": [round(mediana + d, 1) for d in (-3, -1, 0, 1, 3)],
                "date": "2026-10-13T10:00:00+02:00",
                "method": "knock on the phone: WitMotion arrival time minus phone accelerometer timestamp",
            }  # fmt: skip
            if ricostruito_ms is not None:
                flusso["delay_calibration"] |= {
                    "rebuilt_median_ms": round(ricostruito_ms, 1), "rebuilt_spread_ms": 4.0,
                    "rebuilt_delays_ms": [round(ricostruito_ms + d, 1) for d in (-2, 0, 2)],
                }  # fmt: skip
        flussi.append(flusso)
    dati = {
        "app": app, "app_version": "0.2.0-lab", "video_file": f"{nel_json}.mp4", "fps": 240,
        "timing": {
            "first_request_sensor_timestamp_ns": t0,
            "first_frame_sensor_timestamp_ns": t0 + per_richiesta * periodo_ns,
            "last_request_sensor_timestamp_ns": t0 + (richieste - 1) * per_richiesta * periodo_ns,
        },
        "capture_mode": {"session": "MTK_SMVR", "frames_per_request": per_richiesta},
        "file_analysis": {"frames": n_frame, "span_s": (n_frame - 1) * periodo_ns / 1e9},
        "sensors": {"time_base": "elapsedRealtimeNanos", "streams": flussi},
    }  # fmt: skip
    if via_s is not None:
        via = t0 + round(via_s * 1e9)
        dati["start"] = {
            "starter": "app", "t0_ns": via,
            "t0_clock": "elapsedRealtimeNanos (same as the video and IMU timestamps)",
            "t0_source": "AudioTrack timestamp of the via sound",
            "t0_uncertainty": "+ latency of the audio device (USB speaker): not yet calibrated",
            "phases": [{"phase": "posti", "presented_ns": via - 3_500_000_000},
                       {"phase": "pronti", "presented_ns": via - 2_000_000_000},
                       {"phase": "via", "presented_ns": via}],
            "pause_ms": 2000, "aborted": False, "abort_reason": None,
        }  # fmt: skip
    if via_s is not None or porte_m is not None:
        dati["trial"] = {
            "configuration": "D" if via_s is not None else "E", "aborted": False, "abort_reason": None,
            "gate_layout": None if porte_m is None else {
                "id": "layout", "name": "Blocchi", "distances_m": porte_m, "mode": "beam", "buzzer": False,
                "end_gate": None, "connected": False,
            },
        }  # fmt: skip
    percorso = cartella / f"{nome}.json"
    percorso.write_text(json.dumps(dati, indent=2, ensure_ascii=False), encoding="utf-8")
    return percorso


def _corsa(valori: np.ndarray, t: np.ndarray, posizione: str, passi: list[tuple[str, float]]) -> None:
    """|a| di una corsa in `valori` (g sull'asse z, il resto a zero): vedi `genera_registrazione_lab`."""
    contatti = sorted(c for _, c in passi)
    if posizione == "sacro":
        modulo = np.where(t < contatti[0], 2.0, 0.4)
        for c in contatti:
            modulo[(t >= c) & (t < c + 0.15)] = 2.5
    elif posizione.startswith("piede"):
        lato = posizione[-2:].lower()
        propri = sorted(c for lt, c in passi if lt == lato)
        modulo = np.ones(len(t))
        for n, c in enumerate(propri):
            dopo = propri[n + 1] if n + 1 < len(propri) else c + 0.5
            modulo[(t >= c) & (t < c + 0.15)] = 1.5
            modulo[(t >= c + 0.15) & (t < c + 0.165)] = 12.0  # la frustata dello stacco
            modulo[(t >= c + 0.165) & (t < dopo - 0.01)] = 6.0  # il volo
            modulo[np.argmin(np.abs(t - c))] = 12.0  # l'impatto
    else:
        return
    valori[:, :3] = 0.0
    valori[:, 2] = modulo


def genera_fotocellule(
    percorso: Path, prove: list[tuple[str, str, list[tuple[float, float]]]], gruppi: int = 8
) -> Path:
    """Un'esportazione Excel delle fotocellule come quella vera: una riga per prova con ora (testo,
    al minuto), nome, esercizio vuoto, totali e `gruppi` terne «T», «L», «V» (le vuote in fondo).
    `prove`: (ora «AAAA-MM-GG hh:mm», nome, [(tempo del tratto s, lunghezza m)…])."""
    import zipfile
    from xml.sax.saxutils import escape

    condivise: list[str] = []

    def testo(valore: str) -> str:
        if valore not in condivise:
            condivise.append(valore)
        return str(condivise.index(valore))

    def lettera(colonna: int) -> str:
        nome = ""
        colonna += 1
        while colonna:
            colonna, resto = divmod(colonna - 1, 26)
            nome = chr(ord("A") + resto) + nome
        return nome

    def riga(numero: int, celle: list[str | float | None]) -> str:
        parti = []
        for colonna, valore in enumerate(celle):
            if valore is None:
                continue
            posto = f"{lettera(colonna)}{numero}"
            if isinstance(valore, str):
                parti.append(f'<c r="{posto}" t="s"><v>{testo(valore)}</v></c>')
            else:
                parti.append(f'<c r="{posto}"><v>{valore:g}</v></c>')
        return f'<row r="{numero}">{"".join(parti)}</row>'

    intestazione = [None, "Nome", "Esercizio", "Tempo totale(s)", "Distanza totale(m)", "Velocità media(m/s)",
                    "Velocità massima(m/s)", *(["T", "L", "V"] * gruppi)]  # fmt: skip
    righe = [riga(1, intestazione)]
    for n, (ora, nome, tratti) in enumerate(prove, start=2):
        tempo, distanza = sum(t for t, _ in tratti), sum(lunghezza for _, lunghezza in tratti)
        velocita = [round(lunghezza / t, 2) for t, lunghezza in tratti]
        celle = [ora, nome, None, round(tempo, 3), distanza, round(distanza / tempo, 2), max(velocita)]
        for (t, lunghezza), v in zip(tratti, velocita, strict=True):
            celle += [t, lunghezza, v]
        righe.append(riga(n, celle))
    principale = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    relazioni = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    pacchetto = "http://schemas.openxmlformats.org/package/2006/relationships"
    foglio = f'<worksheet xmlns="{principale}"><sheetData>{"".join(righe)}</sheetData></worksheet>'
    stringhe = "".join(f"<si><t>{escape(s)}</t></si>" for s in condivise)
    with zipfile.ZipFile(percorso, "w") as archivio:
        archivio.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="xml" ContentType="application/xml"/></Types>',
        )
        archivio.writestr(
            "xl/workbook.xml",
            f'<workbook xmlns="{principale}" xmlns:r="{relazioni}"><sheets>'
            '<sheet name="All" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        archivio.writestr(
            "xl/_rels/workbook.xml.rels",
            f'<Relationships xmlns="{pacchetto}"><Relationship Id="rId1" Type="{relazioni}/worksheet" '
            'Target="worksheets/sheet1.xml"/></Relationships>',
        )
        archivio.writestr("xl/worksheets/sheet1.xml", foglio)
        archivio.writestr(
            "xl/sharedStrings.xml", f'<sst xmlns="{principale}" count="{len(condivise)}">{stringhe}</sst>'
        )
    return Path(percorso)
