"""I punti del corpo in un fotogramma, con una rete già addestrata: RTMPose a 26 punti, piedi compresi.

Due modelli ONNX di OpenMMLab (https://github.com/open-mmlab/mmpose/tree/main/projects/rtmpose),
fatti girare con onnxruntime sul processore, senza scheda grafica:

- **YOLOX** trova le persone nel fotogramma. Serve all'inizio e quando l'atleta si perde: da un
  fotogramma al successivo il riquadro si ricava dai punti già trovati.
- **RTMPose** trova i 26 punti (schema Halpe26) dentro il riquadro di una persona, ognuno con un voto
  di fiducia: vicino a 1 quando il punto si vede bene, basso quando è coperto o incerto.

La preparazione dell'immagine segue la ricetta che accompagna i modelli (`pipeline.json`): per RTMPose
il riquadro allargato di un quarto, portato alle proporzioni 3:4 e ridotto a 192×256 in RGB normalizzato;
per YOLOX l'immagine in BGR ridotta nel quadrato, con il resto a 114. La lettura dell'uscita (SimCC)
riprende rtmlib (Apache 2.0, https://github.com/Tau-J/rtmlib).

La rete stima i centri delle articolazioni come li vedrebbe una persona, non i reperi anatomici del
vocabolario: i punti che dà sono proposte, da controllare.
"""

from __future__ import annotations

import os
from pathlib import Path

import cv2
import numpy as np

# Prima di caricarlo: se no onnxruntime manda a Microsoft dei dati d'uso, con un identificativo del computer
# (https://github.com/microsoft/onnxruntime/blob/main/docs/Privacy.md).
os.environ["ORT_DISABLE_TELEMETRY"] = "1"
import onnxruntime

PUNTI_HALPE26 = (
    "naso", "occhio sx", "occhio dx", "orecchio sx", "orecchio dx", "spalla sx", "spalla dx",
    "gomito sx", "gomito dx", "polso sx", "polso dx", "anca sx", "anca dx", "ginocchio sx",
    "ginocchio dx", "caviglia sx", "caviglia dx", "testa", "collo", "bacino", "alluce sx", "alluce dx",
    "mignolo sx", "mignolo dx", "tallone sx", "tallone dx",
)  # fmt: skip
"""I 26 punti nell'ordine del modello. Destra e sinistra sono quelle dell'atleta."""

MEDIA_RGB = np.array([123.675, 116.28, 103.53], dtype=np.float32)
SCARTO_RGB = np.array([58.395, 57.12, 57.375], dtype=np.float32)
ALLARGA_RIQUADRO = 1.25
DIVISIONE_SIMCC = 2.0
"""Le uscite di RTMPose hanno due caselle per pixel dell'immagine ridotta."""
FIDUCIA_PERSONA = 0.3
"""Sotto questo voto un riquadro di YOLOX non è una persona."""


def thread_per_la_rete() -> int:
    """Quanti thread dare alla rete: i core veri meno uno, che resta all'interfaccia."""
    return max(1, (os.cpu_count() or 2) // 2 - 1)


def _sessione(modello: Path, thread: int | None) -> onnxruntime.InferenceSession:
    opzioni = onnxruntime.SessionOptions()
    opzioni.intra_op_num_threads = thread or thread_per_la_rete()
    opzioni.log_severity_level = 3  # solo gli errori
    return onnxruntime.InferenceSession(str(modello), opzioni, providers=["CPUExecutionProvider"])


class StimatorePosa:
    """Trova le persone e i punti del corpo in un'immagine RGB (altezza × larghezza × 3, uint8)."""

    def __init__(self, modello_punti: Path, modello_persone: Path | None = None, thread: int | None = None):
        self._punti = _sessione(modello_punti, thread)
        ingresso = self._punti.get_inputs()[0]
        self._ingresso_punti = ingresso.name
        self._altezza, self._larghezza = (int(n) for n in ingresso.shape[2:4])  # 256, 192
        self._persone = None if modello_persone is None else _sessione(modello_persone, thread)
        if self._persone is not None:
            ingresso = self._persone.get_inputs()[0]
            self._ingresso_persone = ingresso.name
            self._lato = int(ingresso.shape[2])  # 416 o 640
        base = Path(modello_punti).parent.name.split("_")[0] or "RTMPose"
        di_partenza = (self._altezza, self._larghezza) == (256, 192)
        self.nome = base if di_partenza else f"{base} {self._altezza}×{self._larghezza}"
        """Il modello dei punti, per dichiararlo nel metodo di ogni campione: «rtmpose-m» per la rete di
        partenza, con la misura dell'immagine per le altre («rtmpose-l 384×288»)."""

    @property
    def trova_persone(self) -> bool:
        return self._persone is not None

    def persone(self, rgb: np.ndarray) -> np.ndarray:
        """I riquadri delle persone: righe (x1, y1, x2, y2, voto), dal voto più alto."""
        if self._persone is None:
            raise RuntimeError("manca il modello che trova le persone")
        altezza, larghezza = rgb.shape[:2]
        rapporto = min(self._lato / altezza, self._lato / larghezza)
        ridotta = cv2.resize(
            rgb[:, :, ::-1],
            (int(larghezza * rapporto), int(altezza * rapporto)),
            interpolation=cv2.INTER_LINEAR,
        )
        quadrato = np.full((self._lato, self._lato, 3), 114, dtype=np.uint8)
        quadrato[: ridotta.shape[0], : ridotta.shape[1]] = ridotta
        ingresso = np.ascontiguousarray(quadrato.transpose(2, 0, 1)[None], dtype=np.float32)
        riquadri = self._persone.run(None, {self._ingresso_persone: ingresso})[0][0]
        riquadri = riquadri[riquadri[:, 4] > FIDUCIA_PERSONA].astype(np.float64)
        riquadri[:, :4] /= rapporto
        return riquadri[np.argsort(-riquadri[:, 4])]

    def punti(self, rgb: np.ndarray, riquadro: np.ndarray | list[float]) -> tuple[np.ndarray, np.ndarray]:
        """I 26 punti della persona nel riquadro (x1, y1, x2, y2): posizioni nell'immagine (26 × 2, pixel
        con il centro del primo a 0, 0) e voti di fiducia (26)."""
        x1, y1, x2, y2 = (float(v) for v in riquadro[:4])
        centro = np.array([(x1 + x2) / 2, (y1 + y2) / 2])
        lati = np.array([x2 - x1, y2 - y1]) * ALLARGA_RIQUADRO
        proporzione = self._larghezza / self._altezza
        if lati[0] > lati[1] * proporzione:
            lati[1] = lati[0] / proporzione
        else:
            lati[0] = lati[1] * proporzione
        # Dal riquadro all'immagine ridotta: scala e spostamento, senza rotazione.
        scala = self._larghezza / lati[0]
        matrice = np.array(
            [
                [scala, 0.0, self._larghezza / 2 - scala * centro[0]],
                [0.0, scala, self._altezza / 2 - scala * centro[1]],
            ]
        )
        ridotta = cv2.warpAffine(rgb, matrice, (self._larghezza, self._altezza), flags=cv2.INTER_LINEAR)
        normale = (ridotta.astype(np.float32) - MEDIA_RGB) / SCARTO_RGB
        ingresso = np.ascontiguousarray(normale.transpose(2, 0, 1)[None])
        simcc_x, simcc_y = self._punti.run(None, {self._ingresso_punti: ingresso})
        caselle = np.stack([simcc_x[0].argmax(axis=1), simcc_y[0].argmax(axis=1)], axis=1)
        fiducia = (simcc_x[0].max(axis=1) + simcc_y[0].max(axis=1)) / 2
        nella_ridotta = caselle / DIVISIONE_SIMCC
        xy = nella_ridotta / np.array([self._larghezza, self._altezza]) * lati + centro - lati / 2
        return xy.astype(np.float64), np.clip(fiducia, 0.0, 1.0).astype(np.float64)
