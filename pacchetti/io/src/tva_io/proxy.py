"""Proxy intra-frame per la navigazione (sessione 02, §2).

MJPEG a piena risoluzione, con gli stessi PTS dell'originale: ogni frame è un keyframe, quindi
seek e passo indietro costano pochi millisecondi. È un file derivato e ricostruibile: sta nella
cache locale e contiene immagini di atleti, quindi non si esporta mai.

I campioni restano in gamma TV, senza conversione (che costerebbe 3,9 ms a frame): il JPEG
risultante non è standard, ma il contenitore MOV dichiara la gamma e il decoder la rilegge.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import av
import platformdirs

from tva_io.scrittura import sostituisci

QUALITA = 3
"""Quantizzatore fisso: circa 45 dB di PSNR sulla luminanza (spike)."""


def cartella_proxy_predefinita() -> Path:
    return platformdirs.user_cache_path("tva", appauthor=False) / "proxy"


def percorso_proxy(sha256: str, cartella: Path | None = None) -> Path:
    return (cartella or cartella_proxy_predefinita()) / f"{sha256}.mov"


def genera_proxy(
    originale: Path,
    sha256: str,
    cartella: Path | None = None,
    *,
    avanzamento: Callable[[int], None] | None = None,
    annulla: Callable[[], bool] | None = None,
) -> Path | None:
    """Genera il proxy, se non c'è già. None se la generazione è stata annullata.

    Si scrive su un file temporaneo e lo si rinomina alla fine: un proxy a metà non viene mai usato.
    """
    destinazione = percorso_proxy(sha256, cartella)
    if destinazione.is_file():
        return destinazione
    destinazione.parent.mkdir(parents=True, exist_ok=True)
    temporaneo = destinazione.with_name(destinazione.stem + ".parziale.mov")

    annullato = False
    try:
        with av.open(str(originale)) as sorgente, av.open(str(temporaneo), "w") as uscita:
            ist = sorgente.streams.video[0]
            ist.codec_context.thread_type = "AUTO"
            ost = uscita.add_stream("mjpeg")
            ost.width, ost.height = ist.codec_context.width, ist.codec_context.height
            ost.pix_fmt = ist.codec_context.pix_fmt
            ost.time_base = ist.time_base
            ost.codec_context.time_base = ist.time_base
            ost.codec_context.color_range = ist.codec_context.color_range
            ost.codec_context.options = {"qmin": str(QUALITA), "qmax": str(QUALITA), "strict": "unofficial"}
            ost.codec_context.thread_type = "SLICE"  # il frame threading dell'encoder non accelera
            ost.codec_context.thread_count = 0
            for n, frame in enumerate(sorgente.decode(ist), start=1):
                if annulla is not None and annulla():
                    annullato = True
                    break
                for pacchetto in ost.encode(frame):
                    uscita.mux(pacchetto)
                if avanzamento is not None:
                    avanzamento(n)
            if not annullato:
                for pacchetto in ost.encode():
                    uscita.mux(pacchetto)
    except BaseException:
        temporaneo.unlink(missing_ok=True)
        raise
    if annullato:
        temporaneo.unlink(missing_ok=True)
        return None
    sostituisci(temporaneo, destinazione)
    return destinazione
