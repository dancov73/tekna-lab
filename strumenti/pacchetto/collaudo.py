"""Il collaudo del pacchetto: nel programma installato c'è tutto e funziona? Lo lancia chi costruisce
l'installatore (`TeknaLab --collaudo <cartella>`), su una macchina senza schermo, con un video inventato.

Scrive `collaudo.txt` (una riga per controllo) e `collaudo.png` (la finestra con il video aperto); esce con 1
se qualcosa manca. Non tocca le impostazioni né i dati di chi usa il computer."""

import subprocess
import sys
import time
import traceback
from collections.abc import Callable
from pathlib import Path


def collauda(cartella: str) -> int:
    dove = Path(cartella).absolute()
    dove.mkdir(parents=True, exist_ok=True)
    righe, sbagli = [], 0
    for nome, controllo in CONTROLLI.items():
        inizio = time.monotonic()
        try:
            esito = f"ok   {nome}: {controllo(dove)}"
        except BaseException:
            sbagli += 1
            esito = f"NO   {nome}\n{traceback.format_exc()}"
        righe.append(f"{esito} ({time.monotonic() - inizio:.1f} s)")
        (dove / "collaudo.txt").write_text("\n".join(righe) + "\n", encoding="utf-8")
        if sys.stdout is not None:  # su Windows il programma non ha una console
            print(righe[-1], flush=True)
    return 1 if sbagli else 0


def _applicazione(dove: Path):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    from tva_app.tema import applica_tema

    applicazione = QApplication.instance()
    if applicazione is None:
        applicazione = QApplication(sys.argv[:1])
        applicazione.setOrganizationName("collaudo-di-tekna-lab")
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        for formato in (QSettings.Format.IniFormat, QSettings.Format.NativeFormat):
            QSettings.setPath(formato, QSettings.Scope.UserScope, str(dove / "impostazioni"))
        applica_tema(applicazione)
    return applicazione


def _risorse(dove: Path) -> str:
    from PySide6.QtGui import QFontDatabase, QGuiApplication

    from tva_app.__main__ import icona
    from tva_app.documenti import GUIDA_BREVE, LICENZA, MANUALE, documento
    from tva_app.lingua import carica_traduzioni
    from tva_app.tema import logo

    _applicazione(dove)
    assert not logo(40).isNull() and len(icona().availableSizes()) == 9, "logo o icona"
    assert "Rubik" in QFontDatabase.families(), "il carattere Rubik"
    frasi = len(carica_traduzioni("en"))
    assert frasi > 3000, "le traduzioni"
    mancano = [nome for nome in (MANUALE, GUIDA_BREVE, LICENZA) if documento(nome) is None]
    assert not mancano, f"documenti che mancano: {mancano}"
    if getattr(sys, "frozen", False):
        licenze = list((Path(sys.executable).parent / "licenze").glob("*"))
        assert len(licenze) > 15, f"nella cartella licenze ci sono {len(licenze)} voci"
    come = QGuiApplication.platformName()
    return f"logo, icone, carattere, {frasi} frasi in inglese, guide, licenze; finestre «{come}»"


def _finestra(dove: Path) -> str:
    """Scrive un video H.264, lo apre nella finestra vera, aspetta l'originale e ne fa una fotografia."""
    from tva_app.finestra import Finestra
    from tva_io.sintetici import genera_video

    applicazione = _applicazione(dove)
    video = genera_video(
        dove / "prova.mp4", [i * 3000 for i in range(40)], codec="libx264", larghezza=640, altezza=360
    )
    finestra = Finestra(cartella_proxy=dove / "proxy", cartella_libreria=dove / "libreria")
    finestra.resize(1366, 728)
    finestra.show()
    finestra.apri_video(video, chiedi=False)
    fine = time.monotonic() + 60
    while time.monotonic() < fine and not finestra.vista.tap_possibile:
        applicazione.processEvents()
        time.sleep(0.01)
    pronto, muscoli = finestra.vista.tap_possibile, finestra.python_del_modello
    for _ in range(20):  # le scritte arrivate per ultime prendono il loro posto
        applicazione.processEvents()
        time.sleep(0.01)
    finestra.grab().save(str(dove / "collaudo.png"))
    finestra.analisi.modificata = False
    finestra.close()
    applicazione.processEvents()
    assert pronto, "il fotogramma originale non è arrivato"
    assert muscoli, "il programma non trova il motore dei muscoli"
    return "un video scritto, aperto e mostrato"


def _immagini(_dove: Path) -> str:
    import cv2
    import numpy as np

    from tva_vision.posa import onnxruntime

    grigia = cv2.cvtColor(np.zeros((40, 60, 3), np.uint8), cv2.COLOR_BGR2GRAY)
    assert cv2.resize(grigia, (30, 20)).shape == (20, 30)
    return f"OpenCV {cv2.__version__}, ONNX Runtime {onnxruntime.__version__}"


def _portachiavi(_dove: Path) -> str:
    import keyring

    return type(keyring.get_keyring()).__module__


def _motore(dove: Path) -> str:
    """OpenSim nel suo programma a parte, e la risposta che dà quando mancano i file del modello."""
    from tva_modello.dove import Motore, motore_installato

    eseguibile = motore_installato()
    assert eseguibile is not None, "l'eseguibile del motore non c'è"

    def lancia(comando: list[str]) -> subprocess.CompletedProcess:
        return subprocess.run(
            comando, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600
        )

    prova = lancia([str(eseguibile), "prova"])
    assert prova.returncode == 0 and "così l'altezza è -0.5" in prova.stdout, prova.stdout + prova.stderr
    senza = lancia(Motore(eseguibile, dove / "vuota").comando(dove / "non-c-e.npz", dove / "risposta.npz"))
    assert senza.returncode == 2 and "ERRORE" in senza.stdout, senza.stdout + senza.stderr
    return "OpenSim calcola"


CONTROLLI: dict[str, Callable[[Path], str]] = {
    "risorse": _risorse,
    "finestra": _finestra,
    "immagini e rete": _immagini,
    "portachiavi": _portachiavi,
    "motore dei muscoli": _motore,
}
