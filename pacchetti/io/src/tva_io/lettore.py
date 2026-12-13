"""Lettura del frame i-esimo, esatto (§3 della sessione 01 e spike della sessione 02).

Il frame si identifica dal suo PTS, mai dalla posizione nominale. Per raggiungerlo si salta
al keyframe precedente e si decodifica in avanti; se il frame richiesto è poco più avanti
dell'ultimo letto e non c'è un keyframe in mezzo, si prosegue senza salto.

La lettura si può interrompere tra un frame e l'altro: serve quando il coach si è già spostato
su un altro frame e questo non interessa più.

Per arrivare a un frame si decodificano comunque quelli che lo precedono dal keyframe: chi legge
può farsi consegnare quelli che gli interessano (per esempio per tenerli in memoria).

Con un video di soli keyframe (il proxy MJPEG) ogni frame si decodifica da solo: andando avanti di
poco si scorrono i pacchetti senza decodificarli e si decodifica solo quello richiesto (serve alla
riproduzione, che salta frame); più lontano si salta direttamente al frame, senza leggere quelli in
mezzo (serve a chi trascina la linea del tempo).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import av
import numpy as np

SALTO_INTRA = 16
"""In un video di soli keyframe: oltre questi frame in avanti si salta, invece di scorrere i pacchetti."""


class ErroreFrame(RuntimeError):
    pass


class LettoreFrame:
    def __init__(
        self, percorso: Path, pts: np.ndarray, chiave: np.ndarray | None = None, *, solo_intra: bool = False
    ):
        self._contenitore = av.open(str(percorso))
        self._stream = self._contenitore.streams.video[0]
        self._solo_intra = solo_intra
        # Il multithreading a frame ritarda l'uscita dei frame: con un pacchetto alla volta non serve.
        self._stream.codec_context.thread_type = "SLICE" if solo_intra else "AUTO"  # AUTO: 4 volte più veloce
        self._pacchetti = None
        self._pts = np.asarray(pts, dtype=np.int64)
        self._chiavi = None if chiave is None else self._pts[np.asarray(chiave, dtype=bool)]
        self._decodifica = None
        self._ultimo_pts: int | None = None
        self.salti = 0
        """Quante volte il lettore ha dovuto saltare a un keyframe (per le misure)."""

    def __len__(self) -> int:
        return len(self._pts)

    def __enter__(self) -> LettoreFrame:
        return self

    def __exit__(self, *_: object) -> None:
        self.chiudi()

    def chiudi(self) -> None:
        self._decodifica = None
        self._contenitore.close()

    def _serve_un_salto(self, obiettivo: int) -> bool:
        if self._decodifica is None or self._ultimo_pts is None or obiettivo <= self._ultimo_pts:
            return True
        if self._chiavi is None:
            return False
        # Un keyframe tra l'ultimo frame letto e l'obiettivo: saltarci costa meno che decodificare tutto.
        return bool(np.any((self._chiavi > self._ultimo_pts) & (self._chiavi <= obiettivo)))

    def frame_da_decodificare(self, indice: int) -> int:
        """Quanti frame vanno decodificati per arrivare a `indice`: dall'ultimo letto se si può
        proseguire, altrimenti dal keyframe che lo precede. Dice se la lettura sarà breve o lunga."""
        obiettivo = int(self._pts[indice])
        if self._solo_intra:
            return 1
        if not self._serve_un_salto(obiettivo):
            return indice - int(np.searchsorted(self._pts, self._ultimo_pts))
        if self._chiavi is None or not len(self._chiavi):
            return indice + 1
        prima = self._chiavi[self._chiavi <= obiettivo]
        return indice - int(np.searchsorted(self._pts, prima[-1])) + 1 if len(prima) else indice + 1

    def frame(
        self,
        indice: int,
        *,
        annulla: Callable[[], bool] | None = None,
        raccogli: Callable[[int, av.VideoFrame], None] | None = None,
        da_raccogliere: set[int] | frozenset[int] = frozenset(),
    ) -> av.VideoFrame | None:
        """Il frame con il PTS di posizione `indice`, oppure None se la lettura è stata annullata.

        I frame incontrati prima dell'obiettivo con PTS in `da_raccogliere` vanno a `raccogli`.
        """
        obiettivo = int(self._pts[indice])
        if self._solo_intra:
            return self._frame_intra(obiettivo, annulla)
        if self._serve_un_salto(obiettivo):
            self._contenitore.seek(obiettivo, stream=self._stream, backward=True, any_frame=False)
            self._decodifica = self._contenitore.decode(self._stream)
            self._ultimo_pts = None
            self.salti += 1
        for frame in self._decodifica:
            if annulla is not None and annulla():
                self._decodifica = None  # stato del decoder a metà strada: al prossimo giro si salta
                return None
            if frame.pts is None:
                continue
            self._ultimo_pts = frame.pts
            if raccogli is not None and frame.pts < obiettivo and frame.pts in da_raccogliere:
                raccogli(frame.pts, frame)
            if frame.pts >= obiettivo:
                if frame.pts != obiettivo:
                    raise ErroreFrame(f"cercato il PTS {obiettivo}, trovato {frame.pts}")
                return frame
        self._decodifica = None
        raise ErroreFrame(f"PTS {obiettivo} oltre la fine del file")

    def _lontano(self, obiettivo: int) -> bool:
        """Soli keyframe: l'obiettivo è molti frame più avanti dell'ultimo letto."""
        distanza = np.searchsorted(self._pts, obiettivo) - np.searchsorted(self._pts, self._ultimo_pts)
        return bool(distanza > SALTO_INTRA)

    def _frame_intra(self, obiettivo: int, annulla: Callable[[], bool] | None) -> av.VideoFrame | None:
        if (
            self._pacchetti is None
            or self._ultimo_pts is None
            or obiettivo <= self._ultimo_pts
            or self._lontano(obiettivo)
        ):
            self._contenitore.seek(obiettivo, stream=self._stream, backward=True, any_frame=False)
            self._pacchetti = self._contenitore.demux(self._stream)
            self._ultimo_pts = None
            self.salti += 1
        for pacchetto in self._pacchetti:
            if annulla is not None and annulla():
                return None  # nessuno stato a metà: il prossimo pacchetto è ancora buono
            if pacchetto.pts is None:
                continue
            self._ultimo_pts = pacchetto.pts
            if pacchetto.pts >= obiettivo:
                if pacchetto.pts != obiettivo:
                    raise ErroreFrame(f"cercato il PTS {obiettivo}, trovato {pacchetto.pts}")
                frame = next(iter(self._stream.codec_context.decode(pacchetto)), None)
                if frame is None:
                    raise ErroreFrame(
                        f"il pacchetto {obiettivo} non dà un frame: non è un video di soli keyframe"
                    )
                return frame
        self._pacchetti = None
        raise ErroreFrame(f"PTS {obiettivo} oltre la fine del file")

    def rgb(self, indice: int, **opzioni) -> np.ndarray | None:
        """Il frame convertito in RGB: la conversione si fa solo per i frame da mostrare."""
        frame = self.frame(indice, **opzioni)
        return None if frame is None else frame.to_ndarray(format="rgb24")
