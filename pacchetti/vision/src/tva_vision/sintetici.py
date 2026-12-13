"""Una fotocamera simulata con focale e distorsione note, per i test e le prove del profilo ottico.

Il foglio stampato (il bersaglio) è visto attraverso il modello di Brown-Conrady: ogni sotto-pixel
del sensore torna sul foglio togliendo la distorsione e invertendo la posa. I sotto-pixel si
mediano per pixel, come fa un sensore che integra la luce sulla sua area: senza, l'aliasing
sposterebbe gli angoli in modo sistematico.
"""

from __future__ import annotations

import cv2
import numpy as np

from tva_vision.ottica import Bersaglio, immagine_bersaglio


def fotografa_bersaglio(
    bersaglio: Bersaglio,
    matrice: np.ndarray,
    distorsione: np.ndarray,
    rvec: np.ndarray,
    centro_mm: np.ndarray,
    larghezza: int,
    altezza: int,
    *,
    sovra: int = 3,
    dpi: int = 100,
    rumore: float = 0.0,
    seme: int | None = None,
) -> np.ndarray:
    """Immagine in scala di grigi del bersaglio con il centro del foglio in `centro_mm` (camera)."""
    foglio = cv2.GaussianBlur(immagine_bersaglio(bersaglio, dpi=dpi), (0, 0), 1.0)
    px_per_mm = dpi / 25.4
    altezza_mm, larghezza_mm = foglio.shape[0] / px_per_mm, foglio.shape[1] / px_per_mm
    passi_x = (np.arange(larghezza * sovra) + 0.5) / sovra - 0.5
    passi_y = (np.arange(altezza * sovra) + 0.5) / sovra - 0.5
    uu, vv = np.meshgrid(passi_x, passi_y)
    pixel = np.stack([uu.ravel(), vv.ravel()], axis=-1).reshape(-1, 1, 2)
    criteri = (cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS, 50, 1e-12)
    ideali = cv2.undistortPoints(pixel, matrice, distorsione, R=None, P=None, criteria=criteri).reshape(-1, 2)
    rotazione = cv2.Rodrigues(np.asarray(rvec, dtype=np.float64))[0]
    meta = np.array([larghezza_mm / 2, altezza_mm / 2, 0])
    origine = np.asarray(centro_mm, dtype=np.float64) - rotazione @ meta
    omografia = np.column_stack([rotazione[:, 0], rotazione[:, 1], origine])  # foglio (mm) → normalizzati
    sul_foglio = np.column_stack([ideali, np.ones(len(ideali))]) @ np.linalg.inv(omografia).T
    forma = (altezza * sovra, larghezza * sovra)
    x = (sul_foglio[:, 0] / sul_foglio[:, 2] * px_per_mm).reshape(forma).astype(np.float32)
    y = (sul_foglio[:, 1] / sul_foglio[:, 2] * px_per_mm).reshape(forma).astype(np.float32)
    fine = cv2.remap(foglio, x, y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=90)
    immagine = cv2.resize(fine.astype(np.float32), (larghezza, altezza), interpolation=cv2.INTER_AREA)
    if rumore:
        immagine = immagine + np.random.default_rng(seme).normal(0, rumore, immagine.shape)
    return np.clip(immagine, 0, 255).astype(np.uint8)


def pose_di_prova(
    n: int, larghezza: int, altezza: int, matrice: np.ndarray, distanza_mm: float, seme: int = 3
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Pose (rvec, centro in mm) che portano il bersaglio in tutta l'immagine, inclinato in più modi."""
    rng = np.random.default_rng(seme)
    pose = []
    for i in range(n):
        u = larghezza * (0.2 + 0.6 * (i % 4) / 3)
        v = altezza * (0.2 + 0.6 * ((i // 4) % 4) / 3)
        centro = np.array([(u - matrice[0, 2]) / matrice[0, 0], (v - matrice[1, 2]) / matrice[1, 1], 1.0])
        pose.append((rng.uniform(-0.45, 0.45, 3) * np.array([1, 1, 0.3]), centro * distanza_mm))
    return pose
