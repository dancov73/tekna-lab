# Che cosa entra nel programma installato (PyInstaller). Lo usa `costruisci.py`, che prima prepara in
# build/pacchetto le icone, i documenti e i dati della versione.
#
# Una cartella, non un file solo: le librerie di Qt restano file a parte, che chi vuole può cambiare con le
# sue (lo chiede la LGPL). Due eseguibili con le stesse librerie: Tekna Lab e il motore dei muscoli.
import sys
from pathlib import Path

QUI = Path(SPECPATH)
PROGETTO = QUI.parents[1]
PRONTI = PROGETTO / "build" / "pacchetto"
WINDOWS = sys.platform == "win32"
NOME, MOTORE = ("TeknaLab", "TeknaLabMotore") if WINDOWS else ("tekna-lab", "tekna-lab-motore")

sys.path.insert(0, str(PROGETTO / "pacchetti" / "modello" / "src"))
from tva_modello.dove import ESEGUIBILE  # noqa: E402

assert ESEGUIBILE.removesuffix(".exe") == MOTORE  # Tekna Lab lo cerca con questo nome

INUTILI = ["tkinter", "pytest", "_pytest", "ruff", "setuptools", "pip", "IPython", "matplotlib"]

app = Analysis(
    [str(QUI / "avvio.py")],
    pathex=[str(QUI)],
    datas=[
        (str(PROGETTO / "pacchetti/app/src/tva_app/risorse"), "tva_app/risorse"),
        (str(PRONTI / "documenti"), "tva_app/risorse/documenti"),
    ],
    hiddenimports=["collaudo"],
    excludes=[*INUTILI, "opensim"],  # OpenSim sta nel motore
)
motore = Analysis(
    [str(QUI / "motore.py")],
    hiddenimports=["opensim"],
    excludes=[*INUTILI, "opensim.moco", "opensim._moco", "PySide6", "cv2", "av", "onnxruntime"],
)

# I modi di disegnare senza una scrivania (macchine senza schermo, chioschi): qui non servono.
SENZA_SCRIVANIA = ("egldeviceintegrations", "/generic/", "eglfs", "linuxfb", "vnc", "vkkhrdisplay", "minimalegl")


def da_tenere(voce):
    """Su Linux le librerie del sistema restano al sistema: portarsi dietro quelle di chi costruisce romperebbe
    il programma altrove. Le dichiara `debian-control`. Di Python si tiene tutto."""
    nome, origine, _ = voce
    if WINDOWS:
        # Il lettore di video di OpenCV: Tekna Lab legge i video con PyAV.
        return not Path(nome).name.startswith("opencv_videoio_ffmpeg")
    if any(pezzo in nome.lower() for pezzo in SENZA_SCRIVANIA):
        return False
    del_sistema = origine.startswith(("/lib/", "/usr/lib/"))
    return not del_sistema or "python3" in origine


for analisi in (app, motore):
    analisi.binaries = [voce for voce in analisi.binaries if da_tenere(voce)]


def eseguibile(analisi, nome, console):
    return EXE(
        PYZ(analisi.pure),
        analisi.scripts,
        exclude_binaries=True,
        name=nome,
        console=console,
        icon=str(PRONTI / "tekna-lab.ico") if WINDOWS else None,
        version=str(PRONTI / f"{nome}.versione.txt") if WINDOWS else None,
        upx=False,
    )


COLLECT(
    # Il motore ha la console: Tekna Lab legge quello che scrive, e lanciandolo non la mostra.
    eseguibile(app, NOME, console=False),
    eseguibile(motore, MOTORE, console=True),
    app.binaries,
    app.datas,
    motore.binaries,
    motore.datas,
    name="Tekna-Lab",
    upx=False,
)
