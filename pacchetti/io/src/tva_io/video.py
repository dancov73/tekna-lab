"""Importatore video (§11 della sessione 01).

Produce una sorgente video con due tracce, Video (tabella dei PTS) e Audio (solo descritta),
più i controlli sulla frequenza. La tabella dei PTS si legge senza decodificare, dai soli
pacchetti, ed è conservata in cache.

Dei metadati si leggono solo quelli elencati qui: la posizione GPS non viene mai importata.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction
from pathlib import Path

import av
import numpy as np
import platformdirs

from tva_core import (
    NS_PER_S,
    OrigineTimestamp,
    Provenienza,
    Sorgente,
    TracciaAudio,
    TracciaVideo,
    Valore,
    tick_in_ns,
)
from tva_io.impronta import calcola_impronta

SOGLIA_BUCO = 1.5
"""Un intervallo oltre 1,5 volte il mediano segnala frame persi."""
TOLLERANZA_FREQUENZA = 0.01
"""Scarto relativo tra frequenza di cattura dichiarata nel file ed effettiva oltre cui si avvisa."""
RAPPORTO_STIRATI = 2.0
"""Oltre questo rapporto i tempi sono stirati (rallentatore salvato come video normale),
non solo imprecisi."""

CHIAVI_FPS_CATTURA = ("com.android.capture.fps", "com.apple.quicktime.capture.fps")
CHIAVI_MARCA = ("com.android.manufacturer", "com.apple.quicktime.make", "make")
CHIAVI_MODELLO = ("com.android.model", "com.apple.quicktime.model", "model")

VERSIONE_CACHE = 1
LETTO_DAL_FILE = "metadato del file"


class CodiceAvviso(StrEnum):
    FRAME_PERSI = "frame_persi"
    FREQUENZA_VARIABILE = "frequenza_variabile"
    FREQUENZA_DISCREPANTE = "frequenza_discrepante"
    TEMPI_STIRATI_SOSPETTI = "tempi_stirati_sospetti"
    DISPOSITIVO_MANCANTE = "dispositivo_mancante"
    AUDIO_ASSENTE = "audio_assente"


@dataclass(frozen=True)
class Avviso:
    codice: CodiceAvviso
    messaggio: str


@dataclass(frozen=True)
class ControlloFrequenza:
    fps_effettivi: float | None
    """Media sugli intervalli senza buchi."""
    fps_cattura: Valore[float] | None
    """Frequenza di cattura scritta nel file, se c'è."""
    intervallo_mediano_ns: int | None
    intervallo_min_ns: int | None
    intervallo_max_ns: int | None
    indici_dopo_buco: tuple[int, ...]
    """Indice del primo frame dopo ogni buco."""
    frequenza_variabile: bool


@dataclass(frozen=True)
class RisultatoImport:
    sorgente: Sorgente
    controllo: ControlloFrequenza
    avvisi: tuple[Avviso, ...]

    def ha(self, codice: CodiceAvviso) -> bool:
        return any(a.codice == codice for a in self.avvisi)


@dataclass(frozen=True)
class TabellaPts:
    pts: np.ndarray
    chiave: np.ndarray
    time_base: Fraction


def cartella_cache_predefinita() -> Path:
    return platformdirs.user_cache_path("tva", appauthor=False) / "pts"


def file_cache_pts(cartella_cache: Path, sha256: str) -> Path:
    return cartella_cache / f"{sha256}.npz"


def leggi_tabella_pts(
    percorso: Path, sha256: str | None = None, cartella_cache: Path | None = None
) -> TabellaPts:
    """Tabella dei PTS dai pacchetti, senza decodifica. Usa la cache se c'è l'hash del file."""
    file_cache = file_cache_pts(cartella_cache, sha256) if (cartella_cache and sha256) else None
    if file_cache is not None and file_cache.is_file():
        with np.load(file_cache) as dati:
            if int(dati["versione"]) == VERSIONE_CACHE:
                return TabellaPts(
                    dati["pts"], dati["chiave"], Fraction(int(dati["tb_num"]), int(dati["tb_den"]))
                )

    with av.open(str(percorso)) as contenitore:
        stream = contenitore.streams.video[0]
        pts, chiave = [], []
        for pacchetto in contenitore.demux(stream):
            if pacchetto.pts is None:  # pacchetto vuoto di fine file
                continue
            pts.append(pacchetto.pts)
            chiave.append(pacchetto.is_keyframe)
        time_base = Fraction(stream.time_base)
    pts_arr = np.asarray(pts, dtype=np.int64)
    ordine = np.argsort(pts_arr, kind="stable")  # con B-frame l'ordine di decodifica differisce
    tabella = TabellaPts(pts_arr[ordine], np.asarray(chiave, dtype=bool)[ordine], time_base)

    if file_cache is not None:
        file_cache.parent.mkdir(parents=True, exist_ok=True)
        np.savez(
            file_cache,
            versione=VERSIONE_CACHE,
            pts=tabella.pts,
            chiave=tabella.chiave,
            tb_num=time_base.numerator,
            tb_den=time_base.denominator,
        )
    return tabella


def controlla_frequenza(
    tempi_ns: np.ndarray, time_base: Fraction, fps_cattura: Valore[float] | None
) -> tuple[ControlloFrequenza, list[Avviso]]:
    avvisi: list[Avviso] = []
    if len(tempi_ns) < 2:
        return ControlloFrequenza(None, fps_cattura, None, None, None, (), False), avvisi

    intervalli = np.diff(tempi_ns)
    mediano = int(np.median(intervalli))
    buchi = intervalli > SOGLIA_BUCO * mediano
    regolari = intervalli[~buchi]
    fps_effettivi = NS_PER_S / float(regolari.mean())

    # Con un time base grossolano anche un video a frequenza fissa oscilla di un tick.
    tick_ns = float(time_base) * NS_PER_S
    variabile = bool(np.ptp(regolari) > max(0.02 * mediano, 2 * tick_ns))

    indici_dopo_buco = tuple(int(i) + 1 for i in np.flatnonzero(buchi))
    if indici_dopo_buco:
        avvisi.append(
            Avviso(
                CodiceAvviso.FRAME_PERSI,
                f"{len(indici_dopo_buco)} buchi oltre {SOGLIA_BUCO}× l'intervallo mediano",
            )
        )
    if variabile:
        avvisi.append(
            Avviso(
                CodiceAvviso.FREQUENZA_VARIABILE,
                f"intervalli tra {regolari.min() / 1e6:.3f} e {regolari.max() / 1e6:.3f} ms: "
                "la posizione di ogni frame va letta dal suo PTS",
            )
        )
    if fps_cattura is not None:
        rapporto = fps_cattura.valore / fps_effettivi
        if rapporto > RAPPORTO_STIRATI:
            avvisi.append(
                Avviso(
                    CodiceAvviso.TEMPI_STIRATI_SOSPETTI,
                    f"cattura dichiarata {fps_cattura.valore:g} fps, tempi del file a "
                    f"{fps_effettivi:.1f} fps (circa {rapporto:.1f}×): va dichiarata la "
                    "frequenza reale di cattura e i tempi diventano ricostruiti",
                )
            )
        elif abs(rapporto - 1) > TOLLERANZA_FREQUENZA:
            avvisi.append(
                Avviso(
                    CodiceAvviso.FREQUENZA_DISCREPANTE,
                    f"cattura dichiarata {fps_cattura.valore:g} fps, effettivi {fps_effettivi:.1f} "
                    f"({(rapporto - 1) * 100:+.1f}%): da verificare con il test del LED",
                )
            )

    controllo = ControlloFrequenza(
        fps_effettivi=fps_effettivi,
        fps_cattura=fps_cattura,
        intervallo_mediano_ns=mediano,
        intervallo_min_ns=int(regolari.min()),
        intervallo_max_ns=int(regolari.max()),
        indici_dopo_buco=indici_dopo_buco,
        frequenza_variabile=variabile,
    )
    return controllo, avvisi


def _primo_tag(tag: dict[str, str], chiavi: tuple[str, ...]) -> tuple[str, str] | None:
    for chiave in chiavi:
        if tag.get(chiave, "").strip():
            return chiave, tag[chiave].strip()
    return None


def importa_video(
    percorso: Path,
    *,
    cartella_cache: Path | None = None,
    dispositivo_dichiarato: str | None = None,
    usa_cache: bool = True,
) -> RisultatoImport:
    percorso = Path(percorso).resolve()
    impronta = calcola_impronta(percorso)
    if usa_cache and cartella_cache is None:
        cartella_cache = cartella_cache_predefinita()
    tabella = leggi_tabella_pts(percorso, impronta.sha256, cartella_cache if usa_cache else None)

    with av.open(str(percorso)) as contenitore:
        tag = {k.lower(): v for k, v in contenitore.metadata.items()}
        stream = contenitore.streams.video[0]
        larghezza, altezza = stream.codec_context.width, stream.codec_context.height
        codec, profilo = stream.codec_context.name, stream.profile
        primo_frame = next(contenitore.decode(stream), None)  # la rotazione sta nei dati del frame
        rotazione = int(getattr(primo_frame, "rotation", 0) or 0)
        audio = None
        if contenitore.streams.audio:
            sa = contenitore.streams.audio[0]
            inizio = sa.start_time if sa.start_time is not None else 0
            audio = TracciaAudio(
                nome="audio",
                indice_stream=sa.index,
                frequenza_hz=sa.codec_context.sample_rate,
                canali=sa.codec_context.layout.nb_channels,
                inizio_ns=int(tick_in_ns(inizio, Fraction(sa.time_base))),
                origine_timestamp=OrigineTimestamp.DISPOSITIVO,
            )
        formato = contenitore.format.name

    traccia_video = TracciaVideo(
        nome="video",
        pts=tabella.pts,
        time_base=tabella.time_base,
        chiave=tabella.chiave,
        larghezza=larghezza,
        altezza=altezza,
        rotazione_gradi=rotazione,
        origine_timestamp=OrigineTimestamp.DISPOSITIVO,
    )

    metadati: dict[str, Valore] = {
        "contenitore": Valore(formato, Provenienza.MISURATO_AUTOMATICO, LETTO_DAL_FILE),
        "codec": Valore(f"{codec} {profilo or ''}".strip(), Provenienza.MISURATO_AUTOMATICO, LETTO_DAL_FILE),
    }
    fps_cattura = None
    if trovato := _primo_tag(tag, CHIAVI_FPS_CATTURA):
        try:
            # FFmpeg formatta i metadati numerici secondo la localizzazione del processo:
            # con quella italiana (che Qt imposta all'avvio) scrive "480,000000".
            numero = float(trovato[1].replace(",", "."))
            fps_cattura = Valore(numero, Provenienza.MISURATO_AUTOMATICO, trovato[0])
            metadati["fps_cattura"] = fps_cattura
        except ValueError:
            pass
    if creazione := tag.get("creation_time"):
        # Solo per il pre-allineamento grossolano, mai come aggancio (§4).
        metadati["creazione"] = Valore(creazione, Provenienza.MISURATO_AUTOMATICO, "creation_time")

    controllo, avvisi = controlla_frequenza(traccia_video.tempi_ns, tabella.time_base, fps_cattura)

    marca, modello = _primo_tag(tag, CHIAVI_MARCA), _primo_tag(tag, CHIAVI_MODELLO)
    if marca or modello:
        nome = " ".join(v for _, v in (marca, modello) if v)
        dispositivo = Valore(nome, Provenienza.MISURATO_AUTOMATICO, LETTO_DAL_FILE)
    elif dispositivo_dichiarato:
        dispositivo = Valore(dispositivo_dichiarato, Provenienza.DICHIARATO)
    else:
        dispositivo = None
        avvisi.append(
            Avviso(
                CodiceAvviso.DISPOSITIVO_MANCANTE,
                "marca e modello assenti: vanno dichiarati per associare il profilo ottico",
            )
        )
    if audio is None:
        avvisi.append(
            Avviso(
                CodiceAvviso.AUDIO_ASSENTE,
                "nessuna traccia audio: la sincronizzazione audio non è disponibile, servono eventi visivi",
            )
        )

    sorgente = Sorgente(
        id=impronta.sha256[:16],
        percorso=percorso,
        tipo="video",
        impronta=impronta,
        orologio=f"PTS del contenitore, time base {tabella.time_base} s",
        tracce=(traccia_video,) if audio is None else (traccia_video, audio),
        dispositivo=dispositivo,
        metadati=metadati,
    )
    return RisultatoImport(sorgente, controllo, tuple(avvisi))
