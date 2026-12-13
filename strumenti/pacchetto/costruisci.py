"""Costruisce Tekna Lab da installare, per il sistema su cui gira (Windows o Linux):

    uv sync --extra opensim --group pacchetto
    uv run --no-sync python strumenti/pacchetto/costruisci.py

In `dist/` lascia la cartella `Tekna-Lab` con il programma, già collaudata, e l'installatore: su Windows un
`.exe` fatto con Inno Setup, su Linux un `.deb`. Con `--codice` fa solo il file compresso del codice, da dare
insieme agli installatori (lo chiede la GPL)."""

from __future__ import annotations

import filecmp
import importlib.metadata
import os
import re
import shutil
import struct
import subprocess
import sys
import sysconfig
from pathlib import Path

QUI = Path(__file__).resolve().parent
PROGETTO = QUI.parents[1]
PRONTI = PROGETTO / "build" / "pacchetto"
USCITA = PROGETTO / "dist"
PROGRAMMA = USCITA / "Tekna-Lab"
WINDOWS = sys.platform == "win32"
sys.path.insert(0, str(PROGETTO / "pacchetti" / "app" / "src"))

from tva_app.documenti import GUIDA_BREVE, LICENZA, MANUALE  # noqa: E402
from tva_app.versione import NOME, VERSIONE  # noqa: E402

DIRITTI = "Copyright © 2026 Daniele Covino (K3IRON)"
NEI_NOMI = VERSIONE.replace(" ", "-")
"""La versione nei nomi dei file: 0.1-beta-1."""

SORGENTI_DELLE_LIBRERIE = {
    "FFmpeg (dentro PyAV)": "https://github.com/PyAV-Org/pyav-ffmpeg e https://ffmpeg.org",
    "x264 (dentro PyAV)": "https://code.videolan.org/videolan/x264",
    "x265 (dentro PyAV)": "https://bitbucket.org/multicoreware/x265_git",
    "FFmpeg (dentro OpenCV)": "https://github.com/opencv/opencv-python e https://ffmpeg.org",
    "Qt 6 (dentro PySide6)": "https://code.qt.io",
    "Simbody (dentro OpenSim)": "https://github.com/simbody/simbody",
    "CasADi (dentro OpenSim)": "https://github.com/casadi/casadi",
    "Rubik": "https://github.com/googlefonts/rubik",
    "Python": "https://www.python.org/downloads/source",
}


def numeri() -> tuple[int, int, int, int]:
    """La versione in quattro numeri, come la vuole Windows: 0.1 beta 1 è 0.1.0.1; quella finita 0.1.0.999."""
    trovati = re.fullmatch(r"(\d+)\.(\d+)(?:\.(\d+))?(?: beta (\d+))?", VERSIONE)
    assert trovati is not None, f"una versione scritta in un modo nuovo: {VERSIONE}"
    grande, piccola, correzione, beta = trovati.groups()
    return int(grande), int(piccola), int(correzione or 0), int(beta or 999)


def versione_debian() -> str:
    """«~» viene prima di tutto: 0.1~beta1 si aggiorna con 0.1."""
    return re.sub(r" beta (\d+)$", r"~beta\1", VERSIONE)


# ----------------------------------------------------------------------------------------- preparare


def prepara() -> None:
    shutil.rmtree(PRONTI, ignore_errors=True)
    (PRONTI / "documenti").mkdir(parents=True)
    for nome in (MANUALE, GUIDA_BREVE, LICENZA):
        shutil.copy(PROGETTO / nome, PRONTI / "documenti")
    disegna_le_icone()
    raccogli_le_licenze(PRONTI / "licenze")
    for nome, cosa in (("TeknaLab", NOME), ("TeknaLabMotore", f"{NOME}, il motore dei muscoli")):
        (PRONTI / f"{nome}.versione.txt").write_text(dati_per_windows(nome, cosa), encoding="utf-8")


def disegna_le_icone() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QApplication

    from tva_app.__main__ import MISURE_GRANDI, MISURE_PICCOLE, icona

    applicazione = QApplication.instance() or QApplication([])
    insieme, disegni = icona(), []
    for misura in (*MISURE_PICCOLE, *MISURE_GRANDI):
        immagine = insieme.pixmap(misura, misura).toImage().convertToFormat(QImage.Format.Format_ARGB32)
        assert immagine.width() == misura
        immagine.save(str(PRONTI / f"{misura}.png"))
        disegni.append((misura, _per_ico(immagine, misura)))
    testata, dove = struct.pack("<HHH", 0, 1, len(disegni)), 6 + 16 * len(disegni)
    for misura, dati in disegni:
        lato = misura % 256  # 256 si scrive zero
        testata += struct.pack("<BBBBHHII", lato, lato, 0, 0, 1, 32, len(dati), dove)
        dove += len(dati)
    (PRONTI / "tekna-lab.ico").write_bytes(testata + b"".join(dati for _, dati in disegni))
    del applicazione


def _per_ico(immagine, misura: int) -> bytes:
    """Le misure piccole senza compressione, come le leggono tutti i Windows; la più grande in PNG."""
    if misura >= 256:
        return (PRONTI / f"{misura}.png").read_bytes()
    righe = bytes(immagine.constBits())
    passo = misura * 4
    punti = b"".join(righe[y * passo : (y + 1) * passo] for y in reversed(range(misura)))
    maschera = bytes((misura + 31) // 32 * 4 * misura)
    testata = struct.pack("<IiiHHIIiiII", 40, misura, misura * 2, 1, 32, 0, len(punti), 0, 0, 0, 0)
    return testata + punti + maschera


def dati_per_windows(nome: str, cosa: str) -> str:
    """Quello che Windows mostra nelle proprietà dell'eseguibile."""
    voci = {
        "CompanyName": "K3IRON",
        "FileDescription": cosa,
        "FileVersion": VERSIONE,
        "InternalName": nome,
        "LegalCopyright": DIRITTI,
        "OriginalFilename": f"{nome}.exe",
        "ProductName": NOME,
        "ProductVersion": VERSIONE,
    }
    scritte = ", ".join(f"StringStruct({chiave!r}, {valore!r})" for chiave, valore in voci.items())
    return (
        f"VSVersionInfo(ffi=FixedFileInfo(filevers={numeri()}, prodvers={numeri()}, mask=0x3F, flags=0x2, "
        "OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)), kids=[StringFileInfo([StringTable('041004B0', "
        f"[{scritte}])]), VarFileInfo([VarStruct('Translation', [0x410, 1200])])])\n"
    )


# ------------------------------------------------------------------------------------------ licenze


def distribuzioni() -> dict[str, importlib.metadata.Distribution]:
    """I pacchetti che finiscono nel programma, con quelli di cui hanno bisogno; i nostri esclusi."""
    trovate: dict[str, importlib.metadata.Distribution] = {}
    da_vedere, visti = ["tva-app", "opensim", "pyinstaller"], set()
    while da_vedere:
        nome = re.sub(r"[-_.]+", "-", da_vedere.pop()).lower()
        if nome in visti:
            continue
        visti.add(nome)
        try:
            questa = importlib.metadata.distribution(nome)
        except importlib.metadata.PackageNotFoundError:
            continue  # serve su un altro sistema
        if not nome.startswith("tva-"):
            trovate[nome] = questa
        if nome != "pyinstaller":  # di lui resta solo l'avvio dell'eseguibile
            servono = [r for r in questa.requires or () if "extra ==" not in r]
            da_vedere += [re.split(r"[ ;<>=!~\[(]", r)[0] for r in servono]
    return dict(sorted(trovate.items()))


def raccogli_le_licenze(dove: Path) -> None:
    """I testi delle licenze di tutto quello che c'è dentro, e dove trovarne il codice."""
    dove.mkdir(parents=True)
    shutil.copy(PROGETTO / "LICENSE", dove / "Tekna Lab - GPL-3.0.txt")
    shutil.copy(PROGETTO / "pacchetti/modello/LICENSE", dove / "Apache-2.0.txt")
    shutil.copy(PROGETTO / "pacchetti/app/src/tva_app/risorse/caratteri/OFL-Rubik.txt", dove)
    for testo in (QUI / "licenze").glob("*.txt"):
        shutil.copy(testo, dove)
    shutil.copy(_licenza_di_python(), dove / "Python.txt")
    righe = [
        f"{NOME} {VERSIONE} usa anche il lavoro di altri. Per ogni parte: versione, licenza dichiarata, dove",
        "sta il suo codice. I testi delle licenze sono in questa cartella; FFmpeg, Qt e CasADi hanno la LGPL",
        "(LGPL-3.0.txt; quello dentro OpenCV LGPL-2.1.txt), x264 e x265 la GPL 2 o successive (GPL-2.0.txt).",
        "",
    ]
    for nome, questa in distribuzioni().items():
        dati = questa.metadata
        licenza = dati.get("License-Expression") or (dati.get("License") or "").split("\n")[0]
        pagine = [p.split(", ", 1)[1] for p in dati.get_all("Project-URL") or () if "://" in p]
        codice = [p for p in pagine if re.search(r"github|gitlab|code\.qt", p) and "issues" not in p]
        pagina = next(iter(codice or pagine), dati.get("Home-page") or f"https://pypi.org/project/{nome}")
        righe.append(f"{nome} {questa.version} · {licenza or 'vedi il testo'} · {pagina}")
        for file in questa.files or ():
            e_una_licenza = re.search(r"licen[sc]e|copying|notice", file.name, re.I)
            if e_una_licenza and file.suffix in ("", ".txt", ".md"):
                vero = Path(questa.locate_file(file))
                if vero.is_file():
                    dentro = "-".join(p for p in file.parts[1:-1] if p != "licenses")
                    arrivo = dove / nome / "-".join(filter(None, (dentro, file.name)))
                    arrivo.parent.mkdir(exist_ok=True)
                    shutil.copy(vero, arrivo)
    righe += ["", *(f"{nome} · {dove_sta}" for nome, dove_sta in SORGENTI_DELLE_LIBRERIE.items())]
    (dove / "ELENCO.txt").write_text("\n".join(righe) + "\n", encoding="utf-8")


def _licenza_di_python() -> Path:
    base, libreria = Path(sys.base_prefix), Path(sysconfig.get_path("stdlib"))
    versione = f"python{sys.version_info.major}.{sys.version_info.minor}"
    candidati = (
        base / "LICENSE.txt", base / "LICENSE", libreria / "LICENSE.txt",
        Path(f"/usr/share/doc/{versione}/copyright"),
    )  # fmt: skip
    return next(c for c in candidati if c.is_file())


# ---------------------------------------------------------------------------------------- costruire


def costruisci() -> None:
    import PyInstaller.__main__

    shutil.rmtree(PROGRAMMA, ignore_errors=True)
    cartelle = ["--distpath", str(USCITA), "--workpath", str(PROGETTO / "build" / "pyinstaller")]
    PyInstaller.__main__.run([str(QUI / "tekna-lab.spec"), "--noconfirm", *cartelle])
    shutil.copytree(PRONTI / "licenze", PROGRAMMA / "licenze")
    if not WINDOWS:
        un_file_solo(PROGRAMMA)
    print(f"{PROGRAMMA}: {peso(PROGRAMMA):.0f} MB", flush=True)


def un_file_solo(cartella: Path) -> None:
    """Su Linux la stessa libreria arriva con più nomi («lib.so», «lib.so.3»): le copie diventano
    collegamenti."""
    per_peso: dict[int, list[Path]] = {}
    for file in sorted(cartella.rglob("*.so*")):
        if file.is_file() and not file.is_symlink():
            per_peso.setdefault(file.stat().st_size, []).append(file)
    for uguali in per_peso.values():
        primo = uguali[0]
        for altro in uguali[1:]:
            if filecmp.cmp(primo, altro, shallow=False):
                altro.unlink()
                altro.symlink_to(os.path.relpath(primo, altro.parent))


def peso(cartella: Path) -> float:
    return sum(f.stat().st_size for f in cartella.rglob("*") if f.is_file() and not f.is_symlink()) / 1e6


def collauda() -> None:
    """Il programma costruito, lanciato da una cartella qualunque e senza il Python del progetto."""
    dove = PROGETTO / "build" / "collaudo"
    shutil.rmtree(dove, ignore_errors=True)
    dove.mkdir(parents=True)
    eseguibile = PROGRAMMA / ("TeknaLab.exe" if WINDOWS else "tekna-lab")
    ambiente = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "VIRTUAL_ENV", "TVA_"))}
    if WINDOWS:  # con le finestre vere: senza schermo mancherebbero i caratteri del sistema, e i segni come ▶
        ambiente.pop("QT_QPA_PLATFORM", None)
    esito = subprocess.run([str(eseguibile), "--collaudo", str(dove)], cwd=dove, env=ambiente, timeout=1200)
    racconto = dove / "collaudo.txt"
    print(racconto.read_text(encoding="utf-8") if racconto.is_file() else "nessun racconto", flush=True)
    if esito.returncode != 0:
        sys.exit(f"il collaudo non è passato ({esito.returncode})")


# ------------------------------------------------------------------------------------ l'installatore


def installatore() -> Path:
    return _per_windows() if WINDOWS else _per_debian()


def _per_windows() -> Path:
    compilatore = shutil.which("iscc") or next(
        (
            str(c)
            for c in (
                Path(os.environ.get(base, "C:/")) / "Inno Setup 6" / "ISCC.exe"
                for base in ("ProgramFiles(x86)", "ProgramFiles")
            )
            if c.is_file()
        ),
        None,
    )
    if compilatore is None:
        sys.exit("manca Inno Setup 6 (https://jrsoftware.org/isinfo.php)")
    nome = f"Tekna-Lab-{NEI_NOMI}-Windows"
    definizioni = {
        "Versione": VERSIONE,
        "Numeri": ".".join(map(str, numeri())),
        "Diritti": DIRITTI,
        "Programma": PROGRAMMA,
        "Icona": PRONTI / "tekna-lab.ico",
        "Uscita": USCITA,
        "NomeDelFile": nome,
    }
    valori = [f"/D{chiave}={valore}" for chiave, valore in definizioni.items()]
    subprocess.run([compilatore, "/Qp", *valori, str(QUI / "windows.iss")], check=True)
    return USCITA / f"{nome}.exe"


def _per_debian() -> Path:
    radice = PROGETTO / "build" / "debian"
    shutil.rmtree(radice, ignore_errors=True)
    shutil.copytree(PROGRAMMA, radice / "opt" / "tekna-lab", symlinks=True)
    (radice / "usr/bin").mkdir(parents=True)
    (radice / "usr/bin/tekna-lab").symlink_to("/opt/tekna-lab/tekna-lab")
    voce = radice / "usr/share/applications/tekna-lab.desktop"
    voce.parent.mkdir(parents=True)
    voce.write_text((QUI / "tekna-lab.desktop").read_text(encoding="utf-8"), encoding="utf-8")
    icone = radice / "usr/share/icons/hicolor"
    for disegno in PRONTI.glob("[0-9]*.png"):
        arrivo = icone / f"{disegno.stem}x{disegno.stem}" / "apps" / "tekna-lab.png"
        arrivo.parent.mkdir(parents=True)
        shutil.copy(disegno, arrivo)
    documenti = radice / "usr/share/doc/tekna-lab"
    documenti.mkdir(parents=True)
    (documenti / "copyright").write_text(
        f"{NOME}, {DIRITTI}.\nGNU GPL versione 3 o successive: /usr/share/common-licenses/GPL-3\n"
        "Le parti fatte da altri e le loro licenze: /opt/tekna-lab/licenze\n",
        encoding="utf-8",
    )
    controllo = radice / "DEBIAN"
    controllo.mkdir()
    (controllo / "control").write_text(
        (QUI / "debian-control")
        .read_text(encoding="utf-8")
        .format(versione=versione_debian(), peso=round(peso(radice) * 1000)),
        encoding="utf-8",
    )
    nome = USCITA / f"Tekna-Lab-{NEI_NOMI}-Linux.deb"
    subprocess.run(["dpkg-deb", "--root-owner-group", "-Zxz", "--build", str(radice), str(nome)], check=True)
    return nome


def codice() -> Path:
    """Il codice da cui nasce questa versione: quello dell'ultimo commit, senza la storia."""
    nome = USCITA / f"Tekna-Lab-{NEI_NOMI}-codice.zip"
    USCITA.mkdir(exist_ok=True)
    comando = ["git", "archive", f"--prefix=tekna-lab-{NEI_NOMI}/", "-o", str(nome), "HEAD"]
    subprocess.run(comando, cwd=PROGETTO, check=True)
    return nome


def main() -> None:
    if sys.argv[1:] == ["--codice"]:
        fatto = codice()
    else:
        prepara()
        costruisci()
        collauda()
        fatto = installatore()
    print(f"{fatto.name}: {fatto.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
